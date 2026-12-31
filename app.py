"""Tableau de bord : streamlit run app.py. Les réglages recalculent tout, sans toucher à la base."""
import copy
import json
import sqlite3

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from planner import db, pipeline, plan
from planner.i18n import LANGS, Lang
from planner.report import BLUE, COSTS, ORANGE

SOFT = "#9c9c9c"
code = st.query_params.get("lang", "fr")                 # lien direct : http://localhost:8501/?lang=en
code = code if code in LANGS else "fr"
st.set_page_config(page_title=Lang(code)("title"), layout="wide")
with st.sidebar:
    code = st.radio("Langue / Language", LANGS, index=LANGS.index(code), horizontal=True,
                    format_func={"fr": "Français", "en": "English"}.get, key="lang")
st.query_params["lang"] = code
L = Lang(code)
num, pct, money = L.num, L.pct, L.money
path = pipeline.ROOT / "data/planner.db"
demo = not path.exists()                                # en ligne : ventes simulées, car M5 ne peut pas être publié
if demo:
    path = pipeline.ROOT / "data/demo/planner.db"
# Lecture seule : plusieurs visiteurs partagent la même base.
con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True) if path.exists() else None
runs = pd.read_sql("SELECT * FROM run ORDER BY run_id", con) if con else pd.DataFrame()
if runs.empty:
    st.info(L("a_empty"))
    st.stop()
demand = db.demand_matrix(con)
tracking = pd.read_sql("SELECT * FROM v_forecast_tracking", con).set_index("run_id")
abc = db.abc_classes(con, pipeline.load_config()["inventory"]["abc"])
con.close()
base_cfg = pipeline.load_config()
H = base_cfg["data"]["period_weeks"]


@st.cache_data(show_spinner=L("a_busy"), max_entries=30)
def compute(as_of: str, cfg: dict, capacity: dict, net_stamp: tuple, _demand):
    net = db.read_network(pipeline.ROOT / "data/network", cfg)
    net["dc"]["capacity_kg_week"] *= net["dc"]["dc"].map(capacity)
    return plan.compute(_demand, net, cfg), net


with st.sidebar:
    st.header(L("a_scenario"))
    level = st.slider(L("a_level"), 80, 99, round(100 * base_cfg["inventory"]["service_level"]), key="level")
    freight = st.slider(L("a_freight"), 50, 200, 100, step=10, key="freight")
    st.subheader(L("a_capacity"))
    dcs = pd.read_csv(pipeline.ROOT / "data/network/dcs.csv")
    capacity = {r.dc: st.slider(r.city, 0, 200, 100, step=10, help=L("a_closed"), key=f"cap_{r.dc}") / 100 for r in dcs.itertuples()}
    st.caption(L("a_safe"))

cfg = copy.deepcopy(base_cfg)
cfg["inventory"]["service_level"] = level / 100
cfg["network"]["freight_multiplier"] *= freight / 100
stamp = tuple(f.stat().st_mtime for f in sorted((pipeline.ROOT / "data/network").glob("*.csv")))
as_of = demand.columns[-1]
ref, _ = compute(as_of, base_cfg, {d: 1.0 for d in capacity}, stamp, demand)
res, net = compute(as_of, cfg, capacity, stamp, demand)
s, s0 = pipeline.summarise(res, as_of), pipeline.summarise(ref, as_of)
city = dict(zip(net["dc"]["dc"], net["dc"]["city"])) | dict(zip(net["source"]["source"], net["source"]["city"])) \
    | {r.region: f"{r.region} ({r.city})" for r in net["region"].itertuples()}

st.title(L("title"))
if demo:
    st.info(L("a_demo", u="https://github.com/jaureskangahSCOM/supply-chain-network-planner" + ("/blob/main/README.fr.md" if code == "fr" else "#readme")))
st.caption(L("a_sub_demo" if demo else "a_sub", d=as_of))


def tile(col, label, value, delta, text, inverse=False):
    col.metric(label, value, text if abs(delta) > 1e-9 else None, delta_color="inverse" if inverse else "normal")


a, b, c, d = st.columns(4)
delta = s["cost_plan"] - s0["cost_plan"]
tile(a, L("a_cost", h=H), money(s["cost_plan"]), round(delta), money(delta, sign=True), True)
delta = s["service_plan"] - s0["service_plan"]
tile(b, L("a_service"), pct(s["service_plan"]), round(delta, 5), L("a_points", x=num(100 * delta, 1, True)))
value = res["simulation"].loc["measured", "stock_value"]
delta = value - ref["simulation"].loc["measured", "stock_value"]
tile(c, L("a_stock"), money(value), round(delta), money(delta, sign=True), True)
delta = s["fill_rate"] - s0["fill_rate"]
tile(d, L("a_fill"), pct(s["fill_rate"]), round(delta, 5), L("a_points", x=num(100 * delta, 1, True)))
if s["service_plan"] < 0.99999:
    st.warning(L("a_short", n=num(res["plan"]["unmet"]["units"].sum())))

layout = dict(margin=dict(l=0, r=0, t=10, b=0), height=340, hovermode="x unified", separators=", " if code == "fr" else ".,",
              legend=dict(orientation="h", y=-0.15))
