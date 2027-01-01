"""Danube bridge defence, with matched openings and observed reserve decisions."""
import argparse
import multiprocessing
from statistics import mean
import json
from concurrent.futures import ProcessPoolExecutor
from tests.danube_strategies import ROOT, e, ULM, DON, AUG, MUN, GUN, STYLES, player

WEST, MID, SPAN, EAST = (8,9), (12,8), (17,7), (22,6)
VARIANTS = ("bridge","town","line","bank","ordinary","steady","foot","watch","screen")
PLANS = (*STYLES,"raid","race","span","sprint")


def defence(g, variant):
    view = e.observation(g,"red")
    own = {u["id"]:u for u in view["units"] if e.alive(u)}
    seen = [e.pos(c) for c in view["contacts"] if c["current"] and e.regular(c)]
    orders = list(e.staff_moves(g,view))
    t = view["turn"]
    goals = {"Lou":ULM,"Ker":ULM,"Hoh":GUN if variant in ("town","bank") else WEST,
             "Gyu":MID,"Kle":DON,"Fer":DON,"Got":AUG if t<=9 else MUN}
    post = SPAN if variant in ("line","steady","foot","bank","watch","screen") else DON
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
        # Match the cavalry screen in both experiments. Only the release
        # decision changes, at the planning boundary or on a new sighting.
        if variant in ("watch","screen"):
            goals["Fer"] = (20,7)
    for uid,u in own.items():
        if not e.regular(u) or u.get("condition"):
            continue
        dest = goals[uid[2:]]
        if (uid=="A-Fer" and dest==(20,7) and not u["engaged"]):
            threatened = any(e.distance(p,EAST)<=1 for p in seen)
            if u["order"].get("relieving"):
                continue
            if e.pos(u)==dest and not u["cooldown"] and variant=="watch":
                orders.append(dict(unit_id=uid,type="reserve",watch="approach",target=list(EAST)))
                continue
            if threatened or e.pos(u)==EAST:
                dest = EAST
        if e.pos(u)==dest:
            order = dict(type="defend")
        elif u["engaged"]:
            continue
        elif u["order"]["target"]==list(dest) and u["order"]["path"]:
            continue
        else:
            force = "A-Kle" if variant=="foot" else "A-Fer"
            order = dict(type="attack",target=list(dest),stance="balanced",
                         forced=uid==force and t==1 and variant not in ("ordinary","steady"))
        orders.append(dict(order,unit_id=uid))
    return orders


def scenario(profile=None):
    sc = json.loads((ROOT/"scenarios/danube.json").read_text())
    if profile:
        sc["ruleset"] = profile
    return sc


def french_orders(g, plan, adapt=True):
    if plan in STYLES:
        return e.local_orders(g,"blue",adapt=adapt)
    blue = player(g,"blue","raid")
    if plan in ("race","span","sprint") and g["turn"]==1:
        for o in blue:
            if o["unit_id"]=="F-Kle":
                o.update(target=list(DON if plan=="race" else SPAN),forced=plan=="sprint")
                o.pop("via",None)
    return blue


def run(case):
    plan,variant,seed,profile,adapt = case
    g = e.new_game(scenario(profile),seed,doctrines={"blue":plan} if plan in STYLES else {})
    hist = []
    while g["phase"]!="ended":
        passage = g["plans"]["blue"].get("passage") if plan in STYLES and adapt else None
        blue = french_orders(g,plan,adapt)
        for side,orders in [("blue",blue),("red",defence(g,variant))]:
            e.submit_orders(g,side,orders)
            e.commit(g,side)
        e.resolve_turn(g)
        frames = g["replay"]["blue"][1:]
        locations = {e.pos(u) for f in frames for u in f["units"] if e.regular(u) and e.alive(u)}
        interceptions = [ev["hex"] for f in g["replay"]["red"][1:] for ev in f["events"]
                         if "contested the crossing from its bank" in ev["message"]]
        releases = [ev["tick"] for f in g["replay"]["red"][1:] for ev in f["events"] if ev.get("reserve_release")]
        moves = {o["unit_id"]:[o["type"],o.get("target"),o.get("attack_tick")] for o in blue}
        hist.append(dict(passage=passage,orders=moves,releases=releases,interceptions=interceptions,don=g["control"].get("17,6"),west=WEST in locations,
                         east=EAST in locations,deep=any(p[1]>=12 for p in locations),
                         crossings=[p for p in (WEST,MID,SPAN,EAST,(3,10)) if p in locations],
                         positions={k:e.pos(u) for k,u in g["units"].items() if e.regular(u) and e.alive(u)}))
    return dict(adapt=adapt,plan=plan,variant=variant,seed=seed,ruleset=g["scenario"]["ruleset"],hist=hist,trains=sum(g["deliveries"]),
                margin=round(g["result"]["red"]["total"]-g["result"]["blue"]["total"],1))


