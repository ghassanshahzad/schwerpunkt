"""Operation outcomes. No prediction uses projected orders or combat rolls."""
from . import breakout, engine as rules


def field_force(game, side):
    return [u for key in ("units", "reinforcements") for u in game.get(key, {}).values()
            if u["side"] == side and rules.regular(u) and rules.alive(u)]


def bounds(game):
    """Conservative final VP intervals for an operation with off-map exits.

    Concede every remaining flag to each side in turn. Assume every live or
    pending division can escape, or none can. Escaped strength is irrevocable.
    Preservation can fall to zero except for troops already off the board.
    """
    sc = game["scenario"]
    mission = sc["breakout"]
    side = mission["side"]
    other = rules.enemy(side)
    saved, maximum = breakout.totals(game)
    possible = saved + sum(u["strength"] for u in field_force(game, side))
    pool = mission["points"]
    flags = sum(o["points"] for o in sc["objectives"])
    base = max(1, maximum)
    guaranteed = breakout.points(game, side)
    ceiling = round(pool * possible / base, 1)
    # Arrival of a fresh unit can improve preservation. Use the full cap
    # whenever the denominator might change.
    live = rules.scores(game)
    def upper(army):
        if any(u["side"] == army and rules.regular(u) for u in game.get("reinforcements", {}).values()):
            return 30
        return live[army]["preservation"]

    ranges = {
        side: (round(guaranteed + round(30 * saved / base, 1), 1),
               round(ceiling + flags + upper(side), 1)),
        other: (round(pool - ceiling, 1),
                round(pool - guaranteed + flags + upper(other), 1)),
    }
    schedule = sc.get("relief")
    if schedule:
        remaining = (len(schedule["turns"]) - len(game["deliveries"])) * schedule["points"]
        for army, (low, high) in ranges.items():
            banked = live[army]["relief"]
            ranges[army] = (round(low + banked, 1), round(high + banked + remaining, 1))
    return ranges


def reason(game):
    sc = game["scenario"]
    if game["turn"] >= sc["max_turns"]:
        return "deadline"
    if not sc.get("early_end"):
        return "secured" if breakout.decided(game) else None
    if any(not field_force(game, s) for s in rules.SIDES):
        return "field_clear"
    if "breakout" in sc:
        ranges = bounds(game)
        if any(ranges[s][0] > ranges[rules.enemy(s)][1] for s in rules.SIDES):
            return "decisive"
    return None


def finish(game, reason, *, conceded=None):
    result = rules.scores(game)
    blue, red = (result[s]["total"] for s in rules.SIDES)
    winner = "blue" if blue > red else "red" if red > blue else None
    if conceded:
        winner = rules.enemy(conceded)
    game.update(phase="ended", result=result, outcome={"reason": reason, "winner": winner})


def concede(game, side):
    if side not in rules.SIDES or game["phase"] != "planning" or game["committed"][side]:
        raise rules.RuleError("Reopen your orders before conceding.")
    finish(game, "concession", conceded=side)


def validate(game):
    if type(game["scenario"].get("early_end", False)) is not bool:
        raise rules.RuleError("Invalid early ending option.")
    if "outcome" not in game:
        return  # Earlier saves only carry the score.
    outcome = game["outcome"]
    if (game["phase"] != "ended" or outcome["winner"] not in (*rules.SIDES, None)
            or outcome["reason"] not in ("concession", "field_clear", "secured", "deadline", "decisive")
            or (outcome["reason"] == "concession" and not outcome["winner"])):
        raise rules.RuleError("Invalid operation result.")
