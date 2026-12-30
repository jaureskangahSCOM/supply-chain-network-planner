import numpy as np
import pandas as pd
import pytest

from planner import forecast as fc
from planner import inventory as inv
from planner import optimize as opt
from planner import plan


# --- Prévision ---------------------------------------------------------------
@pytest.mark.parametrize("name", fc.METHODS)
def test_forecast_never_sees_the_future(name):
    rng = np.random.default_rng(0)
    Y = rng.poisson(20, (5, 140)).astype(float)
    changed = Y.copy()
    changed[:, 70:] = 9999
    a, b = fc.METHODS[name](Y, 4), fc.METHODS[name](changed, 4)
    np.testing.assert_array_equal(a[:71], b[:71])
    assert not np.array_equal(a[125:], b[125:])


def test_ses_on_constant_series_is_exact():
    F = fc.ses(np.full((1, 60), 7.0), 3)
    assert np.allclose(F[60], 7)


def test_seasonal_naive_repeats_last_year():
    Y = np.arange(60, dtype=float)[None]
    assert fc.seasonal_naive(Y, 2)[60].tolist() == [[8, 9]]


def test_metrics_by_hand():
    actual = np.array([10.0, 0.0, 30.0])
    m = fc.metrics(actual, actual - np.array([8.0, 2.0, 33.0]))
    assert m["mae"] == pytest.approx(7 / 3) and m["wape"] == pytest.approx(7 / 40)
    assert m["mape"] == pytest.approx((0.2 + 0.1) / 2) and m["bias"] == pytest.approx(3 / 40)


# --- Stock ---------------------------------------------------------------------
def test_eoq_and_z_by_hand():
    assert inv.eoq(np.array([1000.0]), 50, np.array([4.0]))[0] == 158       # racine(25 000) = 158,1
    assert inv.z_value(0.95) == pytest.approx(1.6449, abs=1e-4)


def test_simulation_by_hand():
    # Départ 10 + 10/2 = 15, délai 1 semaine, demande 6 par semaine, commande de 10 dès que la position <= 10.
    Y = np.full((1, 4), 6.0)
    r = inv.simulate(Y, np.full((4, 1), 10.0), np.array([10.0]), np.array([1]))
    assert r["end_stock"].tolist() == [[9, 3, 7, 1]]
    assert r["orders"].tolist() == [[0, 1, 0, 1]] and r["lost"].sum() == 0


def test_simulation_conserves_units():
    rng = np.random.default_rng(3)
    Y, L, Q = rng.poisson(9, (20, 40)).astype(float), rng.integers(1, 4, 20), np.full(20, 15.0)
    rop = np.full((40, 20), 20.0)
    r = inv.simulate(Y, rop, Q, L)
    start = np.rint(rop[0] + Q / 2)
    left = r["on_hand"] + r["arrivals_after"].sum(axis=1)
    np.testing.assert_allclose(start + r["orders"].sum(axis=1) * Q, (Y - r["lost"]).sum(axis=1) + left)
    assert (r["end_stock"] >= 0).all() and r["lost"].sum() > 0


def test_service_target_is_reached_when_the_formula_assumptions_hold(net, cfg):
    """Demande normale et stable : la couverture mesurée doit retomber sur 95 %."""
    rng = np.random.default_rng(5)
    idx = pd.MultiIndex.from_product([sorted(net["sku"]["sku"]), sorted(net["region"]["region"])], names=["sku", "region"])
    d = pd.DataFrame(np.rint(rng.normal(200, 30, (500, 200)).clip(0)), index=idx, columns=[str(i) for i in range(200)])
    got = plan.run_inventory(plan.run_forecast(d, net, cfg), net, cfg)["simulation"]["coverage"]
    assert got["measured"] == pytest.approx(0.95, abs=0.015)
    assert got["none"] == pytest.approx(0.50, abs=0.04)


