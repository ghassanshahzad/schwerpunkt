"""Isolate the freight effect of routing one moving column past a fighting force."""
from tests.test_corridors import junction
from wargame import engine as e, supply


def convoy(scale, shared, edition):
    g = junction(scale,edition=edition)
    n = 24//scale
    front = g["units"]["B-D1"]
    front["q"] = n
    e.submit_orders(g,"blue",[dict(unit_id="B-D2",type="march",target=[n,0] if shared else [0,n])])
    net = supply.Network(g)
    lowest,short,arrival = 100,0,None
    for tick in range(1,25):
        g["tick"] = tick
        work = {front["id"]:"battle"}
        e.resolve_movement(g,work)
        net.deliver(g,activities=work)
        if arrival is None and not g["units"]["B-D2"]["order"]["path"]:
            arrival = tick/2
        flow = front["freight"]
        lowest = min(lowest,front["supply"])
        short += .5*(flow["received"]<flow["used"])
    return dict(arrival=arrival,short=short,low=lowest,final=front["supply"])


if __name__=="__main__":
    for scale in (4,6):
        for road in ("shared","separate"):
            for version in ("napoleonic-v6","napoleonic-v7"):
                print(scale,road,version,convoy(scale,road=="shared",version))
