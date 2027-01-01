"""Trace supply from public depots. Only the receiving formation knows delivery status."""
import heapq
from math import isfinite

from . import bridges, depots, logistics, traffic, engine as rules


def validate(config, tiles, hex_km=None):
    if not isinstance(config,dict) or ("range_ticks" in config) == ("range_km" in config):
        raise rules.RuleError("Choose exactly one supply range in road kilometres or legacy ticks.")
    if "range_km" in config:
        if any(type(n) not in (int,float) or not isfinite(n) or n <= 0
               for n in (hex_km,config["range_km"])):
            raise rules.RuleError("Supply range and map scale must be positive distances.")
    elif type(config["range_ticks"]) is not int or config["range_ticks"] <= 0:
        raise rules.RuleError("Supply needs a positive range in movement ticks.")
    for side in rules.SIDES:
        sources = config.get(side)
        if not isinstance(sources, list) or not sources:
            raise rules.RuleError("Each army needs a supply source.")
        for source in sources:
            if tiles.get(rules.point(source), {}).get("terrain") not in rules.COST:
                raise rules.RuleError("Supply source must be on passable ground.")


def range_limit(game):
    sc = game["scenario"]
    config = sc["supply"]
    # Legacy range units represent the cost of one third of a road hex.
    steps = config["range_km"]/sc["hex_km"] if "range_km" in config else config["range_ticks"]/3
    return steps * rules.road_ticks(game, None)


def road_range_km(game):
    sc = game["scenario"]
    config = sc["supply"]
    if "range_km" in config:
        return config["range_km"]
    return config["range_ticks"] * sc["hex_km"] / 3


