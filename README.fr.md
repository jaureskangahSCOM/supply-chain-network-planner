# Supply Chain Network Planner

[English](README.md) · **Français**

**Une commande, quatre décisions liées :** prévoir la demande, fixer le stock, choisir les routes, publier le rapport.

**[Essayer le tableau de bord en ligne](https://supply-chain-network-planner.streamlit.app/?lang=fr)** (sans compte). Il utilise des ventes simulées, car les règles de Kaggle interdisent de publier les données M5. Si l'application est en veille, réveille-la et attends environ une minute.

```
ventes (CSV) → SQLite → prévision → politique de stock → programme linéaire → rapport HTML + CSV
                             └ son erreur fixe le        └ ses commandes deviennent
                               stock de sécurité           les livraisons à organiser
```

50 articles, 10 régions, 3 entrepôts, 3 sources. Les ventes sont réelles (M5, Walmart). **Le réseau est simulé** : M5 ne contient ni entrepôts, ni transport, ni délais.

![Tableau de bord : fermer l'entrepôt de Fresno double le coût logistique et le plan fait passer les livraisons par Dallas et Joliet](docs/images/dashboard_fr.png)

*Et si l'entrepôt de Fresno fermait ? Le coût logistique double, de 21 180 $ à 42 695 $, mais toutes les commandes restent livrables par Dallas et Joliet.*

## Résultats sur 14 périodes de 4 semaines

| Question | Résultat |
|---|---|
| La prévision bat-elle la référence ? | WAPE moyen de 33,7 %, contre 37,9 % pour la méthode naïve ; meilleure sur les 14 périodes |
| L'erreur annoncée est-elle confirmée ensuite ? | WAPE de 26,8 % à 39,2 % sur les ventes reçues après chaque prévision |
| Le stock protège-t-il assez ? | 99,1 % des unités servies en simulation. Demande couverte : 93,4 % en moyenne, **sous la cible de 95 %** |
| L'optimisation fait-elle économiser ? | 4,1 % face à une règle simple mais sérieuse, de 0 à 7,4 % selon la période |

L'économie est nulle quand aucun entrepôt n'est saturé : le plus proche est alors déjà le meilleur choix. Face à une règle qui oublierait le fret entrant, elle atteindrait 18,9 %, mais ce serait un point de comparaison trop facile.

Les pourcentages d'économie dépendent des coûts simulés. Ils montrent que la méthode fonctionne, pas ce qu'une vraie entreprise gagnerait.

## Démarrer

Il faut Python 3.11 et deux fichiers de [M5 Forecasting](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data), à placer dans `data/raw/` : `sales_train_evaluation.csv` et `calendar.csv`. Ils ne sont pas inclus dans ce dépôt : les règles de Kaggle l'interdisent.

Pour voir le tableau de bord sans M5, saute les deux commandes de données ci-dessous et lance `streamlit run app.py`. Il s'ouvre alors sur des **ventes simulées** : ses chiffres diffèrent de ceux ci-dessus.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/prepare_data.py     # une seule fois
python run_pipeline.py             # à relancer autant de fois que voulu
streamlit run app.py               # tableau de bord
```

| Commande | Effet |
|---|---|
| `python run_pipeline.py` | Charge la période suivante et recalcule tout |
| `python run_pipeline.py --lang en` | Affiche le résultat en anglais |
| `python run_pipeline.py --no-new-data` | Recalcule sans nouvelle donnée |
| `python run_pipeline.py --periods 5` | Enchaîne cinq périodes |
| `python run_pipeline.py --reset` | Repart de l'historique initial |
| `python -m pytest` | Lance les tests, sans avoir besoin de M5 |

Chaque exécution écrit le rapport dans les deux langues : `report_fr.html` et `report_en.html`. Le tableau de bord se change en haut du menu, ou s'ouvre directement en anglais avec `?lang=en` à la fin de l'adresse.

![Rapport : chiffres clés et erreur de prévision par méthode](docs/images/report_fr.png)

*Haut du rapport écrit à chaque exécution.*

## La preuve d'automatisation

Des résultats différents ne prouvent rien s'ils viennent du hasard. Le projet vérifie donc deux choses, avec une empreinte des résultats :

- **nouvelle période de ventes → nouvelle empreinte**, sans toucher au code ;
- **mêmes données → même empreinte**, même en repartant d'une base vide.

Chaque exécution passe cinq contrôles, dont le coût recalculé en SQL sans le solveur. Tout se fait dans une seule transaction : si un fichier est invalide ou si un contrôle échoue, rien n'est enregistré et la période sera reprise.

## Méthode

**Prévision.** Cinq méthodes, évaluées semaine après semaine sans voir l'avenir. Le choix se fait avant les 26 semaines de test. Une méthode unique pour toutes les séries a remplacé un choix article par article, qui donnait de moins bons résultats aux essais.

**Stock.** Vérification chaque semaine, avec une période de protection P = délai + 1 semaine.

- Stock de sécurité = z × σ, avec z = 1,645 pour 95 %. σ est l'erreur mesurée directement sur P semaines. La formule courante, σ hebdomadaire × √P, suppose des erreurs indépendantes et couvre moins bien la demande ici.
- Point de commande = prévision sur P semaines + stock de sécurité.
- EOQ = √(2 × demande annuelle × coût de commande ÷ coût de possession).
- Le délai retenu est celui de la route autorisée la plus lente. Le stock dépend du délai, le délai du plan, et le plan du stock : ce choix prudent coupe le cercle.

**Réseau.** Programme linéaire (PuLP, solveur CBC) : surcoût d'achat + fret entrant + manutention + fret sortant, sous contraintes de demande, d'équilibre et de capacité. Un manque de capacité est signalé, jamais caché. Le prix dual indique ce que vaudrait un kilo de capacité de plus.

## Limites

- Des ventes ne sont pas la demande : un article absent du rayon affiche zéro.
- Simulés : villes, distances, prix, poids, délais, capacités, coûts et stock de départ.
- Le stock de départ de chaque plan vient d'une simulation sur les 26 dernières semaines, pas d'un inventaire.
- Les flux ne sont pas arrondis en camions pleins et les délais sont fixes.
- Le stock de sécurité est placé dans les régions ; les entrepôts ne font que du transit.
- Les promotions, les prix et les fêtes n'entrent pas dans la prévision.
- Le panier exclut les articles à ventes très rares.

## Organisation

| Fichier | Rôle |
|---|---|
| `run_pipeline.py` | Point d'entrée unique |
| `config.yaml`, `data/network/*.csv` | Réglages et réseau, modifiables sans toucher au code |
| `planner/schema.sql`, `db.py` | Base, vues SQL, contrôle des fichiers reçus |
| `planner/forecast.py`, `inventory.py`, `optimize.py` | Les trois moteurs |
| `planner/plan.py`, `pipeline.py`, `report.py` | Enchaînement, contrôles, rapport |
| `planner/i18n.py` | Tous les textes affichés, en français et en anglais |
| `app.py` | Tableau de bord avec scénarios |
| `scripts/prepare_data.py` | Prépare les ventes réelles M5 |
| `scripts/make_demo.py`, `data/demo/` | Ventes simulées pour la démonstration en ligne |

