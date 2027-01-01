"""Plan a river passage from public geography and one army's reports.

Only a genuine cut between land masses with multiple crossing choices
needs this planner. A short crossing over a stream with a walkable flank
is left to ordinary route selection.
"""
from collections import Counter, defaultdict
from itertools import combinations

from . import engine as rules, operations


def banks(tiles):
    """Label connected land with its least coordinate and group shared fords."""
    fords = {p for p,t in tiles.items() if t["terrain"] == "ford"}
    labels, gates = {}, defaultdict(list)
    if len(fords) < 2:
        return labels,gates
    land = {p for p,t in tiles.items() if t["terrain"] in rules.COST} - fords
    for root in sorted(land):
        if root in labels:
            continue
        stack = [root]
        while stack:
            p = stack.pop()
            if p in labels:
                continue
            labels[p] = root
            stack.extend(q for q in rules.neighbors(p) if q in land and q not in labels)
    for p in sorted(fords):
        sides = sorted({labels[q] for q in rules.neighbors(p) if q in labels})
        for a,b in combinations(sides,2):
            gates[a,b].append(p)
            gates[b,a].append(p)
    return labels,gates


def reported(view):
    return [rules.pos(c) for c in view["contacts"]
            if c["current"] and rules.regular(c) and not c.get("retreating")]


