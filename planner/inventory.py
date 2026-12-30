"""Politique de stock (point de commande, quantité) et simulation semaine par semaine.

Chronologie d'une semaine t : réception -> vérification du stock et commande -> ventes.
Une commande passée en t arrive en t + L. La suivante, passée en t + R, arrive en t + R + L.
Le stock décidé en t doit donc tenir P = L + R semaines : c'est la période de protection.
"""
from math import ceil
from statistics import NormalDist

import numpy as np
import pandas as pd


def z_value(service_level: float) -> float:
    return NormalDist().inv_cdf(service_level)


def lead_weeks(net: dict) -> pd.Series:
    """Délai par (article, région), sur la route autorisée la plus lente.

    Le plan de transport n'est connu qu'après l'optimisation, qui a besoin du stock. Prendre
    le pire délai coupe ce cercle : le stock protège quelle que soit la route choisie.
    """
    routes = (net["sourcing"][["sku", "source"]].merge(net["source"][["source", "prep_days"]])
              .merge(net["inbound_lane"][["source", "dc", "transit_days"]])
              .merge(net["outbound_lane"][["dc", "region", "transit_days"]], on="dc", suffixes=("_in", "_out")))
    days = routes["prep_days"] + routes["transit_days_in"] + routes["transit_days_out"]
    worst = days.groupby([routes["sku"], routes["region"]]).max()
    return worst.map(lambda d: ceil(d / 7)).sort_index()


def eoq(annual_demand, order_cost: float, holding_cost) -> np.ndarray:
    """Quantité économique : racine(2 x demande annuelle x coût de commande / coût de possession)."""
    return np.maximum(1, np.rint(np.sqrt(2 * annual_demand * order_cost / holding_cost)))


def cumulative(M: np.ndarray, P: np.ndarray) -> np.ndarray:
    """Somme sur les P premières semaines, P propre à chaque série. M : (origines, séries, h)."""
    return np.take_along_axis(np.nancumsum(M, axis=2), (P - 1)[None, :, None], axis=2)[:, :, 0]


def simulate(Y, rop, Q, L, review: int = 1) -> dict:
    """Rejoue les ventes réelles. rop : (semaines, séries), connu au début de chaque semaine."""
    n, T = Y.shape
    on_hand = np.rint(rop[0] + Q / 2)
    arrivals = np.zeros((n, T + int(L.max()) + 1))
    idx, lost, end_stock, orders = np.arange(n), np.zeros((n, T)), np.zeros((n, T)), np.zeros((n, T))
    for t in range(T):
        on_hand = on_hand + arrivals[:, t]
        if t % review == 0:
            position = on_hand + arrivals[:, t + 1:].sum(axis=1)
            lots = np.where(position <= rop[t], np.floor((rop[t] - position) / Q) + 1, 0)
            arrivals[idx, t + L] += lots * Q
            orders[:, t] = lots
            on_hand = on_hand + np.where(L == 0, lots * Q, 0)
        sold = np.minimum(on_hand, Y[:, t])
        lost[:, t], on_hand = Y[:, t] - sold, on_hand - sold
        end_stock[:, t] = on_hand
    return {"lost": lost, "end_stock": end_stock, "orders": orders, "on_hand": on_hand,
            "arrivals_after": arrivals[:, T:]}


def planned_orders(on_hand, in_transit, rop, Q, weekly_forecast, review: int = 1) -> np.ndarray:
    """Commandes que la politique passera pendant la période à venir, si la prévision est juste."""
    position, total = on_hand + in_transit, np.zeros_like(rop)
    for t in range(weekly_forecast.shape[1]):
        if t % review == 0:
            lots = np.where(position <= rop, np.floor((rop - position) / Q) + 1, 0)
            position, total = position + lots * Q, total + lots * Q
        position = position - weekly_forecast[:, t]
    return total
