"""Deliver sightings from the observing formation, without exporting its mail."""
from . import campaign, engine as rules


def radius(u,tiles,dark):
    n = 1 if not rules.regular(u) or tiles[rules.pos(u)]["terrain"]=="forest" else 2
    if u["kind"]=="cavalry":
        n += 1
    return 1 if u.get("condition") else max(1,n-int(dark))


def clock(sc,turn,tick):
    return (turn-1)*(sc["turn_hours"]*60//sc["tick_minutes"])+tick


def stamp(sc,c):
    return clock(sc,c["last_seen_turn"],c["last_seen_tick"])


def picture(game,side,visible):
    """Fastest eligible observer. Horse between observer and target screens it."""
    tiles,_ = rules.maps(game)
    observers,screens = [],set()
    dark = campaign.night(game)
    for unit in game["units"].values():
        if not rules.alive(unit):
            continue
        here = rules.pos(unit)
        if unit["side"]==side:
            delay = rules.transmission_ticks(game,rules.command_links(game,unit))
            scout = unit["kind"]=="cavalry" or unit["order"]["type"]=="probe"
            observers.append((here,radius(unit,tiles,dark),delay,scout))
        elif (unit["kind"]=="cavalry" and here in visible and not unit.get("condition")
              and not rules.engagement_of(game,unit["id"])):
            screens.add(here)
    reports = {}
    for p in visible:
        for here,reach,delay,scout in observers:
            distance = rules.distance(here,p)
            if distance>reach:
                continue
            # A flanking view from another bearing can see past the screen.
            if distance>1 and any(s!=p and s!=here and rules.distance(here,s)+rules.distance(s,p)==distance
                                  for s in screens):
                continue
            close = scout and distance<=1
            choice = (delay,not close)
            if p not in reports or choice<reports[p]:
                reports[p] = choice
    for battle in game["engagements"].values():
        if battle["members"][side]:
            for uid in battle["members"][rules.enemy(side)]:
                p = rules.pos(game["units"][uid])
                reports[p] = (0,reports.get(p,(0,True))[1])
    return reports


def snapshot(game,unit,close):
    fraction = unit["strength"]/max(1,unit["max_strength"])
    c = dict(strength_range=rules.strength_range(unit["strength"],10 if close else 25),
             observation="close reconnaissance" if close else "sighting",
             kind=unit["kind"],q=unit["q"],r=unit["r"],current=True,
             strength_estimate="high" if fraction>=.7 else "reduced" if fraction>=.3 else "low",
             last_seen_turn=game["turn"],last_seen_tick=game["tick"])
    if unit.get("condition") in ("routed","shattered"):
        c["retreating"] = True
    return c


def arrivals(game,side,visible):
    sc = game["scenario"]
    if not sc.get("scout_reports"):
        scouts = [rules.pos(u) for u in game["units"].values() if u["side"]==side and rules.alive(u)
                  and (u["kind"]=="cavalry" or u["order"]["type"]=="probe")]
        return {uid:snapshot(game,u,any(rules.distance(p,rules.pos(u))<=1 for p in scouts))
                for uid,u in game["units"].items() if u["side"]!=side and rules.alive(u)
                and rules.pos(u) in visible},visible

    now = clock(sc,game["turn"],game["tick"])
    reports = picture(game,side,visible)
    checked = {p for p,(wait,_) in reports.items() if not wait or not now}
    mail = game.setdefault("scout_mail",{s:[] for s in rules.SIDES})
    queue = mail[side]
    # The last frame and the next planning boundary are the same instant.
    if not game["tick"]:
        queue = [item for item in queue if stamp(sc,item["report"])!=now]
    for uid,u in game["units"].items():
        p = rules.pos(u)
        if u["side"]==side or not rules.alive(u) or p not in reports:
            continue
        delay,coarse = reports[p]
        queue.append(dict(uid=uid,due=now+delay if now else now,report=snapshot(game,u,not coarse)))
    mail[side] = []
    ready = {}
    for item in queue:
        uid,c = item["uid"],item["report"]
        observed = stamp(sc,c)
        prior = game["contacts"][side].get(uid)
        if prior and observed<stamp(sc,prior):
            continue
        if observed<now and rules.pos(c) in checked:
            continue
        if item["due"]>now:
            mail[side].append(item)
        elif uid not in ready or observed>=stamp(sc,ready[uid]):
            c.update(received_turn=game["turn"],received_tick=game["tick"],
                     report_minutes=(now-observed)*sc["tick_minutes"])
            ready[uid] = c
    return ready,checked


def validate(game,tiles):
    sc = game["scenario"]
    error = rules.RuleError("Invalid scout reports in transit.")
    if type(sc.get("scout_reports",False)) is not bool:
        raise error
    if "scout_mail" not in game:
        return
    if not sc.get("scout_reports") or set(game["scout_mail"])!=set(rules.SIDES):
        raise error
    now = clock(sc,game["turn"],game["tick"])
    for side,queue in game["scout_mail"].items():
        if not isinstance(queue,list):
            raise error
        for item in queue:
            c = item["report"]
            u = game["units"].get(item["uid"]) or game.get("escaped",{}).get(item["uid"])
            width = 10 if c["observation"]=="close reconnaissance" else 25
            band = c["strength_range"]
            if (not u or u["side"]==side or set(item)!={"uid","due","report"}
                    or set(c)-{"q","r","strength_range","kind","strength_estimate","current","observation",
                               "last_seen_turn","last_seen_tick","retreating"}
                    or c["kind"]!=u["kind"] or rules.point(rules.pos(c)) not in tiles
                    or type(c.get("retreating",False)) is not bool
                    or type(c["last_seen_turn"]) is not int or not 1<=c["last_seen_turn"]<=game["turn"]
                    or type(c["last_seen_tick"]) is not int
                    or not 0<=c["last_seen_tick"]<=sc["turn_hours"]*60//sc["tick_minutes"]
                    or type(item["due"]) is not int or not 0<=stamp(sc,c)<=now<item["due"]
                    or not isinstance(band,list) or len(band)!=2 or any(type(n) is not int for n in band)
                    or band[0]<0 or band[0]%width or band[1]-band[0]!=width
                    or c["observation"] not in ("close reconnaissance","sighting")
                    or c["strength_estimate"] not in ("low","reduced","high") or c["current"] is not True):
                raise error