def plan_passage(game, view, plan, previous):
    """Remember an axis while the column advances. Reconsider a checked attack."""
    side = view["side"]
    if ("breakout" in game["scenario"] or plan.get("protect") or plan["phase"] == "resupply"
            or view["scenario"].get("relief",{}).get("side") == side
            or view["turn"] >= view["scenario"]["max_turns"]):
        return
    troops = [u for u in view["units"] if rules.regular(u) and rules.alive(u)]
    contacts = reported(view)
    old = previous.get("passage",{})
    if len(troops)<4 or not (old or contacts):
        return
    tiles,_ = rules.maps(game)
    labels,gates = banks(tiles)
    if not gates:
        return
    mass = Counter(labels[rules.pos(u)] for u in troops if rules.pos(u) in labels)
    if not mass:
        return
    origin = tuple(old["origin"]) if old else max(sorted(mass),key=mass.get)
    available = [u for u in troops if not u["engaged"] and not u.get("condition")
                 and u["cohesion"] >= 45 and u["fatigue"] < 75 and u.get("supply",100) >= 30]
    goals = [o for o in view["objectives"] if operations.believed_owner(o) != side
             and len(gates.get((origin,labels.get(rules.pos(o))),()))>=2]
    if not available or not goals:
        return
    style = plan["doctrine"]
    clock = view["turn"]
    last = tuple(old.get("gate",()))
    damaged = rules.bridges.repairs(game,side)
    recent = [rules.pos(c) for c in view["contacts"] if not c["current"] and rules.regular(c)
              and c.get("confidence")!="archived" and not c.get("retreating")]
    occupied = Counter(map(rules.pos,troops))
    best = None
    for goal in goals:
        target = rules.pos(goal)
        far = labels[target]
        choices = gates[origin,far]
        if not old and not any(rules.distance(c,p)<=1 for p in choices for c in contacts):
            continue
        if mass[far] >= max(3,len(troops)//2):
            continue
        for gate in choices:
            # Estimate reach in road hexes. Only reported damage counts.
            near = [u for u in available if labels.get(rules.pos(u))==origin or rules.pos(u)==gate]
            if not near:
                continue
            on = sum(p==gate for p in contacts)
            beside = sum(rules.distance(p,gate)==1 for p in contacts)
            stale = any(rules.distance(p,gate)<=1 for p in recent)
            depth = sorted(rules.distance(rules.pos(u),gate) for u in near)
            reach = sum(depth[:2])/min(2,len(depth))
            # Store progress in forward strength and distance, not hidden enemy losses.
            progress = mass[far]+occupied[gate]
            stalled = 0
            if gate==last and progress <= old["progress"] and depth[0]>=old["distance"]:
                stalled = old["stalled"] + int(previous["turn"]<clock)
            checked = min(2,stalled//2)
            risk = {"depth":8,"forward":5,"offensive":4,"interior":6}[style]
            threat = min(3,1.5*on + .7*beside) + .35*stale
            score = (reach + .65*rules.distance(gate,target) + risk*threat
                     + damaged.get(gate,0)/tiles.costs["road"] - goal["points"]*.28
                     - 3*min(1,occupied[gate]) + 7*checked)
            if gate==last:
                score -= 3
            if list(target)==old.get("target"):
                score -= 1
            if list(target)==plan["focus"]:
                score -= 1.5
            key = (score,gate,target)
            if best is None or key < best[0]:
                best = key,dict(origin=list(origin),gate=list(gate),target=list(target),
                                progress=progress,distance=depth[0],stalled=stalled)
    if best:
        plan["passage"] = best[1]


def validate(passage, tiles):
    if not isinstance(passage,dict) or set(passage)!={"origin","gate","target","progress","distance","stalled"}:
        raise rules.RuleError("Invalid river operation.")
    if (any(rules.point(passage[k]) not in tiles for k in ("origin","gate","target"))
            or tiles[rules.point(passage["gate"])]["terrain"] != "ford"
            or any(type(passage[k]) is not int or passage[k]<0 for k in ("progress","distance","stalled"))):
        raise rules.RuleError("Invalid crossing or progress record.")


def assignments(game, view, plan, mobile, obstacles, claimed):
    """Assign a pair to the chosen axis, and pin a different reported post.

    A None value retains the current route, with progress and command
    transmission intact. Every new order uses the normal player interface.
    """
    if "passage" not in plan or not mobile:
        return {}
    axis = plan["passage"]
    gate, target = tuple(axis["gate"]), tuple(axis["target"])
    tiles,_ = rules.maps(game)
    labels,gates = banks(tiles)
    far = labels.get(target)
    choices = gates.get((tuple(axis["origin"]),far),[])
    if gate not in choices:
        return {}
    other = {p for p,t in tiles.items() if t["terrain"]=="ford" and p!=gate}
    enemies = set(reported(view))
    available = [u for u in mobile if u["cohesion"]>=45 and u["fatigue"]<75 and not u["cooldown"]
                 and u.get("supply",100)>=30 and rules.pos(u) not in other]
    active = {}
    minutes = view["scenario"]["tick_minutes"]
    horizon = view["scenario"]["turn_hours"]*60
    style = plan["doctrine"]

    def route(unit, dest):
        start = rules.pos(unit)
        if start==dest:
            return []
        via = [] if start==gate or labels.get(start)==far or dest==gate else [gate]
        steps = []
        for p in [*via,dest]:
            try:
                steps.extend(rules.pathfind(game,start,p,avoid=other|obstacles,unit=unit))
            except rules.RuleError:
                return None
            start = p
        return steps

    def order_for(unit,dest,path,kind):
        uid = unit["id"]
        order = dict(unit_id=uid,type=kind,target=list(dest),path=path)
        if kind=="attack" and style in ("forward","offensive"):
            order["stance"]="aggressive"
        return order

    # At a defended span, join a direct assault. Otherwise keep the
    # bridge clear for the next division by marching straight through.
    dest = gate if gate in enemies else target
    if dest == gate:
        available = [u for u in available if labels.get(rules.pos(u)) != far]
    # If a fit infantry division is already at a defended alternative,
    # leave it for a probe when a detour only costs another column one step.
    pins = [(rules.distance(p,gate),u["id"],p) for u in available if u["kind"]=="infantry"
            and u["cohesion"]>=60 and u["fatigue"]<60 and u["order"]["type"]!="probe"
            for p in choices if p!=gate and p in enemies and rules.distance(rules.pos(u),p)==1]
    pin = min(pins) if pins and len(available)>=4 else None
    ranked = []
    for u in available:
        path = route(u,dest)
        if not path:
            continue
        kind = "attack" if dest in enemies else "march"
        order = order_for(u,dest,path,kind)
        estimate = rules.preview_route(game,view["side"],order)
        elapsed = estimate["minutes"]
        same = u["order"]["path"]==path and u["order"]["type"]==kind
        score = elapsed - (180 if same else 0) + u["fatigue"] - u["cohesion"]
        if pin and pin[1]==u["id"] and not same:
            score += tiles.costs["plain"]*minutes + minutes
        ranked.append((score,u["id"],order,elapsed,same))
    columns = sorted(ranked)[:max(0,rules.STACK_LIMIT - claimed[dest])]
    if columns:
        deadline = max(c[3] for c in columns)
        timed = len(columns)==2 and dest in enemies and deadline<=horizon - 2*minutes
        for _,uid,order,elapsed,same in columns:
            if timed:
                order["attack_tick"] = deadline//minutes
            active[uid] = None if same and not timed else order
            claimed[dest] += 1

    # A limited probe commits a garrison without feeding more columns
    # into its frontage. Never divert the last mobile formation.
    if columns and pin and pin[1] not in active:
        _,uid,p = pin
        active[uid] = dict(unit_id=uid,type="probe",target=list(p),stance="cautious",path=[list(p)])
    return active
