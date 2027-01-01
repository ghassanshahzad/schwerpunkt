"""Optional campaign march rules. Only friendly columns share a road queue."""
from math import ceil

from . import campaign, travel, engine as rules


def validate(game, roads):
    sc = game["scenario"]
    if (type(sc.get("endurance", False)) is not bool
            or (sc.get("endurance") and sc["tick_minutes"] != 30)):
        raise rules.RuleError("Endurance needs half-hour intervals.")
    gap = sc.get("column_ticks", 0)
    if type(gap) is not int or gap < 0:
        raise rules.RuleError("Invalid column interval.")
    records = game.get("traffic", [])
    if not isinstance(records, list):
        raise rules.RuleError("Invalid road traffic.")
    seen = set()
    for record in records:
        if not isinstance(record, list) or len(record) != 4:
            raise rules.RuleError("Invalid traffic record.")
        side, a, b, ticks = record
        a, b = rules.point(a), rules.point(b)
        if (side not in rules.SIDES or frozenset((a, b)) not in roads
                or (side, a, b) in seen or type(ticks) is not int or not 0 < ticks < gap):
            raise rules.RuleError("Invalid road interval.")
        seen.add((side, a, b))
    maximum = max(travel.costs(sc).values()) + 2 * (sc["travel"]["fatigue_minutes_per_km"] *
              sc["hex_km"] / sc["tick_minutes"] if "travel" in sc else 1)
    for unit in game["units"].values():
        order = unit["order"]
        credit = order.get("credit", 0)
        if type(credit) not in (float,int) or not 0 <= credit < 1 or (credit and "travel" not in sc):
            raise rules.RuleError("Invalid march credit.")
        check_pace(game, unit, order["type"], order.get("forced", False))
        missing = unit.get("straggling", 0)
        if (type(missing) not in (float,int) or not 0 <= missing <= 25
                or (missing and (not sc.get("endurance") or not rules.regular(unit)))):
            raise rules.RuleError("Invalid straggler count.")
        if "step_work" in order and (not sc.get("endurance") or not order["path"]
                or type(order["step_work"]) not in (int,float) or not 1 <= order["step_work"] <= maximum + 1e-7):
            raise rules.RuleError("Invalid march workload.")
        wait = order.get("column_wait", 0)
        if type(wait) is not int or wait < 0 or (wait and not gap):
            raise rules.RuleError("Invalid column wait.")


def edge(unit, dest, roads):
    order = unit["order"]
    if (not rules.regular(unit) or (order["type"] in ("attack", "probe") and len(order["path"]) == 1)
            or frozenset((rules.pos(unit), dest)) not in roads):
        return None
    return unit["side"], rules.pos(unit), dest


def release(game, roads, arrivals):
    """Admit the longest-waiting column, then break ties by formation ID.

    Run before contact. Actual advances alone reserve the route for future
    ticks, so a unit stopped in battle never leaves a fictitious tail.
    """
    if game["scenario"].get("column_ticks", 0) < 2:
        return
    busy = {(side, tuple(a), tuple(b)) for side, a, b, _ in game.get("traffic", [])}
    game["traffic"] = [[side, a, b, left - 1] for side, a, b, left in game.get("traffic", []) if left > 1]
    for dest, incoming in arrivals.items():
        incoming.sort(key=lambda u: (-u["order"].get("column_wait", 0), u["id"]))
        admitted = []
        for unit in incoming:
            key = edge(unit, dest, roads)
            if key and key in busy:
                order = unit["order"]
                if not order.get("column_wait"):
                    rules.event(game, [unit["side"]], f'{unit["name"]} waiting for the column ahead at '
                                f'{dest[0]},{dest[1]}.', "movement", rules.pos(unit))
                order["column_wait"] = order.get("column_wait", 0) + 1
            else:
                admitted.append(unit)
                if key:
                    busy.add(key)
        arrivals[dest] = admitted


