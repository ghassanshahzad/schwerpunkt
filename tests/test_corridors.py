"""Two equal roads leave one depot. Keep marching distance fixed across scales."""
import unittest

from tests.test_campaign import dated, resolve
from wargame import engine as e, supply


def junction(scale, reach=30):
    sc = dated()
    n = 24 // scale
    sc.update(ruleset="napoleonic-v3",hex_km=scale,width=n+1,height=n+1,
              objectives=[dict(q=n,r=n,name="Town",points=10)],
              supply=dict(blue=[[0,0]],red=[[n,n]],range_km=reach),
              tiles=[],roads=[])
    for q in range(n+1):
        for r in range(n+1):
            # The river separates both arms of the junction from the depot.
            terrain = "ford" if q+r == n//2 and min(q,r)==0 else "river" if q+r == n//2 else "plain"
            sc["tiles"].append(dict(q=q,r=r,terrain=terrain))
    for i in range(n):
        sc["roads"].extend([[[i,0],[i+1,0]],[[0,i],[0,i+1]]])
    a,enemy = sc["units"]
    enemy.update(q=n,r=n)
    a.update(q=0,r=0,fatigue=0,strength=100)
    sc["units"].append(dict(a,id="B-D2",name="Second"))
    return e.new_game(sc)


def compare(scale,split):
    g = junction(scale)
    n = 24 // scale
    targets = [[n,0], [0,n] if split else [n,0]]
    ids = ["B-D1","B-D2"]
    e.submit_orders(g,"blue",[dict(unit_id=i,type="march",target=p) for i,p in zip(ids,targets)])
    arrivals = {}
    for turn in range(2):
        resolve(g)
        for frame in g["replay"]["blue"]:
            for u in frame["units"]:
                if u["id"] in ids and not u["order"]["path"]:
                    arrivals.setdefault(u["id"],12*turn + frame["tick"]/2)
        if len(arrivals)==2:
            break
    assert [list(e.pos(g["units"][i])) for i in ids] == targets
    # Isolate transport from all combat rolls and casualties.
    net = supply.Network(g)
    for tick in range(24):
        net.deliver(g,activities={i:"battle" for i in ids})
    return sorted(arrivals.values()), [g["units"][i]["supply"] for i in ids]


class CorridorTests(unittest.TestCase):
    def test_staggered_arrival_and_sustainment(self):
        for scale,arrival in ((4,9.5),(6,10)):
            with self.subTest(scale=scale):
                self.assertEqual(compare(scale,True),([arrival,arrival],[100,100]))
                self.assertEqual(compare(scale,False),([arrival,arrival+2.5],[52,52]))

    def test_road_equivalent_range_boundary(self):
        for scale in (4,6):
            # One crossing costs 4/3 of a road step.
            boundary = 24 + scale/3
            for reach,linked in ((boundary,True),(boundary-.01,False)):
                g = junction(scale,reach)
                g["units"]["B-D1"].update(q=24//scale)
                supply.Network(g).deliver(g,initial=True)
                self.assertEqual(g["units"]["B-D1"]["in_supply"],linked)
                self.assertAlmostEqual(e.observation(g,"blue")["rules"]["supply_range_km"],reach)

    def test_invalid_ranges(self):
        for n in (0,True,None,-5,float("inf"),"60"):
            with self.assertRaises(e.RuleError):
                junction(4,n)
        g = junction(4)
        g["scenario"]["supply"]["range_ticks"] = 12
        with self.assertRaises(e.RuleError):
            e.validate_state(g)
