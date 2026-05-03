# Pipeline Personality Profiler 🧠

> AI-powered CI/CD exception handler that builds behavioral profiles of pipelines and developers, predicts failures before they happen, and generates self-learning prevention rules.

---

## Problem

Most CI/CD tools tell you **what** failed. A red status icon and a log file.

They don't tell you *why* it keeps failing, *who* is causing it, *which files* are toxic, or *what to do differently next time*. And they have no memory — every failure is treated as a fresh, isolated event.

This project fixes that.

---

## What It Does

The system watches every pipeline run, builds behavioral profiles per pipeline and per developer, and uses AI reasoning (Groq / Llama 3.3 70B) to:

- **Predict** failure probability before a pipeline finishes
- **Explain** root cause in plain English
- **Decide** corrective action — halt, warn, skip, or rerun
- **Generate** a structured incident report after every failure
- **Learn** a new prevention rule from each incident and feed it back into the detection engine

---

## Architecture

```
Git Push / Pipeline Event
         │
         ▼
┌─────────────────────┐
│  ① EVENT STREAM     │  Generates events: author, files, stage, status, timestamps
│  event_simulator.py │
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ② STATE MANAGER    │  SQLite persistence — saves all runs, profiles, learned rules
│  state_manager.py   │
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ③ WORKFLOW TRACKER │  Validates build → test → deploy sequence
│  workflow_tracker.py│  Detects: skipped stages, wrong order, stuck pipelines
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ④ PROFILER ENGINE  │  Calculates behavioral scores per pipeline and developer:
│  profiler.py        │  flakiness score · risk score · failure heatmap · toxicity
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ⑤ RULE ENGINE      │  Evaluates 8 hardcoded rules + all learned rules from DB
│  rule_engine.py     │  Returns: triggered rules · severity · recommended actions
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ⑥ LLM HANDLER      │  Groq API / Llama 3.3 70B
│  llm_handler.py     │  Returns: failure_probability · risk_level · personality_summary
│                     │           root_cause · prediction · suggested_actions · prevention_rule
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ⑦ ACTION ENGINE    │  Executes corrective action based on risk level:
│  action_engine.py   │  CRITICAL/HIGH → halt_and_notify · MEDIUM → warn_developer
│                     │  Duplicate → skip_pipeline · Flaky → auto_rerun
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  ⑧ POST MORTEM GEN  │  Generates structured incident report via LLM
│  postmortem.py      │  Extracts new prevention rule → saves to learned_rules table
└─────────┬───────────┘
          │
          └──────────────► ⑤ RULE ENGINE  (feedback loop — system learns from failures)
```

---

## Failure Modes Detected

| Failure Mode | Detection | Response |
|---|---|---|
| **Delayed Events** | Event timestamp > 1 hour behind current time | `flag_and_continue` — developer warned, pipeline proceeds |
| **Duplicate Events** | Same commit hash appears twice in pipeline_runs | `skip_pipeline` — second run blocked entirely |
| **Conflicting Signals** | Same commit hash with both success and failure status | `halt_and_notify` — pipeline halted, team alerted |

---

## Quick Start

### Prerequisites

