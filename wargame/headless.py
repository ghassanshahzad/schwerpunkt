"""Optional file-only workflow; uses the same engine as the browser."""
import argparse
import json
from pathlib import Path
from . import engine as e, operations

def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def write(p,data):
    path=Path(p);temp=path.with_name(path.name+".tmp")
    temp.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    temp.replace(path)

def main():
    p=argparse.ArgumentParser(description="Work with local private game saves and side-filtered order files.")
    commands=p.add_subparsers(dest="cmd",required=True)
    n=commands.add_parser("new");n.add_argument("save");n.add_argument("--scenario",default=str(Path(__file__).resolve().parents[1]/"scenarios"/"crossroads.json"))
    n.add_argument("--seed", type=int)
    for side in e.SIDES:
        n.add_argument(f"--{side}-doctrine", choices=operations.DOCTRINES)
    o=commands.add_parser("observe");o.add_argument("save");o.add_argument("side",choices=e.SIDES);o.add_argument("output")
    a=commands.add_parser("submit");a.add_argument("save");a.add_argument("side",choices=e.SIDES);a.add_argument("orders")
    c=commands.add_parser("commit");c.add_argument("save");c.add_argument("side",choices=e.SIDES)
    b=commands.add_parser("baseline");b.add_argument("save");b.add_argument("side",choices=e.SIDES)
    advice=commands.add_parser("depot-advice",help="Print a suggested field order without changing the save.")
    advice.add_argument("save")
    advice.add_argument("side",choices=e.SIDES)
    end=commands.add_parser("concede");end.add_argument("save");end.add_argument("side",choices=e.SIDES)
    sim=commands.add_parser("simulate");sim.add_argument("save");sim.add_argument("--turns",type=int,default=1)
    args=p.parse_args()
    try:
        if args.cmd=="new":
            if Path(args.save).exists():raise e.RuleError("Save already exists; choose another filename.")
            styles = {side: getattr(args, side + "_doctrine") for side in e.SIDES}
            g = e.new_game(e.load_scenario(args.scenario), args.seed,
                           doctrines={side: style for side, style in styles.items() if style})
            write(args.save, g)
        else:
            g=read(args.save);e.validate_state(g)
            if args.cmd=="depot-advice":
                print(json.dumps(e.quartermaster.advise(g,args.side),indent=2,allow_nan=False))
                return
            if args.cmd=="observe":
                if Path(args.output).resolve()==Path(args.save).resolve():raise e.RuleError("Observation cannot overwrite the private save.")
                write(args.output,e.observation(g,args.side));print(f"Exported {args.side} turn {g['turn']} intelligence to {args.output}");return
            if args.cmd=="submit":e.import_orders(g,args.side,read(args.orders))
            elif args.cmd=="concede":e.endings.concede(g,args.side)
            elif args.cmd=="commit":
                e.commit(g,args.side)
                if all(g["committed"].values()):e.resolve_turn(g)
            elif args.cmd=="baseline":
                e.import_orders(g,args.side,e.local_packet(g,args.side))
                e.commit(g,args.side)
                if all(g["committed"].values()):e.resolve_turn(g)
            elif args.cmd=="simulate":
                for _ in range(max(0,args.turns)):
                    if g["phase"]=="ended":break
                    for side in e.SIDES:
                        if not g["committed"][side]:
                            e.import_orders(g,side,e.local_packet(g,side))
                            e.commit(g,side)
                    e.resolve_turn(g)
            write(args.save,g)
        print(f"{args.save}: turn {g['turn']}, phase {g['phase']}")
        if g["result"]:
            print(json.dumps(g.get("outcome",{})))
            print(json.dumps(g["result"],indent=2))
    except (e.RuleError,OSError,ValueError,KeyError) as exc:p.exit(1,f"Error: {exc}\n")

if __name__=="__main__":main()
