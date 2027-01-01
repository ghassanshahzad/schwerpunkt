"""Headless, deterministic prototype rules; no browser or networking dependency."""
from __future__ import annotations
import copy
import heapq
import math
from itertools import combinations
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from . import breakout, bridges, campaign, couriers, depots, dispatches, endings, guards, logistics, march, operations, planning, pursuit, quartermaster, rally, reserves, river_ops, rulesets, supply, traffic, travel

SIDES = ("blue", "red")
KINDS = {"infantry", "cavalry", "army", "corps"}
DO = {"march", "attack", "probe", "hold", "defend", "withdraw"}
STANCES = {"cautious", "balanced", "aggressive"}
NEIGHBORS = ((1,0),(1,-1),(0,-1),(-1,0),(-1,1),(0,1))
COST = travel.TERRAIN
STACK_LIMIT = 2
VERSION = 1

class RuleError(ValueError):
    pass

def pos(item):
    return (item["q"], item["r"])

def distance(a,b):
    dq,dr=a[0]-b[0],a[1]-b[1]
    return max(abs(dq),abs(dr),abs(dq+dr))

def neighbors(a):
    return [(a[0]+q,a[1]+r) for q,r in NEIGHBORS]

def enemy(side):
    return SIDES[1-SIDES.index(side)]

def regular(u):
    return u["kind"] not in {"army","corps"}

def alive(u):
    return u["strength"] > 0

def point(x):
    if not isinstance(x,(tuple,list)) or len(x)!=2 or any(type(n) is not int for n in x):
        raise RuleError("A hex must be [q,r] with integer coordinates.")
    return tuple(x)

def hold():
    return {"type":"hold","stance":"balanced","target":None,"path":[],"progress":0}

def load_scenario(path):
    return rulesets.resolve(json.loads(Path(path).read_text(encoding="utf-8")))

def new_game(scenario, seed=None, *, doctrines=None):
    scenario=copy.deepcopy(rulesets.resolve(scenario))
    units = {}
    pending = {}
    for u in scenario.pop("units"):
        if u["id"] in units or u["id"] in pending:
            raise RuleError("Duplicate formation ID.")
        u.update(order=hold(), cooldown=0)
        if "arrival_turn" in u:
            pending[u["id"]] = u
        else:
            units[u["id"]] = u
    g={"version":VERSION,"scenario":scenario,"seed":scenario["seed"] if seed is None else int(seed),
       "turn":1,"tick":0,"phase":"planning","committed":{s:False for s in SIDES},
       "units":units,"engagements":{},"contacts":{s:{} for s in SIDES},"events":[],
       "next_engagement":1,"result":None}
    if pending:
        g["reinforcements"] = pending
    if scenario.get("stores") and "logistics" in scenario:
        g["stores"] = {objective_key(site):site["loads"] for site in scenario["stores"]}
    depots.initialise(g)
    update_control(g)
    validate_state(g)
    if "supply" in scenario:
        supply.Network(g).deliver(g, initial=True)
    update_intelligence(g, report=False)
    if doctrines and any(side not in SIDES or style not in operations.DOCTRINES
                         for side, style in doctrines.items()):
        raise RuleError("Unknown side or doctrine.")
    refresh_plans(g, doctrines)
    return g

def maps(g):
    sc=g["scenario"]
    return (travel.Tiles(sc),
            {frozenset((tuple(a),tuple(b))) for a,b in sc["roads"]})

def road_ticks(g, unit):
    sc = g["scenario"]
    mounted = unit and unit["kind"] == "cavalry"
    if "travel" in sc:
        return travel.costs(sc)["mounted" if mounted else "road"]
    return sc.get("cavalry_road_ticks",3) if mounted else 3


def edge_cost(tiles, roads, a,b, road=None):
    if b not in tiles or a not in tiles or distance(a,b)!=1:
        return None
    terrain=tiles[b]["terrain"]
    if terrain not in COST:
        return None
    if frozenset((a,b)) in roads:
        if terrain == "ford":
            return tiles.costs["crossing"]
        return tiles.costs["road"] if road is None else road
    return tiles.costs[terrain]

def pathfind(g,start,goal,*,avoid=(),side=None,unit=None):
    """Return steps excluding start; raises RuleError on disconnected targets."""
    tiles,roads=maps(g)
    if start not in tiles or goal not in tiles or tiles[goal]["terrain"] not in COST:
        raise RuleError("Destination is outside the map or impassable.")
    if start==goal:
        return []
    road = road_ticks(g, unit)
    if unit:
        side = unit["side"]
    repairs = bridges.repairs(g, side) if side else {}
    lower = min(road, *(tiles.costs[k] for k in COST), tiles.costs["crossing"])
    best={start:0}
    parent={}
    queue=[(distance(start,goal)*lower,0,start)]
    while queue:
        _,cost,p=heapq.heappop(queue)
        if cost!=best.get(p):
            continue
        if p==goal:
            path=[]
            while p!=start:
                path.append(list(p));p=parent[p]
            return list(reversed(path))
        for n in neighbors(p):
            if n in avoid and n != goal:
                continue
            step=edge_cost(tiles,roads,p,n,road)
            if step is None:
                continue
            nc=cost+step+repairs.get(n, 0)
            if nc<best.get(n,float("inf")):
                best[n]=nc;parent[n]=p
                heapq.heappush(queue,(nc+distance(n,goal)*lower,nc,n))
    raise RuleError("No traversable route to destination.")

def event(g,sides,message,kind="info",hex_=None):
    e={"turn":g["turn"],"tick":g["tick"],"sides":list(sides),"kind":kind,"message":message}
    if hex_ is not None:e["hex"]=list(hex_)
    g["events"].append(e)
    if len(g["events"])>1800:g["events"]=g["events"][-1800:]

def check_attack_time(g, order):
    if "attack_tick" not in order:
        return
    tick = order["attack_tick"]
    scenario = g["scenario"]
    limit = scenario["turn_hours"] * 60 // scenario["tick_minutes"]
    if order["type"] != "attack" or type(tick) is not int or not 1 <= tick <= limit:
        raise RuleError("Choose an attack time within this turn.")


def command_links(g, unit):
    """Only the issuing side's own HQ positions affect transmission."""
    links = []
    seen = {unit["id"]}
    while unit.get("parent"):
        parent = g["units"].get(unit["parent"])
        if not parent or parent["side"] != unit["side"] or regular(parent) or parent["id"] in seen:
            links.append({"from": unit["id"], "to": None, "connected": False})
            break
        seen.add(parent["id"])
        radius = g["scenario"].get(parent["kind"] + "_range", 4 if parent["kind"] == "corps" else 6)
        span = distance(pos(unit), pos(parent))
        links.append({"from": unit["id"], "to": parent["id"], "range": radius,
                      "distance": span, "connected": alive(parent) and span <= radius})
        unit = parent
    return links


def transmission_ticks(g, links):
    return sum(not link["connected"] for link in links) * g["scenario"].get("command_delay_ticks", 1)


def full_stacks(g, unit):
    if not regular(unit):
        return set()
    counts = Counter(pos(v) for v in g["units"].values()
                     if v["side"] == unit["side"] and regular(v) and alive(v))
    return {p for p, n in counts.items() if n >= STACK_LIMIT}


def automatic_path(g, unit, dest, via=None):
    blocked = full_stacks(g, unit)
    start = pos(unit)
    path = []
    for end in ([via, dest] if via is not None else [dest]):
        try:
            steps = pathfind(g, start, end, avoid=blocked, unit=unit)
        except RuleError:
            # A narrow corridor may clear before the column arrives.
            steps = pathfind(g, start, end, unit=unit)
        path.extend(steps)
        start = end
    return path


def validate_order(g,side,data):
    if not isinstance(data,dict):
        raise RuleError("Each order must be an object.")
    uid=data.get("unit_id")
    u=g["units"].get(uid) if isinstance(uid,str) else None
    if not u or not alive(u) or u["side"]!=side:
        raise RuleError(f"Unavailable friendly unit: {uid!r}")
    typ=data.get("type")
    stance=data.get("stance","balanced")
    if not isinstance(typ,str) or typ not in DO | {"exit","pursue","reserve"} | bridges.ORDERS:
        raise RuleError("Unknown order type.")
    if not isinstance(stance,str) or stance not in STANCES:
        raise RuleError("Unknown stance.")
    if not regular(u) and typ in {"attack","probe","defend"}:
        raise RuleError("HQs cannot attack, probe or prepare defences.")
    if typ == "reserve":
        reserves.check(g,u,data)
    elif "watch" in data:
        raise RuleError("Only reserves watch a post.")
    check_attack_time(g, data)
    rally.check_order(g,u,typ)
    march.check_pace(g, u, typ, data.get("forced", False))
    if typ in ("hold", "defend", "pursue"):
        order = hold()
        order.update(type=typ, stance=stance)
        if typ == "defend":
            order["prepared_minutes"] = u["order"].get("prepared_minutes", 0)
        return uid, order
    dest=point(data.get("target"))
    if typ in bridges.ORDERS:
        bridges.check(g, u, data)
        order = dict(type=typ, stance=stance, target=list(dest), path=[], progress=0)
        delay = transmission_ticks(g, command_links(g, u))
        if delay:
            order["command_wait"] = delay
        return uid, order
    if typ == "exit":
        breakout.check(g, u, dest)
        if engagement_of(g, uid):
            raise RuleError("Disengage before ordering a breakout.")
    if dest==pos(u) and typ != "exit":
        raise RuleError("Choose a different destination or Hold.")
    path=data.get("path")
    if path is None:
        via = point(data["via"]) if "via" in data else None
        path = automatic_path(g, u, dest, via)
    else:
        if not isinstance(path,list) or len(path)>len(g["scenario"]["tiles"])*2:
            raise RuleError("Invalid explicit path.")
        path=[point(p) for p in path]
        if path and path[0]==pos(u):path=path[1:]
        if (path[-1] if path else pos(u)) != dest:
            raise RuleError("Explicit route must end at the target.")
        prev=pos(u);tiles,roads=maps(g)
        for nxt in path:
            if edge_cost(tiles,roads,prev,nxt) is None:
                raise RuleError("Explicit route contains a non-adjacent or impassable step.")
            prev=nxt
        path=[list(p) for p in path]
    order = {"type":typ,"stance":stance,"target":list(dest),"path":path,"progress":0}
    if data.get("forced"):
        order["forced"] = True
    if typ == "reserve":
        order["watch"] = data.get("watch","contact")
        return uid, order
    delay = transmission_ticks(g, command_links(g, u))
    if delay:
        order["command_wait"] = delay
    if "attack_tick" in data:
        if engagement_of(g, uid):
            raise RuleError("A formation in contact cannot schedule an attack.")
        tiles, roads = maps(g)
        wait = max(0, u["cooldown"] - 1) + delay
        start,route,_ = couriers.forecast(g,u,order,tiles,roads)
        elapsed, *_ = march.estimate(g, start, route, tiles, roads, wait)
        if elapsed > data["attack_tick"]:
            raise RuleError(f'{u["name"]} cannot reach the target by that time.')
        order["attack_tick"] = data["attack_tick"]
    return uid, order

