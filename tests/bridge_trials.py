"""Danube bridge defence, with matched openings and observed reserve decisions."""
import argparse
import multiprocessing
from statistics import mean
import json
from concurrent.futures import ProcessPoolExecutor
from tests.danube_strategies import e, ULM, DON, AUG, MUN, GUN, STYLES, player
from tests.test_danube import danube

WEST, MID, EAST = (8,9), (12,8), (22,6)


def defence(g, variant):
    view = e.observation(g,"red")
    own = {u["id"]:u for u in view["units"] if e.alive(u)}
    seen = [e.pos(c) for c in view["contacts"] if c["current"] and e.regular(c)]
    orders = list(e.staff_moves(g,view))
    t = view["turn"]
    goals = {"Lou":ULM,"Ker":ULM,"Hoh":GUN if variant=="town" else WEST,
             "Gyu":MID,"Kle":DON,"Fer":DON,"Got":AUG if t<=9 else MUN}
    post = (17,7) if variant=="line" else DON
    goals["Kle"] = goals["Fer"] = post
    kle = own.get("A-Kle")
    if kle and e.pos(kle)==post and kle["order"].get("prepared_minutes",0)>=240:
        pressure = {p:sum(e.distance(p,q)<=2 for q in seen) for p in (DON,MID,WEST,EAST,AUG,MUN)}
        reserve = max(pressure,key=pressure.get)
        if any(q[0]>=19 and q[1]>=7 for q in seen):
            reserve = MUN
        elif pressure[reserve]<2:
            reserve = EAST if pressure[EAST] else (16,8)
        goals["Fer"] = reserve
    for uid,u in own.items():
        if not e.regular(u) or u.get("condition"):
            continue
        dest = goals[uid[2:]]
        if e.pos(u)==dest:
            order = dict(type="defend")
        elif u["engaged"]:
            continue
        elif u["order"]["target"]==list(dest) and u["order"]["path"]:
            continue
        else:
            order = dict(type="attack",target=list(dest),stance="balanced",
                         forced=uid=="A-Fer" and t==1 and variant!="ordinary")
        orders.append(dict(order,unit_id=uid))
    return orders


def run(case):
    plan,variant,seed = case
    g = e.new_game(danube(),seed,doctrines={"blue":plan} if plan in STYLES else {})
    hist = []
    while g["phase"]!="ended":
        blue = e.local_orders(g,"blue") if plan in STYLES else player(g,"blue","raid")
        if plan=="race" and g["turn"]==1:
            for o in blue:
                if o["unit_id"]=="F-Kle":
                    o.update(target=list(DON))
                    o.pop("via",None)
        for side,orders in [("blue",blue),("red",defence(g,variant))]:
            e.submit_orders(g,side,orders)
            e.commit(g,side)
        e.resolve_turn(g)
        frames = g["replay"]["blue"][1:]
        locations = {e.pos(u) for f in frames for u in f["units"] if e.regular(u) and e.alive(u)}
        hist.append(dict(don=g["control"].get("17,6"),west=WEST in locations,
                         east=EAST in locations,deep=any(p[1]>=12 for p in locations),
                         crossings=[p for p in (WEST,MID,(17,7),EAST,(3,10)) if p in locations],
                         positions={k:e.pos(u) for k,u in g["units"].items() if e.regular(u) and e.alive(u)}))
    return dict(plan=plan,variant=variant,seed=seed,hist=hist,trains=sum(g["deliveries"]),
                margin=round(g["result"]["red"]["total"]-g["result"]["blue"]["total"],1))


def report(rows):
    """Read JSON lines from a completed or partial run."""
    print("Austria France Games AT-wins Draws AT-lead Trains West East Deep AT-Don-T1")
    for variant in ("bridge","town","line","ordinary"):
        for plan in ("AI",*STYLES,"raid","race"):
            cases = [r for r in rows if r["variant"]==variant and
                     (r["plan"] in STYLES if plan=="AI" else r["plan"]==plan)]
            if not cases:
                continue
            margins = [r["margin"] for r in cases]
            print(variant,plan,len(cases),sum(m>0 for m in margins),margins.count(0),
                  round(mean(margins),1),round(mean(r["trains"] for r in cases),2),
                  *(sum(any(h[k] for h in r["hist"]) for r in cases) for k in ("west","east","deep")),
                  sum(r["hist"][0]["don"]=="red" for r in cases))


def bypass():
    """Isolate contact and control delay. Stop the clock at first contact."""
    for where in (None,GUN,WEST):
        g = e.new_game(danube(),1805)
        g["units"] = {k:v for k,v in g["units"].items() if k in ("A-Hoh","F-Dup")}
        u = g["units"]["F-Dup"]
        u.update(q=8,r=8,fatigue=0,parent=None)
        q,r = where or ULM
        g["units"]["A-Hoh"].update(q=q,r=r,parent=None)
        e.submit_orders(g,"red",[dict(unit_id="A-Hoh",type="defend")])
        e.submit_orders(g,"blue",[dict(unit_id="F-Dup",type="march",target=[7,10],path=[[8,9],[7,10]])])
        for t in range(1,25):
            g["tick"] = t
            e.resolve_movement(g)
            if e.pos(u)==(7,10) or e.engagement_of(g,u["id"]):
                break
        print(where,e.pos(u),t/2,"contact" if e.engagement_of(g,u["id"]) else "clear")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",nargs="+",type=str)
    parser.add_argument("--bypass",action="store_true")
    parser.add_argument("--variants",nargs="+",choices=("bridge","town","line","ordinary"),
                        default=["bridge","town","line"])
    parser.add_argument("--workers",type=int,default=6)
    args = parser.parse_args()
    if args.report:
        rows = []
        for path in args.report:
            with open(path) as source:
                rows.extend(json.loads(line) for line in source)
        return report(rows)
    if args.bypass:
        return bypass()
    cases = [(p,v,s) for s in range(1805,1809) for v in args.variants for p in (*STYLES,"raid","race")]
    with ProcessPoolExecutor(args.workers,mp_context=multiprocessing.get_context("spawn")) as pool:
        for row in pool.map(run,cases):
            print(json.dumps(row),flush=True)


if __name__=="__main__":
    main()
