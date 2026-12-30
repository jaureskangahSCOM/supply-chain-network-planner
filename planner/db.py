"""Base SQLite : référentiel, chargement contrôlé de la demande, écriture des résultats."""
import hashlib
import sqlite3
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import pandas as pd

from .i18n import UserError

SCHEMA = Path(__file__).with_name("schema.sql")
NETWORK_TABLES = ["sku", "source", "dc", "region", "sourcing"]
CSV_NAMES = {"sku": "skus", "source": "sources", "dc": "dcs", "region": "regions", "sourcing": "sourcing"}
KEYS = {"sourcing": ["sku", "source"], "inbound_lane": ["source", "dc"], "outbound_lane": ["dc", "region"]}


class DataError(UserError):
    """Fichier refusé : le message dit pourquoi."""


def connect(path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.executescript(SCHEMA.read_text())
    return con


def insert(con, table: str, df: pd.DataFrame, upsert: bool = False) -> None:
    # Volontairement sans DataFrame.to_sql, qui valide la transaction en cours.
    cols = list(df.columns)
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    if upsert:
        key = KEYS.get(table, [table])
        sets = ",".join(f"{c}=excluded.{c}" for c in cols if c not in key)
        sql += f" ON CONFLICT ({','.join(key)}) DO UPDATE SET {sets}"
    con.executemany(sql, df.astype(object).itertuples(index=False, name=None))


def distance_km(a, b, road_factor: float) -> float:
    la1, lo1, la2, lo2 = map(radians, (a.lat, a.lon, b.lat, b.lon))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h)) * road_factor


def build_lanes(net: dict, cfg: dict) -> dict:
    c = cfg["network"]

    def lanes(orig, dest, o, d, rate):
        rows = [(getattr(a, o), getattr(b, d), distance_km(a, b, c["road_factor"]))
                for a in orig.itertuples() for b in dest.itertuples()]
        df = pd.DataFrame(rows, columns=[o, d, "distance_km"])
        df["cost_kg"] = df["distance_km"] * rate * c["freight_multiplier"]
        df["transit_days"] = df["distance_km"] / c["km_per_day"]
        return df

    return {"inbound_lane": lanes(net["source"], net["dc"], "source", "dc", c["inbound_rate"]),
            "outbound_lane": lanes(net["dc"], net["region"], "dc", "region", c["outbound_rate"])}


def read_network(folder: Path, cfg: dict) -> dict:
    net = {t: pd.read_csv(folder / f"{CSV_NAMES[t]}.csv") for t in NETWORK_TABLES}
    missing = set(net["sku"]["sku"]) - set(net["sourcing"]["sku"])
    if missing:
        raise DataError("e_supplier", x=", ".join(sorted(missing)[:5]))
    return net | build_lanes(net, cfg)


def load_network(con, net: dict) -> None:
    for table in NETWORK_TABLES + ["inbound_lane", "outbound_lane"]:
        insert(con, table, net[table], upsert=True)


def pending_files(con, feed: Path) -> list[Path]:
    done = dict(con.execute("SELECT file_name, sha256 FROM ingested_file"))
    pending = []
    for f in sorted(feed.glob("demand_*.csv")):
        if f.name not in done:
            pending.append(f)
        elif hashlib.sha256(f.read_bytes()).hexdigest() != done[f.name]:
            raise DataError("e_changed", f=f.name)
    return pending


def ingest(con, path: Path) -> None:
    """Charge une période de demande, ou la refuse en entier."""
    df = pd.read_csv(path)
    if list(df.columns) != ["sku", "region", "week", "units"]:
        raise DataError("e_columns", f=path.name)
    if df.isna().any().any():
        raise DataError("e_missing", f=path.name)
    if not pd.api.types.is_integer_dtype(df["units"]) or (df["units"] < 0).any():
        raise DataError("e_units", f=path.name)
    for col in ("sku", "region"):
        known = {r[0] for r in con.execute(f"SELECT {col} FROM {col}")}
        if set(df[col]) != known:
            raise DataError("e_list", f=path.name, c=col, a=len(set(df[col]) - known), b=len(known - set(df[col])))
    if df.duplicated(["sku", "region", "week"]).any():
        raise DataError("e_duplicate", f=path.name)
    weeks = pd.to_datetime(sorted(df["week"].unique()))
    if len(df) != df["sku"].nunique() * df["region"].nunique() * len(weeks):
        raise DataError("e_grid", f=path.name)
    last = con.execute("SELECT MAX(week) FROM demand").fetchone()[0]
    expected = ([pd.Timestamp(last)] if last else []) + list(weeks)
    if any((b - a).days != 7 for a, b in zip(expected, expected[1:])):
        raise DataError("e_weeks", f=path.name, d=last)
    insert(con, "demand", df)
    con.execute("INSERT INTO ingested_file VALUES (?,?,?,?,?)",
                (path.name, hashlib.sha256(path.read_bytes()).hexdigest(),
                 df["week"].min(), df["week"].max(), len(df)))


def demand_matrix(con) -> pd.DataFrame:
    df = pd.read_sql("SELECT * FROM demand", con)
    return df.pivot(index=["sku", "region"], columns="week", values="units").sort_index()


def abc_classes(con, cuts: dict) -> pd.Series:
    v = pd.read_sql("SELECT sku, share_before FROM v_sku_value", con).set_index("sku")["share_before"]
    return v.map(lambda x: "A" if x < cuts["A"] else "B" if x < cuts["B"] else "C")