def preview_route(g, side, data):
    uid, order = validate_order(g, side, data)
    unit = g["units"][uid]
    tiles, roads = maps(g)
    minutes = g["scenario"]["tick_minutes"]
    wait = max(0, unit["cooldown"] - 1) + order.get("command_wait", 0)
    if order["type"] == "reserve":
        wait += g["scenario"]["reserve_ticks"] + transmission_ticks(g,command_links(g,unit))
    start,route,message = couriers.forecast(g,unit,order,tiles,roads)
    ticks, end, delays, forecast = march.estimate(g, start, route, tiles, roads, wait,
                                                 explain_pace=data.get("compare_pace",False))
    elapsed = ticks * minutes
    repairs = bridges.repairs(g, side)
    if order["type"] in bridges.ORDERS:
        effort = (repairs[tuple(order["target"])] if order["type"] == "repair"
                  else g["scenario"]["bridges"]["cut_ticks"])
        elapsed = campaign.elapsed(g, effort, wait) * minutes
    if forecast and data.get("compare_pace") and not order.get("forced"):
        faster = dict(route, forced=True)
        time, destination, _, effects = march.estimate(g, start, faster, tiles, roads, wait)
        forecast["forced_estimate"] = dict(minutes=time * minutes, end=destination, **effects)
    if order["type"] == "reserve":
        forecast["alerts"] = {w:reserves.alert(g,side,tuple(order["target"]),w) for w in reserves.WATCHES}
        forecast["alert"] = forecast["alerts"][order["watch"]]
        forecast["response_minutes"] = wait * minutes
    full = full_stacks(g, unit)
    return {"path": order["path"], "minutes": elapsed, "end": end, **forecast, **message,
            **({"repairs": delays} if delays else {}),
            "blocked": [step for step in order["path"] if tuple(step) in full]}


def submit_orders(g,side,orders,*, turn=None,depot=...):
    if side not in SIDES:raise RuleError("Unknown side.")
    if g["phase"]!="planning" or g["committed"][side]:
        raise RuleError("This side is not accepting orders.")
    if turn is not None and (type(turn) is not int or turn!=g["turn"]):
        raise RuleError("Order file is for a different turn.")
    if not isinstance(orders,list) or len(orders)>len(g["units"]):
        raise RuleError("Orders must be a list of friendly unit orders.")
    validated={}
    for data in orders:
        uid,o=validate_order(g,side,data)
        if uid in validated:raise RuleError("Duplicate unit order.")
        validated[uid]=o
    # A bad order cannot partially update the plan.
    if depot is not ...:
        if "depots" not in g:
            raise RuleError("Field depot orders are unavailable.")
        g["depots"][side]["pending"] = None if depot is None else depots.preview(g,side,depot)
    for uid, order in validated.items():
        unit = g["units"][uid]
        if couriers.send(g,unit,order):
            continue
        if unit["order"]["type"] == "defend":
            unit["saved_preparation"] = unit["order"]["prepared_minutes"]
        if order["type"] == "defend":
            order["prepared_minutes"] = unit.pop("saved_preparation", 0)
        unit["order"] = order

def import_orders(g,side,packet):
    if not isinstance(packet,dict) or packet.get("side")!=side or "turn" not in packet:
        raise RuleError("Order packet must specify the selected side and current turn.")
    if packet.get("version",VERSION)!=VERSION:raise RuleError("Unsupported order version.")
    submit_orders(g,side,packet.get("orders"),turn=packet["turn"],depot=packet.get("depot",...))

def commit(g,side):
    if side not in SIDES or g["phase"]!="planning":raise RuleError("Cannot commit now.")
    g["committed"][side]=True

def uncommit(g,side):
    if side not in SIDES or g["phase"]!="planning":raise RuleError("Cannot revise now.")
    if all(g["committed"].values()):raise RuleError("Both plans are already committed.")
    g["committed"][side]=False

def engagement_of(g,uid):
    for e in g["engagements"].values():
        if any(uid in e["members"][s] for s in SIDES):
            return e
    return None

def occupancy(g):
    result=defaultdict(list)
    for u in g["units"].values():
        if alive(u):result[pos(u)].append(u)
    return result

def recalc_order(g,u):
    o=u["order"]
    if o["type"]=="hold" or o["target"] is None:return
    if pos(u)==tuple(o["target"]):
        u["order"]=hold();return
    o.pop("control_wait", None)
    o.pop("step_work", None)
    o.pop("credit", None)
    o.pop("column_wait", None)
    try:o["path"]=automatic_path(g,u,tuple(o["target"]));o["progress"]=0
    except RuleError:u["order"]=hold()

def can_enter(g,u,dest,occ=None):
    if dest in bridges.repairs(g, None):
        return False
    occ=occupancy(g) if occ is None else occ
    there=occ.get(dest,[])
    if any(x["side"]!=u["side"] for x in there):return False
    return not regular(u) or sum(regular(x) for x in there)<STACK_LIMIT

def retreat(g,u,from_hex,forced=True):
    """Abstract withdrawal: units already outside contact may simply break off."""
    if forced and regular(u) and rally.enabled(g):
        rally.forced(g, u, tuple(from_hex))
        return True
    was_withdraw=u["order"]["type"]=="withdraw"
    if pos(u)==tuple(from_hex):
        tiles,roads=maps(g)
        candidates=[p for p in neighbors(pos(u)) if edge_cost(tiles,roads,pos(u),p) is not None and can_enter(g,u,p)]
        if candidates:
            friends = []
            threats = []
            for other in g["units"].values():
                if not alive(other) or other is u:
                    continue
                if other["side"] == u["side"]:
                    friends.append(pos(other))
                elif regular(other) and distance(pos(other), pos(u)) == 1:
                    threats.append(pos(other))

            def retreat_rank(dest):
                exposure = sum(distance(dest, threat) <= 1 for threat in threats)
                support = min((distance(dest, ally) for ally in friends), default=0)
                return exposure, support, edge_cost(tiles, roads, pos(u), dest), dest

            if regular(u) and rally.enabled(g):
                # An explicit withdrawal takes its ordered first step when legal.
                path = u["order"]["path"] if was_withdraw else []
                p = tuple(path[0]) if path and tuple(path[0]) in candidates else rally.fallback(g,u,tuple(from_hex))
                if p is None:
                    return False
            else:
                p = min(candidates, key=retreat_rank)
            u["q"],u["r"]=p
        elif forced:
            u["strength"]=0
            event(g,[u["side"]],f'{u["name"]} could not disengage and is removed.',"combat",pos(u))
        else:
            return False
    routed = forced and (u["morale"] < 24 or u["cohesion"] < 15)
    penalty = 15 if routed else 8 if forced else 3
    u["cohesion"] = max(0, round(u["cohesion"] - penalty, 2))
    u["cooldown"] = 9 if routed else 3
    if was_withdraw and alive(u):recalc_order(g,u)
    else:u["order"]=hold()
    if alive(u):
        action = "routed" if routed else "was forced back" if forced else "withdrew in good order"
        event(g, [u["side"]], f'{u["name"]} {action} at {u["q"]},{u["r"]}.', "combat", from_hex)
    return True

def start_contact(g,t,units):
    existing=next((e for e in g["engagements"].values() if tuple(e["hex"])==t),None)
    members={s:[] for s in SIDES}
    for u in units:
        current=engagement_of(g,u["id"])
        if alive(u) and regular(u) and (current is None or current is existing):
            if u["id"] not in members[u["side"]]:members[u["side"]].append(u["id"])
    if existing:
        for s in SIDES:
            for uid in members[s]:
                if uid not in existing["members"][s]:
                    existing["members"][s].append(uid)
                    existing["probe_ticks"].pop(uid, None)
                    event(g,[s],f'{g["units"][uid]["name"]} joined an engagement.',"combat",t)
        return existing
    if not all(members.values()):return None
    eid=str(g["next_engagement"]);g["next_engagement"]+=1
    e={"id":eid,"hex":list(t),"members":members,"ticks":0,"probe_ticks":{}}
    g["engagements"][eid]=e
    event(g,list(SIDES),f"Engagement at hex {t[0]},{t[1]}.","combat",t)
    return e

