"""Reconstruct the two player plans and compare matched seeds. No rule changes."""
import argparse
import multiprocessing
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from tests.operational_trials import ROOT, STYLES, owners
from wargame import engine as e

ULM, DON, AUG, MUN = (3,9), (17,6), (14,13), (21,16)
GUN, DIL, MEM = (8,10), (12,9), (2,17)


def player(game, side, variant):
    view = e.observation(game, side)
    t = view["turn"]
    orders = list(e.staff_moves(game, view))
    seen = {e.pos(c) for c in view["contacts"] if c["current"] and e.regular(c)}
    for u in view["units"]:
        if not e.regular(u) or not e.alive(u) or u.get("condition"):
            continue
        name = u["id"][2:]
        here = e.pos(u)
        via = None
        cut = None
        if side == "blue":
            if name in ("Dup","Loi","Mal"):
                goal = ULM if t <= 5 or name == "Dup" else MEM if name == "Loi" else GUN
            elif name in ("Bdt","Gro"):
                goal = GUN
            elif name in ("Kle","Bou"):
                goal = MUN
                if variant == "no-raid":
                    goal = AUG
                    if here[1] < 7:
                        via = (17,7)
                elif here[1] < 7:
                    via = (22,6)
            else:
                goal = DON if t <= 2 else AUG if t <= 8 or name == "Gaz" else MUN
                if goal != DON and here[1] < 7:
                    via = (17,7)
        else:
            if variant == "screen" and name == "Kle":
                # Pre-position one infantry division on the exposed eastern depot.
                goal = MUN
            elif name in ("Lou","Got"):
                goal = ULM if t <= 5 else MEM if name == "Lou" else AUG if t <= 9 else (12,17)
            elif name in ("Gyu","Ker"):
                goal = GUN if name == "Gyu" else DIL
                span = (goal[0],goal[1]-1)
                if t >= 8 or (t > 2 and here != goal and u["cohesion"] < 65):
                    goal = (9,13) if t < 10 else MEM if name == "Gyu" else (12,17)
                elif (here == goal and variant != "no-cuts" and span not in seen
                      and span not in e.bridges.repairs(game, side)):
                    cut = span
            elif name == "Hoh":
                goal = AUG if t <= 9 else MUN
            elif name == "Fer":
                goal = DON if t <= 3 else (14,10) if t <= 5 else MUN
                if t >= 10 and here == MUN and u["cohesion"] > 65:
                    threats = [p for p in seen if e.distance(p,MUN) == 1]
                    if threats:
                        goal = min(threats)
            else:
                goal = DON if t <= 3 else AUG if t <= 9 else MUN
        if here == goal:
            order = dict(type="demolish",target=list(cut)) if cut else dict(type="defend")
        elif u["engaged"]:
            if side == "blue" or u["order"]["target"] == list(goal):
                continue
            order = dict(type="withdraw",target=list(goal))
        elif u["cohesion"] < 40:
            order = dict(type="hold")
        elif u["order"]["target"] == list(goal) and u["order"]["path"]:
            continue
        else:
            attack = side == "blue" or goal == DON or goal in seen
            order = dict(type="attack" if attack else "march",target=list(goal),
                         stance="aggressive" if attack else "balanced")
            if via and via != here:
                order["via"] = list(via)
        orders.append(dict(order,unit_id=u["id"]))
    return orders


