"""Compare staging and direct supply on a single bridge and a road with a bypass.

The first turn is real play. A controlled second turn charges the same battle
consumption in every case, without casualties, manoeuvre or combat noise.
"""
from tests.test_depots import road, cut, depot, send
from tests.test_campaign import resolve
from wargame import engine as e, supply


def corridor(scale, bypass):
    g = road(scale,reach=48)
    if bypass:
        sc = g["scenario"]
        mid = 12//scale
        sc["height"] = 2
        sc["tiles"] += [dict(q=q,r=1,terrain="ford" if q==mid else "plain" if q==mid-1 else "river")
                        for q in range(sc["width"])]
        detour = [[mid-1,0],[mid-1,1],[mid,1],[mid+1,0]]
        sc["roads"] += [[a,b] for a,b in zip(detour,detour[1:])]
        sc["supply"]["limits"] = [dict(kind="crossing",at=[mid,1],capacity=3)]
        e.validate_state(g)
    return g


def case(scale, bypass, timing, stage):
    g = corridor(scale,bypass)
    if stage:
        send(g,24//scale-1)
    if timing=="before":
        cut(g)
    resolve(g)
    if timing=="after":
        cut(g)
    network = supply.Network(g)
    u = g["units"]["B-D1"]
    for t in range(1,25):
        g["tick"] = t
        network.deliver(g,activities={"B-D1":"battle"})
    d = depot(g)
    return dict(scale=scale,bypass=bypass,cut=timing,staged=stage,phase=d["phase"],
                stock=u["supply"],linked=u["in_supply"],issued=d["used"],
                remaining=d["loads"],lost=d["lost"])


def rows():
    for scale in (4,6):
        for bypass in (False, True):
            for timing in ("never","before","after"):
                for stage in (False,True):
                    yield case(scale,bypass,timing,stage)


if __name__ == "__main__":
    import csv
    import sys
    data = list(rows())
    writer = csv.DictWriter(sys.stdout,fieldnames=list(data[0]))
    writer.writeheader()
    writer.writerows(data)
