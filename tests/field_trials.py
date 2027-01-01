"""Paired local commanders with field orders off and on. Keep road use fixed."""
import argparse
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from statistics import mean
from tests.operational_trials import STYLES, ROOT
from wargame import engine as e


def trial(case):
    name,seed,index,active = case
    blue,red = STYLES[index],STYLES[(index+1)%len(STYLES)]
    sc = json.loads((ROOT/"scenarios"/(name+".json")).read_text())
    sc["ruleset"]="napoleonic-v7"
    g = e.new_game(sc,seed,doctrines=dict(blue=blue,red=red))
    army = {s:dict(orders=[],hours=0,limited=0,low=0,delay=0,queue=0,open=0) for s in e.SIDES}
    hours = g["scenario"]["tick_minutes"]/60
    while g["phase"]!="ended":
        for s in e.SIDES:
            if active:
                packet = e.local_packet(g,s)
                if "depot" in packet:
                    army[s]["orders"].append([g["turn"],packet["depot"]["target"]])
                e.import_orders(g,s,packet)
            else:
                e.submit_orders(g,s,e.local_orders(g,s))
            e.commit(g,s)
        e.resolve_turn(g)
        for s in e.SIDES:
            data = army[s]
            for frame in g["replay"][s][1:]:
                d = frame["depot"]
                data["delay"] += hours*d["delay"]
                data["queue"] += hours*bool(d.get("queue"))
                data["open"] += hours*(d["phase"]=="open")
                for u in frame["units"]:
                    if not e.alive(u) or not e.regular(u) or not u.get("freight"):
                        continue
                    f = u["freight"]
                    data["hours"] += hours
                    data["limited"] += hours*(f["received"]<f["used"])
                    data["low"] += hours*(u["supply"]<50)
    for s in e.SIDES:
        d = g["depots"][s]
        army[s].update(issued=d["used"],lost=d["lost"],remaining=d["loads"],phase=d["phase"])
    return dict(name=name,seed=seed,blue=blue,red=red,active=active,turns=g["turn"],
                army=army,score=g["result"])


def report(rows):
    print("Map Mode Armies Dispatched Overrun Mean-issued Mean-lost Mean-remaining Mean-queue-h Short-% Low-%")
    for name in sorted({r["name"] for r in rows}):
        for active in (False,True):
            armies = [s for r in rows if r["name"]==name and r["active"]==active for s in r["army"].values()]
            if not armies:
                continue
            total = sum(a["hours"] for a in armies)
            print(name,"stage" if active else "base",len(armies),sum(bool(a["orders"]) for a in armies),
                  sum(a["lost"]>0 for a in armies),
                  *(round(mean(a[k] for a in armies),2) for k in ("issued","lost","remaining","queue")),
                  *(round(100*sum(a[k] for a in armies)/total,2) for k in ("limited","low")))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-seed",type=int,default=1805)
    parser.add_argument("--seeds",type=int,default=2)
    parser.add_argument("--workers",type=int,default=5)
    parser.add_argument("--report",action="store_true")
    parser.add_argument("file")
    args=parser.parse_args()
    if min(args.seeds,args.workers)<1:
        parser.error("Use positive seeds and worker counts.")
    if args.report:
        with open(args.file) as f:
            report([json.loads(line) for line in f if line.strip()])
    else:
        cases=product(("ulm","danube"),range(args.first_seed,args.first_seed+args.seeds),
                      range(len(STYLES)),(False,True))
        with open(args.file,"x") as out, ProcessPoolExecutor(args.workers,mp_context=multiprocessing.get_context("spawn")) as pool:
            rows=[]
            for row in pool.map(trial,cases):
                print(json.dumps(row),file=out,flush=True)
                rows.append(row)
        report(rows)