def trial(case):
    blue,red,seed,profile = case[:4]
    adapt = case[4] if len(case)>4 else True
    sc = json.loads((ROOT/"scenarios/danube.json").read_text(encoding="utf-8"))
    if profile:
        sc["ruleset"] = profile
    g = e.new_game(sc,seed,
                   doctrines={s:v for s,v in zip(e.SIDES,(blue,red)) if v in STYLES})
    history = []
    while g["phase"] != "ended":
        for side,plan in zip(e.SIDES,(blue,red)):
            orders = e.local_orders(g,side,adapt=adapt) if plan in STYLES else player(g,side,plan)
            e.submit_orders(g,side,orders)
            e.commit(g,side)
        e.resolve_turn(g)
        row = dict(owners=owners(g), deliveries=list(g["deliveries"]))
        for side in e.SIDES:
            troops = [u for f in g["replay"][side][1:] for u in f["units"]
                      if e.regular(u) and e.alive(u)]
            limited = [u for u in troops if u["in_supply"] and u.get("freight")
                       and u["freight"]["received"] < u["freight"]["used"]]
            row[side] = dict(limited=len(limited)/2,
                             low=sum(u["supply"] < 50 for u in troops)/2,
                             stock_hours=sum(u["supply"] for u in troops)/2,
                             cut=sum(not u["in_supply"] for u in troops)/2,
                             empty=sum(u["supply"] == 0 for u in troops)/2,
                             hours=len(troops)/2)
        row["raid"] = any(u["kind"]=="cavalry" and e.pos(u)==MUN and e.alive(u)
                          for f in g["replay"]["blue"][1:] for u in f["units"])
        history.append(row)
    return dict(blue=blue,red=red,seed=seed,adapt=adapt,ruleset=sc["ruleset"],history=history,score=g["result"],
                margin=round(g["result"]["blue"]["total"]-g["result"]["red"]["total"],1))


def summary(rows):
    """Match the same cases across editions, weighting exposure by formation-hours."""
    def rate(group,side,metric):
        samples = [turn[side] for case in group for turn in case["history"]]
        hours = sum(t["hours"] for t in samples)
        if not hours or any(metric not in t for t in samples):
            return "—"
        return f"{100 * sum(t[metric] for t in samples)/hours:.2f}"

    yield "| France | Austria | Games | French wins | Draws | Mean French lead | Trains | French short % | Austrian short % | French low % | Austrian low % |"
    yield "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    for b,r in [("raid","AI"),("no-raid","AI"),("AI","defence"),("AI","no-cuts"),
                ("raid","defence"),("no-raid","defence"),("raid","no-cuts"),("raid","screen")]:
        group = [case for case in rows if case["blue"] in (STYLES if b=="AI" else [b])
                 and case["red"] in (STYLES if r=="AI" else [r])]
        if not group:
            continue
        margins = [case["margin"] for case in group]
        trains = mean(sum(case["history"][-1]["deliveries"]) for case in group)
        fields = [b,r,len(group),sum(m>0 for m in margins),margins.count(0),
                  f"{mean(margins):+.1f}",f"{trains:.2f}"]
        fields.extend(rate(group,side,key) for key in ("limited","low") for side in ("blue","red"))
        yield "| " + " | ".join(map(str,fields)) + " |"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--report",action="store_true",help="Summarise an existing run without simulating")
    parser.add_argument("--seeds",type=int,default=6)
    parser.add_argument("--ruleset", help="Compare an earlier installed edition on the same map")
    parser.add_argument("--first-seed",type=int,default=1805)
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--baseline-ai",action="store_true",help="Use the older operational order selection")
    parser.add_argument("--austrian-ai-only",action="store_true",help="Test both French scripts against each AI defence")
    args = parser.parse_args()
    if args.report:
        with args.output.open() as source:
            rows = [json.loads(line) for line in source if line.strip()]
        if len({(row.get("ruleset"),row.get("adapt",False)) for row in rows}) != 1:
            parser.error("Report one nonempty edition and AI mode at a time.")
        print(*summary(rows),sep="\n")
        return
    if args.seeds < 1 or args.workers < 1:
        parser.error("Choose at least one seed and worker.")
    pairs = [("raid","defence"),("no-raid","defence"),("raid","no-cuts"),("raid","screen")]
    for style in STYLES:
        pairs.extend([("raid",style),("no-raid",style),(style,"defence"),(style,"no-cuts")])
    if args.austrian_ai_only:
        pairs = [(b,r) for b,r in pairs if r in STYLES]
    cases = [(b,r,s,args.ruleset,not args.baseline_ai) for s in range(args.first_seed,args.first_seed+args.seeds) for b,r in pairs]
    with args.output.open("x") as out, ProcessPoolExecutor(args.workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        rows = []
        for row in pool.map(trial,cases):
            print(json.dumps(row),file=out,flush=True)
            rows.append(row)
    print(*summary(rows),sep="\n")
    for b,r in pairs:
        margins = [v["margin"] for v in rows if (v["blue"],v["red"]) == (b,r)]
        print(b,r,sum(m>0 for m in margins),round(mean(margins),1))


if __name__ == "__main__":
    main()
