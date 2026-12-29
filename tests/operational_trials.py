"""Repeatable AI matchups and approximations of the two Long Hook playtest openings."""
import argparse
import json
from itertools import product
from pathlib import Path
from statistics import mean

from wargame import engine as e, operations

ROOT = Path(__file__).resolve().parents[1]
STYLES = operations.DOCTRINES


def hook_orders(game):
    """Pin the Tollhouse, bypass south, probe at Old Ferry and turn Reed Ford."""
    orders = []
    for uid, target, kind, via in (
        ("B-D1", (6, 7), "attack", None),
        ("B-D2", (6, 7), "attack", None),
        ("B-D3", (10, 7), "attack", (7, 9)),
        ("B-D4", (10, 7), "attack", (7, 9)),
        ("B-D6", (10, 7), "probe", (10, 5)),
        ("B-K", (14, 7), "attack", (14, 5)),
        ("B-D5", (10, 7), "attack", (14, 6)),
    ):
        start = e.pos(game["units"][uid])
        path = e.pathfind(game, start, via or target)
        if via:
            path.extend(e.pathfind(game, via, target))
        orders.append(dict(unit_id=uid, type=kind, path=path, target=list(target)))
    return orders


def opening_orders(game, side, opening):
    if opening == "hook" and side == "blue":
        if game["turn"] == 1:
            return hook_orders(game)
        if game["turn"] == 2:
            return []  # retain the plotted routes, including the distant crossing
    if opening == "dig" and side == "red" and game["turn"] == 1:
        return [dict(unit_id=u["id"], type="defend") for u in game["units"].values()
                if u["side"] == side and e.regular(u)]
    return e.local_orders(game, side)


def owners(game):
    occupied = e.occupancy(game)
    return {o["name"]: e.owner(game, o, occupied)
            for o in game["scenario"]["objectives"]}


def trial(scenario, seed, blue, red, opening="free"):
    game = e.new_game(scenario, seed, doctrines=dict(blue=blue, red=red))
    history = [owners(game)]
    cut_hours = dict.fromkeys(e.SIDES, 0)
    counters = dict.fromkeys(e.SIDES, 0)
    recaptures = dict.fromkeys(e.SIDES, 0)
    while game["phase"] != "ended":
        for side in e.SIDES:
            orders = opening_orders(game, side, opening)
            plan = game["plans"][side]
            if plan["phase"] == "counterattack":
                counters[side] += int(any(o.get("target") == plan["focus"] and o["type"] == "attack"
                                          for o in orders))
            e.submit_orders(game, side, orders)
            e.commit(game, side)
        e.resolve_turn(game)
        new = owners(game)
        for side in e.SIDES:
            cut_hours[side] += sum(u.get("in_supply") is False and e.alive(u)
                                   for frame in game["replay"][side][1:] for u in frame["units"]
                                   ) * scenario["tick_minutes"] / 60
            recaptures[side] += sum(new[name] == side and history[-1][name] != side
                                    and any(turn[name] == side for turn in history[:-1])
                                    for name in new)
        history.append(new)
    margin = round(game["result"]["blue"]["total"] - game["result"]["red"]["total"], 1)
    return dict(map=scenario["id"], seed=seed, opening=opening, blue=blue, red=red,
                margin=margin, cut_hours=cut_hours, counterattack_turns=counters,
                deliveries=game.get("deliveries", []),
                recaptures=recaptures, control=history)


def cases(name, opening, seed):
    scenario = e.load_scenario(ROOT / "scenarios" / (name + ".json"))
    for blue, red in product(STYLES, repeat=2):
        if opening == "dig" and red != "interior":
            continue
        if opening == "hook" and blue != "offensive":
            continue
        yield trial(scenario, seed, blue, red, opening)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=1, help="Number of consecutive seeds")
    parser.add_argument("--first-seed", type=int, default=1, help="First seed in the block")
    parser.add_argument("--json", type=Path, help="Write one record per game to a new JSON file")
    parser.add_argument("--scenario", choices=("long-hook", "crossroads", "veyr"))
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("Use a positive number of seeds.")
    results = []
    for name, opening in (("long-hook", "dig"), ("long-hook", "hook"),
                          ("long-hook", "free"), ("crossroads", "free"), ("veyr", "free")):
        if args.scenario and args.scenario != name:
            continue
        rows = [r for seed in range(args.first_seed, args.first_seed + args.seeds)
                for r in cases(name, opening, seed)]
        results.extend(rows)
        wins = sum(r["margin"] > 0 for r in rows)
        draws = sum(r["margin"] == 0 for r in rows)
        print(f'{name} {opening}: {wins}W {len(rows)-wins-draws}L {draws}D for Blue, '
              f'mean margin {mean(r["margin"] for r in rows):+.1f} VP, '
              f'{sum(sum(r["recaptures"].values()) for r in rows)} recaptures, '
              f'{sum(sum(r["cut_hours"].values()) for r in rows):g} formation-hours isolated',
              flush=True)
        if rows[0]["deliveries"]:
            print("  Successful deliveries by checkpoint", [sum(column) for column in
                  zip(*(r["deliveries"] for r in rows))], "of", len(rows), flush=True)
    if args.json:
        with args.json.open("x") as f:
            json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
