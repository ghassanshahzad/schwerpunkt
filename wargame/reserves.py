"""A pre-authorised, one-shot response to reports from a designated post."""
from . import engine as rules

WATCHES = ("contact", "approach")


def check(game, unit, data):
    if "reserve_ticks" not in game["scenario"]:
        raise rules.RuleError("This operation has no reserve orders.")
    if not rules.regular(unit) or unit["cooldown"] or unit.get("condition") or rules.engagement_of(game,unit["id"]):
        raise rules.RuleError("Reserve needs an organised combat formation out of contact and recovery.")
    if data.get("watch","contact") not in WATCHES:
        raise rules.RuleError("Choose a reserve trigger of contact or approach.")


def validate(game, unit):
    order = unit["order"]
    enabled = "reserve_ticks" in game["scenario"]
    if "relieving" in order and (not enabled or order["relieving"] is not True
                                or order["type"] != "march" or not rules.regular(unit)):
        raise rules.RuleError("Invalid relief march.")
    if order["type"] != "reserve":
        if "watch" in order:
            raise rules.RuleError("Only reserves watch a post.")
        return
    # A previously assigned reserve may itself have come under attack.
    if (not enabled or not rules.regular(unit) or order.get("watch") not in WATCHES
            or order["progress"] != 0 or not order["path"]
            or rules.point(order["path"][-1]) != rules.point(order["target"])
            or rules.point(order["target"]) == rules.pos(unit)
            or set(order) - {"type","watch","target","path","progress","stance","forced"}):
        raise rules.RuleError("Invalid standing reserve order.")


def alert(game, side, target, watch):
    """Only use what this army knows at the previous observation boundary."""
    for battle in game["engagements"].values():
        friends = battle["members"][side]
        if friends and (tuple(battle["hex"]) == target or
                        any(rules.pos(game["units"][uid]) == target for uid in friends)):
            return "friendly troops in contact"
    close = False
    for c in game["contacts"][side].values():
        if not c["current"] or not rules.regular(c) or c.get("retreating"):
            continue
        distance = rules.distance(rules.pos(c),target)
        if distance == 0:
            return "enemy at the post"
        if distance == 1 and watch == "approach":
            close = True
    return "enemy near the post" if close else None


def report(game, unit):
    order = unit["order"]
    if order["type"] != "reserve":
        return {}
    target = rules.point(order["target"])
    return {"reserve_alert":alert(game,unit["side"],target,order["watch"])}


def release(game):
    """Commit the plotted route once. Waiting does not buy movement progress."""
    for uid in sorted(game["units"]):
        unit = game["units"][uid]
        order = unit["order"]
        if order["type"] != "reserve" or not rules.alive(unit) or unit["cooldown"] or unit.get("condition"):
            continue
        if rules.engagement_of(game,uid):
            continue
        target = rules.point(order["target"])
        reason = alert(game,unit["side"],target,order["watch"])
        if not reason:
            continue
        delay = game["scenario"]["reserve_ticks"] + rules.transmission_ticks(game, rules.command_links(game,unit))
        order.update(type="march",relieving=True,command_wait=delay)
        del order["watch"]
        minutes = delay * game["scenario"]["tick_minutes"]
        rules.event(game,[unit["side"]],f'{unit["name"]} released from reserve · {reason} at '
                    f'{target[0]},{target[1]} · {minutes} min to move out.',"orders",rules.pos(unit))
        game["events"][-1]["reserve_release"] = list(target)
