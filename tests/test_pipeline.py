from string import Formatter

import pandas as pd
import pytest

from planner import db, pipeline
from planner.i18n import TEXT, Lang

from conftest import ROOT


@pytest.fixture
def go(cfg, feed, tmp_path):
    con = db.connect(tmp_path / "t.db")
    yield lambda **k: pipeline.run_once(con, k.pop("cfg", cfg), k.pop("network", ROOT / "data/network"), feed, tmp_path / "out", **k), con, feed
    con.close()


def test_new_data_changes_results_and_same_data_does_not(go):
    run, con, _ = go
    a, b, again = run(), run(), run(new_data=False)
    assert a["hash"] != b["hash"] and b["summary"]["as_of"] > a["summary"]["as_of"]
    assert again["hash"] == b["hash"] and again["loaded"] is None
    assert all(ok for r in (a, b, again) for _, ok, _ in r["checks"])
    assert (b["folder"] / "report_en.html").stat().st_size > 20_000
    # La prévision de la 1re exécution a été confrontée aux 4 semaines reçues ensuite.
    weeks = con.execute("SELECT weeks FROM v_forecast_tracking WHERE run_id = 1").fetchone()
    assert weeks == (4,)


def test_results_do_not_depend_on_the_path_taken(go, tmp_path, cfg):
    """Charger période par période ou tout rejouer dans une base neuve : même empreinte."""
    run, _, feed = go
    run(); step = run()
    con = db.connect(tmp_path / "other.db")
    pipeline.run_once(con, cfg, ROOT / "data/network", feed, tmp_path / "o2")
    assert pipeline.run_once(con, cfg, ROOT / "data/network", feed, tmp_path / "o2")["hash"] == step["hash"]


@pytest.mark.parametrize("breakage, message", [
    (lambda d: d.assign(units=-1), "positifs"),
    (lambda d: d.iloc[1:], "manque des combinaisons"),
    (lambda d: pd.concat([d, d.iloc[:1]]), "double"),
    (lambda d: d.assign(sku="INCONNU"), "liste sku"),
    (lambda d: d.assign(week=(pd.to_datetime(d["week"]) + pd.Timedelta(weeks=1)).dt.strftime("%Y-%m-%d")), "consécutives"),
    (lambda d: d.drop(columns="units"), "colonnes"),
])
def test_bad_file_is_refused_and_nothing_is_saved(go, breakage, message):
    run, con, feed = go
    run()
    target = sorted(feed.glob("*.csv"))[1]
    good = target.read_text()
    breakage(pd.read_csv(target)).to_csv(target, index=False)
    before = con.execute("SELECT COUNT(*) FROM demand").fetchone()
    with pytest.raises(db.DataError, match=message):
        run()
    assert con.execute("SELECT COUNT(*) FROM demand").fetchone() == before
    assert con.execute("SELECT COUNT(*) FROM run").fetchone() == (1,)
    target.write_text(good)                              # fichier corrigé : la même période repart
    assert run()["loaded"] == target.name


def test_failed_check_saves_nothing(go, monkeypatch):
    run, con, _ = go
    run()
    monkeypatch.setattr(pipeline, "checks", lambda *a: [("k_capacity", False, None)])
    with pytest.raises(pipeline.CheckFailed):
        run()
    assert con.execute("SELECT COUNT(*) FROM run").fetchone() == (1,)
    assert con.execute("SELECT COUNT(*) FROM ingested_file").fetchone() == (1,)


def test_checks_catch_a_corrupted_plan(go, monkeypatch):
    run, _, _ = go
    real = pipeline.plan.compute

    def corrupted(*a):
        res = real(*a)
        res["plan"]["outbound"].loc[0, "units"] += 50
        return res
    monkeypatch.setattr(pipeline.plan, "compute", corrupted)
    with pytest.raises(pipeline.CheckFailed, match="livrée.*ressort"):
        run()


def test_edited_history_is_detected(go):
    run, _, feed = go
    run()
    first = sorted(feed.glob("*.csv"))[0]
    first.write_text(first.read_text() + "\n")
    with pytest.raises(db.DataError, match="changé"):
        run()


def test_network_edit_changes_the_plan_without_code(go, tmp_path):
    run, _, _ = go
    a = run()
    folder = tmp_path / "net"
    folder.mkdir()
    for f in (ROOT / "data/network").glob("*.csv"):
        (folder / f.name).write_text(f.read_text())
    dcs = pd.read_csv(folder / "dcs.csv")
    dcs["capacity_kg_week"] = (dcs["capacity_kg_week"] * [0.3, 1.3, 1.3]).round()
    dcs.to_csv(folder / "dcs.csv", index=False)
    assert run(new_data=False, network=folder)["hash"] != a["hash"]


def test_reports_exist_in_both_languages_with_the_same_figures(go):
    run, _, _ = go
    r = run()
    fr, en = ((r["folder"] / f"report_{c}.html").read_text() for c in ("fr", "en"))
    assert "Plan d'approvisionnement" in fr and "Replenishment plan" in en
    assert Lang("fr").money(r["summary"]["cost_plan"]) in fr and Lang("en").money(r["summary"]["cost_plan"]) in en


def test_every_text_has_both_languages_and_the_same_fields():
    fields = lambda s: sorted(f for _, f, _, _ in Formatter().parse(s) if f)
    for key, pair in TEXT.items():
        assert len(pair) == 2 and all(pair) and fields(pair[0]) == fields(pair[1]), key


def test_numbers_follow_the_language():
    assert Lang("en").money(-1234.5, 1) == "-$1,234.5" and Lang("en").money(5, sign=True) == "+$5"
    assert Lang("fr").money(1234.5, 1) == "1\u202f234,5\u202f$" and Lang("en").pct(0.337) == "33.7%"


def test_errors_are_translated():
    e = db.DataError("e_missing", f="x.csv")
    assert "manquantes" in str(e) and e.text(Lang("en")) == "x.csv: missing values"
    assert pipeline.CheckFailed(["k_cost"]).text(Lang("en")).startswith("Check failed")


@pytest.mark.parametrize("scale", [0.2, 0.0])
def test_run_completes_when_capacity_is_too_low(go, cfg, scale):
    run, _, _ = go
    cfg["network"]["dc_capacity_multiplier"] = scale
    r = run(cfg=cfg)
    assert r["summary"]["saving"] is None and r["summary"]["service_plan"] < 1
    page = (r["folder"] / "report_en.html").read_text()
    assert "no comparison" in page and "undelivered and reported" in page
    assert "Sites limiting deliveries" in page and "capacity would save about" not in page