def report(rows):
    """Read JSON lines from a completed or partial run."""
    print("Austria France Games AT-wins Draws AT-lead Trains West East Deep AT-town-T1 Fer-span-T1 Kle-span-T1 Kle-span-T2")
    for variant in VARIANTS:
        for plan in ("AI",*PLANS):
            cases = [r for r in rows if r["variant"]==variant and
                     (r["plan"] in STYLES if plan=="AI" else r["plan"]==plan)]
            if not cases:
                continue
            margins = [r["margin"] for r in cases]
            print(variant,plan,len(cases),sum(m>0 for m in margins),margins.count(0),
                  round(mean(margins),1),round(mean(r["trains"] for r in cases),2),
                  *(sum(any(h[k] for h in r["hist"]) for r in cases) for k in ("west","east","deep")),
                  sum(r["hist"][0]["don"]=="red" for r in cases),
                  *(sum(len(r["hist"])>i and tuple(r["hist"][i]["positions"].get(uid,()))==SPAN
                        for r in cases) for i,uid in ((0,"A-Fer"),(0,"A-Kle"),(1,"A-Kle"))))


def bypass(profile=None):
    """Isolate contact and control delay. Stop the clock at first contact."""
    for where in (None,GUN,WEST):
        g = e.new_game(scenario(profile),1805)
        g["units"] = {k:v for k,v in g["units"].items() if k in ("A-Hoh","F-Dup")}
        u = g["units"]["F-Dup"]
        u.update(q=8,r=8,fatigue=0,parent=None)
        q,r = where or ULM
        g["units"]["A-Hoh"].update(q=q,r=r,parent=None)
        e.submit_orders(g,"red",[dict(unit_id="A-Hoh",type="defend")])
        e.submit_orders(g,"blue",[dict(unit_id="F-Dup",type="march",target=[7,10],path=[[8,9],[7,10]])])
        for t in range(1,25):
            g["tick"] = t
            e.rest_or_prepare(g,g["units"]["A-Hoh"])
            e.resolve_movement(g)
            if e.pos(u)==(7,10) or e.engagement_of(g,u["id"]):
                break
        print(where,e.pos(u),t/2,"contact" if e.engagement_of(g,u["id"]) else "clear")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",nargs="+",type=str)
    parser.add_argument("--bypass",action="store_true")
    parser.add_argument("--variants",nargs="+",choices=VARIANTS,
                        default=["bridge","town","line"])
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--plans",nargs="+",choices=PLANS,default=(*STYLES,"raid","race"))
    parser.add_argument("--ruleset")
    parser.add_argument("--baseline-ai",action="store_true",help="Disable river adaptation for matched comparisons")
    parser.add_argument("--seeds",type=int,default=4)
    parser.add_argument("--first-seed",type=int,default=1805)
    args = parser.parse_args()
    if args.seeds < 1 or args.workers < 1:
        parser.error("Use positive seed and worker counts.")
    if args.report:
        rows = []
        for path in args.report:
            with open(path) as source:
                rows.extend(json.loads(line) for line in source)
        if len({(r.get("ruleset"),r.get("adapt",False)) for r in rows}) != 1:
            parser.error("Report one nonempty edition and AI mode at a time.")
        return report(rows)
    if args.bypass:
        return bypass(args.ruleset)
    cases = [(p,v,s,args.ruleset,not args.baseline_ai) for s in range(args.first_seed,args.first_seed+args.seeds)
             for v in args.variants for p in args.plans]
    with ProcessPoolExecutor(args.workers,mp_context=multiprocessing.get_context("spawn")) as pool:
        for row in pool.map(run,cases):
            print(json.dumps(row),flush=True)


if __name__=="__main__":
    main()