def control_delay(g, unit, dest, occupants):
    """Check one lateral move using tick-start positions, only during resolution."""
    delay = g["scenario"].get("control_delay_ticks", 1)
    if not delay or unit["order"]["type"] == "withdraw":
        return 0
    opposing = enemy(unit["side"])
    if any(other["side"] == opposing and regular(other) for other in occupants.get(dest, [])):
        return 0
    for origin in neighbors(pos(unit)):
        if distance(origin, dest) != 1:
            continue
        if any(other["side"] == opposing and rally.projects(other) for other in occupants.get(origin, [])):
            return delay
    return 0


def ready_moves(g, arrivals, blocked):
    """Resolve friendly capacity simultaneously, including swaps and columns.

    Start by assuming every ready departure succeeds. Each rejected arrival
    restores one occupant at its origin, which may in turn block another move.
    """
    occ = occupancy(g)
    moves = {}
    for dest in sorted(arrivals):
        for unit in arrivals[dest]:
            uid = unit["id"]
            if uid in blocked or not alive(unit) or engagement_of(g, uid):
                continue
            if any(v["side"] != unit["side"] for v in occ.get(dest, [])):
                continue
            moves[uid] = dest

    while True:
        rejected = set()
        for dest in arrivals:
            staying = sum(regular(v) and v["id"] not in moves for v in occ.get(dest, []))
            incoming = [u for u in arrivals[dest] if regular(u) and u["id"] in moves]
            # Prefer reciprocal exchanges before using the usual ID tie break.
            def priority(u):
                reciprocal = any(moves.get(v["id"]) == pos(u) and regular(v)
                                 for v in occ.get(dest, []))
                return not reciprocal, u["id"]

            incoming.sort(key=priority)
            rejected.update(u["id"] for u in incoming[STACK_LIMIT - staying:])
        if not rejected:
            return moves
        for uid in rejected:
            del moves[uid]


def resolve_movement(g, activities=None):
    tiles,roads=maps(g)
    occ=occupancy(g)
    arrivals=defaultdict(list)
    leaving = []
    bridge_jobs = []
    damaged = bridges.repairs(g, None)
    pace = .5 if campaign.night(g) else 1
    for uid in sorted(g["units"]):
        u=g["units"][uid];o=u["order"]
        if not alive(u) or engagement_of(g,uid) or u["cooldown"]:continue
        if o["type"] == "reserve":
            continue
        if o.get("command_wait"):
            o["command_wait"] -= 1
            if not o["command_wait"]:
                del o["command_wait"]
                kind = "bridge" if o["type"] in bridges.ORDERS else "movement"
                event(g, [u["side"]], f'{u["name"]} received {kind} orders.', "orders", pos(u))
            continue
        if o["type"] in bridges.ORDERS:
            bridge_jobs.append((tuple(o["target"]), u))
            continue
        if not o["path"]:
            if o["type"] == "exit":
                leaving.append(u)
            continue
        t=tuple(o["path"][0]);step=edge_cost(tiles,roads,pos(u),t,road_ticks(g,u))
        if step is None:
            recalc_order(g,u);continue
        if t in damaged:
            bridge_jobs.append((t, u))
            continue
        managed = g["scenario"].get("endurance") and regular(u)
        forced = o.get("forced", False)
        if managed:
            step = o.setdefault("step_work", march.work(g["scenario"], step, u["fatigue"], forced, tiles[t]["terrain"] == "ford"))
        if o["progress"] < step:
            if activities is not None:
                activities[uid] = "forced" if forced else "march"
            if managed:
                march.exert(u, forced, 1)
            else:
                change_fatigue(g, u, 1)
            total = round(o["progress"] + pace, 8)
            if abs(total-step) <= travel.EPSILON:
                total = step
            if "travel" in g["scenario"] and total > step:
                o["credit"] = round(total-step, 8)
            o["progress"] = min(step, total)
        if o["progress"] < step:
            continue
        if "control_wait" not in o:
            delay = control_delay(g, u, t, occ)
            if delay:
                o["control_wait"] = delay
                minutes = delay * g["scenario"]["tick_minutes"]
                event(g, [u["side"]], f'{u["name"]} delayed {minutes} min by enemy control moving to {t[0]},{t[1]}.', "movement", t)
        if o.get("control_wait", 0):
            o["control_wait"] -= 1
            continue
        if len(o["path"]) == 1 and g["tick"] < o.get("attack_tick", 0):
            continue
        arrivals[t].append(u)
    march.release(g, tiles, roads, arrivals)
    blocked=set()
    if "crossing_guard" in g["scenario"]:
        guards.recall(g, arrivals)
    # Contacts are detected against tick-start occupants before ordinary movement.
    for t in sorted(arrivals):
        here=occ.get(t,[]); incoming=arrivals[t]
        if not incoming: continue
        everybody=here+incoming
        sides={u["side"] for u in everybody if regular(u)}
        existing=next((e for e in g["engagements"].values() if tuple(e["hex"])==t),None)
        if len(sides)==2 or existing:
            start_contact(g,t,everybody)
            blocked.update(u["id"] for u in incoming)
        elif len({u["side"] for u in everybody})==2:
            # Noncombat HQs may not contest a hex. An HQ in the way evades.
            for u in here:
                if not regular(u) and any(regular(v) and v["side"]!=u["side"] for v in incoming):
                    # Evasion replaces any move already queued for this HQ this tick.
                    blocked.add(u["id"])
                    retreat(g,u,t)
            for u in incoming:
                if not regular(u):blocked.add(u["id"])
    if "crossing_guard" in g["scenario"]:
        guards.intercept(g,tiles,occ,arrivals,blocked)
    moves = ready_moves(g, arrivals, blocked)
    for t in sorted(arrivals):
        for u in sorted(arrivals[t],key=lambda x:x["id"]):
            if u["id"] in blocked or not alive(u) or engagement_of(g,u["id"]):continue
            if u["id"] not in moves:
                event(g, [u["side"]], f'{u["name"]} waiting for space at {t[0]},{t[1]}.', "movement", t)
                continue
            march.moved(g, u, t, tiles, roads)
            u["q"],u["r"]=t
            o=u["order"];o["path"].pop(0)
            credit = o.pop("credit", 0)
            o["progress"] = credit if o["path"] else 0
            o.pop("control_wait", None)
            o.pop("step_work", None)
            sc = g["scenario"]
            loss = sc["travel"]["cohesion_per_km"] * sc["hex_km"] if "travel" in sc else .6
            u["cohesion"]=max(0,round(u["cohesion"]-loss,2))
            event(g,[u["side"]],f'{u["name"]} moved to {t[0]},{t[1]}.',"movement",t)
            if not o["path"] and o["type"] == "exit":
                if not g["scenario"]["breakout"].get("passage_ticks"):
                    leaving.append(u)
                else:
                    event(g, [u["side"]], f'{u["name"]} reached the exit road.', "orders", t)
            elif not o["path"] and o.get("relieving"):
                u["order"] = dict(hold(),type="defend",stance=o["stance"],prepared_minutes=0)
                event(g,[u["side"]],f'{u["name"]} reached its reserve post and began defending.',"orders",t)
            elif not o["path"]:
                u["order"]=hold()
                event(g,[u["side"]],f'{u["name"]} reached its destination.',"orders",t)

    # Check for interception on the same tick, including units already on a gate.
    update_control(g)
    breakout.dispatch(g, leaving)
    bridges.work(g, bridge_jobs, pace, activities)


def change_fatigue(g, unit, amount):
    delta = amount * g["scenario"]["tick_minutes"] / 30
    unit["fatigue"] = round(max(0, min(100, unit["fatigue"] + delta)), 2)


def rest_or_prepare(g, unit):
    order = unit["order"]
    recovery = .25 + .0075 * unit.get("supply", 100)
    if order["type"] == "hold":
        change_fatigue(g, unit, -2 * recovery)
        march.recover(unit)
        unit["cohesion"] = min(100, round(unit["cohesion"] + .55 * recovery, 2))
        unit["morale"] = min(100, round(unit["morale"] + .12 * recovery, 2))
    elif order["type"] == "reserve":
        change_fatigue(g,unit,-.5 * recovery)
    elif order["type"] == "defend":
        change_fatigue(g, unit, -.5 * recovery)
        if order["prepared_minutes"] < 240:
            order["prepared_minutes"] = min(240, order["prepared_minutes"] + g["scenario"]["tick_minutes"])
            if order["prepared_minutes"] == 240:
                event(g, [unit["side"]], f'{unit["name"]} completed defences (+20%).', "orders", pos(unit))


def combat_modifiers(u, terrain, defending):
    factors = {}
    order = u["order"]
    if u.get("condition"):
        factors[u["condition"]] = {"disordered":.75,"routed":.4,"shattered":.2}[u["condition"]]
    if order["type"] in ("attack", "probe"):
        factors[order["type"]] = 1.12 if order["type"] == "attack" else .8
    if order["stance"] != "balanced":
        factors[order["stance"]] = 1.12 if order["stance"] == "aggressive" else .87
    if u.get("straggling"):
        factors["stragglers"] = 1 - u["straggling"] / 100
    if u.get("fatigue"):
        factors["fatigue"] = 1 - .003 * u["fatigue"]
    if u.get("supply", 100) < 100:
        factors["supply"] = .65 + .0035 * u["supply"]
    if defending:
        if order.get("prepared_minutes"):
            factors["prepared defence"] = 1 + .2 * order["prepared_minutes"] / 240
        factors[terrain] = {"forest":1.25, "hill":1.3, "town":1.35, "ford":1.1}.get(terrain,1.06)
    return factors