t1, t2, t3, t4 = st.tabs([L("a_t1"), L("a_t2"), L("a_t3"), L("a_t4")])
fr = res["forecast"]
with t1:
    x, y = st.columns(2)
    sku = x.selectbox(L("item"), sorted(fr.index.unique("sku")), key="sku")
    region = y.selectbox(L("region"), list(net["region"]["region"]), format_func=city.get, key="region")
    i = fr.index.get_loc((sku, region))
    T, start = len(fr.weeks), fr.split
    future = pipeline.next_weeks(as_of, H)
    fig = go.Figure(layout=layout)
    fig.add_scatter(x=fr.weeks, y=fr.Y[i], name=L("actual"), line=dict(color=BLUE, width=2))
    fig.add_scatter(x=fr.weeks[start:], y=fr.F[start:T, i, 0], name=L("a_onestep"), line=dict(color=SOFT, width=2))
    fig.add_scatter(x=future, y=fr.F[T, i, :H], name=L("forecast"), mode="lines+markers", line=dict(color=ORANGE, width=2))
    fig.update_yaxes(title=L("units_week"), rangemode="tozero")
    fig.update_traces(hovertemplate="%{y:,.0f}")
    st.plotly_chart(fig, width="stretch")
    st.subheader(L("a_h_acc", n=cfg["forecast"]["test_weeks"]))
    acc = fr.accuracy.sort_values("wape")
    st.dataframe(pd.DataFrame({L("method"): [L("a_kept", m=L("m_" + m)) if m == fr.chosen else L("m_" + m) for m in acc.index],
                               L("mae"): acc["mae"].map(lambda v: num(v, 2)), "WAPE": acc["wape"].map(pct),
                               "MAPE": acc["mape"].map(pct), L("bias"): acc["bias"].map(pct)}), hide_index=True, width="stretch")
with t2:
    st.subheader(L("a_h_stock"))
    sim = res["simulation"]
    st.dataframe(pd.DataFrame({L("safety_stock"): [L("r_" + k) for k in sim.index], L("coverage"): sim["coverage"].map(pct),
                               L("fill_rate"): sim["fill_rate"].map(pct), L("stockout_weeks"): sim["stockout_share"].map(pct),
                               L("stock_value"): sim["stock_value"].map(money)}), hide_index=True, width="stretch")
    st.caption(L("a_target", p=pct(level / 100, 0)))
    p = res["policy"].reset_index()
    p.insert(2, "abc", p["sku"].map(abc))
    classes = st.multiselect(L("a_abc"), ["A", "B", "C"], ["A", "B", "C"], key="abc")
    only = st.checkbox(L("a_only"), True, key="only")
    p = p[p["abc"].isin(classes) & ((p["planned_order"] > 0) | (not only))]
    show = p[["sku", "region", "abc", "weekly_forecast", "lead_weeks", "safety_stock", "reorder_point", "eoq", "on_hand", "in_transit", "planned_order"]].round(0)
    show.columns = [L("item"), L("region"), "ABC", L("a_f_week"), L("a_lead"), L("safety_stock"), L("rop"), "EOQ", L("a_onhand"), L("a_transit"), L("to_order")]
    st.dataframe(show, hide_index=True, width="stretch")
with t3:
    x, y = st.columns(2)
    with x:
        st.subheader(L("a_h_cost"))
        st.dataframe(pd.DataFrame({"": [L("c_" + k) for k in COSTS], L("rule"): [money(res["rule"]["cost"][k]) for k in COSTS],
                                   L("plan"): [money(res["plan"]["cost"][k]) for k in COSTS]}), hide_index=True, width="stretch")
        st.caption(L("p_network"))
    with y:
        st.subheader(L("a_h_cap"))
        u = res["plan"]["usage"]
        # En cas de manque, le prix dual reflète la pénalité fictive des unités non livrées, pas une économie.
        lacking = len(res["plan"]["unmet"]) > 0
        value = lambda v: L("a_lacking") if lacking and v > 1e-6 else money(1000 * v)
        st.dataframe(pd.DataFrame({L("a_site"): u["node"].map(city), L("a_used"): (u["used_kg"] / 1000).map(lambda v: num(v, 1)),
                                   L("a_cap"): (u["capacity_kg"] / 1000).map(lambda v: num(v, 1)),
                                   L("a_value"): u["shadow_price"].map(value)}), hide_index=True, width="stretch")
        st.caption(L("a_full_short" if lacking else "a_full"))
    st.subheader(L("a_h_flow"))
    w = net["sku"].set_index("sku")["weight_kg"]
    out = res["plan"]["outbound"]
    kg = out.assign(kg=out["units"] * out["sku"].map(w)).pivot_table(index="region", columns="dc", values="kg", aggfunc="sum")
    kg = kg.reindex(index=net["region"]["region"], columns=net["dc"]["dc"]).fillna(0)
    fig = go.Figure(layout=layout | dict(barmode="stack", hovermode="closest"))
    for dc, color in zip(kg.columns, [BLUE, ORANGE, "#00b894"]):
        fig.add_bar(y=[city[r] for r in kg.index], x=kg[dc], name=city[dc], orientation="h", width=0.55,
                    marker=dict(color=color, line=dict(color="white", width=2)), hovertemplate="%{y} : %{x:,.0f} kg<extra>" + city[dc] + "</extra>")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch")
with t4:
    rows = []
    for r in runs.itertuples():
        j = json.loads(r.summary_json)
        seen = pct(tracking.loc[r.run_id, "wape"]) if r.run_id in tracking.index else L("pending")
        rows.append((r.run_id, j["as_of"], pct(j["wape"]), seen, num(j["units_to_ship"]), money(j["cost_plan"]), pct(j["saving"]), r.results_hash))
    st.dataframe(pd.DataFrame(rows, columns=[L(k) for k in ("run", "data_to", "wape_test", "seen", "units", "cost", "saving", "hash")]),
                 hide_index=True, width="stretch")
    st.caption(L("a_proof"))