class Network:
    """Per-resolution cache. The true and observed traces use the same routing rule."""

    def __init__(self, game):
        self.game = game
        self.scenario = game["scenario"]
        self.limit = range_limit(game)
        self.config = game["scenario"]["supply"]
        tiles, roads = rules.maps(game)
        self.local = logistics.local_limits(self.scenario,tiles,roads)
        self.tiles, self.roads = tiles, roads
        self.crossings = {p for p,t in tiles.items() if t["terrain"] == "ford"}
        self.edges = {p: [(q, cost) for q in rules.neighbors(p)
                          if (cost := rules.edge_cost(tiles, roads, p, q))]
                      for p, tile in tiles.items() if tile["terrain"] in rules.COST}
        # Compact integer labels preserve the axial tie-break in Dijkstra.
        self.points = sorted(self.edges)
        self.index = {p:i for i,p in enumerate(self.points)}
        self.adjacent = [[(self.index[q], cost) for q,cost in self.edges[p]]
                         for p in self.points]
        self.cache = {}
        self.dispatch = {}

    @staticmethod
    def obstacles(friendly, enemy, closed):
        # Friendly formations screen their own hex from adjacent interdiction.
        return frozenset(enemy | ({p for q in enemy for p in rules.neighbors(q)} - friendly)
                         | set(closed))

    def trace(self, side, friendly, enemy, closed=(), avoid=None):
        return self._tree(side, self.obstacles(friendly, enemy, closed), avoid)

    def _tree(self, side, blocked, avoid=None, *, field=None):
        key = side, blocked, avoid, field
        if key in self.cache:
            return self.cache[key]
        labels = self.index
        sources = [field] if field is not None else map(tuple,self.config[side])
        starts = [labels[p] for p in sources
                  if p not in blocked and avoid != ("depot",p)]
        if not starts:
            return {}
        limit = self.limit
        if field is not None:
            limit = self.scenario["field_depot"]["range_km"]/self.scenario["hex_km"] * self.tiles.costs["road"]
        points = self.points
        costs = [float("inf")] * len(points)
        for p in blocked:
            if p in labels:
                costs[labels[p]] = -1
        adjacent = self.adjacent
        if avoid and avoid[0] == "crossing":
            if avoid[1] in labels:
                costs[labels[avoid[1]]] = -1
        elif avoid and avoid[0] in ("road","track"):
            a,b = labels[avoid[1]],labels[avoid[2]]
            adjacent = adjacent.copy()
            adjacent[a] = [(q,c) for q,c in adjacent[a] if q != b]
            adjacent[b] = [(q,c) for q,c in adjacent[b] if q != a]
        queue = []
        previous = {}
        for p in starts:
            if costs[p] >= 0:
                costs[p] = 0
                previous[points[p]] = None
                heapq.heappush(queue,(0,p))
        while queue:
            distance, p = heapq.heappop(queue)
            if distance != costs[p]:
                continue
            for q, cost in adjacent[p]:
                total = distance + cost
                if total <= limit + 1e-8 and total < costs[q]:
                    costs[q] = total
                    previous[points[q]] = points[p]
                    heapq.heappush(queue,(total,q))
        self.cache[key] = previous
        return previous

    def plan(self, side, own, blocked, activities=None, *, spend=False, site=...):
        if spend and site is not ...:
            raise rules.RuleError("A projected depot cannot spend loads.")
        sc = self.scenario
        cfg = sc["logistics"]
        hours = sc["tick_minutes"]/60
        demand = tuple((u["id"], rules.pos(u), u["kind"], u["strength"],
                        min(cfg["refill"], (100-u.get("supply",100))/hours),
                        logistics.expected_activity(u) if activities is None
                        else activities.get(u["id"],"rest")) for u in own)
        occupied = traffic.resources(self.game,side,self.roads,self.crossings,current=spend)
        local = self.local
        if occupied:
            local = local.copy()
            for resource,share in occupied.items():
                normal = local.get(resource,cfg["capacity"][resource[0]])
                local[resource] = normal*(1-share)
        key = side, blocked, demand, frozenset(occupied.items())
        if key not in self.dispatch:
            spare = {}
            rates,trees = logistics.allocate(
                sc, own, self._tree(side,blocked), self.roads, self.crossings, activities,
                alternative=lambda avoid: self._tree(side,blocked,avoid),local=local,spare=spare)
            self.dispatch[key] = rates,trees,spare
        rates,trees,spare = self.dispatch[key]
        if sc.get("stores") or "field_depot" in sc:
            rates = {uid:flow.copy() for uid,flow in rates.items()}
        if sc.get("stores"):
            logistics.draw_stores(self.game,side,own,rates,spend=spend)
        if "field_depot" in sc:
            depots.issue(self,side,own,blocked,rates,spare,local,spend=spend,site=site)
        return rates,trees

    def annotate(self, side, units, contacts, closed=()):
        """Never return the actual path. Reconstruct it using current sightings only."""
        own = [u for u in units if rules.regular(u) and rules.alive(u)]
        enemy = {rules.pos(c) for c in contacts if c["current"] and rules.regular(c) and not c.get("retreating")}
        friendly = {rules.pos(u) for u in own if rules.rally.projects(u)}
        blocked = self.obstacles(friendly,enemy,closed)
        previous = self._tree(side,blocked)
        trees = {}
        if "logistics" in self.scenario:
            estimate, trees = self.plan(side, own, blocked)
            for unit in own:
                flow = estimate[unit["id"]].copy()
                if "local" in flow:
                    unit["local_stores"] = self.game["stores"][rules.objective_key(unit)]
                if not flow.get("field") and (not unit.get("in_supply") or rules.pos(unit) not in previous):
                    continue
                unit["freight_estimate"] = flow
                if flow["limit"]:
                    flow["limit"] = [flow["limit"][0], *map(list,flow["limit"][1:])]
        for unit in own:
            p = rules.pos(unit)
            if not unit.get("in_supply") or p not in previous:
                continue
            tree = trees.get(unit["id"], previous)
            path = []
            while tree[p] is not None:
                p = tree[p]
                path.append(list(p))
            unit["supply_route"] = path
        return blocked

    def deliver(self, game, *, initial=False, activities=None):
        positions = {side: set() for side in rules.SIDES}
        formations = [u for u in game["units"].values() if rules.regular(u) and rules.alive(u)]
        for u in formations:
            if rules.rally.projects(u):
                positions[u["side"]].add(rules.pos(u))
        closed = bridges.repairs(game, None)
        blocked = {s:self.obstacles(positions[s],positions[rules.enemy(s)],closed) for s in rules.SIDES}
        links = {s:self._tree(s,blocked[s]) for s in rules.SIDES}
        rates = {}
        if not initial and "logistics" in self.scenario:
            for s in rules.SIDES:
                own = [u for u in formations if u["side"] == s]
                if "field_depot" in self.scenario:
                    depots.advance(game,s,blocked[s],positions[rules.enemy(s)],self.tiles,self.roads)
                receipts, _ = self.plan(s, own, blocked[s], activities or {}, spend=True)
                rates.update(receipts)
        hours = game["scenario"]["tick_minutes"] / 60
        for u in formations:
            side, p = u["side"], rules.pos(u)
            linked = p in links[side]
            old = u.get("in_supply", linked)
            u["in_supply"] = linked
            if linked:
                u.pop("cut_off_defeat", None)
            u.setdefault("supply", 100)
            if initial:
                continue
            if old != linked:
                change = "restored" if linked else "cut"
                rules.event(game, [side], f'{u["name"]} · supply line {change}.', "supply", p)
            if rates:
                logistics.apply(game, u, rates[u["id"]])
            else:
                u["supply"] = round(max(0, min(100, u["supply"] + hours * (8 if linked else -4))), 2)


