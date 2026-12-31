"""Formation breakdown, covering troops and local cavalry pursuit."""
from . import engine as rules


def enabled(game):
    return game["scenario"].get("rally", False)


def projects(unit):
    return rules.regular(unit) and unit.get("condition") not in ("routed", "shattered", "surrendered")


def available(unit):
    return (unit["kind"] == "cavalry" and unit["cohesion"] >= 50 and unit["fatigue"] <= 60
            and not unit.get("condition") and not unit["cooldown"])


def check_order(game, unit, kind):
    state = unit.get("condition")
    if state and kind != "hold" and not (state == "disordered" and kind == "withdraw"):
        raise rules.RuleError(f'{unit["name"]} is {state}. Hold to rally.')
    if kind == "pursue" and (not enabled(game) or not available(unit)
                              or rules.engagement_of(game, unit["id"])):
        raise rules.RuleError("Pursuit needs free cavalry with at least 50 cohesion and at most 60 fatigue.")


def validate(game, unit):
    state = unit.get("condition")
    order = unit["order"]
    if type(enabled(game)) is not bool:
        raise rules.RuleError("Invalid rally setting.")
    if state is not None:
        if (not enabled(game) or not rules.regular(unit)
                or state not in ("disordered", "routed", "shattered", "surrendered")
                or (state == "surrendered" and rules.alive(unit))
                or (order["type"] != "hold" and not (state == "disordered" and order["type"] == "withdraw"))):
            raise rules.RuleError("Invalid broken formation.")
    if type(unit.get("cut_off_defeat", False)) is not bool:
        raise rules.RuleError("Invalid defeat record.")
    if "flight" in unit:
        flight = unit["flight"]
        rules.point(flight["from"])
        if (state not in ("routed","shattered") or type(flight["ticks"]) is not int
                or not 1 <= flight["ticks"] <= 3):
            raise rules.RuleError("Invalid retreat.")
    if order["type"] == "pursue" and (not enabled(game) or unit["kind"] != "cavalry"
                                        or order["path"] or order["target"] is not None):
        raise rules.RuleError("Invalid pursuit reserve.")


def friendly(game, unit, p):
    return [u for u in game["units"].values()
            if u is not unit and rules.alive(u) and u["side"] == unit["side"]
            and not u.get("condition") and rules.distance(rules.pos(u), p) <= 1]


def covering(game, unit, point):
    return any(rules.regular(u) and u["cohesion"] >= 40 and not rules.engagement_of(game, u["id"])
               for u in friendly(game, unit, point))


def fallback(game, unit, threat):
    """An involuntary step must not run toward the fight or onto a closed span."""
    start = rules.pos(unit)
    tiles, roads = rules.maps(game)
    occupied = rules.occupancy(game)
    hostile = [rules.pos(u) for u in game["units"].values()
               if u["side"] != unit["side"] and rules.alive(u) and projects(u)
               and rules.distance(rules.pos(u), start) <= 2]
    fights = {tuple(e["hex"]) for e in game["engagements"].values()}
    # Find a way home without tracing back through the lost position.
    rear = {}
    if "supply" in game["scenario"]:
        side = unit["side"]
        positions = {s:set() for s in rules.SIDES}
        for other in game["units"].values():
            if other is not unit and rules.alive(other) and projects(other):
                positions[other["side"]].add(rules.pos(other))
        closed = set(rules.bridges.repairs(game,None)) | fights | {start,threat}
        rear = rules.supply.Network(game).trace(side,positions[side],positions[rules.enemy(side)],closed)
    choices = []
    for p in rules.neighbors(start):
        cost = rules.edge_cost(tiles, roads, start, p)
        if (not cost or p in fights or p == threat or not rules.can_enter(game, unit, p, occupied)
                or rules.distance(p, threat) < rules.distance(start, threat)):
            continue
        exposed = sum(rules.distance(p, t) <= 1 for t in hostile)
        enemy_flag = game.get("control",{}).get(f"{p[0]},{p[1]}") == rules.enemy(unit["side"])
        steps = 0
        point = p
        while point in rear and rear[point] is not None:
            point = rear[point]
            steps += 1
        choices.append((bool(exposed), enemy_flag, p not in rear, exposed, steps,
                        not covering(game, unit, p), -rules.distance(p, threat), cost, p))
    return min(choices)[-1] if choices else None


def surrender(game, unit, cause, contact):
    side = unit["side"]
    unit.update(condition="surrendered", strength=0, order=rules.hold(), cooldown=0)
    unit.pop("flight", None)
    rules.event(game, [side], f'{unit["name"]} surrendered · {cause}.', "combat", rules.pos(unit))
    rules.event(game, [rules.enemy(side)], "Enemy troops surrendered.", "combat", contact)


