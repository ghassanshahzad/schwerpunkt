"""Count delivered changes and delayed enemy reports in complete campaigns."""
import json
from pathlib import Path
from wargame import engine as e


def trial(name,edition,seed):
    sc = json.loads((Path(__file__).resolve().parents[1]/"scenarios"/(name+".json")).read_text())
    sc["ruleset"] = edition
    game = e.new_game(sc,seed,doctrines=dict(blue="forward",red="depth"))
    changes = interrupted = received = late = reports = 0
    while game["phase"]!="ended":
        for side in e.SIDES:
            e.import_orders(game,side,e.local_packet(game,side))
            e.commit(game,side)
        changes += sum("courier" in u for u in game["units"].values())
        # Exercise the same private save boundary on each pair of orders.
        game = json.loads(json.dumps(game))
        e.validate_state(game)
        e.resolve_turn(game)
        for side in e.SIDES:
            for frame in game["replay"][side][1:]:
                for c in frame["contacts"]:
                    if c["current"]:
                        reports += 1
                        late += int(c.get("report_minutes",0)>0)
                for event in frame["events"]:
                    if event["kind"]=="orders":
                        interrupted += int("replacement cancelled" in event["message"])
                        received += int(" · received " in event["message"])
    return dict(map=name,ruleset=edition,turn=game["turn"],changes=changes,received=received,
                interrupted=interrupted,reports=reports,late=late)


if __name__=="__main__":
    for scenario in ("ulm","danube"):
        for version in ("napoleonic-v7","napoleonic-v9"):
            print(trial(scenario,version,1805),flush=True)
