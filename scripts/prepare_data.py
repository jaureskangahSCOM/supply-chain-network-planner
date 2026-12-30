"""Prépare les données, une seule fois.

1. Lit les ventes M5 (réelles) et choisit un panier d'articles.
2. Écrit l'historique initial, puis un fichier par nouvelle période dans data/feed/,
   comme si le système de vente envoyait un fichier toutes les quatre semaines.
3. Écrit le réseau (simulé) dans data/network/, en CSV modifiables à la main.

English: picks a basket of items from the real M5 sales, writes the starting history and one
file per new four-week period to data/feed/, and writes the simulated network to data/network/.

Usage : python scripts/prepare_data.py --m5 /chemin/vers/le/dossier/M5
Le dossier doit contenir sales_train_evaluation.csv et calendar.csv.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
FEED, NETWORK = ROOT / "data/feed", ROOT / "data/network"
SEED = 42
SKUS_PER_CATEGORY = {"FOODS": 30, "HOUSEHOLD": 14, "HOBBIES": 6}
FEED_WEEKS = 52          # nombre de semaines gardées pour les exécutions suivantes

# M5 donne l'État de chaque magasin, pas la ville : les villes sont une hypothèse.
REGIONS = [
    ("CA_1", "Los Angeles", 34.05, -118.24), ("CA_2", "San Diego", 32.72, -117.16),
    ("CA_3", "San Jose", 37.34, -121.89), ("CA_4", "Sacramento", 38.58, -121.49),
    ("TX_1", "Houston", 29.76, -95.37), ("TX_2", "San Antonio", 29.42, -98.49),
    ("TX_3", "Austin", 30.27, -97.74), ("WI_1", "Milwaukee", 43.04, -87.91),
    ("WI_2", "Madison", 43.07, -89.40), ("WI_3", "Green Bay", 44.51, -88.01),
]
# id, ville, lat, lon, part de la demande moyenne que la capacité couvre, délai de préparation (jours)
SOURCES = [
    ("SRC_WEST", "Long Beach", 33.77, -118.19, 0.65, 14),
    ("SRC_SOUTH", "Laredo", 27.51, -99.51, 0.60, 10),
    ("SRC_EAST", "Columbus", 39.96, -83.00, 0.60, 7),
]
# id, ville, lat, lon, part de la demande moyenne, manutention $/kg
DCS = [
    ("DC_FRESNO", "Fresno", 36.74, -119.79, 0.40, 0.055),
    ("DC_DALLAS", "Dallas", 32.78, -96.80, 0.55, 0.040),
    ("DC_JOLIET", "Joliet", 41.53, -88.08, 0.45, 0.045),
]


def weekly_sales(m5: Path) -> pd.DataFrame:
    cal = pd.read_csv(m5 / "calendar.csv", usecols=["d", "date", "wm_yr_wk"], parse_dates=["date"])
    sales = pd.read_csv(m5 / "sales_train_evaluation.csv")
    days = [c for c in sales.columns if c.startswith("d_")]
    cal = cal.set_index("d").loc[days]
    full = cal.groupby("wm_yr_wk")["date"].agg(["min", "size"]).query("size == 7")["min"]
    values, codes = sales[days].to_numpy(np.int32), cal["wm_yr_wk"].to_numpy()
    out = pd.DataFrame({wk.date().isoformat(): values[:, codes == code].sum(axis=1)
                        for code, wk in full.items()})
    out.index = pd.MultiIndex.from_frame(sales[["item_id", "store_id"]], names=["sku", "region"])
    return out


def choose_skus(history: pd.DataFrame) -> list[str]:
    """Panier varié : articles vendus partout, tirés sur toute l'étendue des volumes.

    Le choix n'utilise que l'historique initial : regarder l'avenir fausserait les tests.
    """
    active = (history > 0).mean(axis=1).groupby("sku").min()
    volume = history.mean(axis=1).groupby("sku").min()
    ok = active.index[(active >= 0.80) & (volume >= 2)]
    total, rng, chosen = history.sum(axis=1).groupby("sku").sum(), np.random.default_rng(SEED), []
    for cat, n in SKUS_PER_CATEGORY.items():
        pool = total[[s for s in ok if s.startswith(cat)]].sort_values()
        if len(pool) < n:
            sys.exit(f"Pas assez d'articles admissibles en {cat} : {len(pool)} pour {n}")
        chosen += [rng.choice(part) for part in np.array_split(pool.index.to_numpy(), n)]
    return sorted(chosen)


def write_network(history: pd.DataFrame) -> None:
    rng = np.random.default_rng(SEED)
    ranges = {"FOODS": ((1.5, 9), (0.3, 2.0)), "HOUSEHOLD": ((3, 18), (0.4, 3.5)), "HOBBIES": ((3, 25), (0.2, 1.5))}
    skus, sourcing = [], []
    ids = [s[0] for s in SOURCES]
    for sku in history.index.unique("sku"):
        cat = sku.split("_")[0]
        (p0, p1), (w0, w1) = ranges[cat]
        cost = round(rng.uniform(p0, p1), 2)
        skus.append((sku, cat, cost, round(rng.uniform(w0, w1), 2)))
        # Deux fournisseurs possibles par article ; le second coûte 0 à 4 % de plus.
        a, b = rng.choice(ids, 2, replace=False)
        sourcing += [(sku, a, cost), (sku, b, round(cost * rng.uniform(1.0, 1.04), 2))]
    skus = pd.DataFrame(skus, columns=["sku", "category", "unit_cost", "weight_kg"])
    kg = history.mean(axis=1).groupby("sku").sum().mul(skus.set_index("sku")["weight_kg"]).sum()
    cap = lambda share: int(round(kg * share, -1))  # kg par semaine
    skus.to_csv(NETWORK / "skus.csv", index=False)
    pd.DataFrame(sourcing, columns=["sku", "source", "purchase_cost"]).to_csv(NETWORK / "sourcing.csv", index=False)
    pd.DataFrame(REGIONS, columns=["region", "city", "lat", "lon"]).to_csv(NETWORK / "regions.csv", index=False)
    pd.DataFrame([(i, c, la, lo, cap(s), d) for i, c, la, lo, s, d in SOURCES],
                 columns=["source", "city", "lat", "lon", "capacity_kg_week", "prep_days"]).to_csv(NETWORK / "sources.csv", index=False)
    pd.DataFrame([(i, c, la, lo, cap(s), h) for i, c, la, lo, s, h in DCS],
                 columns=["dc", "city", "lat", "lon", "capacity_kg_week", "handling_cost_kg"]).to_csv(NETWORK / "dcs.csv", index=False)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--m5", type=Path, default=ROOT / "data/raw")
    ap.add_argument("--rebuild-network", action="store_true", help="réécrit les CSV du réseau, efface tes modifications / rewrites the network CSVs, discards your edits")
    args = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())["data"]
    sales = weekly_sales(args.m5)
    n0, step = cfg["initial_weeks"], cfg["period_weeks"]
    sales = sales.iloc[:, -(n0 + FEED_WEEKS):]
    history = sales.iloc[:, :n0]
    existing = NETWORK / "skus.csv"
    keep = existing.exists() and not args.rebuild_network
    chosen = pd.read_csv(existing)["sku"].tolist() if keep else choose_skus(history)
    sales = sales.loc[sales.index.get_level_values("sku").isin(chosen)].sort_index()
    if not keep:
        NETWORK.mkdir(parents=True, exist_ok=True)
        write_network(sales.iloc[:, :n0])
    FEED.mkdir(parents=True, exist_ok=True)
    cuts = [(0, n0)] + [(i, i + step) for i in range(n0, sales.shape[1] - step + 1, step)]
    for a, b in cuts:
        part = sales.iloc[:, a:b]
        long = part.rename_axis(columns="week").stack().rename("units").reset_index()
        long.to_csv(FEED / f"demand_{part.columns[-1]}.csv", index=False)
    size = f"{len(chosen)} x {sales.index.unique('region').size}"
    print(f"{size} articles x régions ; historique {sales.columns[0]} -> {sales.columns[n0 - 1]}, puis {len(cuts) - 1} périodes de {step} semaines")
    print(f"{size} items x regions; history {sales.columns[0]} -> {sales.columns[n0 - 1]}, then {len(cuts) - 1} periods of {step} weeks")


if __name__ == "__main__":
    main()
