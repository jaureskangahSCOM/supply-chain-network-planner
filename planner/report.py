"""Rapport HTML autonome (français et anglais) et fichiers CSV d'une exécution."""
import base64
import html
import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .i18n import LANGS, Lang

INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE, SOFT = "#257de0", "#f47230", "#c2c2c2"
COSTS = ("purchase_premium", "inbound", "handling", "outbound", "total")


def _axes(w=8.4, h=3.0):
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=MUTED, length=0, labelsize=8.5)
    ax.set_axisbelow(True)
    return fig, ax


def _img(fig, alt: str) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return f'<img alt="{html.escape(alt)}" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def chart_accuracy(L: Lang, acc: pd.DataFrame, chosen: str) -> str:
    a = acc.sort_values("wape", ascending=False)
    fig, ax = _axes(h=2.6)
    ax.barh(range(len(a)), a["wape"] * 100, height=0.55, color=[BLUE if m == chosen else SOFT for m in a.index])
    ax.set_yticks(range(len(a)), [L("m_" + m) for m in a.index], color=INK)
    for i, v in enumerate(a["wape"]):
        ax.text(v * 100 + 0.5, i, L.pct(v), va="center", fontsize=8.5, color=INK)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    return _img(fig, L("alt_acc"))


def chart_demand(L: Lang, fr, H: int, last: int = 52) -> str:
    total = fr.Y.sum(axis=0)[-last:]
    future = fr.F[len(fr.weeks), :, :H].sum(axis=0)
    x = pd.to_datetime(fr.weeks[-last:])
    xf = pd.date_range(x[-1] + pd.Timedelta(weeks=1), periods=H, freq="7D")
    fig, ax = _axes()
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.plot(x, total, color=BLUE, lw=2, label=L("actual"))
    ax.plot(xf, future, color=ORANGE, lw=2, marker="o", ms=4, label=L("forecast"))
    ax.set_ylim(0, max(total.max(), future.max()) * 1.12)
    ax.yaxis.set_major_formatter(lambda v, _: L.num(v))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%m/%Y"))
    ax.set_ylabel(L("units_week"), color=MUTED, fontsize=8.5)
    ax.legend(frameon=False, fontsize=8.5, labelcolor=MUTED, loc="lower left", ncols=2)
    return _img(fig, L("alt_dem"))


def chart_capacity(L: Lang, usage: pd.DataFrame, names: dict) -> str:
    u = usage.iloc[::-1]
    share = (u["used_kg"] / u["capacity_kg"].where(u["capacity_kg"] > 0)).fillna(0) * 100
    fig, ax = _axes(h=2.5)
    ax.barh(range(len(u)), [100] * len(u), height=0.5, color="#efefef")
    ax.barh(range(len(u)), share, height=0.5, color=BLUE)
    ax.set_yticks(range(len(u)), [names[n] for n in u["node"]], color=INK)
    for i, (s, k, c) in enumerate(zip(share, u["used_kg"], u["capacity_kg"])):
        ax.text(102, i, L("tonnes", p=L.pct(s / 100, 0), a=L.num(k / 1000, 1), b=L.num(c / 1000, 1)), va="center", fontsize=8.5, color=INK)
    ax.set_xlim(0, 135)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    return _img(fig, L("alt_cap"))


def table(head: list, rows: list, strong: int | None = None) -> str:
    h = "".join(f"<th>{c}</th>" for c in head)
    b = "".join(f"<tr{' class=strong' if i == strong else ''}>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>"
                for i, r in enumerate(rows))
    return f"<div class=scroll><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>"


CSS = """
body{margin:0;background:#f9f9f9;color:#191919;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:920px;margin:auto;padding:32px 20px 64px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 8px}
p{margin:8px 0;max-width:72ch}.muted{color:#666}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:22px 0}
.tile,.card{background:#fff;border:1px solid #e7e7e7;border-radius:8px;padding:14px 16px}.tile b{display:block;font-size:25px;font-weight:600}
.tile span{color:#666;font-size:13px}.card{margin:12px 0}img{width:100%;height:auto;display:block}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}
th{color:#666;font-weight:500;text-align:right;padding:6px 8px;border-bottom:1px solid #c2c2c2}td{text-align:right;padding:6px 8px;border-bottom:1px solid #efefef}
th:first-child,td:first-child{text-align:left}.strong td{font-weight:600}.ok{color:#006c10}
"""


def write(folder: Path, res, net, cfg, s, digest, control, history, tracking, abc) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    policy = res["policy"].assign(abc=res["policy"].index.get_level_values("sku").map(abc))
    policy.round(2).to_csv(folder / "stock_policy.csv")
    res["plan"]["inbound"].round(2).to_csv(folder / "flows_source_dc.csv", index=False)
    res["plan"]["outbound"].round(2).to_csv(folder / "flows_dc_region.csv", index=False)
    res["forecast"].accuracy.round(4).to_csv(folder / "forecast_accuracy.csv")
    (folder / "summary.json").write_text(json.dumps(s | {"results_hash": digest}, indent=2, ensure_ascii=False))
    for code in LANGS:
        page = render(Lang(code), res, policy, net, cfg, s, digest, control, history, tracking)
        (folder / f"report_{code}.html").write_text(page, encoding="utf-8")