def approach_bonus(units, target):
    approaches = {pos(u) for u in units if u["order"]["type"] == "attack"
                  and distance(pos(u), target) == 1}
    if any(distance(a, b) == 2 for a in approaches for b in approaches):
        return {"flanking": 1.15}
    if len(approaches) > 1:
        return {"converging attack": 1.05}
    return {}


def power(u,terrain,defending):
    p=max(.1,u["strength"]*(.45+.55*u["cohesion"]/100)*(.55+.45*u["morale"]/100)*(.8+.4*u["experience"]/100))
    for factor in combat_modifiers(u, terrain, defending).values():
        p *= factor
    return p


def exposure(units, terrain):
    # Divisions sharing one approach split its available frontage.
    frontage = Counter(pos(unit) for unit in units)
    width = .7 if terrain == "ford" else .85
    return {origin: (1 + width * (count - 1)) / count for origin, count in frontage.items()}


def loss_estimate(loss):
    if loss < 3:
        return "uncertain"
    if loss < 10:
        return "light"
    if loss < 25:
        return "moderate"
    return "heavy"


def strength_range(strength, width):
    """Inclusive strength-point bands. A full division falls in the top band."""
    upper = max(width, math.ceil(strength / width) * width)
    return [upper - width, upper]


def resolve_combat(g,rng):
    tiles,_=maps(g)
    for eid in list(g["engagements"]):
        e=g["engagements"][eid];t=tuple(e["hex"]);e["ticks"]+=1
        probes = e["probe_ticks"]
        before = {side: {uid: dict(g["units"][uid]) for uid in ids}
                  for side, ids in e["members"].items()}
        for s in SIDES:
            for uid in list(e["members"][s]):
                u=g["units"][uid]
                if not alive(u):
                    e["members"][s].remove(uid);continue
                if u["order"]["type"] != "probe":
                    probes.pop(uid, None)
                if u["order"]["type"] == "withdraw" or probes.get(uid, 0) >= 2:
                    if retreat(g,u,t,forced=False):e["members"][s].remove(uid)
        bonuses = {side: {} for side in SIDES}
        fought = set()
        if "losses" not in e and e["ticks"] > 1:
            # Saves from before loss accounting lack the first intervals.
            e["incomplete_losses"] = True
        losses = e.setdefault("losses", {side: 0 for side in SIDES})
        if all(e["members"].values()):
            units={s:[g["units"][uid] for uid in e["members"][s]] for s in SIDES}
            terrain = tiles[t]["terrain"]
            frontage = {}
            p = {}
            for side in SIDES:
                fought.update(e["members"][side])
                bonuses[side] = approach_bonus(units[side], t)
                frontage[side] = exposure(units[side], terrain)
                frontage[side][t] = 1  # Occupants already hold the ground.
                p[side] = sum(power(u, terrain, pos(u) == t) * frontage[side][pos(u)]
                              for u in units[side])
                for factor in bonuses[side].values():
                    p[side] *= factor
            for s in SIDES:
                pressure = p[enemy(s)] / (p[s] + p[enemy(s)])
                flanked = "flanking" in bonuses[enemy(s)]
                # One opposing division cannot inflict a full division's losses on every target.
                share = min(1, len(units[enemy(s)]) / len(units[s]))
                for u in units[s]:
                    if u["order"]["type"] == "probe":
                        probes[u["id"]] = probes.get(u["id"], 0) + 1
                    preparation = u["order"].get("prepared_minutes", 0) / 240 if pos(u) == t else 0
                    if flanked:
                        preparation *= .5
                    change_fatigue(g, u, 3)
                    intensity={"cautious":.85,"balanced":1,"aggressive":1.15}[u["order"]["stance"]]
                    casualty=(.25+1.35*pressure)*rng.uniform(.7,1.3)*intensity
                    stress=(1.4+5.6*pressure)*rng.uniform(.8,1.2)*intensity
                    casualty *= share * (1 - .18 * preparation)
                    stress *= (.55 + .45 * share) * (1 - .06 * preparation)
                    if flanked:
                        stress *= 1.08
                    losses[s] += min(casualty, u["strength"])
                    u["strength"]=max(0,round(u["strength"]-casualty,2))
                    u["cohesion"]=max(0,round(u["cohesion"]-stress,2))
                    morale_loss = (.4 + 1.5 * pressure) * rng.uniform(.8, 1.2)
                    u["morale"] = max(0, round(u["morale"] - morale_loss * (1.5 if flanked else 1), 2))
                    if u["strength"]<8 or u["cohesion"]<25 or u["morale"]<24 or u.get("condition") in ("routed","shattered"):
                        if u["strength"]<8:u["strength"]=0
                        e["members"][s].remove(u["id"])
                        if alive(u):
                            reason = u.get("condition") or ("cohesion below 25" if u["cohesion"] < 25 else "morale below 24")
                            event(g, [s], f'{u["name"]} forced to retreat due to {reason}.', "combat", t)
                            retreat(g,u,t)
                        else:event(g,[s],f'{u["name"]} is no longer combat effective.',"combat",pos(u))
                    elif (u["order"]["stance"] == "cautious" and u["cohesion"] < 48) or (
                        flanked and u["order"]["stance"] == "balanced" and u["cohesion"] < 29
                    ):
                        if retreat(g,u,t,forced=False):e["members"][s].remove(u["id"])
        if "guard" in e and not any(e["guard"] in ids for ids in e["members"].values()):
            del e["guard"]
        for side, participants in before.items():
            lines = []
            details = []
            for uid, initial in participants.items():
                unit = g["units"][uid]
                changes = " · ".join(
                    f"{field} {initial[field]:g} → {unit[field]:g}"
                    for field in ("strength", "cohesion", "morale", "fatigue")
                )
                factors = {}
                if uid in fought:
                    factors = combat_modifiers(initial, tiles[t]["terrain"], pos(initial) == t)
                    if frontage[side][pos(initial)] < 1:
                        factors["shared frontage"] = frontage[side][pos(initial)]
                    factors.update(bonuses[side])
                details.append({"id":uid, "name":unit["name"], "factors":factors,
                                "changes":{field:[initial[field], unit[field]]
                                           for field in ("strength", "cohesion", "morale", "fatigue")}})
                role = initial["order"]["type"]
                if uid == e.get("guard"):
                    role += " guarding crossing"
                if pos(initial) == t:
                    role += " defending " + tiles[t]["terrain"]
                lines.append(f'{unit["name"]} ({role}, {initial["order"]["stance"]}) · {changes}')
            event(g, [side], " / ".join(lines), "battle", t)
            outcome = "In contact"
            if not e["members"][side]:
                outcome = "Friendly formations out of contact"
            elif not e["members"][enemy(side)]:
                outcome = "Enemy contact broken"
            report = g["events"][-1]
            report.update(engagement=eid, details=details, outcome=outcome)
            if any(uid in fought for uid in participants):
                opposing = sum(u["strength"] for uid, u in before[enemy(side)].items() if uid in fought)
                report["enemy_strength"] = strength_range(opposing, 25)
            if not all(e["members"].values()) and losses[enemy(side)] and not e.get("incomplete_losses"):
                report["enemy_losses"] = loss_estimate(losses[enemy(side)])
        if not all(e["members"].values()):
            for s in SIDES:
                msg="Enemy contact broken." if e["members"][s] else "Contact ended; friendly units disengaged."
                event(g,[s],msg,"combat",t)
            del g["engagements"][eid]

def visibility(g,side):
    tiles,_=maps(g)
    own=[u for u in g["units"].values() if u["side"]==side and alive(u)]
    visible=set()
    dark = campaign.night(g)
    for u in own:
        radius = 1 if not regular(u) or tiles[pos(u)]["terrain"] == "forest" else 2
        if u["kind"] == "cavalry":
            radius += 1
        if dark:
            radius = max(1, radius - 1)
        if u.get("condition"):
            radius = 1
        for q in range(u["q"]-radius,u["q"]+radius+1):
            for r in range(u["r"]-radius,u["r"]+radius+1):
                p=(q,r)
                if p in tiles and distance(p,pos(u))<=radius:visible.add(p)
    # Engagements are contacts even if their participants are not on the target.
    for e in g["engagements"].values():
        if e["members"][side]:
            for uid in e["members"][enemy(side)]:
                if alive(g["units"][uid]):visible.add(pos(g["units"][uid]))
    return visible

def update_intelligence(g, report=True):
    for side in SIDES:
        visible=visibility(g,side);contacts=g["contacts"][side]
        bridges.observe(g, side, visible, report)
        memory = g.setdefault("observed_control", {}).setdefault(side, {})
        for objective in g["scenario"]["objectives"]:
            if pos(objective) in visible:
                key = objective_key(objective)
                memory[key] = g.get("control", {}).get(key)
        seen=set()
        scouts = [pos(unit) for unit in g["units"].values()
                  if unit["side"] == side and alive(unit)
                  and (unit["kind"] == "cavalry" or unit["order"]["type"] == "probe")]
        for u in g["units"].values():
            if u["side"]==side or not alive(u) or pos(u) not in visible:continue
            uid=u["id"];seen.add(uid);first=uid not in contacts
            # Stable approximate observations; never export opponent's actual strength/order.
            fraction=u["strength"]/max(1,u["max_strength"])
            band="high" if fraction>=.7 else ("reduced" if fraction>=.3 else "low")
            close = any(distance(p, pos(u)) <= 1 for p in scouts)
            prior = contacts.get(uid, {})
            contacts[uid]={"strength_range":strength_range(u["strength"], 10 if close else 25),
                           "observation":"close reconnaissance" if close else "sighting",
                           "contact_id":contacts[uid]["contact_id"] if not first else f"C-{len(contacts)+1:02d}","kind":u["kind"],"q":u["q"],"r":u["r"],
                           "strength_estimate":band,"last_seen_turn":g["turn"],
                           "last_seen_tick":g["tick"],"current":True}
            if u.get("condition") in ("routed", "shattered"):
                contacts[uid]["retreating"] = True
            reacquired = not first and not prior["current"]
            refined = close and prior.get("observation") != "close reconnaissance"
            if report and (first or reacquired or refined):
                low, high = contacts[uid]["strength_range"]
                source = "Sighted again" if reacquired else "Close reconnaissance" if close else "Sighted"
                event(g, [side], f'{source} · {contacts[uid]["contact_id"]} · {u["kind"]} at {u["q"]},{u["r"]} · estimated strength {low}–{high}.', "intelligence", pos(u))
        for uid,c in contacts.items():
            if uid not in seen:
                c["current"] = False
                if pos(c) in visible:
                    c["position_checked"] = True


