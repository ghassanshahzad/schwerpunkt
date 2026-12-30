"""Repeatable AI matchups and fixed player openings for specific operations."""
import argparse
import json
from itertools import product
from pathlib import Path
from statistics import mean

from wargame import engine as e, operations

ROOT = Path(__file__).resolve().parents[1]
STYLES = operations.DOCTRINES
DANUBE_OPENINGS = ("garrison", "fall-back", "storm", "turn-east")
ULM_OPENINGS = ("west", "east", "split", "guard", "cut", "split-cut", "stand")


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
    if opening == "garrison" and side == "red":
        return ([dict(type="defend",unit_id=u["id"]) for u in game["units"].values()
                 if u["side"] == side and e.regular(u)] if game["turn"] == 1 else [])
    if opening == "fall-back" and side == "red" and game["turn"] <= 2:
        posts = {"A-Lou":[14,13], "A-Ker":[12,17], "A-Gyu":[14,10], "A-Got":[21,16],
                 "A-Hoh":[2,17], "A-Kle":[21,16], "A-Fer":[17,6]}
        return ([dict(type="march",unit_id=u,target=t) for u,t in posts.items()]
                if game["turn"] == 1 else [])
    if opening in ("storm", "turn-east") and side == "blue" and game["turn"] <= 2:
        if game["turn"] == 2:
            return []
        western = [[3,9],[3,9],[8,10],[8,10],[17,6],[3,9],[3,9]]
        eastern = [[3,9],[8,10],[8,10],[17,6],[14,13],[14,13],[21,16]]
        return [dict(type="attack",unit_id="F-"+uid,target=t) for uid,t in zip(
                ("Dup","Loi","Mal","Kle","Gaz","Oud","Suc"), western if opening == "storm" else eastern)]
    if opening in ("guard", "cut", "split-cut", "stand") and side == "red":
        # Hold Ulm for one or three deadlines. Cut the Elchingen bridge
        # with a second detachment, then send it west if still free.
        guard = {"A-Lou": 4 if opening in ("guard", "stand", "split-cut") else 2}
        if opening != "guard":
            guard["A-Gyu"] = 2
        if game["turn"] == 1:
            route = "split" if opening == "split-cut" else "west"
            orders = [o for o in opening_orders(game, side, route) if o["unit_id"] not in guard]
            orders.append(dict(unit_id="A-Lou", type="defend"))
            if "A-Gyu" in guard:
                orders.append(dict(unit_id="A-Gyu", type="demolish", target=[10, 10]))
            return orders
        return [dict(unit_id=uid, type="exit", target=[8,0]) for uid, due in guard.items()
                if due == game["turn"] and e.alive(game["units"][uid])
                and not game["units"][uid].get("condition") and not e.engagement_of(game, uid)]
    if opening in ("west", "east", "split") and side == "red":
        if game["turn"] > 1:
            return []  # All-in escape, no replotting after interception.
        exits = game["scenario"]["breakout"]["exits"]
        orders = []
        for u in game["units"].values():
            if u["side"] != side or not e.regular(u):
                continue
            east = opening == "east" or (opening == "split" and u["id"] in ("A-Ker", "A-Gyu", "A-Fer"))
            orders.append(dict(unit_id=u["id"], type="exit", stance="aggressive",
                               target=list(e.pos(exits[int(east)]))))
        return orders
    if opening in ("centre", "sally") and side == "blue" and game["turn"] <= 2:
        if game["turn"] == 2:
            return []
        orders = [dict(unit_id=uid, type="attack", stance="aggressive", via=[7,6], target=[12,6])
                  for uid in ("B-D1", "B-D2", "B-D3", "B-K")]
        orders.append(dict(unit_id="B-D5", type="defend"))
        if opening == "sally":
            orders.append(dict(unit_id="B-D6", type="attack", stance="aggressive", target=[8,6]))
        else:
            orders.append(dict(unit_id="B-D6", type="defend"))
        return orders
    if opening == "siege" and side == "red" and game["turn"] <= 2:
        if game["turn"] == 2:
            return []
        return [dict(unit_id="R-D1", type="defend"),
                *[dict(unit_id=uid, type="march", target=[8,6]) for uid in ("R-D2", "R-D3")],
                *[dict(unit_id=uid, type="attack", target=[12,6]) for uid in ("R-D4", "R-D5")]]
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
                deliveries=game.get("deliveries", []), turns=game["turn"],
                ending=game.get("outcome", {}).get("reason"),
                escaped=len(game.get("escaped", {})), breakout=game["result"]["red"].get("breakout"),
                recaptures=recaptures, control=history)


def cases(name, opening, seed):
    scenario = e.load_scenario(ROOT / "scenarios" / (name + ".json"))
    for blue, red in product(STYLES, repeat=2):
        if opening in ("dig", *ULM_OPENINGS, "siege", "garrison", "fall-back") and red != "interior":
            continue
        if opening in ("hook", "centre", "sally", "storm", "turn-east") and blue != "offensive":
            continue
        yield trial(scenario, seed, blue, red, opening)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=1, help="Number of consecutive seeds")
    parser.add_argument("--first-seed", type=int, default=1, help="First seed in the block")
    parser.add_argument("--json", type=Path, help="Write one record per game to a new JSON file")
    parser.add_argument("--scenario", choices=("long-hook", "crossroads", "veyr", "ulm", "danube"))
    parser.add_argument("--openings", action="store_true", help="Also test fixed openings for Veyr and both Ulm maps")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("Use a positive number of seeds.")
    results = []
    runs = [("long-hook", "dig"), ("long-hook", "hook"),
            ("long-hook", "free"), ("crossroads", "free"), ("veyr", "free")]
    if args.scenario in ("ulm", "danube"):
        runs.append((args.scenario, "free"))
    if args.openings:
        runs.extend(("veyr", opening) for opening in ("centre", "sally", "siege"))
        if args.scenario == "danube":
            runs.extend(("danube", opening) for opening in DANUBE_OPENINGS)
        if args.scenario == "ulm":
            runs.extend(("ulm", opening) for opening in ULM_OPENINGS)
    for name, opening in runs:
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
        if name == "ulm":
            print(f'  Mean Austrian breakout {mean(r["breakout"] for r in rows):.1f} VP, '
                  f'{mean(r["escaped"] for r in rows):.1f} formations', flush=True)
        if rows[0]["deliveries"]:
            print("  Successful deliveries by checkpoint", [sum(column) for column in
                  zip(*(r["deliveries"] for r in rows))], "of", len(rows), flush=True)
    if args.json:
        with args.json.open("x") as f:
            json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
