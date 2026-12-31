"""Le tableau de bord, dans les deux langues. Sans data/planner.db, il s'ouvre sur la démonstration."""
import hashlib
import shutil
import subprocess
import sys

from streamlit.testing.v1 import AppTest

from conftest import ROOT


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
    values = next(d.value["Value of 1 more t"] for d in app.dataframe if "Value of 1 more t" in d.value)
    assert "Not enough capacity" in set(values) and set(values) <= {"Not enough capacity", "$0"}


def test_online_demo_says_sales_are_simulated(tmp_path):
    """Une copie sans données M5, comme sur Streamlit : bandeau visible, base jamais modifiée."""
    for name in ("app.py", "config.yaml"):
        shutil.copy(ROOT / name, tmp_path)
    shutil.copytree(ROOT / "planner", tmp_path / "planner")
    shutil.copytree(ROOT / "data/network", tmp_path / "data/network")
    shutil.copytree(ROOT / "data/demo", tmp_path / "data/demo")
    script = tmp_path / "check.py"
    script.write_text("""
from streamlit.testing.v1 import AppTest
for lang, word in (("fr", "simulées"), ("en", "simulated")):
    app = AppTest.from_file("app.py", default_timeout=60)
    app.query_params["lang"] = lang
    app.run()
    assert not app.exception and word in app.info[0].value and len(app.metric) == 4
    assert "M5" not in app.caption[-1].value and "M5" not in "".join(c.value for c in app.caption)
""")
    base = tmp_path / "data/demo/planner.db"
    before = hashlib.sha256(base.read_bytes()).hexdigest()
    done = subprocess.run([sys.executable, "check.py"], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    assert hashlib.sha256(base.read_bytes()).hexdigest() == before