def contact_reports(g, side):
    """Age the last report from the simulation clock, never from hidden unit state."""
    sc = g["scenario"]
    reports = copy.deepcopy(list(g["contacts"][side].values()))
    for c in reports:
        turns = g["turn"] - c["last_seen_turn"]
        ticks = g["tick"] - c["last_seen_tick"]
        age = max(0, turns * sc["turn_hours"] * 60 + ticks * sc["tick_minutes"])
        c["age_minutes"] = age
        if c["current"]:
            c["confidence"] = "high" if c.get("observation") == "close reconnaissance" else "moderate"
        elif c.get("position_checked") or age >= 720:
            c["confidence"] = "archived"
        else:
            c["confidence"] = "low"
    return reports

def objective_key(o):
    return f'{o["q"]},{o["r"]}'


def update_control(g):
    """Only physical entry by a surviving combat formation transfers the flag."""
    control = g.setdefault("control", {})
    occ = occupancy(g)
    for o in g["scenario"]["objectives"]:
        for unit in occ.get(pos(o), []):
            if rally.projects(unit):
                control[objective_key(o)] = unit["side"]
                break


def owner(g, objective, occ):
    # Also cover legacy saves and scenarios edited before the first tick.
    return next((u["side"] for u in occ.get(pos(objective), []) if rally.projects(u)),
                g.get("control", {}).get(objective_key(objective)))


def scores(g):
    occ=occupancy(g);result={}
    for s in SIDES:
        held=[o for o in g["scenario"]["objectives"] if owner(g, o, occ) == s]
        units=[u for u in g["units"].values() if u["side"]==s and regular(u)]
        units.extend(u for u in g.get("escaped", {}).values() if u["side"] == s)
        preserve=round(30*sum(u["strength"] for u in units)/max(1,sum(u["max_strength"] for u in units)),1)
        result[s]={"objectives":sum(o["points"] for o in held),"preservation":preserve,"total":round(sum(o["points"] for o in held)+preserve,1)}
        if "breakout" in g["scenario"]:
            result[s]["breakout"] = breakout.points(g, s)
            result[s]["total"] = round(result[s]["total"] + result[s]["breakout"], 1)
        if "relief" in g["scenario"]:
            result[s]["relief"] = supply.relief_points(g, s)
            result[s]["total"] = round(result[s]["total"] + result[s]["relief"], 1)
    return result

def resolve_turn(g):
    if g["phase"]!="planning" or not all(g["committed"].values()):
        raise RuleError("Both sides must commit before resolution.")
    update_control(g)
    g["phase"]="resolving";g["tick"]=0
    ticks=int(g["scenario"]["turn_hours"]*60/g["scenario"]["tick_minutes"])
    rng=random.Random(g["seed"]*1000003+g["turn"])
    for unit in g["units"].values():
        unit.pop("saved_preparation", None)
    g["replay"] = {side: [] for side in SIDES}
    network = supply.Network(g) if "supply" in g["scenario"] else None
    record_frame(g, network)
    for t in range(1,ticks+1):
        g["tick"]=t
        activities = {}
        if "reserve_ticks" in g["scenario"]:
            reserves.release(g)
        for u in g["units"].values():
            if not alive(u):continue
            if u["cooldown"]:u["cooldown"]-=1
            if not engagement_of(g, u["id"]):
                if u["order"]["type"] == "defend" and u["order"]["prepared_minutes"] < 240:
                    activities[u["id"]] = "work"
                rest_or_prepare(g, u)
                rally.recover(g, u)
        resolve_movement(g, activities)
        if g["scenario"].get("couriers"):
            couriers.deliver(g)
        for unit in g["units"].values():
            order = unit["order"]
            if order.get("attack_tick") == t:
                del order["attack_tick"]
                contact = engagement_of(g, unit["id"])
                if not contact or contact["hex"] != order["target"]:
                    event(g, [unit["side"]], f'{unit["name"]} missed the attack time.', "orders", order["target"])
        for battle in g["engagements"].values():
            for members in battle["members"].values():
                activities.update(dict.fromkeys(members, "battle"))
        resolve_combat(g,rng)
        update_control(g)
        if network:
            network.deliver(g, activities=activities)
        if t == ticks:
            supply.check_relief(g)
        update_intelligence(g)
        record_frame(g, network)
    for s in SIDES:
        event(g,[s],f'Turn {g["turn"]} resolved.',"turn")
    reason = endings.reason(g)
    if reason:
        endings.finish(g, reason)
    else:
        g["turn"]+=1;g["tick"]=0;g["phase"]="planning"
        g["committed"]={s:False for s in SIDES}
        arrived = campaign.enter(g)
        if arrived:
            update_control(g)
            if network:
                network.deliver(g, initial=True)
        if arrived or "start" in g["scenario"]:
            update_intelligence(g)
        refresh_plans(g)
    validate_state(g)
    return g

def battlefield(g,side,network=None):
    if side not in SIDES:raise RuleError("Unknown side.")
    sc=g["scenario"]
    own=[]
    tiles, roads = maps(g)
    for u in g["units"].values():
        if u["side"]!=side:continue
        detail=copy.deepcopy(u)
        detail.update(rally.condition_report(g, u))
        links = command_links(g, u)
        detail["command_links"] = links
        detail["command_delay"] = transmission_ticks(g, links)
        e=engagement_of(g,u["id"])
        detail.update(guards.report(g,u,tiles,e))
        detail.update(reserves.report(g,u))
        detail["engaged"]=bool(e);detail["engagement_hex"]=e["hex"][:] if e else None
        if u["order"]["path"] and u["order"]["type"] != "reserve":
            order = u["order"]
            target = tuple(order["path"][0])
            cost = edge_cost(tiles, roads, pos(u), target, road_ticks(g, u))
            if sc.get("endurance") and regular(u):
                cost = order.get("step_work", march.work(sc, cost, u["fatigue"], order.get("forced", False), tiles[target]["terrain"] == "ford"))
            detail["step_ticks"] = cost
        own.append(detail)
    vis=visibility(g,side)
    objectives=[]
    occ=occupancy(g)
    for o in sc["objectives"]:
        item=copy.deepcopy(o);p=pos(o)
        item["observed_owner"] = owner(g, o, occ) if p in vis else "unknown"
        if p in vis:
            item["garrisoned"] = any(rally.projects(u) for u in occ.get(p, []))
        else:
            item["last_owner"] = g.get("observed_control", {}).get(side, {}).get(objective_key(o))
        objectives.append(item)
    depot_info = {}
    if "supply" in sc:
        network = network or supply.Network(g)
        blocked = network.annotate(side, own, g["contacts"][side].values(), bridges.repairs(g, side))
        depot_info = depots.report(g,side,vis,network,blocked)
    mission = sc.get("relief")
    receipts = {}
    if mission and (mission["side"] == side or g["phase"] == "ended"):
        receipts["deliveries"] = list(g["deliveries"])
    return {**traffic.report(g,side), **depot_info, **campaign.report(g, side), **bridges.reports(g, side, vis), **breakout.report(g, side), **receipts, "turn":g["turn"], "tick":g["tick"], "objectives":objectives, "units":own,
            "contacts":contact_reports(g, side),
            "visible_hexes":[list(p) for p in sorted(vis)]}


def record_frame(g, network=None):
    for side in SIDES:
        frame = battlefield(g, side, network)
        entries = []
        for entry in reversed(g["events"]):
            if (entry["turn"], entry["tick"]) != (g["turn"], g["tick"]):
                break
            if side in entry["sides"] and g["tick"]:
                entries.append({k:copy.deepcopy(v) for k,v in entry.items() if k != "sides"})
        frame["events"] = entries[::-1]
        g["replay"][side].append(frame)


