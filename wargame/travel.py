"""Map scale and daylight work, independent of period and scenario names."""
import math

# Rates are rounded to eight decimals. Snap accumulated work at tick boundaries.
EPSILON = 1e-7
TERRAIN = {"plain":5, "forest":7, "hill":8, "town":5, "ford":6}


def validate(sc):
    from .engine import RuleError
    if "travel" not in sc:
        return
    model = sc["travel"]
    scale = sc["hex_km"]
    if type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0:
        raise RuleError("Hex size must be a positive distance.")
    rates = model["minutes_per_km"]
    if set(rates) != set(TERRAIN) | {"road","mounted","crossing"}:
        raise RuleError("Travel needs road, mounted, crossing and terrain rates.")
    for value in [*rates.values(), model["minimum_minutes_per_km"], model["forced_minutes_per_km"],
                  model["fatigue_minutes_per_km"], model["cohesion_per_km"]]:
        if type(value) not in (float,int) or not math.isfinite(value) or value < 0:
            raise RuleError("Invalid travel rate.")
    minimum = model["minimum_minutes_per_km"]
    if min(rates.values()) < minimum or minimum * scale < sc["tick_minutes"]:
        raise RuleError("At maximum speed each hex must take at least one interval.")


def costs(sc):
    if "travel" not in sc:
        return dict(TERRAIN,road=3,mounted=sc.get("cavalry_road_ticks",3),crossing=4)
    return {k:round(v * sc["hex_km"] / sc["tick_minutes"], 8)
            for k,v in sc["travel"]["minutes_per_km"].items()}


class Tiles(dict):
    def __init__(self, sc):
        super().__init__({(t["q"],t["r"]):t for t in sc["tiles"]})
        self.costs = costs(sc)


def timetable(game, effort, elapsed, credit):
    """Carry unused fractions along one continuous route across changes of light."""
    from .campaign import night
    dark = night(game)
    dated = "start" in game["scenario"]
    remaining = effort - credit
    while remaining > EPSILON:
        pace = .5 if dated and dark != bool(elapsed // 24 % 2) else 1
        ticks = min(math.ceil((remaining - EPSILON) / pace), 24 - elapsed % 24)
        elapsed += ticks
        remaining = round(remaining - ticks * pace, 8)
    return elapsed, max(0, -remaining)
