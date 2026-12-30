"""Toute la chaîne de calcul, sans fichier ni base : demande + réseau + réglages -> résultats.

Le script, le tableau de bord et les tests appellent cette même fonction.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import forecast as fc
from . import inventory as inv
from . import optimize as opt
from .i18n import UserError


@dataclass
class ForecastResult:
    weeks: list
    index: pd.MultiIndex
    Y: np.ndarray
    chosen: str                 # méthode retenue, la même pour toutes les séries
    F: np.ndarray               # prévisions de la méthode retenue, F[t, série, h]
    accuracy: pd.DataFrame      # erreurs sur les semaines de test
    split: int                  # première semaine de test
    L: np.ndarray               # délai en semaines
    P: np.ndarray               # période de protection
    h: int


def run_forecast(demand: pd.DataFrame, net: dict, cfg: dict) -> ForecastResult:
    Y, index = demand.to_numpy(float), demand.index
    H = cfg["data"]["period_weeks"]
    L = inv.lead_weeks(net).reindex(index).to_numpy(int)
    P = L + cfg["inventory"]["review_weeks"]
    h, T = max(H, int(P.max())), Y.shape[1]
    split, first = T - cfg["forecast"]["test_weeks"], cfg["forecast"]["min_train_weeks"]
    if split - h - first < 8:
        raise UserError("e_history", n=T)
    F = fc.all_forecasts(Y, h)
    names = list(F)
    # Choix de la méthode : uniquement avant la période de test.
    calib, test = range(first, split - H + 1), range(split, T - H + 1)
    mae = np.stack([np.abs(fc.errors(Y, F[m], calib, H)).mean(axis=(0, 2)) for m in names])
    chosen = names[int(mae.mean(axis=1).argmin())]
    # Variante mesurée pour comparaison : la meilleure méthode de chaque série.
    own = np.take_along_axis(np.stack([F[m] for m in names]), mae.argmin(axis=0)[None, None, :, None], axis=0)[0]
    actual = np.stack([Y[:, t:t + H] for t in test])
    acc = {m: fc.metrics(actual, fc.errors(Y, f, test, H)) for m, f in (F | {"per_series": own}).items()}
    acc = pd.DataFrame(acc).T.rename_axis("method")
    return ForecastResult(list(demand.columns), index, Y, chosen, F[chosen], acc, split, L, P, h)


def run_inventory(fr: ForecastResult, net: dict, cfg: dict) -> dict:
    c, Y, P, L, T = cfg["inventory"], fr.Y, fr.P, fr.L, fr.Y.shape[1]
    z, first = inv.z_value(c["service_level"]), cfg["forecast"]["min_train_weeks"]
    unit_cost = net["sku"].set_index("sku")["unit_cost"].reindex(fr.index.get_level_values("sku")).to_numpy()
    holding = c["holding_rate"] * unit_cost
    fP = inv.cumulative(fr.F, P)
    last = T - fr.h                                        # dernière origine dont l'issue est connue
    actP = inv.cumulative(np.stack([Y[:, t:t + fr.h] for t in range(last + 1)]), P)
    errP = actP - fP[:last + 1]
    err1 = np.stack([Y[:, t] - fr.F[t, :, 0] for t in range(T)])
    rms = lambda e: np.sqrt(np.nanmean(e ** 2, axis=0))

    def quantity(t):
        return inv.eoq(fr.F[t].mean(axis=1) * 52, c["order_cost"], holding)

    # Essai honnête : réglé sur le passé, rejoué sur les semaines de test.
    s, cal = fr.split, slice(first, fr.split - fr.h + 1)
    rules = {"none": np.zeros(len(P)), "textbook": z * rms(err1[first:s]) * np.sqrt(P),
             "measured": z * rms(errP[cal])}
    sims, Q0 = {}, quantity(s)
    for name, ss in rules.items():
        rop = fP[s:T] + ss
        sim = inv.simulate(Y[:, s:], rop, Q0, L, c["review_weeks"])
        weeks, demand = T - s, Y[:, s:].sum()
        sims[name] = sim | {"kpi": {
            "coverage": float((actP[s:last + 1] <= rop[:last + 1 - s]).mean()),
            "fill_rate": float(1 - sim["lost"].sum() / demand),
            "stockout_weeks": int((sim["lost"] > 0).sum()),
            "stockout_share": float((sim["lost"] > 0).mean()),
            "orders_per_week": float((sim["orders"] > 0).sum() / weeks),
            "stock_value": float((sim["end_stock"].mean(axis=1) * unit_cost).sum()),
            "holding_cost_year": float((sim["end_stock"].mean(axis=1) * holding).sum())}}

    # Politique à appliquer maintenant : toute l'expérience disponible.
    sigma = rms(errP[first:])
    ss, Q = z * sigma, quantity(T)
    rop, H = fP[T] + ss, cfg["data"]["period_weeks"]
    on_hand, transit = sims["measured"]["on_hand"], sims["measured"]["arrivals_after"].sum(axis=1)
    future = fr.F[T, :, :H]
    policy = pd.DataFrame({"method": fr.chosen, "weekly_forecast": future.mean(axis=1), "lead_weeks": L,
                           "sigma": sigma, "safety_stock": ss, "reorder_point": rop, "eoq": Q.astype(int),
                           "on_hand": on_hand, "in_transit": transit,
                           "planned_order": inv.planned_orders(on_hand, transit, rop, Q, future, c["review_weeks"]).astype(int)},
                          index=fr.index)
    return {"policy": policy, "simulation": pd.DataFrame({k: v["kpi"] for k, v in sims.items()}).T}


def run_network(policy: pd.DataFrame, net: dict, cfg: dict) -> dict:
    weeks = cfg["data"]["period_weeks"]
    return {"plan": opt.optimise(policy["planned_order"], net, cfg, weeks),
            "rule": opt.simple_rule(policy["planned_order"], net, cfg, weeks),
            "price_rule": opt.simple_rule(policy["planned_order"], net, cfg, weeks, landed=False)}


def compute(demand: pd.DataFrame, net: dict, cfg: dict) -> dict:
    fr = run_forecast(demand, net, cfg)
    stock = run_inventory(fr, net, cfg)
    return {"forecast": fr, **stock, **run_network(stock["policy"], net, cfg)}
