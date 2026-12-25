# FraudShield
[Live guest demo](https://software-fieldwork.linencucumber17.chatgpt.site/FraudShield/) · [Video](https://software-fieldwork.linencucumber17.chatgpt.site/FraudShield/demo.mp4) · [Portfolio](https://software-fieldwork.linencucumber17.chatgpt.site/)

## Problem

Analysts need to decide which unusual payments deserve review and explain the decision. FraudShield ranks synthetic activity and shows the evidence behind each score.

## Try it

Choose 15, 30 or 60 recent payments. Select mean risk, volume or open alerts to inspect individual scores, individual amounts or the running count of unresolved alerts. Switch the distribution between payment counts and dollars. The Analytics page evaluates all loaded events separately from the chart window. Hover over the chart or focus it and use the arrow keys to read a value.

The browser demo replays pre-scored examples. The Python version runs the model and stores review decisions in SQLite.

Start the simulation. Open Alerts and select a transaction ID. Review the score, replay the event and resolve the case. Analytics compares decisions to synthetic labels. Simulator changes future decisions.

## Run locally

Extract the archive and open a terminal inside FraudShield. With Docker Compose, run `docker compose up --build`. Open [localhost:4101](http://localhost:4101) after startup. Stop with `docker compose down`. The named volume retains the database.

For a native installation, use Python 3.12 in a fresh virtual environment and run

```sh
python -m pip install -r requirements.txt
python -m uvicorn app:app --port 4101
```

The first installation requires internet access. The default native database is demo.db in this directory. Set DB_PATH in the shell to change it. Use only sample data on a trusted local machine.

## Demo

The recording shows the Python server scoring synthetic activity. The public browser demo replays pre-scored events.

[Captioned walkthrough](docs/walkthrough.mp4) · [Test output](docs/test-results.txt)

![Demo screen](docs/1.png)

## Architecture

```mermaid
flowchart LR
    Browser <-->|HTTP JSON| Server["FastAPI"]
    Server <--> SQLite
```

The browser polls every 1.1 seconds. One request per active tick generates a batch. Each event combines six signals with an Isolation Forest fitted to a separate synthetic sample. Scores cap at 100. The low, medium, high and critical bands start at 0, 30, 60 and 80. Only high and critical events enter review. The latest 500 decisions feed the dashboard.

### Data model

events uses a unique transaction ID and stores customer, cost, region, device, time, label, score, reasons and resolution. config holds the stream flag, rate, threshold and last tick.

### API

POST JSON to /api/{action}. Use state to read the current data. Shared resets are disabled. To run a fresh demo locally, stop the server and start it with DB_PATH pointing to a new file. Responses contain a dashboard snapshot unless specified. Open /docs for the route schema. toggle starts or pauses generation. settings accepts rate (1–10) and limit (1–100000 USD). resolve and replay accept an existing id.

## Results

Replaying an event preserved the original decision. The automated test also verified alert resolution and the start and pause controls. These are functional checks on synthetic data, with no claims about real-world detection accuracy.

## Verification

Run `python -m pip install -r requirements.txt && python test_app.py`. The test uses an isolated database. Measurements are local observations and depend on hardware.

## Limitations and next steps

The stream advances while polled and resumes on the next request after restart. There is no background broker or real payment connection. Scores are illustrative. Add an independent event worker and validate thresholds on representative data before real use.

## Authorship

OpenAI Codex assisted with implementation, testing, documentation and deployment. Commit dates are unchanged.

## Comparing the detector with simple baselines

Run `python evaluate.py` against a fresh temporary database. A fixed seed generates a separate 2,000-event sequence with 265 simulated positives. All six cities can be a home city. Account profiles set typical spending, and legitimate travel, new devices and occasional large purchases overlap with simulated account misuse. The detector compares a location with the account's home region. It never uses a specific city as a fraud flag.

| Rule | Precision | Recall |
|---|---:|---:|
| Austin alone | 14.5% | 18.1% |
| Amount above $350 | 62.5% | 26.4% |
| Combined score at least 60 | 72.6% | 55.1% |

The combined detector flagged 201 payments, including 55 false alarms, and missed 119 positives. The synthetic generator and rules still share assumptions. These numbers are useful for regression checks only. A real evaluation needs independent labeled payments, a chronological split, cost-sensitive threshold selection and monitoring by customer segment. Existing databases retain their earlier rows until replaced with a fresh DB_PATH.
