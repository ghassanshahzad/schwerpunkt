"""Run with python3 -m tests.crossing_balance --seeds 100 from the project root."""
import argparse
from pathlib import Path
from statistics import mean

from wargame import engine

SCENARIO = Path(__file__).resolve().parents[1] / "scenarios" / "crossroads.json"
TARGET = (9, 7)
ATTACKERS = ("B-D3", "B-D4")
DEFENDERS = ("R-D3", "R-D4")


def crossing(scenario, case, seed):
    flank = case in "DG"
    defenders = DEFENDERS if case in "FG" else DEFENDERS[:1]
    positions = {"B-D3": (8, 7), "B-D4": (10, 6) if flank else (7, 7)}
    positions.update(dict.fromkeys(defenders, TARGET))
    units = []
    for unit in scenario["units"]:
        unit = unit.copy()
        if unit["id"] in positions:
            unit["q"], unit["r"] = positions[unit["id"]]
        if case == "E" and unit["id"] in ATTACKERS:
            unit["fatigue"] = 60
        units.append(unit)
    game = engine.new_game(dict(scenario, units=units), seed)
    if case not in "AB":
        engine.submit_orders(game, "red", [{"unit_id": uid, "type": "defend"} for uid in defenders])
    timing = {} if case == "A" else {"attack_tick": 8}
    engine.submit_orders(game, "blue", [
        dict(unit_id=uid, type="attack", target=list(TARGET), **timing) for uid in ATTACKERS
    ])
    for side in engine.SIDES:
        engine.commit(game, side)
    engine.resolve_turn(game)
    units = game["units"]

    def occupies(ids):
        return any(engine.alive(units[uid]) and engine.pos(units[uid]) == TARGET for uid in ids)

    def losses(ids):
        return sum(units[uid]["max_strength"] - units[uid]["strength"] for uid in ids)

    return (losses(ATTACKERS), losses(defenders), 100 * (not occupies(defenders)),
            100 * occupies(ATTACKERS), 100 * bool(game["engagements"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("Use at least one seed.")
    scenario = engine.load_scenario(SCENARIO)
    print("Case   Blue loss   Red loss   Red gone %   Blue holds %   Fighting %")
    for case in "ABCDEFG":
        runs = [crossing(scenario, case, seed) for seed in range(args.seeds)]
        print(case, *(f"{mean(column):11.2f}" for column in zip(*runs)), flush=True)