def observation(g,side):
    costs = travel.costs(g["scenario"])
    sc = g["scenario"]
    return {**battlefield(g,side), "version":VERSION, "side":side,
            "replay_turn":g["replay"][side][0]["turn"] if g.get("replay", {}).get(side) else None,
            "phase":g["phase"],"committed":dict(g["committed"]),
            "scenario":{k:copy.deepcopy(sc[k]) for k in ("ruleset","id","name","description","width","height","hex_km","turn_hours","tick_minutes","max_turns","tiles","roads","sides","supply","relief","start","breakout","bridges","cavalry_road_ticks","early_end","rally","column_ticks","endurance","logistics","crossing_guard","reserve_ticks","field_depot","road_use","couriers") if k in sc},
            "battles":[{k:copy.deepcopy(v) for k,v in entry.items() if k!="sides"}
                       for entry in g["events"] if side in entry["sides"] and entry["kind"] in ("combat", "battle")][-300:],
            "events":[{k:copy.deepcopy(v) for k,v in e.items() if k!="sides"} for e in g["events"] if side in e["sides"] and e["kind"] != "battle"][-100:],
            "result":copy.deepcopy(g["result"]), "outcome":copy.deepcopy(g.get("outcome")),
            "order_schema":{"version":VERSION,"side":side,"turn":g["turn"],"orders":[{"unit_id":"<friendly unit id>","type":"march","target":[0,0],"stance":"balanced"}]},
            "rules":{"objectives":"Combat formations capture on entry. Control persists until enemy recapture. Unknown means outside sight.",
                     "command":"New movement orders add the friendly unit command_delay in ticks. Hold, Defend and breaking contact are immediate.",
                     "supply":("Freight gives actual hourly receipts and use. Freight estimates use sightings and current orders."
                               if "logistics" in sc else "When enabled, supply_route is estimated from sightings. Stocks change by +8/h linked or -4/h cut. At zero, power is 65% and recovery 25%."),
                     **({"field_depot":"Optional top-level depot in the order packet. Use type stage and target [q,r]. Optional source at base, via for a waypoint. Null cancels an unexecuted change. Omit to continue."} if "field_depot" in sc else {}),
                     "control_delay_ticks":sc.get("control_delay_ticks", 1),
                     "attack_tick":"Optional attack arrival tick this turn, starting at 1. Use the same tick and target to coordinate.",
                     **({"rally":"Disordered troops may Hold or Withdraw. Routed and shattered troops must Hold. Shattered troops need support. Free cavalry can use pursue beside a fight."} if rally.enabled(g) else {}),
                     **({"bridges":"Adjacent infantry may demolish or repair, targeting the bridge without moving. Marching combat formations repair on approach. Only reported damage enters estimates."} if "bridges" in sc else {}),
                     **({"exit":"Target an exit with a combat formation out of contact. Replacing its order resets passage. Successful departure is permanent."} if breakout.available(sc, side) else {}),
                     **({"reserve":"Watch target until friendly contact or enemy there. watch=approach includes adjacent reported enemies. On release march to target and defend."} if "reserve_ticks" in sc else {}),
                     "order_types":sorted(DO | ({"reserve"} if "reserve_ticks" in sc else set()) | ({"pursue"} if rally.enabled(g) else set()) | ({"exit"} if breakout.available(sc, side) else set()) | (bridges.ORDERS if "bridges" in sc else set())),"stances":sorted(STANCES),"terrain_travel_ticks":{k:v for k,v in costs.items() if k in COST},
                     **({"supply_range_km":supply.road_range_km(g)} if "supply" in sc and "hex_km" in sc else {}),
                     "road_ticks":costs["road"],"mounted_ticks":costs["mounted"],"stack_limit_divisions":STACK_LIMIT,
                     "path":"Optional adjacent hex list ending at target; omitted = pathfinding. Hold and Defend have no target. Defend builds up to +20% over four hours. Hold recovers fatigue faster. Omitted units retain their existing orders."}}

def corps_plan(g, side, hq_id, destination, mission):
    """Draft ordinary direct orders without committing or changing the plan."""
    hq = g["units"].get(hq_id) if isinstance(hq_id, str) else None
    if not hq or hq["side"] != side or hq["kind"] != "corps" or not alive(hq):
        raise RuleError("Select an active friendly corps HQ.")
    target = point(destination)
    if not any(pos(o) == target for o in g["scenario"]["objectives"]):
        raise RuleError("Select a scenario objective.")
    if mission not in ("march", "attack", "probe", "stage", "envelop"):
        raise RuleError("Unknown corps mission.")
    reserved = 0
    candidates = []
    notes = []
    for unit in g["units"].values():
        if unit["side"] != side or not regular(unit) or not alive(unit):
            continue
        here = pos(unit) == target
        if here or unit["order"]["target"] == list(target):
            reserved += 1
        if unit.get("parent") != hq_id:
            continue
        if engagement_of(g, unit["id"]):
            notes.append(unit["name"] + " · in contact")
        elif unit.get("condition"):
            notes.append(unit["name"] + " · rallying")
        elif unit["order"]["type"] != "hold":
            notes.append(unit["name"] + " · existing " + unit["order"]["type"])
        elif unit["fatigue"] >= 75 or unit["cohesion"] < 35:
            notes.append(unit["name"] + " · resting")
        elif here:
            notes.append(unit["name"] + " · already on objective")
        else:
            if mission in ("stage", "envelop"):
                candidates.append(unit["id"])
                continue
            order = {"unit_id":unit["id"], "type":mission, "target":list(target)}
            try:
                route = preview_route(g, side, order)
            except RuleError:
                notes.append(unit["name"] + " · no route")
                continue
            candidates.append({"name":unit["name"], "order":order, **route})
    if mission in ("stage", "envelop"):
        try:
            if mission == "envelop" and reserved:
                raise RuleError("A formation already occupies or is heading for this objective.")
            plan = planning.approach_plan(g, side, candidates, target, stage=mission == "stage")
        except RuleError as exc:
            return {"turn":g["turn"], "proposals":[], "notes":[*notes, str(exc)]}
        selected = {row["order"]["unit_id"] for row in plan["proposals"]}
        notes.extend(g["units"][uid]["name"] + " · reserve" for uid in candidates if uid not in selected)
        plan["notes"] = notes
        return plan
    candidates.sort(key=lambda row: (row["minutes"], row["order"]["unit_id"]))
    slots = max(0, STACK_LIMIT - reserved)
    if mission == "probe":
        slots = min(slots, 1)
    for row in candidates[slots:]:
        notes.append(row["name"] + " · reserve")
    chosen = candidates[:slots]
    if mission == "attack" and len(chosen) > 1:
        latest = chosen[-1]["minutes"]
        if latest <= g["scenario"]["turn_hours"] * 60:
            for row in chosen:
                row["order"]["attack_tick"] = latest // g["scenario"]["tick_minutes"]
        else:
            notes.append("No common time this turn. Attack on arrival.")
    return {"proposals": chosen, "notes": notes, "turn": g["turn"]}


def staff_moves(g, obs):
    """Keep HQs near their own subordinates and clear of reported enemies."""
    tiles, roads = maps(g)
    threats = [pos(c) for c in obs["contacts"] if c["current"] and regular(c)]
    friendly = [u for u in obs["units"] if alive(u)]
    for hq in friendly:
        if regular(hq):
            continue
        children = [unit for unit in friendly if unit.get("parent") == hq["id"]]
        if not children:
            continue
        start = pos(hq)
        radius = children[0]["command_links"][0]["range"]
        def rank(hex_):
            distances = [distance(hex_, pos(unit)) for unit in children]
            exposed = any(distance(hex_, threat) <= 1 for threat in threats)
            return (exposed, sum(d > radius for d in distances),
                    sum(max(0, d - 2) for d in distances), distance(start, hex_), hex_)

        options = [point for point in neighbors(start)
                   if edge_cost(tiles, roads, start, point) and point not in threats]
        best = min([start, *options], key=rank)
        if best != start:
            yield {"unit_id": hq["id"], "type": "march", "target": list(best)}
        elif hq["order"]["path"]:
            yield {"unit_id": hq["id"], "type": "hold"}


def refresh_plans(g, doctrines=None):
    plans = g.setdefault("plans", {})
    for side in SIDES:
        previous = plans.get(side, {})
        style = (doctrines or {}).get(side) or previous.get("doctrine") or operations.doctrine(g["seed"], side)
        view = battlefield(g, side)
        view.update(side=side, scenario={"max_turns": g["scenario"]["max_turns"]})
        if "supply" in g["scenario"]:
            view["scenario"]["supply"] = g["scenario"]["supply"]
        if "relief" in g["scenario"]:
            view["scenario"]["relief"] = supply.next_mission(g["scenario"]["relief"], g["turn"])
            operations.weigh_depots(view)
        plans[side] = operations.advance_plan(view, previous, style)
        river_ops.plan_passage(g,view,plans[side],previous)


def local_packet(g, side, *, adapt=True):
    """Complete opponent packet, including a separately validated army instruction."""
    orders = local_orders(g,side,adapt=adapt)
    packet = dict(turn=g["turn"],side=side,orders=orders)
    advice = quartermaster.advise(g,side,orders) if adapt else None
    if advice:
        packet["depot"] = advice["order"]
    return packet


