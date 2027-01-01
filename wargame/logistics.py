"""Hourly freight allocation on a side's supply tree. No scenario-specific policy."""
from collections import defaultdict
from math import isfinite

from . import engine as rules

RESOURCES = {"depot", "road", "track", "crossing"}
ACTIVITIES = {"rest", "work", "march", "forced", "battle"}


def validate(sc):
    if "logistics" not in sc:
        return
    cfg = sc["logistics"]
    if ("supply" not in sc or not isinstance(cfg, dict)
            or set(cfg) != {"capacity", "consumption", "load_factor", "strength_per_load", "haul_km", "refill"}):
        raise rules.RuleError("Logistics needs a supply network and a complete freight model.")
    values = [cfg["strength_per_load"], cfg["haul_km"], cfg["refill"], sc["hex_km"]]
    for key, required in (("capacity", RESOURCES), ("consumption", ACTIVITIES),
                          ("load_factor", rules.KINDS - {"army","corps"})):
        if not isinstance(cfg[key],dict) or set(cfg[key]) != required:
            raise rules.RuleError(f"Invalid logistics table {key}.")
        values.extend(cfg[key].values())
    if any(type(v) not in (int,float) or not isfinite(v) or v <= 0 for v in values):
        raise rules.RuleError("Freight parameters must be finite and positive.")


def local_limits(sc, tiles, roads):
    """Index public infrastructure. Each segment shares one limit in either direction."""
    config = sc["supply"]
    entries = config.get("limits", [])
    if not isinstance(entries,list) or (entries and "logistics" not in sc):
        raise rules.RuleError("Local transport limits need a list and a freight model.")
    result = {}
    for item in entries:
        if not isinstance(item,dict) or item.get("kind") not in ("road","track","depot","crossing"):
            raise rules.RuleError("Unknown transport resource.")
        kind = item["kind"]
        segment = kind in ("road","track")
        if set(item) != ({"kind","at","capacity","to"} if segment else {"kind","at","capacity"}):
            raise rules.RuleError("Invalid transport limit fields.")
        value = item["capacity"]
        if type(value) not in (int,float) or not isfinite(value) or value <= 0:
            raise rules.RuleError("Local transport capacity must be positive.")
        a = rules.point(item["at"])
        if segment:
            b = rules.point(item["to"])
            valid = (rules.edge_cost(tiles,roads,a,b) is not None and
                     ((frozenset((a,b)) in roads) == (kind=="road")))
            key = (kind,*sorted((a,b)))
        else:
            valid = (tiles.get(a,{}).get("terrain")=="ford" if kind=="crossing"
                     else any(list(a) in config[side] for side in rules.SIDES))
            key = (kind,a)
        if not valid or key in result:
            raise rules.RuleError("Transport limit must identify a unique existing resource.")
        result[key] = value
    return result


def expected_activity(unit):
    """Demand if the current order is carried out at the current position."""
    if unit.get("engaged"):
        return "battle"
    order = unit["order"]
    if order["path"] and order["type"] != "reserve":
        return "forced" if order.get("forced") else "march"
    if (order["type"] in ("repair","demolish")
            or (order["type"] == "defend" and order["prepared_minutes"] < 240)):
        return "work"
    return "rest"


def load_weight(sc, unit):
    cfg = sc["logistics"]
    return unit["strength"] / cfg["strength_per_load"] * cfg["load_factor"][unit["kind"]]


def resources(unit, previous, roads, crossings, sc):
    """Load on each segment for one point/hour replenished at the counter."""
    cfg = sc["logistics"]
    load = load_weight(sc,unit)
    p = rules.pos(unit)
    result = {}
    distance = 0
    while True:
        if p in crossings:
            result["crossing",p] = load
        source = previous[p]
        if source is None:
            break
        channel = "road" if frozenset((p,source)) in roads else "track"
        result[(channel, *sorted((source,p)))] = load
        distance += sc["hex_km"]
        p = source
    # Longer round trips keep more of the dispatch train in use.
    result["depot",p] = load * (1 + distance / cfg["haul_km"])
    return result