def validate_relief(game):
    sc = game["scenario"]
    mission = sc["relief"]
    if (not isinstance(mission, dict) or "supply" not in sc
            or mission.get("kind", "relief") not in ("relief", "train")
            or mission.get("side") not in rules.SIDES
            or rules.point(mission.get("target")) not in {rules.pos(o) for o in sc["objectives"]}
            or type(mission.get("points")) is not int or mission["points"] <= 0):
        raise rules.RuleError("Relief needs a supply network, a side, an objective and positive points.")
    turns = mission.get("turns")
    if (not isinstance(turns, list) or not turns
            or any(type(t) is not int or not 1 <= t <= sc["max_turns"] for t in turns)
            or turns != sorted(set(turns))):
        raise rules.RuleError("Invalid relief schedule.")
    if "posts" in mission:
        posts = mission["posts"]
        if (not isinstance(posts, list) or len(posts) != len(turns) or posts[0] != mission["target"]
                or any(rules.point(p) not in {rules.pos(o) for o in sc["objectives"]} for p in posts)):
            raise rules.RuleError("Each deadline needs an objective starting with the first target.")
    history = game.setdefault("deliveries", [])
    resolved = game["phase"] == "ended" and game.get("outcome", {}).get("reason") != "concession"
    through = game["turn"] if resolved else game["turn"] - 1
    if (not isinstance(history, list) or any(type(status) is not bool for status in history)
            or len(history) != sum(t <= through for t in turns)):
        raise rules.RuleError("Invalid relief history.")


def next_mission(schedule, turn):
    if not schedule or "posts" not in schedule:
        return schedule
    index = next((i for i, t in enumerate(schedule["turns"]) if t >= turn), -1)
    return dict(schedule, target=schedule["posts"][index])


def check_relief(game):
    """Called once at the final interval, after normal supply delivery."""
    mission = next_mission(game["scenario"].get("relief"), game["turn"])
    if not mission or game["turn"] not in mission["turns"]:
        return
    target, side = tuple(mission["target"]), mission["side"]
    arrived = any(rules.alive(u) and rules.rally.projects(u) and u["side"] == side
                  and rules.pos(u) == target and u.get("in_supply") for u in game["units"].values())
    game["deliveries"].append(arrived)
    report = "Relief delivered" if arrived else "Relief missed"
    if mission.get("kind") == "train":
        report = "Wagon train sent" if arrived else "Wagon train lost"
    rules.event(game, [side], f'{report} at {target[0]},{target[1]}.', "supply", target)


def relief_points(game, side):
    mission = game["scenario"]["relief"]
    success = side == mission["side"]
    return mission["points"] * game["deliveries"].count(success)