- Python 3.10+
- A free [Groq API key](https://console.groq.com) (takes 2 minutes)
- Internet access for API calls

### Installation

```bash
pip install groq google-generativeai streamlit pandas apscheduler
```

### Configuration

Open `config.py` and add your key:

```python
GROQ_API_KEY = "your_groq_api_key_here"
```

### Run

```bash
streamlit run dashboard/app.py
```

The dashboard opens at `http://localhost:8501`. On first load it seeds 150 simulated pipeline events automatically.

---

## Dashboard

Three tabs:

**Pipeline Trace** — traces a single event through all 7 components in real time. Each component shows exactly what it received and decided.

**Personality Profiles** — one card per pipeline showing failure rate, risk score, flakiness score, trend direction, most dangerous developer, most toxic file, and a failure heatmap by day of week. Developer risk leaderboard below.

**AI Reasoning** — full LLM analysis: behavioral summary, failure prediction, root cause, prevention rule, and a Generate Incident Report button that triggers the post-mortem generator.

---

## Project Structure

```
pipeline-personality-profiler/
├── src/
│   ├── event_simulator.py    # Generates synthetic CI/CD events and anomaly scenarios
│   ├── state_manager.py      # Thread-safe SQLite persistence for all runs, profiles, rules
│   ├── workflow_tracker.py   # Validates build → test → deploy stage sequence
│   ├── rule_engine.py        # Evaluates hardcoded + dynamically learned failure rules
│   ├── profiler.py           # Computes flakiness, risk, heatmap, toxicity scores
│   ├── llm_handler.py        # Sends structured context to Groq, parses JSON response
│   ├── action_engine.py      # Decides and executes corrective action
│   └── postmortem.py         # Generates incident reports, extracts learned rules
├── dashboard/
│   └── app.py                # Streamlit UI — 3 tabs, architecture banner, component trace
├── tests/
│   └── test_cases.py         # 8 unit tests covering all failure modes and components
├── docs/
│   ├── documentation.md      # Full technical documentation
│   └── prompt_strategy.md    # Complete prompt log — every prompt used to build this
├── config.py                 # GROQ_API_KEY and project settings
├── database.db               # SQLite database (auto-created on first run)
├── requirements.txt          # Python dependencies
└── README.md
```

---

## Tech Stack

| Tool | Purpose |
|---|---|
| Python 3.10+ | Core language |
| SQLite | Zero-setup local persistence — thread-safe per-method connections |
| Groq API (Llama 3.3 70B) | Low-latency LLM reasoning — free tier |
| Streamlit | Interactive dashboard UI |
| Pandas | Profile data transforms and leaderboard views |
| APScheduler | Pipeline timing simulation |
| Cursor AI | All code generated via AI — no manual coding |

---

## Scoring Algorithms

| Score | How It Works |
|---|---|
| **Flakiness Score** | Detects alternating pass/fail on same files without code changes. Range 0.0–1.0 |
| **Developer Risk Score** | Base failure rate + weighted bonuses: +0.2 for toxic files, +0.1 for Friday evening pattern, +0.1 for conflicts |
| **Pipeline Risk Score** | Base failure rate + weighted bonuses: +0.2 for degrading trend, +0.1 for delayed events, +0.1 for duplicates |
| **File Toxicity** | How often a file appears in failing commits relative to all failing commits for that pipeline |
| **Failure Heatmap** | Failure rate bucketed into 14 slots — 7 days × morning/evening — across last 100 runs |

---

## Self-Learning Rule Loop

After every failure the post-mortem generator sends the full incident context to the LLM and asks it to extract a prevention rule. That rule is saved to the `learned_rules` table. On the next event the rule engine loads all learned rules from the database and evaluates them alongside the 8 hardcoded rules.

The system rewrites its own detection logic from experience. Each incident makes it smarter.

---

## Test Cases

```bash
python -m unittest tests.test_cases -v
```

| Test | What It Covers |
|---|---|
| `test_event_generation` | All 13 required fields present with valid values |
| `test_duplicate_detection` | Same commit hash, is_duplicate flag set |
| `test_delayed_event_detection` | Timestamp > 1 hour behind, is_delayed flag set |
| `test_conflict_detection` | Same commit hash with success + failure status |
| `test_workflow_stage_order` | Out-of-order stages trigger stage_skipped violation |
| `test_developer_risk_scoring` | dev_alice risk_score >= 0.5 after 100 seeded events |
| `test_rule_engine_high_risk` | HIGH severity rule fires for dev_alice + toxic files |
| `test_state_manager_persistence` | Saved event retrievable from SQLite |

Expected: **8 passed, 0 failed**

---



*Pipeline Personality Profiler · AI Only Project .*#   A I _ e x c e p t i o n _ h a n d l e r  
 