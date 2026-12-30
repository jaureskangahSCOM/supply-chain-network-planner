"""Programme linéaire : quel fournisseur, quel entrepôt, pour chaque article et chaque région.

Variables   x[article, source, entrepôt], y[article, entrepôt, région], manque[article, région] >= 0
Minimiser   surcoût d'achat + fret entrant + manutention + fret sortant + pénalité x manque
Sous        demande :   somme_entrepôts y + manque = commandes prévues par la politique de stock
            équilibre : tout ce qui entre dans un entrepôt en ressort, article par article
            capacité :  kg expédiés par source et kg traités par entrepôt
"""
import numpy as np
import pandas as pd
import pulp

from .i18n import UserError


def _inputs(net, cfg, weeks):
    cap = {"source": net["source"].set_index("source")["capacity_kg_week"] * weeks,
           "dc": net["dc"].set_index("dc")["capacity_kg_week"] * weeks * cfg["network"]["dc_capacity_multiplier"]}
    weight = net["sku"].set_index("sku")["weight_kg"]
    handling = net["dc"].set_index("dc")["handling_cost_kg"]
    s = net["sourcing"]
    premium = (s["purchase_cost"] - s.groupby("sku")["purchase_cost"].transform("min")).set_axis(
        pd.MultiIndex.from_frame(s[["sku", "source"]]))
    inb = net["inbound_lane"].set_index(["source", "dc"])["cost_kg"]
    out = net["outbound_lane"].set_index(["dc", "region"])["cost_kg"]
    return cap, weight, handling, premium, inb, out


def plan_cost(inbound, outbound, net, cfg, weeks) -> dict:
    """Coût recalculé depuis les flux (même calcul pour le plan optimisé et la règle simple)."""
    _, w, handling, premium, inb, out = _inputs(net, cfg, weeks)
    kg_in = inbound["units"] * inbound["sku"].map(w)
    kg_out = outbound["units"] * outbound["sku"].map(w)
    look = lambda s, df, cols: s.reindex(pd.MultiIndex.from_frame(df[cols])).to_numpy()
    cost = {"purchase_premium": float((inbound["units"] * look(premium, inbound, ["sku", "source"])).sum()),
            "inbound": float((kg_in * look(inb, inbound, ["source", "dc"])).sum()),
            "handling": float((kg_in * inbound["dc"].map(handling)).sum()),
            "outbound": float((kg_out * look(out, outbound, ["dc", "region"])).sum())}
    return cost | {"total": sum(cost.values())}