def distribute(requests, routes, remaining):
    """Raise all fulfilment fractions together until the next bottleneck.

    Freeze only the requests using a saturated resource. Unrelated branches
    continue drawing from their residual capacities. Stable order also makes
    the arithmetic independent of counter insertion order.
    """
    active = sorted(uid for uid, need in requests.items() if need > 0 and uid in routes)
    fraction = 0
    served, limits = {}, {}
    while active:
        use = defaultdict(float)
        for uid in active:
            for key, load in routes[uid].items():
                use[key] += requests[uid] * load
        ratios = {key:remaining[key] / demand for key,demand in use.items()}
        delta = min(1 - fraction, min(ratios.values()))
        fraction += delta
        for key, demand in use.items():
            remaining[key] = max(0.,remaining[key] - delta*demand)
        if fraction >= 1 - 1e-10:
            served.update((uid,requests[uid]) for uid in active)
            break
        saturated = {k for k,r in ratios.items() if r <= delta + 1e-10}
        pending = []
        for uid in active:
            shared = saturated.intersection(routes[uid])
            if shared:
                served[uid] = fraction * requests[uid]
                limits[uid] = min(shared)
            else:
                pending.append(uid)
        active = pending
    return served, limits


def balance(routes, units, trees, demand, reserve, limits, alternative, resources_for):
    """Keep one route per formation. Relieve overloaded links by whole columns.

    Try the shortest detour around each constrained resource. Accept a change
    only if it reduces aggregate overload, with current demand ahead of refill.
    Moving each column at most once bounds work even in a dense theatre.
    """
    used, requested = defaultdict(float), defaultdict(float)

    def update(uid, route, sign):
        for k, load in route.items():
            used[k] += sign * load * demand[uid]
            requested[k] += sign * load * (demand[uid] + reserve[uid])

    def excess(k, value):
        limit = limits.get(k,limits[k[0]])
        return (value / limit - 1)**2 if value > limit else 0.

    def savings(change, amounts, quantity):
        return round(sum(excess(k,amounts[k]) - excess(k,amounts[k]+v*quantity)
                         for k,v in change.items() if v), 8)

    for uid in sorted(routes):
        update(uid, routes[uid], 1)
    fixed = set()
    avoid = set()
    while len(fixed) < len(routes):
        busy = [k for k in requested if requested[k] > limits.get(k,limits[k[0]]) + 1e-8 and k not in avoid]
        if not busy:
            break
        key = max(busy,key=lambda k:(excess(k,used[k]),excess(k,requested[k]),k))
        candidates = [uid for uid in sorted(routes) if uid not in fixed and key in routes[uid]]
        if not candidates or (len(candidates) < 2 and key not in limits):
            avoid.add(key)
            continue
        other = alternative(key)
        best = (0,0)
        choice = None
        for uid in candidates:
            if rules.pos(units[uid]) not in other:
                continue
            route = resources_for(units[uid],other)
            delta = dict(route)
            for k,v in routes[uid].items():
                delta[k] = delta.get(k,0) - v
            gain = (savings(delta,used,demand[uid]),
                    savings(delta,requested,demand[uid]+reserve[uid]))
            if gain > best:
                best,choice = gain,(uid,route)
        if not choice:
            avoid.add(key)
            continue
        uid,route = choice
        update(uid,routes[uid],-1)
        update(uid,route,1)
        trees[uid] = other
        routes[uid] = route
        fixed.add(uid)


