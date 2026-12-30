"""Données fabriquées : les tests tournent sans M5."""
import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from planner import db, pipeline  # noqa: E402


@pytest.fixture
def cfg():
    return copy.deepcopy(pipeline.load_config())


@pytest.fixture
def net(cfg):
    return db.read_network(ROOT / "data/network", cfg)


@pytest.fixture
def demand(net):
    rng = np.random.default_rng(1)
    idx = pd.MultiIndex.from_product([sorted(net["sku"]["sku"]), sorted(net["region"]["region"])], names=["sku", "region"])
    weeks = pd.date_range("2020-01-04", periods=116, freq="7D").strftime("%Y-%m-%d")
    mean = rng.gamma(2, 12, len(idx))[:, None]
    return pd.DataFrame(rng.poisson(mean, (len(idx), len(weeks))), index=idx, columns=pd.Index(weeks, name="week"))


@pytest.fixture
def feed(tmp_path, demand):
    folder = tmp_path / "feed"
    folder.mkdir()
    for a, b in [(0, 104), (104, 108), (108, 112)]:
        part = demand.iloc[:, a:b]
        part.stack().rename("units").reset_index().to_csv(folder / f"demand_{part.columns[-1]}.csv", index=False)
    return folder
