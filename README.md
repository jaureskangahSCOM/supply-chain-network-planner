# Supply Chain Network Planner

**English** · [Français](README.fr.md)

**One command, four linked decisions:** forecast demand, set inventory levels, choose routes, publish the report.

**[Try the live dashboard](https://supply-chain-network-planner.streamlit.app/?lang=en)** (no account needed). It runs on simulated sales, because Kaggle's rules do not allow the M5 data to be published. If the app is asleep, wake it up and wait about a minute.

```
sales (CSV) → SQLite → forecast → inventory policy → linear program → HTML report + CSV
                          └ its error sets       └ its orders become
                            the safety stock       the shipments to route
```

50 items, 10 regions, 3 warehouses, 3 sources. Sales are real (M5, Walmart). **The network is simulated**: M5 has no warehouses, freight or lead times.

![Dashboard: closing the Fresno warehouse doubles logistics cost, and the plan reroutes shipments through Dallas and Joliet](docs/images/dashboard_en.png)

*What if the Fresno warehouse closed? Logistics cost doubles from $21,180 to $42,695, but every order can still be delivered through Dallas and Joliet.*

## Results over 14 four-week periods

| Question | Result |
|---|---|
| Does the forecast beat the baseline? | Average WAPE of 33.7%, versus 37.9% for the naïve method; better in all 14 periods |
| Does the stated error hold up afterwards? | WAPE of 26.8% to 39.2% on sales received after each forecast |
| Is there enough stock? | 99.1% of units served in simulation. Demand covered: 93.4% on average, **below the 95% target** |
| Does optimisation save money? | 4.1% versus a simple but sensible rule, from 0 to 7.4% depending on the period |

The saving is zero when no warehouse is full, because the nearest one is then already the best choice. Against a rule that ignores inbound freight it would be 18.9%, but that baseline would be too easy to beat.

The savings depend on simulated costs. They show that the method works, not what a real company would save.

## Getting started

You need Python 3.11 and two files from [M5 Forecasting](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data), placed in `data/raw/`: `sales_train_evaluation.csv` and `calendar.csv`. They are not included in this repository: Kaggle's rules do not allow it.

To see the dashboard without M5, skip the two data commands below and run `streamlit run app.py`. It then opens on **simulated sales**, so its figures differ from those above.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/prepare_data.py       # once
python run_pipeline.py --lang en     # run it as many times as you like
streamlit run app.py                 # dashboard
```

| Command | What it does |
|---|---|
| `python run_pipeline.py --lang en` | Loads the next period and recalculates everything |
| `python run_pipeline.py --lang en --no-new-data` | Recalculates without new data |
| `python run_pipeline.py --lang en --periods 5` | Runs five periods in a row |
| `python run_pipeline.py --lang en --reset` | Starts over from the initial history |
| `python -m pytest` | Runs the tests; M5 is not needed |

Every run writes the report in both languages: `report_en.html` and `report_fr.html`. Switch the dashboard language at the top of the sidebar, or open it in English directly by adding `?lang=en` to the address.

![Report: summary figures and forecast error by method](docs/images/report_en.png)

*Top of the report written by each run.*

## Proof of automation

Different results prove nothing if they come from randomness. The project therefore checks two things, using a fingerprint of the results:

- **new sales period → new fingerprint**, with no code change;
- **same data → same fingerprint**, even when starting from an empty database.

Each run goes through five checks, including the cost recomputed in SQL without the solver. Everything happens in a single transaction: if a file is invalid or a check fails, nothing is saved and the next run retries that period.

## Method

**Forecast.** Five methods, evaluated week by week without seeing the future. The choice is made before the 26 test weeks. One method for all series replaced a choice made item by item, which performed worse in testing.

**Inventory.** Weekly review, with a protection period P = lead time + 1 week.

- Safety stock = z × σ, with z = 1.645 for 95%. σ is the error measured directly over P weeks. The usual formula, weekly σ × √P, assumes independent errors and covers demand less well here.
- Reorder point = forecast over P weeks + safety stock.
- EOQ = √(2 × annual demand × order cost ÷ holding cost).
- The lead time used is that of the slowest allowed route. Stock depends on lead time, lead time on the plan, and the plan on stock: this cautious choice breaks the loop.

**Network.** Linear program (PuLP, CBC solver): purchase premium + inbound freight + handling + outbound freight, subject to demand, flow balance and capacity. A capacity shortage is reported, never hidden. The shadow price shows what one more kilogram of capacity would be worth.

## Limitations

- Sales are not demand: an item missing from the shelf shows zero.
- Simulated: cities, distances, prices, weights, lead times, capacities, costs and opening stock.
- The opening stock of each plan comes from a simulation of the last 26 weeks, not from a stock count.
- Flows are not rounded to full trucks, and lead times are fixed.
- Safety stock sits in the regions; warehouses are only transit points.
- Promotions, prices and holidays are not part of the forecast.
- The basket leaves out items that rarely sell.

## Layout

| File | Role |
|---|---|
| `run_pipeline.py` | Single entry point |
| `config.yaml`, `data/network/*.csv` | Settings and network, editable without touching the code |
| `planner/schema.sql`, `db.py` | Database, SQL views, validation of incoming files |
| `planner/forecast.py`, `inventory.py`, `optimize.py` | The three engines |
| `planner/plan.py`, `pipeline.py`, `report.py` | Orchestration, checks, report |
| `planner/i18n.py` | Every displayed text, in French and English |
| `app.py` | Dashboard with scenarios |
| `scripts/prepare_data.py` | Prepares the real M5 sales |
| `scripts/make_demo.py`, `data/demo/` | Simulated sales for the online demo |

Code comments are in French.
