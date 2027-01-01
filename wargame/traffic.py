"""Temporary road occupation by friendly formations and supply wagons."""
from . import engine as rules


def lane(sc, side, start, end, tiles, roads):
    # Multiple roads onto the same crossing share its entrance.
    if "road_use" in sc and tiles[end]["terrain"]=="ford":
        return side,None,end
    if frozenset((start,end)) in roads:
        return side,start,end
    return None


def validate(game, tiles, roads):
    sc = game["scenario"]
    gap = sc.get("column_ticks",0)
    if type(gap) is not int or gap<0:
        raise rules.RuleError("Invalid column interval.")
    shared = "road_use" in sc
    if shared:
        cfg = sc["road_use"]
        if ("logistics" not in sc or not isinstance(cfg,dict)
                or set(cfg)!={"division","wagons"}
                or any(type(f) not in (float,int) or not 0<f<1 for f in cfg.values())):
            raise rules.RuleError("Shared roads require freight and fractional traffic loads.")
    records = game.get("traffic",[])
    if not isinstance(records,list) or (gap<2 and records):
        raise rules.RuleError("Invalid road traffic.")
    maximum = gap if shared else gap-1
    seen = set()
    for row in records:
        if not isinstance(row,list) or len(row)!=(5 if shared else 4):
            raise rules.RuleError("Invalid traffic record.")
        side,a,b,left = row[:4]
        a,b = rules.point(a),rules.point(b)
        if (side not in rules.SIDES or not rules.edge_cost(tiles,roads,a,b)
                or type(left) is not int or not 0<left<=maximum
                or (shared and (row[4] not in ("division","wagons")
                    or (row[4]=="wagons" and "field_depot" not in sc)))):
            raise rules.RuleError("Invalid road interval.")
        key = lane(sc,side,a,b,tiles,roads)
        if key is None or key in seen:
            raise rules.RuleError("Overlapping traffic or missing road.")
        seen.add(key)


def busy(game, tiles, roads):
    return {lane(game["scenario"],side,tuple(a),tuple(b),tiles,roads)
            for side,a,b,*_ in game.get("traffic",())}


def start_interval(game, tiles, roads):
    """Keep the old four-field countdown convention for prior editions."""
    shared = "road_use" in game["scenario"]
    if not shared:
        occupied = busy(game,tiles,roads)
    game["traffic"] = [[side,a,b,left-1,*kind] for side,a,b,left,*kind in game.get("traffic",())
                       if left>1]
    return busy(game,tiles,roads) if shared else occupied


def book(game, side, origin, dest, kind):
    sc = game["scenario"]
    gap = sc["column_ticks"]
    tail = [gap,kind] if "road_use" in sc else [gap-1]
    game.setdefault("traffic",[]).append([side,list(origin),list(dest),*tail])


def wagon_waits(game, side, here, dest, tiles, roads):
    if "road_use" not in game["scenario"] or game["scenario"].get("column_ticks",0)<2:
        return False
    key = lane(game["scenario"],side,here,dest,tiles,roads)
    if key:
        if key in busy(game,tiles,roads):
            return True
        book(game,side,here,dest,"wagons")
    return False


def resources(game, side, roads, crossings, *, current):
    """Use the greatest load once per physical resource, including reciprocal moves."""
    sc = game["scenario"]
    if "road_use" not in sc:
        return {}
    reserved = {}
    for army,a,b,left,kind in game.get("traffic",()):
        if side!=army or (not current and left==1):
            continue
        a,b = tuple(a),tuple(b)
        segment = "road" if frozenset((a,b)) in roads else "track"
        keys = [(segment,*sorted((a,b)))]
        if b in crossings:
            keys.append(("crossing",b))
        for key in keys:
            reserved[key] = max(reserved.get(key,0),sc["road_use"][kind])
    return reserved


def report(game, side):
    if "road_use" not in game["scenario"] or game["scenario"].get("column_ticks",0)<2:
        return {}
    return {"road_traffic":[dict(start=list(a),end=list(b),ticks=left-1,kind=kind)
            for army,a,b,left,kind in game.get("traffic",()) if army==side and left>1]}
