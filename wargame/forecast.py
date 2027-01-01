"""Compare a group at its predicted stopping places using only friendly reports."""
from . import bridges, engine as rules, logistics, supply


def group(game, side, orders):
    if side not in rules.SIDES or not isinstance(orders,list) or not 0 < len(orders) <= len(game["units"]):
        raise rules.RuleError("Preview needs a group of friendly orders.")
    routes = []
    selected = {}
    for order in orders:
        if not isinstance(order,dict) or order.get("type") not in ("reserve","march","attack","probe","withdraw","exit"):
            raise rules.RuleError("Choose movement orders to compare.")
        route = rules.preview_route(game,side,dict(order,compare_pace=True,forced=False))
        uid = order["unit_id"]
        if uid in selected:
            raise rules.RuleError("Duplicate unit in preview.")
        selected[uid] = route
        routes.append(route)
    if "logistics" not in game["scenario"]:
        return routes

    network = supply.Network(game)
    # Only marchable regulars count. No forecast for units already in contact.
    own = [dict(u,engaged=bool(rules.engagement_of(game,u["id"])))
           for u in game["units"].values() if u["side"] == side and rules.alive(u) and rules.regular(u)]
    movers = [u for u in own if u["id"] in selected and not u["engaged"] and selected[u["id"]]["path"]]
    if not movers:
        return routes
    contacts = rules.contact_reports(game,side)
    enemy = {rules.pos(c) for c in contacts if c["current"] and rules.regular(c) and not c.get("retreating")}
    closed = bridges.repairs(game,side)
    for forced in (False,True):
        if forced and not all("forced_estimate" in selected[u["id"]] for u in movers):
            continue
        projected = {}
        for unit in movers:
            uid = unit["id"]
            base = selected[uid]
            route = base["forced_estimate"] if forced else base
            unit["q"], unit["r"] = route["end"]
            route["sustainment"] = {}
            projected[uid] = route["sustainment"]
        friendly = {rules.pos(u) for u in own if rules.rally.projects(u)}
        blocked = network.obstacles(friendly,enemy,closed)
        for condition in ("forced" if forced else "march","battle"):
            activities = {u["id"]:condition if u["id"] in projected else logistics.expected_activity(u)
                          for u in own}
            receipts, trees = network.plan(side,own,blocked,activities)
            for uid,summary in projected.items():
                info = receipts[uid]
                limit = info["limit"]
                summary[condition] = dict(linked=uid in trees, received=info["received"],used=info["used"],
                                          **({"field":info["field"]} if "field" in info else {}),
                                          limit=[limit[0],*map(list,limit[1:])] if limit else None)
    return routes
