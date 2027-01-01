"""Localhost HTTP adapter for the headless rules engine."""
from __future__ import annotations
import argparse
import copy
import json
import random
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from . import engine, forecast, operations, planning, supply

ROOT = Path(__file__).resolve().parent.parent
STATIC = {"/":("index.html","text/html; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),"/depot.js":("depot.js","text/javascript; charset=utf-8")}

class Session:
    def __init__(self,scenario=None, *, seed=None, doctrine=None, vary=False):
        selected = Path(scenario or ROOT/"scenarios"/"crossroads.json")
        self.scenarios = {}
        self.editions = {}
        sources = sorted((ROOT / "scenarios").glob("*.json"))
        for source in [p for p in sources if p != selected] + [selected]:
            raw = json.loads(source.read_text(encoding="utf-8"))
            versions = engine.rulesets.editions(raw)
            self.editions[raw["id"]] = versions
            self.scenario = versions[raw.get("ruleset")]
            self.scenarios[raw["id"]] = self.scenario
        self.seed = seed
        self.doctrine = doctrine
        self.vary = vary
        self.game = self.fresh_game()
        self.lock=threading.RLock()
    def fresh_game(self, scenario=None):
        styles = {}
        for side in engine.SIDES:
            if self.doctrine:
                styles[side] = self.doctrine
            elif self.vary and self.seed is None:
                styles[side] = random.choice(operations.DOCTRINES)
        return engine.new_game(scenario or self.scenario, self.seed, doctrines=styles)

    def action(self,path,payload):
        if not isinstance(payload,dict):raise engine.RuleError("Expected a JSON object.")
        side=payload.get("side","blue")
        if side not in engine.SIDES:raise engine.RuleError("Unknown side.")
        if path == "/api/scenarios":
            return [{k:copy.deepcopy(sc[k]) for k in ("id","name","description","max_turns","turn_hours","sides")}
                    for sc in self.scenarios.values()]
        if path == "/api/replay":
            return copy.deepcopy(self.game.get("replay", {}).get(side, []))
        if path == "/api/approaches":
            return planning.approach_plan(self.game, side, payload.get("units"), payload.get("target"),
                                          stage=payload.get("stage") is True)
        if path == "/api/corps-plan":
            return engine.corps_plan(self.game, side, payload.get("hq"), payload.get("target"),
                                     payload.get("mission"))
        if path == "/api/depot-advice":
            return engine.quartermaster.advise(self.game,side)
        if path == "/api/preview-depot":
            return engine.depots.survey(self.game,side,payload.get("depot"))
        if path == "/api/preview-group":
            return forecast.group(self.game, side, payload.get("orders"))
        if path == "/api/preview":
            return engine.preview_route(self.game, side, payload.get("order"))
        old=self.game
        g=copy.deepcopy(old)
        if path=="/api/order":
            engine.submit_orders(g,side,[payload.get("order")],turn=payload.get("turn"))
        elif path=="/api/import":
            engine.import_orders(g,side,payload.get("packet"))
        elif path=="/api/concede":
            if payload.get("turn") != g["turn"] or "side" not in payload:
                raise engine.RuleError("Confirm the current turn and army before conceding.")
            engine.endings.concede(g,side)
        elif path=="/api/commit":
            engine.commit(g,side)
        elif path=="/api/uncommit":
            engine.uncommit(g,side)
        elif path=="/api/local-opponent":
            s=engine.enemy(side)
            if not g["committed"][s]:
                engine.import_orders(g,s,engine.local_packet(g,s))
                engine.commit(g,s)
            if not g["committed"][side]:engine.commit(g,side)
        elif path=="/api/reset":
            scenario_id = payload.get("scenario", self.scenario["id"])
            if not isinstance(scenario_id, str) or scenario_id not in self.scenarios:
                raise engine.RuleError("Unknown scenario.")
            g = self.fresh_game(self.scenarios[scenario_id])
        elif path=="/api/load":
            g=payload.get("save")
            if not isinstance(g,dict):raise engine.RuleError("Expected a full save object.")
            engine.validate_state(g)
            if g["phase"]=="resolving":raise engine.RuleError("Cannot load an interrupted resolution.")
            expected = engine.rulesets.compatible(self.editions[self.scenario["id"]], g["scenario"])
            if "stores" not in g["scenario"]:
                expected.pop("stores",None)
            if "supply" not in g["scenario"] and "supply" in expected:
                g["scenario"]["supply"] = copy.deepcopy(expected["supply"])
                if g["scenario"] == expected:
                    supply.Network(g).deliver(g, initial=True)
            for option in ("cavalry_road_ticks", "early_end", "rally", "column_ticks", "endurance"):
                if option in expected:
                    g["scenario"].setdefault(option, expected[option])
            # A pre-train save cannot reconstruct past deliveries or move
            # divisions back off the map. Retain its briefing and scoring.
            if expected.get("relief", {}).get("kind") == "train" and "relief" not in g["scenario"]:
                expected.pop("relief")
                expected["sides"] = copy.deepcopy(expected["sides"])
                for army in engine.SIDES:
                    brief = g["scenario"].get("sides", {}).get(army, {}).get("brief")
                    if isinstance(brief, str):
                        expected["sides"][army]["brief"] = brief
            if ("bridges" in expected and "bridges" not in g["scenario"]
                    and {**g["scenario"], "bridges": expected["bridges"]} == expected):
                # First-edition operations only modelled intact crossings.
                g["scenario"]["bridges"] = copy.deepcopy(expected["bridges"])
                for army in engine.SIDES:
                    engine.bridges.observe(g, army, engine.visibility(g, army), False)
            if g["scenario"]!=expected:raise engine.RuleError("Save scenario does not match this server.")
        else:raise engine.RuleError("Unknown action.")
        if g["phase"]=="planning" and all(g["committed"].values()):
            engine.resolve_turn(g)
        result=engine.observation(g,side)
        if path == "/api/reset":
            self.scenario = self.scenarios[scenario_id]
        self.game=g
        return result

def handler(session):
    class Handler(BaseHTTPRequestHandler):
        def send_json(self,obj,status=200):
            body=json.dumps(obj,separators=(",",":"),allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers();self.wfile.write(body)
        def do_GET(self):
            url=urlparse(self.path)
            if url.path in STATIC:
                filename,mime=STATIC[url.path]
                body=(ROOT/"web"/filename).read_bytes()
                self.send_response(200);self.send_header("Content-Type",mime)
                self.send_header("Cache-Control","no-cache");self.send_header("Content-Length",str(len(body)))
                self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
                self.end_headers();self.wfile.write(body);return
            try:
                with session.lock:
                    if url.path=="/api/view":
                        side=parse_qs(url.query).get("side",["blue"])[0]
                        self.send_json(engine.observation(session.game,side));return
                    if url.path=="/api/save":
                        self.send_json(session.game);return
                self.send_json({"error":"Not found."},404)
            except engine.RuleError as exc:self.send_json({"error":str(exc)},400)
        def do_POST(self):
            # Local-only service. Reject non-JSON and cross-origin mutations.
            origin=self.headers.get("Origin")
            allowed={f"http://127.0.0.1:{self.server.server_port}",f"http://localhost:{self.server.server_port}"}
            if origin and origin not in allowed:
                self.send_json({"error":"Cross-origin request denied."},403);return
            try:
                if self.headers.get_content_type()!="application/json":raise engine.RuleError("JSON required.")
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=5_000_000:raise engine.RuleError("Invalid request size.")
                payload=json.loads(self.rfile.read(n))
                with session.lock:
                    self.send_json(session.action(urlparse(self.path).path,payload))
            except (engine.RuleError,ValueError,TypeError,KeyError,AttributeError) as exc:
                self.send_json({"error":str(exc) or "Malformed request."},400)
        def log_message(self,format,*args):
            pass
    return Handler

def main():
    parser=argparse.ArgumentParser(description="Launch the local Schwerpunkt prototype.")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--scenario",type=Path)
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--seed", type=int, help="Fix combat and doctrine draws for repeatable play")
    parser.add_argument("--doctrine", choices=operations.DOCTRINES, help="Fix the local opponent's doctrine")
    args=parser.parse_args()
    session=Session(args.scenario, seed=args.seed, doctrine=args.doctrine, vary=True)
    with ThreadingHTTPServer(("127.0.0.1",args.port),handler(session)) as httpd:
        url=f"http://127.0.0.1:{httpd.server_port}"
        print(f"Wargame: {url}\nPress Ctrl+C to stop.",flush=True)
        if not args.no_browser:webbrowser.open(url)
        try:httpd.serve_forever()
        except KeyboardInterrupt:pass
if __name__=="__main__":main()
