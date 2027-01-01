"""Prepared infantry can contest one vacant crossing from a neighbouring bank."""
from . import engine as rules


def validate(sc):
    if "crossing_guard" not in sc:
        return
    cfg = sc["crossing_guard"]
    if (not isinstance(cfg,dict) or set(cfg) != {"minutes","cohesion","fatigue"}
            or any(type(n) is not int for n in cfg.values())
            or not 0 < cfg["minutes"] <= 240 or cfg["minutes"] % sc["tick_minutes"]
            or not 0 <= cfg["cohesion"] <= 100 or not 0 <= cfg["fatigue"] <= 100):
        raise rules.RuleError("Invalid crossing guard requirements.")


def readiness(unit, cfg):
    if unit.get("condition") or unit["cooldown"]:
        return "Recovering"
    if unit["cohesion"] < cfg["cohesion"]:
        return "Low cohesion"
    if unit["fatigue"] > cfg["fatigue"]:
        return "Fatigued"
    order = unit["order"]
    if order["type"] != "defend":
        return "Requires Defend"
    left = cfg["minutes"] - order["prepared_minutes"]
    return f"{left} min to prepare" if left > 0 else "Ready"


def report(game, unit, tiles, battle):
    cfg = game["scenario"].get("crossing_guard")
    if not cfg or unit["kind"] != "infantry" or not rules.alive(unit):
        return {}
    here = rules.pos(unit)
    if tiles[here]["terrain"] == "ford":
        return {}
    sites = [list(p) for p in rules.neighbors(here) if tiles.get(p,{}).get("terrain")=="ford"]
    if not sites:
        return {}
    state = readiness(unit,cfg)
    if battle:
        state = "Contesting crossing" if battle.get("guard")==unit["id"] else "In contact"
    return {"guard":dict(sites=sites,status=state)}


def recall(game, arrivals):
    """A direct attack on the bank takes precedence over fighting at a distance."""
    for eid, battle in list(game["engagements"].items()):
        if "guard" not in battle:
            continue
        uid = battle["guard"]
        unit = game["units"][uid]
        side = unit["side"]
        here = rules.pos(unit)
        if not any(u["side"] != side and rules.regular(u) for u in arrivals.get(here,())):
            continue
        del battle["guard"]
        battle["members"][side].remove(uid)
        battle["probe_ticks"].pop(uid,None)
        rules.event(game,[side],f'{unit["name"]} recalled to defend its bank.',"combat",here)
        if not battle["members"][side]:
            del game["engagements"][eid]
            rules.event(game,[rules.enemy(side)],"Contact broken at crossing.","combat",battle["hex"])


def intercept(game, tiles, occ, arrivals, blocked):
    """Resolve after ordinary contacts so pinned guards cannot also block passage."""
    cfg = game["scenario"]["crossing_guard"]
    for p in sorted(arrivals):
        if tiles[p]["terrain"] != "ford" or any(rules.regular(u) for u in occ.get(p,())):
            continue
        incoming = [u for u in arrivals[p] if u["id"] not in blocked and rules.regular(u)
                    and not rules.engagement_of(game,u["id"])]
        if not incoming or any(tuple(b["hex"])==p for b in game["engagements"].values()):
            continue
        side = rules.enemy(incoming[0]["side"])
        guards = [u for q in rules.neighbors(p) for u in occ.get(q,())
                  if u["side"]==side and u["kind"]=="infantry" and tiles[q]["terrain"]!="ford"
                  and readiness(u,cfg)=="Ready" and not rules.engagement_of(game,u["id"])]
        if not guards:
            continue
        guard = min(guards,key=lambda u:(-u["cohesion"],u["fatigue"],u["id"]))
        battle = rules.start_contact(game,p,[guard,*incoming])
        battle["guard"] = guard["id"]
        blocked.update(u["id"] for u in arrivals[p])
        rules.event(game,[side],f'{guard["name"]} contested the crossing from its bank.',"combat",p)
        rules.event(game,[rules.enemy(side)],"Enemy contested the crossing from the bank.","combat",p)
