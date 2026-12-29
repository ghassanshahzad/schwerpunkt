"""Trace supply from public depots. Only the receiving formation knows delivery status."""
import heapq

from . import engine as rules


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


class Network:
    """Per-resolution cache. The true and observed traces use the same routing rule."""

    def __init__(self, game):
        self.config = game["scenario"]["supply"]
        tiles, roads = rules.maps(game)
        self.edges = {p: [(q, cost) for q in rules.neighbors(p)
                          if (cost := rules.edge_cost(tiles, roads, p, q))]
                      for p, tile in tiles.items() if tile["terrain"] in rules.COST}
        self.cache = {}

    def trace(self, side, friendly, enemy):
        # Friendly formations screen their own hex from adjacent interdiction.
        blocked = enemy | ({p for q in enemy for p in rules.neighbors(q)} - friendly)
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
                if q in blocked or total > self.config["range_ticks"] or total >= costs.get(q, float("inf")):
                    continue
                costs[q], previous[q] = total, p
                heapq.heappush(queue, (total, q))
        self.cache[key] = previous
        return previous

    def annotate(self, side, units, contacts):
        """Never return the actual path. Reconstruct it using current sightings only."""
        own = [u for u in units if rules.regular(u) and rules.alive(u)]
        enemy = {rules.pos(c) for c in contacts if c["current"] and rules.regular(c)}
        previous = self.trace(side, {rules.pos(u) for u in own}, enemy)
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
            positions[u["side"]].add(rules.pos(u))
        links = {s: self.trace(s, positions[s], positions[rules.enemy(s)]) for s in rules.SIDES}
        hours = game["scenario"]["tick_minutes"] / 60
        for u in formations:
            side, p = u["side"], rules.pos(u)
            linked = p in links[side]
            old = u.get("in_supply", linked)
            u["in_supply"] = linked
            u.setdefault("supply", 100)
            if initial:
                continue
            if old != linked:
                change = "restored" if linked else "cut"
                rules.event(game, [side], f'{u["name"]} · supply line {change}.', "supply", p)
            u["supply"] = round(max(0, min(100, u["supply"] + hours * (8 if linked else -4))), 2)
