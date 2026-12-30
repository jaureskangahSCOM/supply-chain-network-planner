"""Prévision hebdomadaire et backtest à origine glissante.

Chaque méthode renvoie un tableau F[t, série, h] : la prévision faite au début de la
semaine t pour la semaine t + h, en n'utilisant que les semaines 0 à t - 1.
F[T] (T = nombre de semaines connues) est donc la vraie prévision, celle de l'avenir,
et les lignes précédentes sont le backtest. Un seul code pour les deux : pas d'écart possible.
"""
import numpy as np

SEASON = 52


def _flat(level: np.ndarray, h: int) -> np.ndarray:
    return np.repeat(level[:, :, None], h, axis=2)


def _empty(Y, h):
    return np.full((Y.shape[1] + 1, Y.shape[0], h), np.nan)


def naive(Y, h):
    F = _empty(Y, h)
    F[1:] = _flat(Y.T, h)
    return F


def seasonal_naive(Y, h):
    F = _empty(Y, h)
    for t in range(SEASON, Y.shape[1] + 1):
        F[t] = Y[:, t - SEASON:t - SEASON + h]
    return F


def moving_average(Y, h, k=8):
    F = _empty(Y, h)
    for t in range(k, Y.shape[1] + 1):
        F[t] = Y[:, t - k:t].mean(axis=1)[:, None]
    return F


def damped_trend(Y, h, alphas=(0.05, 0.1, 0.2, 0.3, 0.5), betas=(0.05, 0.15, 0.3), phi=0.9):
    """À chaque semaine, garde les réglages qui ont fait la plus petite erreur jusque-là."""
    n, T = Y.shape
    A, B = (g.reshape(-1, 1) for g in np.meshgrid(alphas, betas))
    start = min(8, T)
    level = np.repeat(Y[:, :start].mean(axis=1)[None], len(A), axis=0)
    trend, sse, F = np.zeros_like(level), np.zeros_like(level), _empty(Y, h)
    damp = np.cumsum(phi ** np.arange(1, h + 1))
    for t in range(start, T + 1):
        best = sse.argmin(axis=0), np.arange(n)
        F[t] = np.maximum(level[best][:, None] + trend[best][:, None] * damp, 0)
        if t < T:
            pred = level + phi * trend
            sse += (Y[:, t] - pred) ** 2
            new = A * Y[:, t] + (1 - A) * pred
            trend = B * (new - level) + (1 - B) * phi * trend
            level = new
    return F


def ses(Y, h):
    return damped_trend(Y, h, alphas=(0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 0.8), betas=(0.0,))


METHODS = {"naive": naive, "seasonal_naive": seasonal_naive, "moving_average": moving_average,
           "ses": ses, "damped_trend": damped_trend}


def all_forecasts(Y: np.ndarray, h: int) -> dict:
    return {name: f(Y.astype(float), h) for name, f in METHODS.items()}


def errors(Y: np.ndarray, F: np.ndarray, origins, h: int) -> np.ndarray:
    """Erreur (réel - prévu), forme (origines, séries, h). L'horizon entier doit être connu."""
    actual = np.stack([Y[:, t:t + h] for t in origins])
    return actual - F[list(origins), :, :h]


def metrics(actual: np.ndarray, err: np.ndarray) -> dict:
    """MAE, WAPE et biais sur tout ; MAPE seulement là où la vente n'est pas nulle."""
    pos = actual > 0
    return {"mae": float(np.abs(err).mean()), "wape": float(np.abs(err).sum() / actual.sum()),
            "mape": float((np.abs(err[pos]) / actual[pos]).mean()),
            "rmse": float(np.sqrt((err ** 2).mean())), "bias": float(-err.sum() / actual.sum())}
