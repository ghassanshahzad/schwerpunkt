"""Trace supply from public depots. Only the receiving formation knows delivery status."""
import heapq

from . import bridges, engine as rules


def validate(config, tiles):
    if not isinstance(config, dict) or type(config.get("range_ticks")) is not int or config["range_ticks"] <= 0:
        raise rules.RuleError("Supply needs a positive range in movement ticks.")
    for side in rules.SIDES:
        sources = config.get(side)
        if not isinstance(sources, list) or not sources:
            raise rules.RuleError("Each army needs a supply source.")
        for source in sources:
            if tiles.get(rules.point(source), {}).get("terrain") not in rules.COST:
                raise rules.RuleError("Supply source must be on passable ground.")


def range_limit(game):
    # Legacy range units represent the cost of one third of a road hex.
    return game["scenario"]["supply"]["range_ticks"] * rules.road_ticks(game, None) / 3


class Network:
    """Per-resolution cache. The true and observed traces use the same routing rule."""

    def __init__(self, game):
        self.limit = range_limit(game)
        self.config = game["scenario"]["supply"]
        tiles, roads = rules.maps(game)
        self.edges = {p: [(q, cost) for q in rules.neighbors(p)
                          if (cost := rules.edge_cost(tiles, roads, p, q))]
                      for p, tile in tiles.items() if tile["terrain"] in rules.COST}
        self.cache = {}

    def trace(self, side, friendly, enemy, closed=()):
        # Friendly formations screen their own hex from adjacent interdiction.
        blocked = enemy | ({p for q in enemy for p in rules.neighbors(q)} - friendly)
        blocked.update(closed)
        key = side, frozenset(blocked)
        if key in self.cache:
            return self.cache[key]
        costs = {tuple(p): 0 for p in self.config[side] if tuple(p) not in blocked}
        previous = dict.fromkeys(costs)
        queue = [(0, p) for p in costs]
        heapq.heapify(queue)
        while queue:
            distance, p = heapq.heappop(queue)
            if distance != costs[p]:
                continue
            for q, cost in self.edges[p]:
                total = distance + cost
                if q in blocked or total > self.limit or total >= costs.get(q, float("inf")):
                    continue
                costs[q], previous[q] = total, p
                heapq.heappush(queue, (total, q))
        self.cache[key] = previous
        return previous

    def annotate(self, side, units, contacts, closed=()):
        """Never return the actual path. Reconstruct it using current sightings only."""
        own = [u for u in units if rules.regular(u) and rules.alive(u)]
        enemy = {rules.pos(c) for c in contacts if c["current"] and rules.regular(c) and not c.get("retreating")}
        previous = self.trace(side, {rules.pos(u) for u in own if rules.rally.projects(u)}, enemy, closed)
        for unit in own:
            p = rules.pos(unit)
            if not unit.get("in_supply") or p not in previous:
                continue
            path = []
            while previous[p] is not None:
                p = previous[p]
                path.append(list(p))
            unit["supply_route"] = path

    def deliver(self, game, *, initial=False):
        positions = {side: set() for side in rules.SIDES}
        formations = [u for u in game["units"].values() if rules.regular(u) and rules.alive(u)]
        for u in formations:
            if rules.rally.projects(u):
                positions[u["side"]].add(rules.pos(u))
        closed = bridges.repairs(game, None)
        links = {s: self.trace(s, positions[s], positions[rules.enemy(s)], closed) for s in rules.SIDES}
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
