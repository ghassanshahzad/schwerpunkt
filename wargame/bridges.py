"""Bridge work, public sites and each army's last reports."""
from collections import defaultdict

from . import engine as rules

ORDERS = {"demolish", "repair"}


def sites(game):
    return game["scenario"].get("bridges", {}).get("sites", ())


def site_at(game, point):
    return next((site for site in sites(game) if rules.pos(site) == point), None)


def validate(game, tiles):
    sc = game["scenario"]
    damage = game.get("bridge_damage", {})
    memory = game.get("bridge_reports", {})
    if "bridges" not in sc:
        if damage or memory:
            raise rules.RuleError("Unexpected bridge records.")
        return
    config = sc["bridges"]
    if (not isinstance(sites(game), list) or not sites(game)
            or any(type(config[k]) is not int or config[k] <= 0 for k in ("cut_ticks", "repair_ticks"))):
        raise rules.RuleError("Bridges require sites and positive work times.")
    keys = set()
    for site in sites(game):
        p = rules.point(rules.pos(site))
        key = rules.objective_key(site)
        if (key in keys or p not in tiles or tiles[p]["terrain"] != "ford"
                or not isinstance(site["name"], str) or not site["name"].strip()):
            raise rules.RuleError("Each bridge needs a separate crossing hex and a name.")
        keys.add(key)
    for key, remaining in damage.items():
        if (key not in keys or type(remaining) not in (int, float)
                or not 0 < remaining <= config["repair_ticks"] or remaining % .5):
            raise rules.RuleError("Invalid bridge damage.")
    if any(rules.objective_key(u) in damage and rules.alive(u) for u in game["units"].values()):
        raise rules.RuleError("A formation cannot occupy a damaged bridge.")
    for side, reports in memory.items():
        if side not in rules.SIDES:
            raise rules.RuleError("Unknown bridge observer.")
        for key, report in reports.items():
            remaining = report["remaining"]
            if (key not in keys or type(remaining) not in (int, float)
                    or not 0 <= remaining <= config["repair_ticks"] or remaining % .5
                    or type(report["turn"]) is not int or not 1 <= report["turn"] <= game["turn"]
                    or type(report["tick"]) is not int
                    or not 0 <= report["tick"] <= sc["turn_hours"] * 60 // sc["tick_minutes"]):
                raise rules.RuleError("Invalid bridge report.")


def observe(game, side, visible, notify):
    if not sites(game):
        return
    memory = game.setdefault("bridge_reports", {}).setdefault(side, {})
    for site in sites(game):
        p = rules.pos(site)
        if p not in visible:
            continue
        key = rules.objective_key(site)
        previous = memory.get(key, {})
        left = game.get("bridge_damage", {}).get(key, 0)
        memory[key] = dict(remaining=left, turn=game["turn"], tick=game["tick"])
        if notify and bool(previous.get("remaining")) != bool(left):
            condition = "damaged · supply blocked" if left else "open to traffic"
            rules.event(game, [side], f'{site["name"]} bridge {condition}.', "supply", p)


def reports(game, side, visible):
    if not sites(game):
        return {}
    memory = game.get("bridge_reports", {}).get(side, {})
    return {"crossings": [
        {**site, **memory.get(rules.objective_key(site), {}), "current": rules.pos(site) in visible}
        for site in sites(game)]}


def repairs(game, side):
    """Only known work enters path estimates. None is for actual supply delivery."""
    if side is None:
        damage = game.get("bridge_damage", {})
        return {rules.pos(s): damage[rules.objective_key(s)] for s in sites(game)
                if rules.objective_key(s) in damage}
    memory = game.get("bridge_reports", {}).get(side, {})
    return {rules.pos(s): memory[rules.objective_key(s)]["remaining"] for s in sites(game)
            if memory.get(rules.objective_key(s), {}).get("remaining")}


def check(game, unit, order, *, saved=False):
    p = rules.point(order["target"])
    site = site_at(game, p)
    if (not site or unit["kind"] != "infantry" or rules.distance(rules.pos(unit), p) != 1
            or site_at(game, rules.pos(unit))):
        raise rules.RuleError("Select infantry on a bank next to the bridge.")
    if saved:
        done = order["progress"]
        limit = game["scenario"]["bridges"]["cut_ticks"] if order["type"] == "demolish" else 1
        if order["path"] or type(done) not in (int, float) or not 0 <= done < limit or done % .5:
            raise rules.RuleError("Invalid bridge order.")
        return
    if rules.engagement_of(game, unit["id"]):
        raise rules.RuleError("Disengage before ordering bridge work.")
    if any(k in order for k in ("path", "via")):
        raise rules.RuleError("Bridge work is ordered from a neighbouring bank.")
    if (p in repairs(game, unit["side"])) != (order["type"] == "repair"):
        raise rules.RuleError("The reported condition of the bridge has changed.")


def work(game, jobs, pace, activities=None):
    """Resolve bank parties after arrivals. Contact and traffic outrank demolition."""
    if not jobs:
        return
    occupied = rules.occupancy(game)
    damage = game.setdefault("bridge_damage", {})
    config = game["scenario"]["bridges"]
    teams = defaultdict(list)
    for p, unit in jobs:
        if rules.alive(unit) and not rules.engagement_of(game, unit["id"]):
            teams[p].append(unit)
    for p, team in sorted(teams.items()):
        site = site_at(game, p)
        key = rules.objective_key(site)
        if key in damage:
            # Marching columns have pioneers. HQs alone cannot open a crossing.
            eligible = []
            for u in team:
                if u["order"]["type"] == "demolish":
                    u["order"] = rules.hold()
                elif rules.regular(u):
                    eligible.append(u)
            if not eligible:
                continue
            lead = min(eligible, key=lambda u: (u["order"]["type"] != "repair", u["id"]))
            if damage[key] == config["repair_ticks"]:
                rules.event(game, [lead["side"]], f'{lead["name"]} began restoring {site["name"]} bridge.',
                            "orders", p)
            rules.change_fatigue(game, lead, 1)
            if activities is not None:
                activities[lead["id"]] = "work"
            damage[key] -= pace
            if damage[key] <= 0:
                del damage[key]
                for unit in team:
                    if unit["order"]["type"] == "repair":
                        unit["order"] = rules.hold()
            continue

        for unit in team:
            order = unit["order"]
            if order["type"] != "demolish" or key in damage:
                unit["order"] = rules.hold()
                continue
            if occupied.get(p) or any(tuple(e["hex"]) == p for e in game["engagements"].values()):
                rules.event(game, [unit["side"]], f'{site["name"]} bridge occupied · demolition cancelled.',
                            "orders", p)
                unit["order"] = rules.hold()
                continue
            rules.change_fatigue(game, unit, 1)
            if activities is not None:
                activities[unit["id"]] = "work"
            order["progress"] += pace
            if order["progress"] >= config["cut_ticks"]:
                damage[key] = config["repair_ticks"]
                unit["order"] = rules.hold()