def local_orders(g,side,*,adapt=True):
    """Plan from friendly observations and public terrain using normal orders."""
    obs = observation(g, side)
    plan = g.get("plans", {}).get(side)
    if not plan:
        plan = operations.advance_plan(obs, {}, operations.doctrine(g["seed"], side))
    if "relief" in obs["scenario"]:
        obs["scenario"]["relief"] = supply.next_mission(obs["scenario"]["relief"], g["turn"])
        operations.weigh_depots(obs)
    result = list(staff_moves(g, obs))
    recovering = {u["id"] for u in obs["units"] if u.get("condition")}
    obs["units"] = [u for u in obs["units"] if u["id"] not in recovering]
    assigned = rally.local_reserves(g, obs)
    obs["units"] = [u for u in obs["units"] if u["id"] not in assigned]
    assigned.update(pursuit.assignments(g, obs, plan))
    result.extend(order for order in assigned.values() if order)
    objectives = obs["objectives"]
    if not objectives:
        return result
    claimed = Counter()
    current = {pos(c) for c in obs["contacts"] if c["current"] and regular(c)}
    stale = {pos(c) for c in obs["contacts"] if not c["current"] and regular(c)
             and c["confidence"] != "archived"}
    tiles, roads = maps(g)
    units = [u for u in obs["units"] if alive(u) and regular(u)]
    units = [u for u in units if u["id"] not in assigned]
    held = {pos(o) for o in objectives if operations.believed_owner(o) == side}
    open_goals = [o for o in objectives if pos(o) not in held]
    focus = tuple(plan["focus"] or ())
    style = plan["doctrine"]
    final_turn = g["turn"] == obs["scenario"]["max_turns"]
    if plan["phase"] == "resupply" and focus not in {pos(o) for o in objectives}:
        if any(pos(u) == focus for u in units):
            held.add(focus)
        else:
            open_goals.append(dict(q=focus[0], r=focus[1], points=36, observed_owner=None))
    goals = open_goals or objectives
    protect = {tuple(p) for p in plan.get("protect", [])} & held
    if protect:
        goals = [o for o in objectives if pos(o) in protect]
    elif open_goals and focus in held and plan["phase"] == "relieve":
        goals = open_goals + [o for o in objectives if pos(o) == focus]
    # A flag needs a garrison only when the threat justifies it. A nearby
    # unoccupied objective can be reclaimed even during a defensive operation.
    occupied = Counter(pos(u) for u in units)
    obstacles = current | {p for p, count in occupied.items() if count >= STACK_LIMIT}
    detachments = operations.unopposed_orders(g, obs, units, open_goals, held, obstacles)
    result.extend(detachments.values())
    for move in detachments.values():
        claimed[tuple(move["target"])] += 1
    territorial = sum(o["points"] for o in objectives if pos(o) in held)
    behind = 2 * territorial < sum(o["points"] for o in objectives)
    mission = obs["scenario"].get("relief")
    relief_target = tuple(mission["target"]) if mission and g["turn"] <= mission["turns"][-1] else None
    if relief_target and mission["side"] == side:
        gap = operations.corridor_gap(g, obs, mission)
        if gap and gap not in held:
            focus = gap
            protect = set()
            goals = open_goals[:]
            if not any(pos(o) == gap for o in goals):
                gap_goal = dict(q=gap[0], r=gap[1], points=2 * mission["points"] + 16,
                                observed_owner=None)
                goals.append(gap_goal)
                open_goals.append(gap_goal)
    schedule = dispatches.defence_schedule(obs,plan) if adapt else []
    mobile = []
    # Leave the less mobile division in place when a road objective is stacked.
    for u in sorted(units, key=lambda unit: (unit["cohesion"] - unit["fatigue"], unit["id"])):
        uid = u["id"]
        here = pos(u)
        if uid in detachments:
            continue
        if u["engaged"]:
            keep_line = here in held and (final_turn or here in protect or here == relief_target)
            if not keep_line and u["cohesion"] < (45 if style == "depth" else 35):
                options = [p for p in neighbors(here)
                           if edge_cost(tiles, roads, here, p) and p not in current]
                if options:
                    target = max(options, key=lambda p: distance(p, tuple(u["engagement_hex"])))
                    result.append({"unit_id":uid, "type":"withdraw", "target":list(target), "stance":"cautious"})
            else:
                claimed[here] += 1
            continue
        tired = u["fatigue"] >= 75 or u["cohesion"] < 35
        quiet = not any(distance(p, here) <= 2 for p in current | stale)
        can_release = (here != relief_target and behind and quiet and not tired and not claimed[here]
                       and occupied[here] == 1 and plan["phase"] != "resupply"
                       and (final_turn or plan["phase"] == "counterattack"))
        besieged = here == relief_target and any(distance(here, p) <= 2 for p in current)
        if here in held and not can_release and (not claimed[here] or not open_goals or here in protect or besieged):
            claimed[here] += 1
            if here in protect and u["order"].get("prepared_minutes") and u["cohesion"] >= 35:
                tired = False
            result.append({"unit_id":uid, "type":"hold" if tired else "defend"})
        elif uid == plan["reserve"] and here not in held and not final_turn and not schedule:
            result.append(operations.reserve_order(g, obs, u, plan))
        elif tired and not final_turn:
            result.append({"unit_id":uid, "type":"hold"})
        else:
            mobile.append(u)

    # Try to bypass reported troops and full friendly stacks en route.
    routes = {}
    if not final_turn and plan["phase"] != "resupply" and "supply" in obs["scenario"]:
        for unit in mobile[:]:
            if unit.get("in_supply") is False and unit["supply"] <= 60 and not protect:
                order = operations.rejoin_order(g, obs, unit, obstacles)
                if order.get("target"):
                    obstacles.add(tuple(order["target"]))
                result.append(order)
                mobile.remove(unit)
    if adapt:
        station = (dispatches.protect(g,obs,plan,schedule,mobile,obstacles,claimed) if schedule else
                   dispatches.columns(g,obs,plan,mobile,obstacles,claimed))
        result.extend(o for o in station.values() if o)
        mobile = [u for u in mobile if u["id"] not in station]
        if not protect and plan["phase"]!="resupply" and "breakout" not in obs["scenario"]:
            raid = quartermaster.raid(g,obs,mobile,obstacles,claimed)
            if raid:
                result.append(raid)
                claimed[tuple(raid["target"])] += 1
                mobile = [u for u in mobile if u["id"]!=raid["unit_id"]]
        passage = river_ops.assignments(g,obs,plan,mobile,obstacles,claimed)
        result.extend(o for o in passage.values() if o)
        mobile = [u for u in mobile if u["id"] not in passage]
    minutes = obs["scenario"]["tick_minutes"]
    horizon = obs["scenario"]["turn_hours"] * 60
    for goal in goals:
        target = pos(goal)
        for unit in mobile:
            if pos(unit) == target:
                continue
            try:
                path = pathfind(g, pos(unit), target, avoid=obstacles, unit=unit)
            except RuleError:
                try:
                    path = pathfind(g, pos(unit), target, unit=unit)
                except RuleError:
                    continue
            route = preview_route(g, side, {"unit_id":unit["id"], "type":"march",
                                            "path":path, "target":list(target)})
            route["approach"] = tuple(route["path"][-2]) if len(route["path"]) > 1 else pos(unit)
            routes[unit["id"], target] = route

    def assign(unit, goal, attack_tick=None):
        target = pos(goal)
        uid = unit["id"]
        mobile.remove(unit)
        claimed[target] += 1
        kind = "attack" if target in current else "march"
        if not final_turn and target in stale and goal["observed_owner"] == "unknown" and claimed[target] == 1:
            kind = "probe"
        path = routes[uid, target]["path"]
        if attack_tick is None and unit["order"]["type"] == kind and unit["order"]["path"] == path:
            return
        order = {"unit_id":uid, "type":kind, "target":list(target), "path":path}
        if style == "offensive" and target == focus and kind in ("march", "attack"):
            order["stance"] = "aggressive"
        elif kind == "probe" or (style == "depth" and target != focus and kind == "march"):
            order["stance"] = "cautious"
        if attack_tick is not None:
            order["attack_tick"] = attack_tick
        result.append(order)

    # Concentrate a ready pair against a reported position before distributing
    # the rest. Prefer converging routes, valuable ground and prompt arrivals.
    pairs = []
    for goal in open_goals:
        target = pos(goal)
        if target not in current or protect:
            continue
        ready = [u for u in mobile if (u["id"], target) in routes
                 and u["cohesion"] >= (30 if final_turn else 50)]
        for left, right in combinations(ready, 2):
            first, second = (routes[u["id"], target] for u in (left, right))
            arrival = max(first["minutes"], second["minutes"])
            if arrival > horizon or (final_turn and arrival > .8 * horizon):
                continue
            spread = distance(first["approach"], second["approach"])
            readiness = min(left["cohesion"], right["cohesion"])
            score = goal["points"] + 5 * spread - arrival / 60 + readiness / 4
            if target == focus:
                score += 15
            pairs.append((score, goal, left, right))
    for _, goal, left, right in sorted(pairs, key=lambda item: -item[0]):
        if claimed[pos(goal)] or left not in mobile or right not in mobile:
            continue
        target = pos(goal)
        operations.flank_route(g, left, right, target, obstacles, routes,
                               horizon * .8 if final_turn else horizon)
        tick = max(routes[u["id"], target]["minutes"] for u in (left, right)) // minutes
        assign(left, goal, tick)
        assign(right, goal, tick)

    def priority(unit, goal):
        target = pos(goal)
        hours = routes[unit["id"], target]["minutes"] / 60
        threats = sum(distance(target, pos(contact)) <= 2 for contact in obs["contacts"]
                      if contact["current"] and regular(contact))
        if target in protect:
            return hours - 2 * threats, target
        urgency = 5 * min(2, threats) if target in held else 0
        if target == focus:
            urgency += 10 if style == "offensive" or plan["phase"] == "counterattack" else 6
            if style == "depth" and target in held:
                urgency += 8
        if style == "forward":
            urgency += 3 * min(2, threats)
        if unit["order"]["target"] == list(target):
            urgency += 3
        return hours + 4 * claimed[target] - goal["points"] / 4 - urgency, target

    # Give the closest available formations first choice of the main axis.
    if protect:
        mobile.sort(key=lambda u: min(routes.get((u["id"], p), {}).get("minutes", math.inf)
                                      for p in protect))
    elif plan["phase"] == "exploit":
        mobile.sort(key=lambda u: (pos(u) not in held,
                                  routes.get((u["id"], focus), {}).get("minutes", math.inf)))
    elif style in ("offensive", "interior") or plan["phase"] == "counterattack":
        mobile.sort(key=lambda u: routes.get((u["id"], focus), {}).get("minutes", math.inf))
    for unit in mobile[:]:
        choices = [o for o in goals
                   if claimed[pos(o)] < STACK_LIMIT and (unit["id"], pos(o)) in routes
                   and (not final_turn or routes[unit["id"], pos(o)]["minutes"] <= horizon)]
        if not choices:
            if focus and open_goals and not final_turn:
                result.append(operations.reserve_order(g, obs, unit, plan))
            else:
                result.append({"unit_id":unit["id"], "type":"hold"})
            continue
        goal = min(choices, key=lambda o: priority(unit, o))
        if pos(goal) in current and not final_turn:
            # Wait for a nearby recovering partner rather than feeding a lone
            # assault into an occupied objective just before relief arrives.
            support = any(other is not unit and 35 <= other["cohesion"] < 50
                          and not other["engaged"] and pos(other) not in held
                          and distance(pos(other), pos(goal)) <= 2 for other in units)
            if unit["cohesion"] < 50 or (support and not claimed[pos(goal)]):
                result.append({"unit_id":unit["id"], "type":"hold"})
                continue
        assign(unit, goal)
    return result