def test_higher_service_means_more_safety_stock(net, cfg, demand):
    fr = plan.run_forecast(demand, net, cfg)
    low = plan.run_inventory(fr, net, cfg)
    cfg["inventory"]["service_level"] = 0.99
    high = plan.run_inventory(fr, net, cfg)
    assert (high["policy"]["safety_stock"] > low["policy"]["safety_stock"]).all()
    assert high["simulation"].loc["measured", "fill_rate"] >= low["simulation"].loc["measured", "fill_rate"]


# --- Réseau ----------------------------------------------------------------------
def tiny():
    """1 article de 1 kg, 1 source, 2 entrepôts, 2 régions : solution calculable à la main."""
    f = pd.DataFrame
    net = {"sku": f({"sku": ["K"], "unit_cost": [1.0], "weight_kg": [1.0]}),
           "source": f({"source": ["S"], "capacity_kg_week": [100.0], "prep_days": [7]}),
           "dc": f({"dc": ["D1", "D2"], "capacity_kg_week": [15.0, 50.0], "handling_cost_kg": [0.0, 0.0]}),
           "region": f({"region": ["R1", "R2"]}),
           "sourcing": f({"sku": ["K"], "source": ["S"], "purchase_cost": [1.0]}),
           "inbound_lane": f({"source": ["S", "S"], "dc": ["D1", "D2"], "cost_kg": [1.0, 1.0], "distance_km": [1, 1]}),
           "outbound_lane": f({"dc": ["D1", "D1", "D2", "D2"], "region": ["R1", "R2"] * 2,
                               "cost_kg": [1.0, 1.0, 2.0, 6.0], "distance_km": [1, 1, 2, 6]})}
    needs = pd.Series([10, 10], index=pd.MultiIndex.from_tuples([("K", "R1"), ("K", "R2")], names=["sku", "region"]))
    return needs, net, {"network": {"dc_capacity_multiplier": 1.0, "unmet_penalty": 1000.0}}


def test_optimum_by_hand():
    # D1 n'a que 15 kg : R2 (détour à +5) y passe en entier, R1 (détour à +1) cède 5 kg à D2.
    needs, net, cfg = tiny()
    best, rule = opt.optimise(needs, net, cfg, 1), opt.simple_rule(needs, net, cfg, 1)
    assert best["cost"]["total"] == pytest.approx(20 + 15 + 10)
    assert rule["cost"]["total"] == pytest.approx(20 + 10 + 5 + 30)     # la règle sert R1 d'abord
    assert best["usage"].set_index("node").loc["D1", "shadow_price"] == pytest.approx(1.0)


def test_shortage_is_reported_not_hidden():
    needs, net, cfg = tiny()
    net["dc"]["capacity_kg_week"] = [5.0, 5.0]
    r = opt.optimise(needs, net, cfg, 1)
    assert r["unmet"]["units"].sum() == pytest.approx(10)
    assert (r["usage"]["used_kg"] <= r["usage"]["capacity_kg"] + 1e-6).all()


def test_closed_network_delivers_nothing():
    needs, net, cfg = tiny()
    net["dc"]["capacity_kg_week"] = [0.0, 0.0]
    r = opt.optimise(needs, net, cfg, 1)
    assert r["unmet"]["units"].sum() == 20 and r["cost"]["total"] == 0
    assert opt.simple_rule(needs, net, cfg, 1)["unmet"]["units"].sum() == 20


def test_plan_is_feasible_and_never_worse_than_the_rule(net, cfg):
    rng = np.random.default_rng(9)
    idx = pd.MultiIndex.from_product([sorted(net["sku"]["sku"]), sorted(net["region"]["region"])], names=["sku", "region"])
    for scale in (90, 125):
        needs = pd.Series(rng.integers(0, 2 * scale, 500), index=idx)
        best, rule = opt.optimise(needs, net, cfg, 4), opt.simple_rule(needs, net, cfg, 4)
        sent = best["outbound"].groupby(["sku", "region"])["units"].sum()
        assert best["unmet"].empty and rule["unmet"].empty
        np.testing.assert_allclose(sent.reindex(idx, fill_value=0), needs, atol=1e-3)
        assert best["cost"]["total"] <= rule["cost"]["total"] + 1e-3
