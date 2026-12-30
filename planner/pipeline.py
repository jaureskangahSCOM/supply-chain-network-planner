"""Une exécution : charger une période -> calculer -> contrôler -> enregistrer -> rapport.

Tout se passe dans une seule transaction. Si un contrôle échoue, rien n'est enregistré et
la même période sera reprise à l'exécution suivante.
"""
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yaml

from . import db, plan, report
from .i18n import UserError

ROOT = Path(__file__).resolve().parents[1]


class CheckFailed(UserError):
    def __init__(self, keys):
        self.keys = keys
        super().__init__("e_check")

    def text(self, L):
        return L("e_check", x="; ".join(L(k) for k in self.keys))


def load_config(path: Path = ROOT / "config.yaml") -> dict:
    return yaml.safe_load(path.read_text())


def next_weeks(last: str, n: int) -> list[str]:
    d = datetime.fromisoformat(last)
    return [(d + timedelta(weeks=i + 1)).date().isoformat() for i in range(n)]


def summarise(res: dict, as_of: str) -> dict:
    fr, sim = res["forecast"], res["simulation"].loc["measured"]
    best, base = res["plan"]["cost"]["total"], res["rule"]["cost"]["total"]
    needs = res["policy"]["planned_order"].sum()
    # Une économie n'a de sens que si les deux plans livrent tout.
    comparable = base > 0 and res["plan"]["unmet"].empty and res["rule"]["unmet"].empty
    return {"as_of": as_of, "history_weeks": len(fr.weeks), "method": fr.chosen,
            "wape": fr.accuracy.loc[fr.chosen, "wape"], "mae": fr.accuracy.loc[fr.chosen, "mae"],
            "mape": fr.accuracy.loc[fr.chosen, "mape"], "wape_naive": fr.accuracy.loc["naive", "wape"],
            "coverage": sim["coverage"], "fill_rate": sim["fill_rate"],
            "units_to_ship": int(needs), "service_plan": 1 - res["plan"]["unmet"]["units"].sum() / max(needs, 1),
            "cost_plan": best, "cost_rule": base, "saving": 1 - best / base if comparable else None,
            "cost_price_rule": res["price_rule"]["cost"]["total"]}


def fingerprint(res: dict) -> str:
    parts = [res["policy"].round(4).to_csv(), res["plan"]["inbound"].round(3).to_csv(index=False),
             res["plan"]["outbound"].round(3).to_csv(index=False)]
    return hashlib.sha256("".join(parts).encode()).hexdigest()[:12]


def save(con, res: dict, as_of: str, cfg: dict, summary: dict, digest: str) -> int:
    run_id = con.execute("INSERT INTO run (executed_at, as_of_week, results_hash, config_json, summary_json) VALUES (?,?,?,?,?)",
                         (datetime.now().isoformat(timespec="seconds"), as_of, digest, json.dumps(cfg),
                          json.dumps(summary))).lastrowid
    fr, H = res["forecast"], cfg["data"]["period_weeks"]
    future = pd.DataFrame(fr.F[len(fr.weeks), :, :H], index=fr.index, columns=next_weeks(as_of, H))
    long = future.rename_axis(columns="week").stack().rename("units").reset_index().assign(run_id=run_id, method=fr.chosen)
    db.insert(con, "forecast", long)
    db.insert(con, "policy", res["policy"].reset_index().assign(run_id=run_id))
    db.insert(con, "inbound_flow", res["plan"]["inbound"].assign(run_id=run_id))
    db.insert(con, "outbound_flow", res["plan"]["outbound"].assign(run_id=run_id))
    return run_id


def checks(con, run_id: int, res: dict) -> list[tuple]:
    """Contrôles relus depuis la base, indépendants du solveur : (clé, réussi, détail selon la langue)."""
    one = lambda sql, *a: con.execute(sql, a).fetchone()[0] or 0.0
    p, out = res["plan"], []
    gap = one("""SELECT MAX(ABS(n.q - COALESCE(o.u, 0))) FROM
                 (SELECT sku, region, planned_order AS q FROM policy WHERE run_id = ?1) n LEFT JOIN
                 (SELECT sku, region, SUM(units) AS u FROM outbound_flow WHERE run_id = ?1 GROUP BY 1, 2) o
                 USING (sku, region)""", run_id)
    unmet = float(p["unmet"]["units"].sum())
    out.append(("k_demand", gap < 0.01 or unmet > 0,
                lambda L: L("d_none") if unmet == 0 else L("d_unmet", n=L.num(unmet))))
    bal = one("""SELECT MAX(ABS(d)) FROM (SELECT SUM(u) AS d FROM (
                 SELECT sku, dc, units AS u FROM inbound_flow WHERE run_id = ?1 UNION ALL
                 SELECT sku, dc, -units FROM outbound_flow WHERE run_id = ?1) GROUP BY sku, dc)""", run_id)
    out.append(("k_balance", bal < 0.01, lambda L: L("d_balance", n=L.num(bal, 4))))
    over = float((p["usage"]["used_kg"] - p["usage"]["capacity_kg"]).max())
    out.append(("k_capacity", over < 0.5, lambda L: L("d_capacity", n=L.num(max(0, -over)))))
    row = con.execute("SELECT total FROM v_run_cost WHERE run_id = ?", (run_id,)).fetchone()
    sql_cost, solver = (row[0] if row else 0.0), p["cost"]["total"]
    out.append(("k_cost", abs(sql_cost - solver) < 0.5, 
                lambda L: L("d_cost", a=L.money(sql_cost, 2), b=L.money(solver, 2))))
    comparable = unmet == 0 and res["rule"]["unmet"].empty
    out.append(("k_rule",
                not comparable or solver <= res["rule"]["cost"]["total"] + 0.5,
                lambda L: L("d_same" if comparable else "d_diff")))
    return out


def run_once(con, cfg: dict, network: Path, feed: Path, out_dir: Path, new_data: bool = True) -> dict:
    try:
        con.execute("BEGIN")
        net = db.read_network(network, cfg)
        db.load_network(con, net)
        pending = db.pending_files(con, feed)
        first = con.execute("SELECT COUNT(*) FROM demand").fetchone()[0] == 0
        if first and not pending:
            raise db.DataError("e_nofeed", x=feed)
        loaded = pending[0].name if pending and (new_data or first) else None
        if loaded:
            db.ingest(con, pending[0])
        demand = db.demand_matrix(con)
        as_of = demand.columns[-1]
        res = plan.compute(demand, net, cfg)
        summary, digest = summarise(res, as_of), fingerprint(res)
        run_id = save(con, res, as_of, cfg, summary, digest)
        control = checks(con, run_id, res)
        failed = [name for name, ok, _ in control if not ok]
        if failed:
            raise CheckFailed(failed)
        history = pd.read_sql("SELECT run_id, executed_at, as_of_week, results_hash, summary_json FROM run ORDER BY run_id", con)
        tracking = pd.read_sql("SELECT * FROM v_forecast_tracking", con).set_index("run_id")
        abc = db.abc_classes(con, cfg["inventory"]["abc"])
        folder = out_dir / f"run_{run_id:03d}_{as_of}"
        report.write(folder, res, net, cfg, summary, digest, control, history, tracking, abc)
        con.commit()
    except BaseException:
        con.rollback()
        raise
    return {"run_id": run_id, "loaded": loaded, "remaining": len(pending) - bool(loaded), "summary": summary,
            "hash": digest, "checks": control, "folder": folder}