def validate_state(g):
    """Invariant checks also used for local save import."""
    try:
        if g["version"]!=VERSION or g["phase"] not in ("planning","resolving","ended"):raise RuleError("Unsupported save.")
        if not isinstance(g["turn"],int) or g["turn"]<1:raise RuleError("Invalid turn.")
        if set(g["committed"])!=set(SIDES) or any(type(v) is not bool for v in g["committed"].values()):raise RuleError("Invalid commit state.")
        response = g["scenario"].get("reserve_ticks",1)
        if type(response) is not int or response < 1:
            raise RuleError("Reserve mobilisation requires a positive number of ticks.")
        guards.validate(g["scenario"])
        travel.validate(g["scenario"])
        logistics.validate(g["scenario"])
        logistics.validate_stores(g)
        tiles,roads=maps(g)
        depots.validate(g,tiles,roads)
        march.validate(g, roads, tiles)
        if not tiles:raise RuleError("Empty map.")
        if "control" not in g:
            update_control(g)
        memory = g.get("observed_control", {})
        if not isinstance(memory, dict) or any(
                side not in SIDES or not isinstance(reports, dict)
                or any(v is not None and v not in SIDES for v in reports.values())
                for side, reports in memory.items()):
            raise RuleError("Invalid remembered control.")
        flags = g["control"]
        if (not isinstance(flags, dict) or any(v not in SIDES for v in flags.values())
                or not set(flags).issubset({objective_key(o) for o in g["scenario"]["objectives"]})):
            raise RuleError("Invalid objective control.")
        if "supply" in g["scenario"]:
            supply.validate(g["scenario"]["supply"], tiles, g["scenario"].get("hex_km"))
            logistics.local_limits(g["scenario"],tiles,roads)
        if "relief" in g["scenario"]:
            supply.validate_relief(g)
        for key in ("army_range", "corps_range", "command_delay_ticks"):
            setting = g["scenario"].get(key, 0)
            if type(setting) is not int or setting < 0:
                raise RuleError("Command distances and delays must be nonnegative integers.")
        delay = g["scenario"].get("control_delay_ticks", 1)
        if type(delay) is not int or delay < 0:
            raise RuleError("Control delay must be a nonnegative tick count.")
        speed = g["scenario"].get("cavalry_road_ticks", 3)
        if type(speed) is not int or speed not in (2, 3):
            raise RuleError("Cavalry road time must be 2 or 3 ticks.")
        endings.validate(g)
        campaign.validate(g)
        if type(g["scenario"].get("couriers",False)) is not bool:
            raise RuleError("Invalid courier setting.")
        breakout.validate(g, tiles)
        bridges.validate(g, tiles)
        seen=set()
        for uid,u in {**g["units"], **g.get("reinforcements", {}), **g.get("escaped", {})}.items():
            if uid!=u["id"] or u["side"] not in SIDES or u["kind"] not in KINDS:raise RuleError("Invalid unit identity.")
            if pos(u) not in tiles or tiles[pos(u)]["terrain"] not in COST:raise RuleError("Unit is off map or impassable terrain.")
            for field in ("strength","cohesion","morale","experience","max_strength"):
                if not isinstance(u[field],(int,float)) or not 0<=u[field]<=10000:raise RuleError("Invalid unit metric.")
            if u["strength"]>u["max_strength"] or any(u[k]>100 for k in ("cohesion","morale","experience")):raise RuleError("Invalid unit bounds.")
            o=u["order"]
            if o["type"] not in DO | {"exit","pursue","reserve"} | bridges.ORDERS or o["stance"] not in STANCES or not isinstance(o["path"],list):raise RuleError("Invalid saved order.")
            rally.validate(g,u)
            couriers.validate(g,u,tiles,roads)
            reserves.validate(g,u)
            saved = u.get("saved_preparation", 0)
            if type(saved) not in (int, float) or not 0 <= saved <= 240:
                raise RuleError("Invalid saved preparation.")
            fatigue = u.setdefault("fatigue", 0)
            if type(u.get("supply", 100)) not in (int, float) or not 0 <= u.get("supply", 100) <= 100:
                raise RuleError("Invalid supply level.")
            if type(u.get("in_supply", True)) is not bool:
                raise RuleError("Invalid supply link.")
            if type(fatigue) not in (int, float) or not 0 <= fatigue <= 100:
                raise RuleError("Invalid fatigue.")
            if o["type"] == "defend":
                minutes = o.get("prepared_minutes")
                if not regular(u) or o["path"] or o["target"] is not None or type(minutes) not in (int, float) or not 0 <= minutes <= 240:
                    raise RuleError("Invalid defensive position.")
            elif "prepared_minutes" in o:
                raise RuleError("Preparation requires Defend.")
            if o["type"] in bridges.ORDERS:
                bridges.check(g, u, o, saved=True)
            pending = o.get("command_wait", 0)
            if type(pending) is not int or pending < 0 or (pending and not o["path"] and o["type"] not in {"exit"} | bridges.ORDERS):
                raise RuleError("Invalid transmission delay.")
            wait = o.get("control_wait", 0)
            if type(wait) is not int or not 0 <= wait <= delay:
                raise RuleError("Invalid control delay.")
            check_attack_time(g, o)
            prev=pos(u)
            for step in o["path"]:
                p=point(step)
                if p not in tiles or tiles[p]["terrain"] not in COST or distance(prev,p)!=1:raise RuleError("Invalid saved route.")
                prev=p
            if "passage" in o and (o["type"] != "exit" or o["path"]
                    or type(o["passage"]) is not int
                    or not 0 < o["passage"] < g["scenario"]["breakout"].get("passage_ticks", 0)):
                raise RuleError("Invalid exit progress.")
            if o["type"] == "exit":
                breakout.check(g, u, point(o["target"]))
                if prev != point(o["target"]):
                    raise RuleError("Exit route must reach the designated road.")
        for e in g["engagements"].values():
            if "probe_ticks" not in e:
                e["probe_ticks"] = {uid: e["ticks"] for ids in e["members"].values()
                                    for uid in ids if g["units"][uid]["order"]["type"] == "probe"}
            if any(type(count) is not int or count < 0 for count in e["probe_ticks"].values()):
                raise RuleError("Invalid probe duration.")
            if "guard" in e:
                u = g["units"][e["guard"]]
                t = point(e["hex"])
                if ("crossing_guard" not in g["scenario"] or u["kind"] != "infantry"
                        or u["id"] not in e["members"][u["side"]] or distance(pos(u),t) != 1
                        or tiles[t]["terrain"] != "ford" or tiles[pos(u)]["terrain"] == "ford"):
                    raise RuleError("Invalid crossing guard.")
            if not all(e["members"].get(s) for s in SIDES):raise RuleError("Empty engagement.")
            if tuple(e["hex"]) not in tiles:raise RuleError("Invalid engagement location.")
            for s in SIDES:
                for uid in e["members"][s]:
                    u=g["units"][uid]
                    if uid in seen or not regular(u) or not alive(u) or u["side"]!=s:raise RuleError("Invalid engagement membership.")
                    seen.add(uid)
        for p,units in occupancy(g).items():
            if len({u["side"] for u in units})>1:raise RuleError("Opposing units share a hex.")
            if sum(regular(u) for u in units)>STACK_LIMIT:raise RuleError("Stacking violation.")
        if "replay" in g:
            for side in SIDES:
                frames = g["replay"][side]
                if not isinstance(frames, list):
                    raise RuleError("Invalid replay.")
                for tick, frame in enumerate(frames):
                    if frame["tick"] != tick or any(u["side"] != side for u in frame["units"]):
                        raise RuleError("Invalid replay frame.")
        for side, plan in g.get("plans", {}).items():
            if side not in SIDES or plan["doctrine"] not in operations.DOCTRINES:
                raise RuleError("Invalid operational plan.")
            if "passage" in plan:
                if type(plan.get("turn")) is not int or not 1 <= plan["turn"] <= g["turn"]:
                    raise RuleError("Invalid river operation date.")
                river_ops.validate(plan["passage"],tiles)
            if plan["focus"] is not None:
                if point(plan["focus"]) not in tiles or type(plan["since"]) is not int:
                    raise RuleError("Invalid operational focus.")
            if not isinstance(plan["held"], list) or any(point(p) not in tiles for p in plan["held"]):
                raise RuleError("Invalid operational history.")
            if not isinstance(plan.get("protect", []), list) or any(p not in plan["held"] for p in plan.get("protect", [])):
                raise RuleError("Invalid defensive priority.")
            if plan["phase"] not in ("advance", "counterattack", "exploit", "relieve", "secure", "resupply"):
                raise RuleError("Invalid operational phase.")
            if plan["reserve"] is not None and g["units"][plan["reserve"]]["side"] != side:
                raise RuleError("Invalid reserve.")
        if set(g["contacts"])!=set(SIDES) or not isinstance(g["events"],list):raise RuleError("Invalid intelligence data.")
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise RuleError("Malformed game state.") from exc
    return True
