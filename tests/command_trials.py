"""A division reverses course at dusk. Only the HQ's march differs."""
import copy

from tests.test_campaign import resolve
from tests.test_shared_traffic import trunk, march
from wargame import engine as e


def approach(forward):
    g = trunk()
    division = g["units"]["B-D1"]
    division["q"] = 0
    g["units"]["B-C"] = dict(copy.deepcopy(division),id="B-C",kind="corps",name="Corps HQ")
    division["parent"] = "B-C"
    e.update_intelligence(g,report=False)
    orders = [march("B-D1",10)]
    if forward:
        orders.append(march("B-C",7))
    e.submit_orders(g,"blue",orders)
    resolve(g)
    return g


def trial(forward,reverse,delay_ticks=None,*,couriers=False):
    g = approach(forward)
    if couriers:
        g["scenario"]["couriers"] = True
    if delay_ticks is not None:
        g["scenario"]["command_delay_ticks"] = delay_ticks
    unit = g["units"]["B-D1"]
    hq = g["units"]["B-C"]["q"]
    order = march(unit["id"],6)
    before = unit["q"],unit["order"]["progress"]
    if reverse:
        e.submit_orders(g,"blue",[order])
    delay = unit.get("courier",unit)["order"].get("command_wait",0)
    # The same threat approaches the town in all four runs.
    e.submit_orders(g,"red",[march("R-D1",6,"attack")])
    resolve(g)
    minutes = g["scenario"]["tick_minutes"]
    positions = [next(u["q"] for u in f["units"] if u["id"]=="B-D1") for f in g["replay"]["blue"]]
    change = next((i for i,q in enumerate(positions) if q!=before[0]),None)
    return dict(hq=hq,reverse=reverse,start=before,wait=delay*minutes,
                first_move=None if change is None else (change*minutes,positions[change]))


if __name__=="__main__":
    for forward in (True,False):
        for reverse in (False,True):
            print(trial(forward,reverse))
    print(trial(False,True,delay_ticks=3))
    print(trial(False,True,delay_ticks=3,couriers=True))