def moved(game, unit, dest, roads):
    gap = game["scenario"].get("column_ticks", 0)
    if gap < 2:
        return
    key = edge(unit, dest, roads)
    if key:
        game["traffic"].append([unit["side"], list(rules.pos(unit)), list(dest), gap - 1])
    unit["order"].pop("column_wait", None)

def check_pace(game, unit, kind, forced):
    if type(forced) is not bool or (forced and (
            not game["scenario"].get("endurance") or not rules.regular(unit)
            or kind not in ("reserve", "march", "attack", "probe", "withdraw", "exit"))):
        raise rules.RuleError("A forced march requires a combat formation and a movement order.")


def work(sc, base, fatigue, forced, crossing):
    """Lock the workload on departure. River work cannot be hurried."""
    penalty = int(fatigue >= 60) + int(fatigue >= 85)
    if "travel" in sc:
        model = sc["travel"]
        scale = sc["hex_km"] / sc["tick_minutes"]
        change = penalty * model["fatigue_minutes_per_km"]
        if forced and not crossing:
            change -= model["forced_minutes_per_km"]
        return round(max(scale * model["minimum_minutes_per_km"], base + change * scale),8)
    return max(2, base + penalty - int(forced and not crossing))


def exert(unit, forced, ticks):
    # Percentage of surviving strength still on the road. Combat losses
    # reduce both the present troops and this pool proportionally.
    fatigue = unit["fatigue"]
    spent = ticks if forced else max(0, ticks - max(0, ceil(60 - fatigue)))
    if spent:
        unit["straggling"] = min(25, unit.get("straggling", 0) + .5 * spent)
    unit["fatigue"] = min(100, fatigue + ticks * (2 if forced else 1))


def recover(unit):
    if unit.get("straggling") and unit.get("in_supply", True):
        unit["straggling"] = max(0, unit["straggling"] - 1)


def estimate(game, unit, order, tiles, roads, wait, *, explain_pace=False):
    """Unopposed timetable. Same costs, light changes and effort as resolution."""
    previous = end = rules.pos(unit)
    repairs = rules.bridges.repairs(game, unit["side"])
    delays = []
    elapsed = wait + int(order["type"] == "exit" and not order["path"])
    managed = game["scenario"].get("endurance") and rules.regular(unit)
    limit = game["scenario"]["turn_hours"] * 60 // game["scenario"]["tick_minutes"]
    projected = unit.copy()
    forced = order.get("forced", False)
    limits = set()
    credit = 0
    for step in order["path"]:
        dest = tuple(step)
        if dest in repairs:
            done = campaign.elapsed(game, repairs.pop(dest), elapsed)
            projected["fatigue"] = min(100, projected["fatigue"] + done - elapsed)
            elapsed = done
            delays.append(list(dest))
        effort = rules.edge_cost(tiles, roads, previous, dest, rules.road_ticks(game, unit))
        if managed:
            base = effort
            crossing = tiles[dest]["terrain"] == "ford"
            effort = work(game["scenario"], base, projected["fatigue"], forced, crossing)
            if explain_pace and not forced:
                # Compare using the same fatigue at the start of each leg.
                # If any leg can gain time, the overall result may instead
                # reflect the clock or higher fatigue on later legs.
                if crossing:
                    limits.add("crossing")
                elif work(game["scenario"],base,projected["fatigue"],True,False) < effort:
                    limits.add("can_gain")
                elif game["scenario"].get("travel",{}).get("forced_minutes_per_km")==0:
                    limits.add("rules")
                else:
                    limits.add("minimum")
        if "travel" in game["scenario"]:
            done, credit = travel.timetable(game, effort, elapsed, credit)
        else:
            done = campaign.elapsed(game, effort, elapsed)
        if managed:
            exert(projected, forced, done - elapsed)
        elapsed = done
        if elapsed <= limit:
            end = dest
        previous = dest
    forecast = {}
    if managed and order["path"]:
        forecast.update(fatigue=projected["fatigue"], straggling=projected.get("straggling", 0))
        if limits and "can_gain" not in limits:
            forecast["pace_limits"] = sorted(limits)
    return elapsed, list(end), delays, forecast
