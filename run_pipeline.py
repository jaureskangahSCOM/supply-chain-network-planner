"""Point d'entrée unique / Single entry point: prévision -> stock -> optimisation -> rapport.

    python run_pipeline.py                 charge la période suivante / loads the next period
    python run_pipeline.py --lang en       affichage en anglais / English output
    python run_pipeline.py --no-new-data   mêmes données, mêmes résultats / same data, same results
    python run_pipeline.py --periods 5     enchaîne cinq périodes / runs five periods
    python run_pipeline.py --reset         repart de l'historique initial / starts over
"""
import argparse
import sys
import time

from planner import db, pipeline
from planner.i18n import LANGS, Lang, UserError


def main() -> int:
    root = pipeline.ROOT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-new-data", action="store_true")
    ap.add_argument("--periods", type=int, default=1)
    ap.add_argument("--reset", action="store_true", help="efface la base, garde les rapports / clears the database, keeps reports")
    ap.add_argument("--lang", choices=LANGS, default="fr")
    args = ap.parse_args()
    L = Lang(args.lang)
    path = root / "data/planner.db"
    if args.reset:
        path.unlink(missing_ok=True)
    con = db.connect(path)
    try:
        for _ in range(max(1, args.periods)):
            t = time.time()
            r = pipeline.run_once(con, pipeline.load_config(), root / "data/network", root / "data/feed",
                                  root / "outputs", new_data=not args.no_new_data)
            s = r["summary"]
            print("\n" + L("o_run", n=r["run_id"], s=L.num(time.time() - t, 1)))
            for line in (
                    L("o_data", f=r["loaded"] or L("o_none"), d=s["as_of"], n=r["remaining"]),
                    L("o_forecast", a=L.pct(s["wape"]), b=L.pct(s["wape_naive"]), m=s["method"]),
                    L("o_stock", a=L.pct(s["coverage"]), b=L.pct(s["fill_rate"])),
                    L("o_network", a=L.money(s["cost_plan"]), b=L.money(s["cost_rule"]), c=L.pct(s["saving"])),
                    L("o_checks", n=len(r["checks"]), x=r["hash"]),
                    L("o_report", f=r["folder"].relative_to(root) / f"report_{L.code}.html")):
                print("  " + line)
            if not r["loaded"] or not r["remaining"]:
                break
    except (UserError, FileNotFoundError) as e:
        print(L("o_stop", x=e.text(L) if isinstance(e, UserError) else e), file=sys.stderr)
        return 1
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
