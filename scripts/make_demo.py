"""Fabrique data/demo/planner.db : la base du tableau de bord en ligne.

Les règles de Kaggle interdisent de publier les ventes M5. Les ventes de cette base sont donc
entièrement simulées ; le réseau, les réglages et les calculs sont ceux du projet. Aucune vente
M5 n'est lue ici : seuls le tirage aléatoire et les hypothèses ci-dessous fixent la demande.

English: builds the database behind the online dashboard. Kaggle's rules forbid publishing the
M5 sales, so these sales are fully simulated. No M5 sales are read here.

Usage : python scripts/make_demo.py
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from planner import db, pipeline  # noqa: E402

SEED = 7
PERIODS = 10                 # périodes de 4 semaines après l'historique initial
LAST_WEEK = "2026-11-28"
LOAD = 0.80                  # demande moyenne, en part de la capacité totale des entrepôts
DISPERSION = 12              # loi binomiale négative : plus petit = ventes plus irrégulières


def simulate(net: dict, weeks: pd.DatetimeIndex) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    sku, regions, T = net["sku"], net["region"]["region"], len(weeks)
    n, m, t = len(sku), len(regions), np.arange(T)
    popularity = rng.lognormal(0, 0.8, (n, 1)) * rng.lognormal(0, 0.25, m) * rng.lognormal(0, 0.3, (n, m))
    kg = (popularity * sku["weight_kg"].to_numpy()[:, None]).sum()
    level = popularity * net["dc"]["capacity_kg_week"].sum() * LOAD / kg
    trend = 1 + rng.normal(0.02, 0.06, (n, 1, 1)) * t / 52
    year = 2 * np.pi * (t / 52 + rng.uniform(0, 1, (n, 1, 1)))
    season = 1 + rng.uniform(0, 0.18, (n, 1, 1)) * np.sin(year)
    # Le niveau de chaque série dérive lentement : c'est ce qui rend la prévision utile.
    noise = rng.normal(0, 0.05, (n, m, T))
    drift = np.zeros_like(noise)
    for k in range(1, T):
        drift[..., k] = 0.95 * drift[..., k - 1] + noise[..., k]
    promo = np.where(rng.random((n, m, T)) < 0.02, rng.uniform(1.4, 2.2, (n, m, T)), 1)
    mean = np.maximum(level[..., None] * trend * season * np.exp(drift) * promo, 0.05)
    units = rng.negative_binomial(DISPERSION, DISPERSION / (DISPERSION + mean))
    idx = pd.MultiIndex.from_product([sku["sku"], regions], names=["sku", "region"])
    return pd.DataFrame(units.reshape(n * m, T), index=idx, columns=pd.Index(weeks.strftime("%Y-%m-%d"), name="week"))


def main() -> None:
    cfg = pipeline.load_config()
    n0, step = cfg["data"]["initial_weeks"], cfg["data"]["period_weeks"]
    network = ROOT / "data/network"
    weeks = pd.date_range(end=LAST_WEEK, periods=n0 + PERIODS * step, freq="7D")
    sales = simulate(db.read_network(network, cfg), weeks)
    path = ROOT / "data/demo/planner.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    con = db.connect(path)
    with tempfile.TemporaryDirectory() as tmp:
        feed = Path(tmp) / "feed"
        feed.mkdir()
        for a, b in [(0, n0)] + [(i, i + step) for i in range(n0, len(weeks), step)]:
            part = sales.iloc[:, a:b]
            part.stack().rename("units").reset_index().to_csv(feed / f"demand_{part.columns[-1]}.csv", index=False)
        for _ in range(PERIODS + 1):
            r = pipeline.run_once(con, cfg, network, feed, Path(tmp) / "outputs")
            s = r["summary"]
            print(s["as_of"], s["method"], *(f"{k}={s[k]:.3f}" for k in ("wape", "wape_naive", "coverage", "fill_rate", "cost_plan", "service_plan")),
                  "saving", s["saving"], r["hash"])
    # Le tableau de bord recalcule le plan : inutile de publier le détail des anciennes exécutions.
    for table in ("policy", "inbound_flow", "outbound_flow"):
        con.execute(f"DELETE FROM {table}")
    con.commit()
    con.execute("VACUUM")
    con.close()
    print(f"{path.relative_to(ROOT)} : {path.stat().st_size / 1e6:.1f} Mo")


if __name__ == "__main__":
    main()
