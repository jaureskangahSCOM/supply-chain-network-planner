"""Tous les textes affichés, en français et en anglais, côte à côte.

L = Lang("en") ; L("cle", n=3) rend le texte ; L.num, L.pct et L.money suivent les usages de la langue.
"""
LANGS = ("fr", "en")

TEXT = {
    # Méthodes, stocks de sécurité, coûts
    "m_naive": ("Naïve (dernière semaine)", "Naïve (last week)"),
    "m_seasonal_naive": ("Naïve saisonnière (même semaine, an dernier)", "Seasonal naïve (same week last year)"),
    "m_moving_average": ("Moyenne mobile 8 semaines", "8-week moving average"),
    "m_ses": ("Lissage exponentiel simple", "Simple exponential smoothing"),
    "m_damped_trend": ("Lissage avec tendance amortie", "Damped trend smoothing"),
    "m_per_series": ("Meilleure méthode choisie article par article", "Best method picked item by item"),
    "r_none": ("Aucun", "None"),
    "r_textbook": ("Formule classique : z × σ hebdo × √P", "Textbook formula: z × weekly σ × √P"),
    "r_measured": ("Retenu : z × σ mesuré sur P semaines", "Used here: z × σ measured over P weeks"),
    "c_purchase_premium": ("Surcoût d'achat", "Purchase premium"),
    "c_inbound": ("Fret source → entrepôt", "Freight, source → warehouse"),
    "c_handling": ("Manutention", "Handling"),
    "c_outbound": ("Fret entrepôt → région", "Freight, warehouse → region"),
    "c_total": ("Total", "Total"),

    # Colonnes
    "method": ("Méthode", "Method"), "mae": ("MAE (unités)", "MAE (units)"), "bias": ("Biais", "Bias"),
    "safety_stock": ("Stock de sécurité", "Safety stock"), "coverage": ("Demande couverte", "Demand covered"),
    "fill_rate": ("Unités servies", "Units served"), "stockout_weeks": ("Semaines en rupture", "Weeks with a stockout"),
    "orders_week": ("Commandes / sem.", "Orders / week"), "stock_value": ("Valeur du stock", "Stock value"),
    "item": ("Article", "Item"), "region": ("Région", "Region"), "position": ("Stock + transit", "On hand + in transit"),
    "rop": ("Point de commande", "Reorder point"), "to_order": ("À commander", "To order"),
    "period_cost": ("Coût sur la période", "Cost for the period"), "rule": ("Règle simple", "Simple rule"),
    "plan": ("Plan optimisé", "Optimised plan"), "gap": ("Écart", "Difference"), "kg_shipped": ("kg livrés", "kg shipped"),
    "check": ("Contrôle", "Check"), "result": ("Résultat", "Result"), "detail": ("Détail", "Detail"), "passed": ("réussi", "passed"),
    "run": ("Exécution", "Run"), "data_to": ("Données jusqu'au", "Data up to"), "wape_test": ("WAPE test", "Test WAPE"),
    "seen": ("Erreur constatée", "Actual error"), "units": ("Unités", "Units"), "cost": ("Coût", "Cost"),
    "saving": ("Économie", "Saving"), "hash": ("Empreinte", "Fingerprint"), "pending": ("à venir", "pending"),
    "run_no": ("n° {n}", "#{n}"), "actual": ("Ventes réelles", "Actual sales"), "forecast": ("Prévision", "Forecast"),
    "units_week": ("Unités par semaine", "Units per week"), "tonnes": ("{p}  ({a} t sur {b} t)", "{p}  ({a} t of {b} t)"),

    # Rapport
    "title": ("Plan d'approvisionnement", "Replenishment plan"),
    "sub": ("Demande connue jusqu'à la semaine du {d} ({n} semaines). Plan pour les {h} semaines suivantes. Empreinte {x}.",
            "Demand known up to the week of {d} ({n} weeks). Plan for the next {h} weeks. Fingerprint {x}."),
    "t_cost": ("coût logistique du plan, {p} sous la règle simple", "logistics cost of the plan, {p} below the simple rule"),
    "t_cost_na": ("coût logistique du plan ; pas de comparaison, la capacité ne suffit pas à tout livrer",
                  "logistics cost of the plan; no comparison, as capacity is too low to deliver everything"),
    "t_service": ("des {n} unités à livrer sont couvertes par le plan", "of the {n} units to ship are covered by the plan"),
    "t_wape": ("d'erreur de prévision (WAPE), contre {p} pour la méthode naïve", "forecast error (WAPE), versus {p} for the naïve method"),
    "t_fill": ("de la demande servie dans la simulation de stock", "of demand served in the inventory simulation"),
    "h_forecast": ("1. Prévision", "1. Forecast"),
    "p_forecast": ("Méthode retenue : <b>{m}</b>, choisie avant les {n} semaines de test. Les erreurs ci-dessous portent sur ces semaines.",
                   "Selected method: <b>{m}</b>, chosen before the {n} test weeks. The errors below are measured on those weeks."),
    "n_metrics": ("Le MAPE exclut les semaines sans vente, où il ne se calcule pas. Le WAPE divise l'erreur totale par les ventes totales. Un biais positif signifie que l'on prévoit trop.",
                  "MAPE leaves out weeks with no sales, where it is undefined. WAPE divides total error by total sales. A positive bias means over-forecasting."),
    "h_stock": ("2. Politique de stock", "2. Inventory policy"),
    "p_stock": ("Trois stocks de sécurité, rejoués sur les mêmes semaines de test. « Demande couverte » est la part des moments où le point de commande suffisait jusqu'à l'arrivée de la commande suivante : c'est la mesure à comparer à la cible de {p}.",
                "Three safety stocks, replayed on the same test weeks. “Demand covered” is how often the reorder point was enough to last until the next order arrived. Compare it with the {p} target."),
    "hit": ("La cible est atteinte.", "The target is met."),
    "miss": ("La cible de {p} n'est pas atteinte. Deux causes probables : les ventes réelles ont plus de pointes que la loi normale utilisée dans la formule, et σ est estimé sur un historique court.",
             "The {p} target is not met. Two likely causes: real sales have more spikes than the normal distribution in the formula assumes, and σ is estimated from a short history."),
    "h_orders": ("Commandes à passer en premier", "Orders to place first"),
    "p_orders": ("{a} couples article-région sur {b} sont déjà sous leur point de commande. Les 12 plus importants en valeur :",
                 "{a} of {b} item-region pairs are already at or below their reorder point. The 12 largest by value:"),
    "h_network": ("3. Réseau", "3. Network"),
    "p_network": ("La règle simple envoie chaque région vers l'entrepôt le plus proche, puis choisit le fournisseur le moins cher rendu à cet entrepôt.",
                  "The simple rule serves each region from its nearest warehouse, then picks the supplier with the lowest cost delivered to that warehouse."),
    "dual": ("{s} est saturé : 1 000 kg de capacité en plus feraient économiser environ {m} sur la période, tant que le plan garde la même structure.",
             "{s} is full: another 1,000 kg of capacity would save about {m} over the period, as long as the plan keeps the same structure."),
    "no_dual": ("Aucun site n'est saturé : ajouter de la capacité ne ferait rien économiser. Dans ce cas, la règle simple est souvent déjà la meilleure.",
                "No site is full, so extra capacity would save nothing. In that case the simple rule is often already the best plan."),
    "dual_short": ("La capacité ne suffit pas à tout livrer. Sites qui limitent les livraisons : {s}. La valeur d'une capacité supplémentaire n'est pas chiffrée, car elle dépendrait d'une pénalité fictive.",
                   "Capacity is too low to deliver everything. Sites limiting deliveries: {s}. The value of extra capacity is not shown because it would depend on an artificial penalty."),
    "h_checks": ("4. Contrôles", "4. Checks"), "h_runs": ("5. Exécutions", "5. Runs"),
    "p_runs": ("« Erreur constatée » compare la prévision de chaque exécution aux ventes reçues ensuite.",
               "“Actual error” compares each run's forecast with the sales received afterwards."),
    "foot": ("Les ventes viennent de M5 (Walmart). Le réseau, les coûts, les poids, les délais et le stock de départ sont simulés.",
             "Sales come from M5 (Walmart). The network, costs, weights, lead times and opening stock are simulated."),
    "alt_acc": ("Erreur WAPE par méthode", "WAPE by method"), "alt_cap": ("Capacité utilisée par site", "Capacity used by site"),
    "alt_dem": ("Demande hebdomadaire totale et prévision", "Total weekly demand and forecast"),

    # Contrôles
    "k_demand": ("Chaque commande prévue est livrée", "Every planned order is delivered"),
    "k_balance": ("Tout ce qui entre dans un entrepôt en ressort", "Everything that enters a warehouse leaves it"),
    "k_capacity": ("Aucune capacité dépassée", "No capacity is exceeded"),
    "k_cost": ("Coût recalculé en SQL = coût du solveur", "Cost recomputed in SQL = solver cost"),
    "k_rule": ("Le plan optimisé ne coûte pas plus que la règle simple", "The optimised plan costs no more than the simple rule"),
    "d_none": ("aucun manque", "no shortage"),
    "d_unmet": ("capacité insuffisante : {n} unités non livrées, signalées", "not enough capacity: {n} units undelivered and reported"),
    "d_balance": ("écart maximal {n} unité", "largest gap {n} units"), "d_capacity": ("marge minimale {n} kg", "smallest margin {n} kg"),
    "d_cost": ("{a} et {b}", "{a} and {b}"), "d_same": ("comparaison à service égal", "compared at equal service"),
    "d_diff": ("non comparable : livraisons différentes", "not comparable: deliveries differ"),

    # Erreurs
    "e_supplier": ("Articles sans fournisseur : {x}", "Items without a supplier: {x}"),
    "e_changed": ("{f} a changé depuis son chargement. Relancer avec --reset pour repartir de zéro.", "{f} has changed since it was loaded. Run again with --reset to start over."),
    "e_columns": ("{f} : colonnes attendues sku, region, week, units", "{f}: expected columns sku, region, week, units"),
    "e_missing": ("{f} : valeurs manquantes", "{f}: missing values"),
    "e_units": ("{f} : les quantités doivent être des entiers positifs ou nuls", "{f}: units must be whole numbers, zero or more"),
    "e_list": ("{f} : liste {c} différente du réseau ({a} inconnus, {b} absents)", "{f}: {c} list does not match the network ({a} unknown, {b} missing)"),
    "e_duplicate": ("{f} : lignes en double", "{f}: duplicate rows"),
    "e_grid": ("{f} : il manque des combinaisons article-région-semaine", "{f}: some item-region-week combinations are missing"),
    "e_weeks": ("{f} : semaines non consécutives (dernière semaine connue : {d})", "{f}: weeks are not consecutive (last known week: {d})"),
    "e_nofeed": ("Aucun fichier de demande dans {x}. Lancer d'abord scripts/prepare_data.py.", "No demand file in {x}. Run scripts/prepare_data.py first."),
    "e_solver": ("Optimisation non résolue : {x}", "Optimisation not solved: {x}"),
    "e_history": ("Historique trop court : {n} semaines", "History too short: {n} weeks"),
    "e_check": ("Contrôle échoué, rien n'a été enregistré : {x}", "Check failed, nothing was saved: {x}"),

    # Terminal
    "o_run": ("Exécution n° {n} ({s} s)", "Run #{n} ({s} s)"),
    "o_data": ("Données    {f} ; connues jusqu'au {d} ; {n} période(s) en attente", "Data       {f}; known up to {d}; {n} period(s) waiting"),
    "o_none": ("aucune nouvelle", "nothing new"),
    "o_forecast": ("Prévision  WAPE {a} (naïve {b}), méthode {m}", "Forecast   WAPE {a} (naïve {b}), method {m}"),
    "o_stock": ("Stock      demande couverte {a}, unités servies {b}", "Inventory  demand covered {a}, units served {b}"),
    "o_network": ("Réseau     {a} (règle simple {b}, économie {c})", "Network    {a} (simple rule {b}, saving {c})"),
    "o_checks": ("Contrôles  {n} réussis ; empreinte {x}", "Checks     {n} passed; fingerprint {x}"),
    "o_report": ("Rapport    {f}", "Report     {f}"), "o_stop": ("ARRÊT : {x}", "STOPPED: {x}"),

    # Tableau de bord
    "a_empty": ("Aucune exécution. Lancer d'abord : python run_pipeline.py", "No run yet. Start with: python run_pipeline.py"),
    "a_busy": ("Calcul en cours…", "Calculating…"), "a_scenario": ("Scénario", "Scenario"),
    "a_level": ("Niveau de service visé (%)", "Target service level (%)"), "a_freight": ("Coût du transport (% de la base)", "Freight cost (% of base)"),
    "a_capacity": ("Capacité des entrepôts (%)", "Warehouse capacity (%)"), "a_closed": ("0 = entrepôt fermé", "0 = warehouse closed"),
    "a_safe": ("Ces réglages ne modifient ni la base ni config.yaml.", "These settings change neither the database nor config.yaml."),
    "a_sub": ("Ventes réelles M5 jusqu'à la semaine du {d}. Réseau, coûts et stock de départ simulés. Écarts calculés face aux réglages de base.",
              "Real M5 sales up to the week of {d}. Network, costs and opening stock are simulated. Changes are measured against the base settings."),
    "a_sub_demo": ("Ventes simulées jusqu'à la semaine du {d}. Réseau, coûts et stock de départ simulés. Écarts calculés face aux réglages de base.",
                   "Simulated sales up to the week of {d}. Network, costs and opening stock are simulated too. Changes are measured against the base settings."),
    "a_demo": ("**Version de démonstration : les ventes sont simulées.** Les règles de Kaggle interdisent de publier les ventes M5. "
               "Les calculs sont les mêmes, mais les chiffres diffèrent de ceux du projet. [Voir les résultats sur les ventes réelles]({u})",
               "**Demo version: sales are simulated.** Kaggle's rules do not allow the M5 sales to be published. "
               "The calculations are the same, but the figures differ from the project's. [See the results on real sales]({u})"),
    "a_cost": ("Coût logistique, {h} semaines", "Logistics cost, {h} weeks"), "a_service": ("Commandes livrables", "Orders deliverable"),
    "a_stock": ("Stock moyen simulé", "Average simulated stock"), "a_fill": ("Unités servies (simulation)", "Units served (simulation)"),
    "a_points": ("{x} pt", "{x} pts"),
    "a_short": ("La capacité ne suffit pas : {n} unités ne peuvent pas être livrées. Le coût affiché ne couvre que les unités livrées.",
                "Not enough capacity: {n} units cannot be delivered. The cost shown covers delivered units only."),
    "a_t1": ("Prévision", "Forecast"), "a_t2": ("Stock", "Inventory"), "a_t3": ("Réseau", "Network"), "a_t4": ("Exécutions", "Runs"),
    "a_onestep": ("Prévue une semaine avant (test)", "Forecast one week ahead (test)"),
    "a_h_acc": ("Erreur sur les {n} semaines de test, toutes séries", "Error over the {n} test weeks, all series"),
    "a_kept": ("{m} (retenue)", "{m} (selected)"),
    "a_h_stock": ("Trois stocks de sécurité, rejoués sur les semaines de test", "Three safety stocks, replayed on the test weeks"),
    "a_target": ("« Demande couverte » se compare à la cible de {p}.", "Compare “Demand covered” with the {p} target."),
    "a_abc": ("Classes ABC", "ABC classes"), "a_only": ("Seulement les articles à commander", "Only items to order"),
    "a_f_week": ("Prévision / sem.", "Forecast / week"), "a_lead": ("Délai (sem.)", "Lead time (weeks)"),
    "a_onhand": ("En stock", "On hand"), "a_transit": ("En transit", "In transit"),
    "a_h_cost": ("Coût face à la règle simple", "Cost versus the simple rule"),
    "a_h_cap": ("Capacité utilisée", "Capacity used"), "a_site": ("Site", "Site"), "a_used": ("Utilisé (t)", "Used (t)"),
    "a_cap": ("Capacité (t)", "Capacity (t)"), "a_value": ("Valeur de 1 t de plus", "Value of 1 more t"),
    "a_full": ("Une valeur supérieure à zéro signale un site saturé.", "A value above zero means the site is full."),
    "a_lacking": ("Capacité insuffisante", "Not enough capacity"),
    "a_full_short": ("Tant que des commandes restent non livrées, la valeur d'une tonne de plus n'est pas chiffrée pour les sites saturés.",
                     "While orders remain undelivered, the value of one more tonne is not shown for full sites."),
    "a_h_flow": ("Flux entrepôt → région (kg)", "Warehouse → region flows (kg)"),
    "a_proof": ("Mêmes données et mêmes réglages : même empreinte. Nouvelle période : nouvelle empreinte.",
                "Same data and same settings: same fingerprint. New period: new fingerprint."),
}


class Lang:
    def __init__(self, code: str = "fr"):
        self.code, self._i = code, LANGS.index(code)

    def __call__(self, key: str, **values) -> str:
        text = TEXT[key][self._i]
        return text.format(**values) if values else text

    def num(self, v, d: int = 0, sign: bool = False) -> str:
        text = f"{v:{'+' if sign else ''},.{d}f}"
        return text if self.code == "en" else text.replace(",", "\u202f").replace(".", ",")

    def pct(self, v, d: int = 1) -> str:
        if v is None:
            return "–"
        return self.num(100 * v, d) + ("%" if self.code == "en" else "\u202f%")

    def money(self, v, d: int = 0, sign: bool = False) -> str:
        if self.code == "fr":
            return self.num(v, d, sign) + "\u202f$"
        return ("-" if v < 0 else "+" if sign else "") + "$" + self.num(abs(v), d)


class UserError(Exception):
    """Erreur destinée à l'utilisateur, lisible dans les deux langues."""

    def __init__(self, key: str, **values):
        self.key, self.values = key, values
        super().__init__(self.text(Lang("fr")))

    def text(self, L: Lang) -> str:
        return L(self.key, **self.values)
