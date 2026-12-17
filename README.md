# Vigil

Vigil scores simulated sign-ins and puts the most interesting ones in a review queue. Select an event to see how the device, country, time and recent failures affected its score. Try another threshold to see how many false alarms you would trade for fewer missed anomalies.

**Python · SQLite · JavaScript · logistic regression · no runtime dependencies outside Python's standard library**

## Run locally

Use Python 3.11 or newer with SQLite. Extract the entire folder, open a terminal in it and run the following command.

```sh
python3 app.py --open
```

On Windows, use `py app.py --open`. The first run generates synthetic data, trains the model and creates `vigil.db`. Reopening the same file retains reviews and scores. The server listens on [127.0.0.1:8765](http://127.0.0.1:8765/). Press Ctrl+C to stop it. For a different port or a fresh workspace, run `python3 app.py --port 8770 --database second.db --open`.

**Offline option** — Open the included `Vigil.html` directly in a browser. It embeds the model and a fresh test week, so you can use the queue, simulate sign-ins and export CSV with no server. Reloading clears changes in this version. Regenerate it at any time with `python3 export_demo.py`. Export always starts from synthetic data and never reads your working database.

## A two-minute walkthrough

1. In **Activity**, select event EV-784. The login differs from Anika's usual device, country and hour, and follows six failed attempts. Expand the score explanation to see how the model combines these observations.
2. Click **Simulate sign-in** and score Anika's usual pattern. Then open the simulator again, choose **Try unusual activity** and score it. Compare the two results in **All events**.
3. Confirm or dismiss a flag. Open **Reviewed** to inspect its history and reopen it. Search by name, event ID, country or device. Export downloads every row matching the current filter across all pages.
4. In **Model report**, move the threshold from 22 to 50. False alarms drop from 13 to 6. The number of missed anomalies rises from 8 to 20. The slider previews a policy without changing the queue.

## Results on the synthetic test week

The generator uses 48 fictional profiles and a fixed seed. Each event has a hidden class that influences, but does not determine, the observations. Both classes can exhibit the same behavior. No accounts, IP addresses, credentials or real sign-in records are collected.

| Method | Caught | False alarms | Missed | Correctly cleared | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| At least three prior failures | 28 | 38 | 26 | 694 | 42.4% | 51.9% | 46.7% |
| Logistic regression at 22 | 46 | 13 | 8 | 719 | 78.0% | 85.2% | 81.4% |
| Same model at 50, for comparison | 34 | 6 | 20 | 726 | 85.0% | 63.0% | 72.3% |

The classifier fits 3,323 events from 5 November to 2 December 2026. It selects a threshold using the next 797 and evaluates on the final 786 from 10–16 December. Every date is in UTC. The simulator and review actions stay separate from evaluation. Run `python3 app.py --evaluate` for a fresh run without touching SQLite.

**Scope** — This is a local, single-user educational project. Synthetic observations reflect assumptions in the generator. The numbers cannot predict performance on a production login system. A score of 80 does not establish an 80% probability of a real incident. The app has no real authentication, enforcement, TLS or external log ingestion. Keep it bound to the loopback interface and use synthetic inputs.

## How the pieces fit

| File | Responsibility |
| --- | --- |
| [app.py](app.py) | Start the service, select the database or run an evaluation |
| [vigil/model.py](vigil/model.py) | Generate profiles and events, extract features, train a logistic classifier and choose the threshold |
| [vigil/store.py](vigil/store.py) | Validate input and write model, event and review records to SQLite |
| [vigil/server.py](vigil/server.py) | Route JSON requests and serve the local dashboard |
| [web/app.js](web/app.js) | Render event details, graph, CSV export, simulation and threshold explorer |
| [export_demo.py](export_demo.py) | Embed a fresh dataset, trained weights, UI and styles into a single HTML file |
| [API.md](API.md) | Request examples and review conflict behavior |
| [WALKTHROUGH.md](WALKTHROUGH.md) | Scoring math, two errors to investigate and interview discussion |

## Verification

```sh
python3 -m unittest discover -v
python3 export_demo.py
node tests/dashboard.cjs
python3 tests/live_check.py
```

The 17 Python tests run the HTTP handler in memory and exercise training, validation, persistence and concurrent reviews. The five JavaScript checks use Node 22 and a minimal DOM stub, including a check that every offline score matches the Python result. The final optional check binds a real loopback port and uses a temporary database. CI runs these checks on pushes and pull requests. Node is only needed for the JavaScript checks.

To inspect layout manually, try the two-minute walkthrough in a full-width and a phone-sized window. Reload after reviewing an event. The Python version should preserve that decision, while the offline export starts over.
