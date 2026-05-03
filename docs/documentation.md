# Pipeline Personality Profiler
## AI-Powered CI/CD Exception Handler

---

## Problem Statement
Modern CI/CD tooling is excellent at telling teams when a pipeline has failed, but weak at explaining why similar failures keep recurring. Most systems focus on static logs, single-run status, and infrastructure health, while ignoring behavioral context such as who pushed the changes, which file combinations are repeatedly problematic, and whether failures cluster in specific time windows. This creates a blind spot between "alerting" and "understanding."

Over time, repeated patterns can silently accumulate: the same developer pushes to risky files, the same pair of modules fails integration, or the same workflow stage repeatedly breaks under similar conditions. Because these patterns are spread across many runs, they are difficult to identify manually and are often treated as isolated incidents rather than systemic signals. As a result, teams spend time firefighting instead of reducing root causes.

The Pipeline Personality Profiler addresses this gap by combining behavioral profiling with AI reasoning. It tracks CI/CD events over time, computes risk and flakiness signals, applies deterministic rules for known patterns, and enriches decisions with LLM-based interpretation. The goal is not just to detect failures, but to predict, explain, and prevent them through a continuous learning loop.

## Use Case
The CI/CD Pipeline Exception Handler monitors simulated pipeline events such as build, test, and deploy transitions, along with contextual metadata (developer, files changed, branch, delay/duplicate/conflict flags). It continuously profiles pipelines and developers to identify degradation trends, toxic file patterns, and risky behavioral signatures.

The primary users are platform engineers, DevOps/SRE teams, release managers, and tech leads who need faster operational clarity during delivery incidents. Instead of reading raw logs across multiple systems, they get a consolidated view of risk level, triggered rules, AI explanation, recommended actions, and postmortem outputs.

The core value is proactive reliability management: earlier intervention on high-risk pushes, clearer root-cause narratives, automated corrective actions, and a self-learning rule loop that improves detection over time.

## Scope
**IN SCOPE**
- Event simulation for CI/CD-like signals
- SQLite-backed state management
- Behavioral profiling for pipelines and developers
- Rule engine for known failure patterns
- LLM reasoning for contextual prediction and explanation
- Action engine for automated decision outputs
- Self-learning postmortem generation and rule feedback
- Streamlit dashboard for real-time monitoring and analysis

**OUT OF SCOPE**
- Real GitHub/Git provider integration
- Actual CI/CD pipeline execution or deployment orchestration
- Multi-user authentication, RBAC, and enterprise identity flows

## Approach
The system uses a hybrid detection model. First, rule-based detection captures known high-signal patterns such as toxic file combinations, duplicate events, delayed events, conflict indicators, and high-risk profile thresholds. These rules provide deterministic, explainable, low-latency checks.

Second, LLM reasoning adds contextual interpretation. It consumes the current event, profile metrics, rule summary, and historical risk indicators to estimate failure probability, classify risk level, suggest mitigations, and propose prevention rules. This helps capture behavioral anomalies that are difficult to encode with static logic alone.

Combining both approaches is stronger than either in isolation. Rules give reliability and auditability for known issues; LLMs provide adaptive insight for ambiguous scenarios. Together they deliver both precision and flexibility in incident handling.

## Architecture
### Component Breakdown
- **Event Simulator**: Generates synthetic CI/CD events with weighted failure probabilities, duplicate/delayed/conflict scenarios, and realistic metadata.
- **State Manager**: Owns all SQLite operations for runs, pipeline profiles, developer profiles, and learned rules using method-level DB connections.
- **Workflow Tracker**: Tracks expected stage sequence (`build -> test -> deploy`) and flags order violations, repeated stages, and stuck workflows.
- **Profiler Engine**: Computes flakiness, risk scores, trend state, failure heatmaps, toxic files, and dangerous developer signals.
- **Rule Engine**: Evaluates hardcoded and learned rules against event + profile context and returns triggered actions with severity.
- **LLM Handler**: Builds structured prompts, calls Groq models, parses JSON-only responses, and returns predictive analysis payloads.
- **Action Engine**: Converts LLM + rules into actionable decisions (halt, warn, review, rerun, skip, continue) and logs execution outcomes.
- **Post Mortem Generator**: Produces incident reports, saves markdown artifacts, extracts prevention rules, and feeds rules back to the engine.
- **Dashboard**: Streamlit interface for simulation, live event feed, profile cards, AI reasoning view, and incident report generation.

### Architecture Diagram
`Event Stream -> State Manager -> Workflow Tracker -> Rule Engine -> LLM (Groq) -> Action Engine -> Post Mortem Generator -> Rule Engine (feedback loop)`

## Implementation
The stack is intentionally lightweight: Python for rapid iteration, Streamlit for interactive operations UI, SQLite for local persistence, and Groq-hosted LLMs for reasoning. This keeps the prototype easy to run while still demonstrating full end-to-end intelligence flow.

Database design is centered around four operational tables: `pipeline_runs`, `pipeline_profiles`, `developer_profiles`, and `learned_rules`. This separates raw event telemetry from computed intelligence and learned policy outputs, making retrieval and incremental updates straightforward.

Scoring algorithms include flakiness (alternating outcomes on unchanged files), developer risk (failure rate + weighted behavioral factors), pipeline risk (failure rate + trend/delay/duplicate weights), and toxicity signals (most failure-correlated files/developers). These heuristics provide interpretable risk dimensions.

LLM prompts are structured with strict system/user separation and JSON-only output constraints. Context includes event fields, profile metrics, and rule summaries so the model can produce failure probability, root cause, action suggestions, and prevention rules in machine-consumable format.

A self-learning loop closes the system: postmortem generation proposes a new preventive rule, that rule is persisted, and the rule engine evaluates it on future events. This turns each failure into future detection capability.

## Failure Modes Handled
1. **Delayed Events**  
   Example: an event arrives with a timestamp two hours behind real time. The system marks it delayed, lowers trust in sequence timing, and applies cautionary actions.

2. **Duplicate Events**  
   Example: the same commit/event metadata appears twice. The system flags duplication and can skip pipeline execution to avoid redundant processing.

3. **Conflicting Signals**  
   Example: two events share the same commit hash but report opposite statuses (success/failure). The system treats this as a high-severity conflict and prioritizes halt/notify actions.

---
