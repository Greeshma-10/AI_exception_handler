# Prompt Strategy Document
## AI-Powered CI/CD Exception Handler

## Overview
All major modules in this project were generated and iteratively refined with AI assistance in Cursor. This document records the complete prompt flow used to scaffold, implement, and stabilize the system, including architecture decisions, module-level generation, and bug-fix follow-ups.

## Prompt Log

### Prompt 1 - Project Structure
**What was prompted**: Create the full folder/file scaffold for the project with placeholder comments and dependencies.  
**What was generated**: `src`, `dashboard`, `tests`, and `docs` directories plus base files and `requirements.txt`.  
**What it updated**: Initial repository structure and starter files.

### Prompt 2 - Event Simulator
**What was prompted**: Build realistic CI/CD event generation with weighted failure behavior and scenario simulators.  
**What was generated**: `generate_event`, `generate_batch`, `simulate_duplicate`, `simulate_delayed_event`, `simulate_conflict`, weighted failure logic.  
**What it updated**: `src/event_simulator.py`.

### Prompt 3 - State Manager
**What was prompted**: Implement SQLite persistence for runs, profiles, and learned rules with CRUD/upsert helpers.  
**What was generated**: Four-table schema, save/get methods, profile upserts, correlation query utilities.  
**What it updated**: `src/state_manager.py`.

### Prompt 4 - Profiler Engine
**What was prompted**: Compute behavioral risk metrics for pipelines and developers.  
**What was generated**: flakiness/risk/trend calculations, heatmap builder, toxic file/developer finders, profile builders.  
**What it updated**: `src/profiler.py`.

### Prompt 5 - Rule Engine
**What was prompted**: Add hardcoded known-pattern rules plus learned-rule evaluation and action extraction.  
**What was generated**: hardcoded rule set, event evaluation, severity ranking, recommended actions, learned-rule creation.  
**What it updated**: `src/rule_engine.py`.

### Prompt 6 - LLM Handler
**What was prompted**: Integrate Groq for JSON-only event analysis and predictions.  
**What was generated**: prompt builder, Groq API call wrapper, robust JSON parsing/fallback behavior, helper metrics formatter.  
**What it updated**: `src/llm_handler.py`.

### Prompt 7 - Action Engine
**What was prompted**: Decide and simulate remediation actions from rule + LLM outputs.  
**What was generated**: decision matrix, execution payloads, session action log, formatted console report.  
**What it updated**: `src/action_engine.py`.

### Prompt 8 - Post Mortem Generator
**What was prompted**: Generate incident postmortems and feed learned rules back into the rule engine.  
**What was generated**: LLM-driven postmortem JSON generation, markdown persistence, rule extraction and learning loop.  
**What it updated**: `src/postmortem.py` and generated markdown reports in `docs`.

### Prompt 8B - Workflow Tracker
**What was prompted**: Track expected stage sequences and detect workflow violations.  
**What was generated**: active workflow state, sequence validation, stuck detection, violation summaries/status methods.  
**What it updated**: `src/workflow_tracker.py`.

### Prompt 9 - Streamlit Dashboard
**What was prompted**: Build complete live dashboard with simulation controls, profile views, and AI reasoning panel.  
**What was generated**: sidebar simulation runner, database stats, three-tab UI, live reasoning, postmortem generation actions.  
**What it updated**: `dashboard/app.py`.

### Prompt 10 - Bug Fixes (threading, imports)
**What was prompted**: Resolve runtime issues around imports and SQLite thread safety and remove direct connection dependencies.  
**What was generated**: `sys.path` fixes, method-level SQLite connections with `check_same_thread=False`, removal of direct conn usage from dependent modules, dashboard data-access fixes.  
**What it updated**: `src/state_manager.py`, `src/profiler.py`, `dashboard/app.py`, and several `src` modules.

## LLM Interaction Flow
`Input -> Prompt Built -> Groq API Called -> Response Parsed -> Action Taken -> Rule Learned`

## Prompt Design Principles
- **JSON-only outputs**: Enforced to guarantee machine-parseable responses for downstream modules (action engine, postmortem, rule learning).
- **System + user separation**: System prompt defines role and output constraints; user prompt injects event/profile context dynamically.
- **Structured profile context**: Pipeline/developer metrics and triggered rule summaries are passed in consistent fields to improve reasoning quality.
- **Prevention-rule extraction**: LLM output includes a normalized `prevention_rule`/`new_rule` structure so rule-learning can be automated without manual transformation.

---