def render(L: Lang, res, policy, net, cfg, s, digest, control, history, tracking) -> str:
    num, pct, money = L.num, L.pct, L.money
    fr, plan, rule, H = res["forecast"], res["plan"], res["rule"], cfg["data"]["period_weeks"]
    names = {r.source: r.city for r in net["source"].itertuples()} | {r.dc: r.city for r in net["dc"].itertuples()} \
        | {r.region: f"{r.region} ({r.city})" for r in net["region"].itertuples()}
    chosen, level = fr.chosen, cfg["inventory"]["service_level"]
    acc = fr.accuracy.sort_values("wape")
    acc_rows = [(L("m_" + m), num(r.mae, 2), pct(r.wape), pct(r.mape), pct(r.bias)) for m, r in acc.iterrows()]
    sim_rows = [(L("r_" + k), pct(r.coverage), pct(r.fill_rate), pct(r.stockout_share), num(r.orders_per_week), money(r.stock_value))
                for k, r in res["simulation"].iterrows()]
    diff = lambda a, b: "–" if b == 0 or abs(a / b - 1) < 0.0005 else ("+" if a > b else "") + pct(a / b - 1)
    cost_rows = [(L("c_" + k), money(rule["cost"][k]), money(plan["cost"][k]), diff(plan["cost"][k], rule["cost"][k])) for k in COSTS]
    w = net["sku"].set_index("sku")["weight_kg"]
    kg = plan["outbound"].assign(kg=lambda d: d["units"] * d["sku"].map(w)).pivot_table(index="region", columns="dc", values="kg", aggfunc="sum")
    kg = kg.reindex(index=net["region"]["region"], columns=net["dc"]["dc"]).fillna(0)
    flow_rows = [(names[r], *(num(v) if v else "–" for v in row)) for r, row in zip(kg.index, kg.to_numpy())]
    urgent = policy[policy["on_hand"] + policy["in_transit"] <= policy["reorder_point"]].copy()
    urgent["value"] = urgent["planned_order"] * urgent.index.get_level_values("sku").map(net["sku"].set_index("sku")["unit_cost"])
    top_rows = [(i[0], i[1], r.abc, num(r.on_hand + r.in_transit), num(r.reorder_point), num(r.eoq), num(r.planned_order))
                for i, r in urgent.sort_values("value", ascending=False).head(12).iterrows()]
    hist_rows = []
    for r in history.itertuples():
        j = json.loads(r.summary_json)
        seen = pct(tracking.loc[r.run_id, "wape"]) if r.run_id in tracking.index else L("pending")
        hist_rows.append((L("run_no", n=r.run_id), j["as_of"], pct(j["wape"]), seen, num(j["units_to_ship"]),
                          money(j["cost_plan"]), pct(j["saving"]), r.results_hash))
    tight = plan["usage"][plan["usage"]["shadow_price"] > 1e-6]
    dual = " ".join(L("dual", s=names[r.node], m=money(1000 * r.shadow_price)) for r in tight.itertuples()) or L("no_dual")
    if len(plan["unmet"]):    # le prix dual reflète alors la pénalité fictive, pas une économie
        dual = L("dual_short", s=", ".join(names[n] for n in tight["node"]))
    verdict = L("hit") if res["simulation"].loc["measured", "coverage"] >= level else L("miss", p=pct(level, 0))
    head = lambda *keys: [L(k) for k in keys]
    title = f"{L('title')}, {s['as_of']}"
    tiles = [(money(s["cost_plan"]), L("t_cost", p=pct(s["saving"])) if s["saving"] is not None else L("t_cost_na")), (pct(s["service_plan"]), L("t_service", n=num(s["units_to_ship"]))),
             (pct(s["wape"]), L("t_wape", p=pct(s["wape_naive"]))), (pct(s["fill_rate"]), L("t_fill"))]
    body = f"""<h1>{title}</h1>
<p class=muted>{L("sub", d=s['as_of'], n=s['history_weeks'], h=H, x=digest)}</p>
<div class=tiles>{"".join(f"<div class=tile><b>{a}</b><span>{b}</span></div>" for a, b in tiles)}</div>
<h2>{L("h_forecast")}</h2>
<p>{L("p_forecast", m=L("m_" + chosen).lower(), n=cfg['forecast']['test_weeks'])}</p>
<div class=card>{chart_accuracy(L, fr.accuracy, chosen)}</div>
{table([*head("method", "mae"), "WAPE", "MAPE", L("bias")], acc_rows, list(acc.index).index(chosen))}
<p class=muted>{L("n_metrics")}</p>
<div class=card>{chart_demand(L, fr, H)}</div>
<h2>{L("h_stock")}</h2>
<p>{L("p_stock", p=pct(level, 0))} {verdict}</p>
{table(head("safety_stock", "coverage", "fill_rate", "stockout_weeks", "orders_week", "stock_value"), sim_rows, 2)}
<h2>{L("h_orders")}</h2>
<p>{L("p_orders", a=len(urgent), b=len(policy))}</p>
{table([*head("item", "region"), "ABC", *head("position", "rop"), "EOQ", L("to_order")], top_rows)}
<h2>{L("h_network")}</h2>
<p>{L("p_network")}</p>
{table(head("period_cost", "rule", "plan", "gap"), cost_rows, 4)}
<div class=card>{chart_capacity(L, plan['usage'], names)}</div><p>{dual}</p>
{table([L("kg_shipped"), *(names[d] for d in kg.columns)], flow_rows)}
<h2>{L("h_checks")}</h2>
{table(head("check", "result", "detail"), [(L(k), f'<span class=ok>✓ {L("passed")}</span>', d(L)) for k, _, d in control])}
<h2>{L("h_runs")}</h2>
<p>{L("p_runs")}</p>
{table(head("run", "data_to", "wape_test", "seen", "units", "cost", "saving", "hash"), hist_rows, len(hist_rows) - 1)}
<p class=muted>{L("foot")}</p>"""
    return (f"<!DOCTYPE html><html lang={L.code}><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            f"<title>{title}</title><style>{CSS}</style><main>{body}</main></html>")