def forced(game, unit, target):
    """Reactions use the battlefield after combat damage, never an opponent's plan."""
    start = rules.pos(unit)
    side = unit["side"]
    prior = unit.get("condition")
    covered = covering(game, unit, start)
    if unit.get("cut_off_defeat") and not unit.get("in_supply", True) and not covered:
        surrender(game, unit, "defeated again before relief", target)
        return
    if not unit.get("in_supply", True):
        unit["cut_off_defeat"] = True
    if prior in ("routed","shattered") and not covered:
        surrender(game, unit, "caught before rallying", target)
        return
    dest = fallback(game, unit, target)
    if not dest and (start == target or not covered):
        surrender(game, unit, "no line of retreat", target)
        return
    dest = dest or start
    terrain = rules.maps(game)[0][dest]["terrain"]
    screened = covered or covering(game, unit, dest)
    mounted = [u for u in game["units"].values()
               if u["side"] != side and rules.alive(u) and u["order"]["type"] == "pursue"
               and available(u) and not rules.engagement_of(game, u["id"])
               and rules.distance(rules.pos(u), start) == 1]
    chased = bool(mounted) and not screened and terrain in ("plain","hill")
    rout = unit["cohesion"] < 15 or unit["morale"] < 24 or prior or chased
    unit["cohesion"] = max(0, round(unit["cohesion"] - (15 if rout else 8), 2))
    unit["cooldown"] = 9 if rout else 3
    unit["order"] = rules.hold()
    unit["q"], unit["r"] = dest
    unit["condition"] = "routed" if rout else "disordered"
    if chased:
        horse = min(mounted, key=lambda u: (u["fatigue"], u["id"]))
        rules.change_fatigue(game, horse, 12)
        horse["order"] = rules.hold()
        horse["cooldown"] = 3
        unit["strength"] = round(unit["strength"] * .85, 2)
        unit["morale"] = max(0, round(unit["morale"] - 10, 2))
        rules.event(game, [horse["side"]], f'{horse["name"]} pursued retreating troops.', "combat", start)
        rules.event(game, [side], f'{unit["name"]} lost stragglers to cavalry pursuit.', "combat", dest)
        if prior or unit["strength"] < 8:
            surrender(game, unit, "overtaken by cavalry", start)
            return
    if rout:
        if prior or unit["morale"] < 20 or chased:
            unit["condition"] = "shattered"
        unit["flight"] = {"ticks":3, "from":list(target)}
    state = unit["condition"]
    cover = " · retreat covered" if screened else ""
    rules.event(game, [side], f'{unit["name"]} {state} at {dest[0]},{dest[1]}{cover}.', "combat", dest)


def recover(game, unit):
    """Called once per quiet interval, before anyone moves."""
    state = unit.get("condition")
    if not state or unit["order"]["type"] != "hold":
        return
    p = rules.pos(unit)
    flight = unit.get("flight")
    if flight:
        flight["ticks"] -= 1
        if not flight["ticks"]:
            unit.pop("flight")
            if not covering(game, unit, p):
                dest = fallback(game, unit, tuple(flight["from"]))
                if dest:
                    unit["q"], unit["r"] = dest
                    rules.event(game, [unit["side"]], f'{unit["name"]} fell back again to {dest[0]},{dest[1]}.',
                                "movement", dest)
        return
    supported = bool(friendly(game, unit, p))
    if state == "shattered" and not supported:
        if not unit.get("in_supply", True) and not unit["cooldown"] and any(
                u["side"] != unit["side"] and rules.alive(u) and projects(u)
                and rules.distance(rules.pos(u), p) == 1 for u in game["units"].values()):
            surrender(game, unit, "cut off and surrounded", p)
        return
    rate = (.25 + .0075 * unit.get("supply", 100)) * (2 if supported else 1)
    unit["cohesion"] = min(100, round(unit["cohesion"] + rate * .55, 2))
    unit["morale"] = min(100, round(unit["morale"] + rate, 2))
    if not unit["cooldown"] and unit["cohesion"] >= 35 and unit["morale"] >= 35:
        unit.pop("condition")
        rules.event(game, [unit["side"]], f'{unit["name"]} rallied and can take orders.', "orders", p)


def condition_report(game, unit):
    if unit.get("condition") and rules.alive(unit):
        support = bool(friendly(game, unit, rules.pos(unit)))
        return {"rally_support":support}
    return {}


def local_reserves(game, view):
    """Exploit observed flight, or wait beside a battle already in progress."""
    if not enabled(game):
        return {}
    choices = {}
    fleeing = {rules.pos(c) for c in view["contacts"] if c["current"] and c.get("retreating")}
    battles = {tuple(u["engagement_hex"]) for u in view["units"] if u["engaged"]}
    for unit in view["units"]:
        if unit["engaged"] or not rules.alive(unit) or not available(unit):
            continue
        start = rules.pos(unit)
        targets = sorted((rules.distance(start, p), p) for p in fleeing)
        if targets and targets[0][0] <= 2:
            target = targets[0][1]
            try:
                path = rules.pathfind(game, start, target, unit=unit)
            except rules.RuleError:
                continue
            if len(path) <= 2:
                choices[unit["id"]] = dict(unit_id=unit["id"], type="attack",
                                             target=list(target), path=path)
                fleeing.remove(target)
        elif any(rules.distance(start, p) == 1 for p in battles):
            choices[unit["id"]] = dict(unit_id=unit["id"], type="pursue")
    return choices
