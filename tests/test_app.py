"""Le tableau de bord, dans les deux langues. Sauté tant qu'aucune exécution n'existe."""
import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT

pytestmark = pytest.mark.skipif(not (ROOT / "data/planner.db").exists(), reason="lancer d'abord run_pipeline.py")


def test_switching_language_keeps_the_scenario():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not app.exception and app.title[0].value == "Plan d'approvisionnement"
    app.slider(key="cap_DC_FRESNO").set_value(0).run()
    french = app.metric[0].delta
    app.radio(key="lang").set_value("en").run()
    assert not app.exception and app.title[0].value == "Replenishment plan"
    assert app.slider(key="cap_DC_FRESNO").value == 0
    digits = lambda t: "".join(c for c in t if c.isdigit())
    assert french and digits(app.metric[0].delta) == digits(french)
    assert [t.label for t in app.tabs] == ["Forecast", "Inventory", "Network", "Runs"]
    for dc in ("DC_DALLAS", "DC_JOLIET"):
        app.slider(key=f"cap_{dc}").set_value(0)
    app.run()
    assert not app.exception and "cannot be delivered" in app.warning[0].value