def optimise(needs: pd.Series, net: dict, cfg: dict, weeks: int) -> dict:
    """needs : unités à livrer, indexées par (article, région)."""
    cap, w, handling, premium, inb, out = _inputs(net, cfg, weeks)
    needs = needs[needs > 0]
    dcs, by_sku = list(cap["dc"].index), needs.groupby(level="sku")
    prob = pulp.LpProblem("reseau", pulp.LpMinimize)
    x, y, short = {}, {}, {}
    for sku, group in by_sku:
        for s in premium[sku].index:
            for d in dcs:
                x[sku, s, d] = pulp.LpVariable(f"x_{len(x)}", 0)
        for (_, r) in group.index:
            short[sku, r] = pulp.LpVariable(f"m_{len(short)}", 0)
            for d in dcs:
                y[sku, d, r] = pulp.LpVariable(f"y_{len(y)}", 0)
    prob += (pulp.lpSum(v * (premium[k, s] + w[k] * (inb[s, d] + handling[d])) for (k, s, d), v in x.items())
             + pulp.lpSum(v * w[k] * out[d, r] for (k, d, r), v in y.items())
             + cfg["network"]["unmet_penalty"] * pulp.lpSum(short.values()))
    for (k, r), q in needs.items():
        prob += pulp.lpSum(y[k, d, r] for d in dcs) + short[k, r] == float(q)
    for k, group in by_sku:
        for d in dcs:
            prob += (pulp.lpSum(x[k, s, d] for s in premium[k].index)
                     == pulp.lpSum(y[k, d, r] for _, r in group.index))
    caps = {}
    for s in cap["source"].index:
        caps["source", s] = pulp.LpConstraint(pulp.lpSum(v * w[k] for (k, s2, _), v in x.items() if s2 == s),
                                              pulp.LpConstraintLE, f"cap_{s}", float(cap["source"][s]))
    for d in dcs:
        caps["dc", d] = pulp.LpConstraint(pulp.lpSum(v * w[k] for (k, _, d2), v in x.items() if d2 == d),
                                          pulp.LpConstraintLE, f"cap_{d}", float(cap["dc"][d]))
    for c in caps.values():
        prob += c
    status = pulp.LpStatus[prob.solve(pulp.PULP_CBC_CMD(msg=False, threads=1))]
    if status != "Optimal":
        raise UserError("e_solver", x=status)

    def flows(var, cols):
        rows = [(*k, v.value()) for k, v in var.items() if v.value() > 1e-6]
        return pd.DataFrame(rows, columns=[*cols, "units"])

    inbound, outbound = flows(x, ["sku", "source", "dc"]), flows(y, ["sku", "dc", "region"])
    unmet = flows(short, ["sku", "region"])
    usage = []
    for (level, node), c in caps.items():
        col = "source" if level == "source" else "dc"
        f = inbound[inbound[col] == node]
        used = float((f["units"] * f["sku"].map(w)).sum())
        # Prix dual : économie obtenue avec un kg de capacité de plus.
        usage.append((level, node, used, float(cap[level][node]), max(0.0, -(c.pi or 0.0))))
    return {"inbound": inbound, "outbound": outbound, "unmet": unmet,
            "usage": pd.DataFrame(usage, columns=["level", "node", "used_kg", "capacity_kg", "shadow_price"]),
            "objective": pulp.value(prob.objective), "cost": plan_cost(inbound, outbound, net, cfg, weeks),
            "size": (len(prob.variables()), len(prob.constraints))}


def simple_rule(needs: pd.Series, net: dict, cfg: dict, weeks: int, landed: bool = True) -> dict:
    """Point de comparaison : entrepôt le plus proche, puis fournisseur le moins cher rendu à cet entrepôt.

    Même demande, mêmes capacités. Quand un site est plein, on passe au suivant.
    landed=False : variante naïve qui regarde seulement le prix d'achat et oublie le fret entrant.
    """
    cap, w, _, premium, inbound_cost, _ = _inputs(net, cfg, weeks)
    left = {k: v.astype(float).to_dict() for k, v in cap.items()}
    lanes = net["outbound_lane"].sort_values(["distance_km", "dc"])
    nearest = {r: g["dc"].tolist() for r, g in lanes.groupby("region")}
    suppliers = {(k, d): sorted(premium[k].index, key=lambda s: premium[k, s] + landed * w[k] * inbound_cost[s, d])
                 for k in premium.index.unique("sku") for d in cap["dc"].index}
    inb, out, unmet = [], [], []
    for (k, r), q in needs[needs > 0].sort_index(level=["region", "sku"]).items():
        for d in nearest[r]:
            for s in suppliers[k, d]:
                take = max(0.0, min(q, left["dc"][d] / w[k], left["source"][s] / w[k]))
                if take > 1e-9:
                    inb.append((k, s, d, take)); out.append((k, d, r, take))
                    left["dc"][d] -= take * w[k]; left["source"][s] -= take * w[k]
                    q -= take
        if q > 1e-6:
            unmet.append((k, r, q))
    inbound = pd.DataFrame(inb, columns=["sku", "source", "dc", "units"]).groupby(["sku", "source", "dc"], as_index=False).sum()
    outbound = pd.DataFrame(out, columns=["sku", "dc", "region", "units"]).groupby(["sku", "dc", "region"], as_index=False).sum()
    return {"inbound": inbound, "outbound": outbound, "cost": plan_cost(inbound, outbound, net, cfg, weeks),
            "unmet": pd.DataFrame(unmet, columns=["sku", "region", "units"])}