def allocate(sc, units, previous, roads, crossings, activities=None, alternative=None, local=None, spare=None):
    """Compute hourly receipts and the routing tree selected for each formation."""
    cfg = sc["logistics"]
    hours = sc["tick_minutes"]/60
    routes, demand, reserve, modes, trees = {}, {}, {}, {}, {}

    def resources_for(unit, tree):
        return resources(unit,tree,roads,crossings,sc)

    for u in units:
        uid = u["id"]
        modes[uid] = expected_activity(u) if activities is None else activities.get(uid,"rest")
        demand[uid] = cfg["consumption"][modes[uid]]
        reserve[uid] = min(cfg["refill"], (100-u.get("supply",100)) / hours)
        if rules.pos(u) in previous:
            trees[uid] = previous
            routes[uid] = resources_for(u,previous)
    limits = {**cfg["capacity"], **(local or {})}
    if alternative:
        balance(routes,{u["id"]:u for u in units},trees,demand,reserve,limits,alternative,resources_for)
    capacity = {k:limits.get(k,limits[k[0]]) for route in routes.values() for k in route}
    used, limited = distribute(demand, routes, capacity)
    extra, refill_limits = distribute(reserve, routes, capacity)
    if spare is not None:
        spare.update(capacity)
    result = {}
    for uid, cost in demand.items():
        received = used.get(uid,0) + extra.get(uid,0)
        result[uid] = dict(activity=modes[uid], received=round(received,4), used=cost,
                           limit=limited.get(uid,refill_limits.get(uid)))
    return result, trees


def apply(game, unit, flow):
    """Report actual receipts only. The true route and bottleneck stay private."""
    unit["freight"] = {k:flow[k] for k in ("activity","received","used")}
    hours = game["scenario"]["tick_minutes"]/60
    for source in ("local","field"):
        if flow.get(source):
            unit["freight"][source] = flow[source]
    old = unit["supply"]
    amount = old + hours * (flow["received"]-flow["used"])
    unit["supply"] = round(max(0,min(100,amount)),4)
    for threshold in (50,0):
        if old > threshold >= unit["supply"]:
            reason = "limited deliveries" if unit["in_supply"] else "line cut"
            rules.event(game,[unit["side"]],f'{unit["name"]} · stock at {threshold}% or less, {reason}.',
                        "supply",rules.pos(unit))


def validate_stores(game):
    sc = game["scenario"]
    if "logistics" not in sc or not sc.get("stores"):
        return
    sites = sc["stores"]
    remaining = game.get("stores",{})
    objectives = {rules.pos(o) for o in sc["objectives"]}
    if not isinstance(remaining,dict) or len(remaining) != len(sites):
        raise rules.RuleError("Invalid store inventory.")
    for site in sites:
        amount = remaining.get(rules.objective_key(site))
        if (rules.pos(site) not in objectives or site["side"] not in rules.SIDES
                or type(site["loads"]) is not int or site["loads"] <= 0
                or type(amount) not in (float,int) or not 0 <= amount <= site["loads"]):
            raise rules.RuleError("Invalid objective stores.")


def draw_stores(game, side, units, rates, *, spend=False):
    """Share finite stores among the garrison in proportion to its unmet demand."""
    sc = game["scenario"]
    cfg = sc["logistics"]
    hours = sc["tick_minutes"]/60
    for site in sc.get("stores",[]):
        if site["side"] != side:
            continue
        key = rules.objective_key(site)
        remaining = game["stores"][key]
        if spend and game["control"].get(key) == rules.enemy(side):
            game["stores"][key] = 0
            continue
        if not spend and not any(u["side"] == side and rules.alive(u) and rules.regular(u)
                                 and rules.pos(u) == rules.pos(site) for u in game["units"].values()):
            continue
        gaps = {}
        total = 0
        for unit in units:
            if rules.pos(unit) != rules.pos(site):
                continue
            uid = unit["id"]
            flow = rates[uid]
            gap = max(0,flow["used"] - flow["received"])
            gaps[uid] = gap
            total += gap * hours * load_weight(sc,unit)
        fraction = min(1,remaining/total) if total else 0
        for uid,gap in gaps.items():
            flow = rates[uid]
            flow["local"] = round(gap*fraction,4)
            flow["received"] = round(flow["received"]+flow["local"],4)
        if spend and total and remaining:
            game["stores"][key] = round(max(0,remaining-total),6)
            if not game["stores"][key]:
                rules.event(game,[side],"Local stores exhausted.","supply",rules.pos(site))
