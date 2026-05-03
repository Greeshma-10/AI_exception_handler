import sys, os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from src.event_simulator import generate_event, generate_batch
from src.event_simulator import simulate_duplicate, simulate_delayed_event, simulate_conflict
from src.state_manager import StateManager
from src.workflow_tracker import WorkflowTracker
from src.profiler import Profiler
from src.rule_engine import RuleEngine
from src.llm_handler import LLMHandler
from src.action_engine import ActionEngine
from src.postmortem import PostMortemGenerator
from config import GROQ_API_KEY

import streamlit as st # type: ignore
import pandas as pd
import json
import time
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.append(SRC_DIR)

st.set_page_config(
    page_title="Pipeline Personality Profiler",
    page_icon="🧠",
    layout="wide"
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Inter:wght@400;500;600;700&display=swap');

/* Architecture pipeline banner */
.arch-banner {
    display: flex;
    align-items: center;
    gap: 0;
    background: #0f172a;
    border-radius: 12px;
    padding: 16px 20px;
    margin-bottom: 24px;
    overflow-x: auto;
    border: 1px solid #1e293b;
}
.arch-node {
    display: flex;
    flex-direction: column;
    align-items: center;
    min-width: 110px;
    text-align: center;
}
.arch-node .icon {
    font-size: 20px;
    margin-bottom: 4px;
}
.arch-node .label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.05em;
    padding: 4px 8px;
    border-radius: 6px;
    white-space: nowrap;
}
.arch-node .sublabel {
    font-size: 9px;
    color: #64748b;
    margin-top: 3px;
    font-family: 'Inter', sans-serif;
}
.arch-arrow {
    color: #334155;
    font-size: 18px;
    padding: 0 4px;
    flex-shrink: 0;
    margin-bottom: 16px;
}

/* Active node highlight */
.arch-node.active .label { box-shadow: 0 0 10px currentColor; }

/* Color per component */
.color-event    { background: #1e3a5f; color: #60a5fa; border: 1px solid #2563eb; }
.color-state    { background: #1a3a2a; color: #4ade80; border: 1px solid #16a34a; }
.color-workflow { background: #2d1f4a; color: #c084fc; border: 1px solid #9333ea; }
.color-profiler { background: #3a2a1a; color: #fb923c; border: 1px solid #ea580c; }
.color-rule     { background: #3a1a1a; color: #f87171; border: 1px solid #dc2626; }
.color-llm      { background: #1a2a3a; color: #38bdf8; border: 1px solid #0284c7; }
.color-action   { background: #3a1a2a; color: #f472b6; border: 1px solid #db2777; }

/* Component section cards */
.component-card {
    border-radius: 10px;
    padding: 14px 16px;
    margin-bottom: 12px;
    border-left: 4px solid;
}
.card-event    { background: #0c1929; border-color: #2563eb; }
.card-state    { background: #0a1f13; border-color: #16a34a; }
.card-workflow { background: #160d2a; border-color: #9333ea; }
.card-profiler { background: #1f1308; border-color: #ea580c; }
.card-rule     { background: #1f0808; border-color: #dc2626; }
.card-llm      { background: #081520; border-color: #0284c7; }
.card-action   { background: #1f0814; border-color: #db2777; }

.card-title {
    font-family: 'JetBrains Mono', monospace;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.08em;
    margin-bottom: 8px;
    text-transform: uppercase;
}
.card-value {
    font-family: 'Inter', sans-serif;
    font-size: 14px;
    color: #cbd5e1;
}

/* Status badge */
.status-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 20px;
    font-size: 11px;
    font-weight: 700;
    font-family: 'JetBrains Mono', monospace;
    letter-spacing: 0.05em;
}
.badge-critical { background: #450a0a; color: #f87171; border: 1px solid #991b1b; }
.badge-high     { background: #431407; color: #fb923c; border: 1px solid #9a3412; }
.badge-medium   { background: #422006; color: #fbbf24; border: 1px solid #92400e; }
.badge-low      { background: #052e16; color: #4ade80; border: 1px solid #166534; }

/* Risk meter */
.risk-display {
    text-align: center;
    padding: 20px;
    border-radius: 12px;
    background: #0f172a;
    border: 1px solid #1e293b;
}
.risk-level-text {
    font-family: 'JetBrains Mono', monospace;
    font-size: 32px;
    font-weight: 700;
    letter-spacing: 0.05em;
}

/* Section header */
.section-header {
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #475569;
    padding: 4px 0;
    margin: 16px 0 8px;
    border-bottom: 1px solid #1e293b;
}

/* Pipeline flow indicator */
.flow-step {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 10px 0;
    border-bottom: 1px solid #1e293b;
}
.flow-step:last-child { border-bottom: none; }
.flow-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-top: 6px;
    flex-shrink: 0;
}
.flow-content { flex: 1; }
.flow-time { font-size: 10px; color: #64748b; font-family: 'JetBrains Mono', monospace; }
.flow-text { font-size: 13px; color: #cbd5e1; }
</style>
""", unsafe_allow_html=True)


# ── Session state init ────────────────────────────────────────────────────────
def _init_state():
    if "sm" not in st.session_state:
        st.session_state.sm = StateManager()
        st.session_state.wt = WorkflowTracker(st.session_state.sm)
        st.session_state.profiler = Profiler(st.session_state.sm)
        st.session_state.re = RuleEngine(st.session_state.sm)
        st.session_state.llm = LLMHandler(groq_api_key=GROQ_API_KEY)
        st.session_state.ae = ActionEngine(st.session_state.sm)
        st.session_state.pm = PostMortemGenerator(
            st.session_state.sm, st.session_state.re, st.session_state.llm)
        st.session_state.latest_result = None

    if "seeded_data" not in st.session_state:
        with st.spinner("Initialising pipeline simulation..."):
            events = generate_batch(150)
            for event in events:
                st.session_state.sm.save_event(event)
            st.session_state.profiler.build_all_profiles()
            st.session_state.seeded_data = True


def _run_simulation(event_type):
    if event_type == "Normal Event":
        event = generate_event()
    elif event_type == "High Risk Push":
        event = generate_event()
        event["developer"] = "dev_alice"
        event["files_changed"] = ["auth.js", "payment.py"]
        event["is_duplicate"] = False
        event["is_delayed"] = False
        event["has_conflict"] = False
    elif event_type == "Duplicate Event":
        pair = simulate_duplicate()
        event = pair[0]
        st.session_state.sm.save_event(pair[1])
    elif event_type == "Delayed Event":
        event = simulate_delayed_event()
    else:
        pair = simulate_conflict()
        event = pair[0]
        st.session_state.sm.save_event(pair[1])

    # ── Run each architecture component and store outputs ──
    st.session_state.sm.save_event(event)
    tracking   = st.session_state.wt.track_event(event)
    pip_prof   = st.session_state.profiler.build_full_pipeline_profile(event["pipeline_name"])
    dev_prof   = st.session_state.profiler.build_full_developer_profile(event["developer"])
    triggered  = st.session_state.re.evaluate_event(event, pip_prof, dev_prof)
    rule_summ  = st.session_state.re.get_rule_summary(triggered)
    llm_result = st.session_state.llm.analyze_pipeline_event(
        event, pip_prof, dev_prof, triggered, rule_summ)
    decision   = st.session_state.ae.decide_action(llm_result, triggered)
    action_res = st.session_state.ae.execute_action(decision, event, llm_result)

    st.session_state.latest_result = {
        "event": event,
        "tracking": tracking,
        "pip_prof": pip_prof,
        "dev_prof": dev_prof,
        "triggered": triggered,
        "rule_summ": rule_summ,
        "llm_result": llm_result,
        "decision": decision,
        "action_res": action_res,
    }


def _risk_color(level):
    l = str(level or "").upper()
    if l == "CRITICAL": return "#ef4444"
    if l == "HIGH":     return "#f97316"
    if l == "MEDIUM":   return "#eab308"
    return "#22c55e"


def _badge_class(level):
    l = str(level or "").upper()
    if l == "CRITICAL": return "badge-critical"
    if l == "HIGH":     return "badge-high"
    if l == "MEDIUM":   return "badge-medium"
    return "badge-low"


def _count_events():
    total = 0
    for p in st.session_state.sm.get_all_pipelines():
        total += len(st.session_state.sm.get_recent_runs(p, limit=9999))
    return total


def _recent_df(limit=8):
    all_runs = []
    for p in st.session_state.sm.get_all_pipelines():
        all_runs.extend(st.session_state.sm.get_recent_runs(p, limit=limit))
    if not all_runs:
        return pd.DataFrame()
    df = pd.DataFrame(all_runs)
    cols = ["pipeline_name", "developer", "stage", "status", "timestamp"]
    cols = [c for c in cols if c in df.columns]
    return df[cols].sort_values("timestamp", ascending=False).head(limit).reset_index(drop=True)


# ── Init ──────────────────────────────────────────────────────────────────────
_init_state()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🧠 Pipeline Personality Profiler")
    st.caption("AI-Powered CI/CD Exception Handler")
    st.divider()

    st.markdown("### ⚡ Simulate Event")
    event_type = st.selectbox("Failure Mode", [
        "Normal Event", "High Risk Push",
        "Duplicate Event", "Delayed Event", "Conflict Event"
    ])

    # Explain what each mode does
    mode_desc = {
        "Normal Event":    "Random push — low to medium risk",
        "High Risk Push":  "dev_alice pushes auth.js + payment.py",
        "Duplicate Event": "Same commit fires pipeline twice",
        "Delayed Event":   "Event arrives 2 hours late",
        "Conflict Event":  "Same commit: pass + fail contradiction",
    }
    st.caption(mode_desc[event_type])

    if st.button("▶  Run Simulation", use_container_width=True, type="primary"):
        with st.spinner("Processing through all pipeline components..."):
            _run_simulation(event_type)
        st.success("Pipeline analysis complete")

    st.divider()
    st.markdown("### 📊 System Stats")
    col1, col2 = st.columns(2)
    col1.metric("Events", _count_events())
    col2.metric("Learned Rules", len(st.session_state.sm.get_all_learned_rules()))
    st.metric("Active Pipelines", len(st.session_state.sm.get_all_pipelines()))

    st.divider()
    # Architecture legend in sidebar
    st.markdown("### 🗺 Architecture")
    st.markdown("""
    <div style='font-size:11px; font-family: monospace; line-height: 2;'>
    <span style='color:#60a5fa'>① Event Stream</span><br>
    <span style='color:#64748b'>↓</span><br>
    <span style='color:#4ade80'>② State Manager</span><br>
    <span style='color:#64748b'>↓</span><br>
    <span style='color:#c084fc'>③ Workflow Tracker</span><br>
    <span style='color:#64748b'>↓</span><br>
    <span style='color:#fb923c'>④ Profiler Engine</span><br>
    <span style='color:#64748b'>↓</span><br>
    <span style='color:#f87171'>⑤ Rule Engine</span><br>
    <span style='color:#64748b'>↓</span><br>
    <span style='color:#38bdf8'>⑥ LLM — Groq</span><br>
    <span style='color:#64748b'>↓</span><br>
    <span style='color:#f472b6'>⑦ Action Engine</span>
    </div>
    """, unsafe_allow_html=True)



# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["🔴 Live Pipeline Trace", "👤 Personality Profiles", "🧠 AI Reasoning"])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — LIVE PIPELINE TRACE
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    latest = st.session_state.latest_result

    if not latest:
        st.info("Select an event type in the sidebar and click **▶ Run Simulation** to trace a pipeline event through all 7 components.")
        st.stop()

    event      = latest["event"]
    tracking   = latest["tracking"]
    pip_prof   = latest["pip_prof"]
    dev_prof   = latest["dev_prof"]
    triggered  = latest["triggered"]
    llm_result = latest["llm_result"]
    decision   = latest["decision"]
    action_res = latest["action_res"]

    risk_level = str(llm_result.get("risk_level", "LOW")).upper()
    risk_color = _risk_color(risk_level)
    badge      = _badge_class(risk_level)
    fail_prob  = float(llm_result.get("failure_probability", 0.0))

    # ── Top summary bar ──
    r1, r2, r3, r4 = st.columns([2, 1, 1, 1])
    with r1:
        st.markdown(f"""
        <div style='padding:12px 0'>
          <div style='font-size:11px;color:#64748b;font-family:monospace;letter-spacing:0.1em'>OVERALL RISK ASSESSMENT</div>
          <div style='font-size:36px;font-weight:700;color:{risk_color};font-family:monospace'>{risk_level}</div>
          <div style='font-size:13px;color:#94a3b8'>Failure probability: <b style="color:{risk_color}">{fail_prob:.0%}</b></div>
        </div>
        """, unsafe_allow_html=True)
    st.divider()

    # ── Per-component trace ──
    st.markdown("### 🔍 Component-by-Component Trace")
    st.caption("Each box below shows exactly what one architecture component saw and decided")
    st.markdown("")

    # ① EVENT STREAM
    with st.container():
        st.markdown("""<div class="section-header">① EVENT STREAM — git push received</div>""", unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(f"""
        <div class="component-card card-event">
          <div class="card-title" style="color:#60a5fa">Pipeline</div>
          <div class="card-value">{event.get('pipeline_name')}</div>
        </div>""", unsafe_allow_html=True)
        c2.markdown(f"""
        <div class="component-card card-event">
          <div class="card-title" style="color:#60a5fa">Developer</div>
          <div class="card-value">{event.get('developer')}</div>
        </div>""", unsafe_allow_html=True)
        c3.markdown(f"""
        <div class="component-card card-event">
          <div class="card-title" style="color:#60a5fa">Files Changed</div>
          <div class="card-value">{', '.join(event.get('files_changed', []))}</div>
        </div>""", unsafe_allow_html=True)
        c4.markdown(f"""
        <div class="component-card card-event">
          <div class="card-title" style="color:#60a5fa">Branch / Stage</div>
          <div class="card-value">{event.get('branch')} → {event.get('stage')}</div>
        </div>""", unsafe_allow_html=True)

        # Anomaly flags
        flags = []
        if event.get("is_duplicate"): flags.append("🔁 DUPLICATE")
        if event.get("is_delayed"):   flags.append("⏰ DELAYED")
        if event.get("has_conflict"): flags.append("⚡ CONFLICT")
        if flags:
            st.markdown(f"**Anomaly flags detected:** " + "  |  ".join([f"`{f}`" for f in flags]))
        else:
            st.caption("No anomaly flags on this event")

    st.markdown("---")

    # ② STATE MANAGER
    with st.container():
        st.markdown("""<div class="section-header">② STATE MANAGER — event persisted to SQLite</div>""", unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        c1.markdown(f"""
        <div class="component-card card-state">
          <div class="card-title" style="color:#4ade80">Commit Hash</div>
          <div class="card-value" style="font-family:monospace">{event.get('commit_hash')}</div>
        </div>""", unsafe_allow_html=True)
        c2.markdown(f"""
        <div class="component-card card-state">
          <div class="card-title" style="color:#4ade80">Event ID (saved)</div>
          <div class="card-value" style="font-family:monospace;font-size:11px">{event.get('event_id', '')[:24]}...</div>
        </div>""", unsafe_allow_html=True)
        c3.markdown(f"""
        <div class="component-card card-state">
          <div class="card-title" style="color:#4ade80">Duration</div>
          <div class="card-value">{event.get('duration_seconds')}s</div>
        </div>""", unsafe_allow_html=True)
        st.caption("✅ Event saved to pipeline_runs table. Profile tables will be updated after scoring.")

    st.markdown("---")

    # ③ WORKFLOW TRACKER
    with st.container():
        st.markdown("""<div class="section-header">③ WORKFLOW TRACKER — stage order validated</div>""", unsafe_allow_html=True)
        violations = tracking.get("violations", [])
        c1, c2, c3 = st.columns(3)
        c1.markdown(f"""
        <div class="component-card card-workflow">
          <div class="card-title" style="color:#c084fc">Current Stage</div>
          <div class="card-value">{tracking.get('current_stage', event.get('stage'))}</div>
        </div>""", unsafe_allow_html=True)
        c2.markdown(f"""
        <div class="component-card card-workflow">
          <div class="card-title" style="color:#c084fc">Stages Completed</div>
          <div class="card-value">{' → '.join(tracking.get('stages_completed', [])) or 'none yet'}</div>
        </div>""", unsafe_allow_html=True)
        c3.markdown(f"""
        <div class="component-card card-workflow">
          <div class="card-title" style="color:#c084fc">Tracker Status</div>
          <div class="card-value">{tracking.get('status', 'normal').upper()}</div>
        </div>""", unsafe_allow_html=True)

        if violations:
            for v in violations:
                st.warning(f"⚠️ **Violation:** `{v.get('type')}` — {v.get('message')}")
        else:
            st.success("✅ Stage sequence is correct: build → test → deploy")

    st.markdown("---")

    # ④ PROFILER
    with st.container():
        st.markdown("""<div class="section-header">④ PROFILER ENGINE — behavioral scores calculated</div>""", unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(f"""
        <div class="component-card card-profiler">
          <div class="card-title" style="color:#fb923c">Pipeline Risk Score</div>
          <div class="card-value">{pip_prof.get('risk_score', 0):.2f} / 1.0</div>
        </div>""", unsafe_allow_html=True)
        c2.markdown(f"""
        <div class="component-card card-profiler">
          <div class="card-title" style="color:#fb923c">Developer Risk Score</div>
          <div class="card-value">{dev_prof.get('risk_score', 0):.2f} / 1.0</div>
        </div>""", unsafe_allow_html=True)
        c3.markdown(f"""
        <div class="component-card card-profiler">
          <div class="card-title" style="color:#fb923c">Pipeline Trend</div>
          <div class="card-value">{'🔴 Degrading' if pip_prof.get('trend') == 'degrading' else '🟢 Improving' if pip_prof.get('trend') == 'improving' else '🟡 Stable'}</div>
        </div>""", unsafe_allow_html=True)
        c4.markdown(f"""
        <div class="component-card card-profiler">
          <div class="card-title" style="color:#fb923c">Most Toxic File</div>
          <div class="card-value" style="font-family:monospace;font-size:12px">{pip_prof.get('most_toxic_file', 'N/A')}</div>
        </div>""", unsafe_allow_html=True)
        st.caption(f"Pipeline failure rate: **{(pip_prof.get('total_failures',0)/max(pip_prof.get('total_runs',1),1)*100):.1f}%** over {pip_prof.get('total_runs',0)} runs  |  Developer failure rate: **{(dev_prof.get('total_failures',0)/max(dev_prof.get('total_pushes',1),1)*100):.1f}%** over {dev_prof.get('total_pushes',0)} pushes")

    st.markdown("---")

    # ⑤ RULE ENGINE
    with st.container():
        st.markdown("""<div class="section-header">⑤ RULE ENGINE — hardcoded + learned rules evaluated</div>""", unsafe_allow_html=True)
        if triggered:
            high_rules = [r for r in triggered if r.get("severity") == "HIGH"]
            med_rules  = [r for r in triggered if r.get("severity") == "MEDIUM"]
            low_rules  = [r for r in triggered if r.get("severity") == "LOW"]

            rc1, rc2, rc3 = st.columns(3)
            rc1.metric("HIGH Severity Rules", len(high_rules))
            rc2.metric("MEDIUM Severity Rules", len(med_rules))
            rc3.metric("LOW Severity Rules", len(low_rules))

            for rule in triggered:
                sev = rule.get("severity", "LOW")
                color = "#ef4444" if sev == "HIGH" else "#eab308" if sev == "MEDIUM" else "#22c55e"
                st.markdown(f"""
                <div class="component-card card-rule" style="margin-bottom:6px">
                  <span style="color:{color};font-family:monospace;font-size:11px;font-weight:700">[{sev}]</span>
                  <span style="color:#e2e8f0;margin-left:8px">{rule.get('name')}</span>
                  <span style="color:#64748b;margin-left:8px">→ {rule.get('action')}</span>
                  <div style="color:#94a3b8;font-size:12px;margin-top:4px">{rule.get('reason','')}</div>
                </div>""", unsafe_allow_html=True)
        else:
            st.success("No rules triggered — event appears safe")

    st.markdown("---")

    # ⑥ LLM
    with st.container():
        st.markdown("""<div class="section-header">⑥ LLM — Groq / Llama 3.3 70B — behavioral reasoning</div>""", unsafe_allow_html=True)
        lc1, lc2 = st.columns([1, 1])
        with lc1:
            st.markdown(f"""
            <div class="component-card card-llm">
              <div class="card-title" style="color:#38bdf8">Behavioral Analysis</div>
              <div class="card-value" style="font-size:13px;line-height:1.6">{llm_result.get('personality_summary','')}</div>
            </div>""", unsafe_allow_html=True)
            st.markdown(f"""
            <div class="component-card card-llm">
              <div class="card-title" style="color:#38bdf8">Root Cause</div>
              <div class="card-value">{llm_result.get('root_cause','')}</div>
            </div>""", unsafe_allow_html=True)
        with lc2:
            st.markdown(f"""
            <div class="component-card card-llm">
              <div class="card-title" style="color:#38bdf8">Prediction</div>
              <div class="card-value">{llm_result.get('prediction','')}</div>
            </div>""", unsafe_allow_html=True)
            prev = llm_result.get("prevention_rule", {})
            st.markdown(f"""
            <div class="component-card card-llm">
              <div class="card-title" style="color:#38bdf8">Prevention Rule Generated</div>
              <div class="card-value" style="font-size:12px">{prev.get('condition','')}</div>
              <div style="color:#64748b;font-size:11px;margin-top:4px">Confidence: {prev.get('confidence',0):.0%}</div>
            </div>""", unsafe_allow_html=True)

        # Suggested actions
        actions = llm_result.get("suggested_actions", [])
        if actions:
            st.markdown("**⚡ AI Suggested Actions:**")
            ac1, ac2, ac3 = st.columns(len(actions) if len(actions) <= 3 else 3)
            cols = [ac1, ac2, ac3]
            for i, action in enumerate(actions[:3]):
                cols[i].info(action)

    st.markdown("---")

    # ⑦ ACTION ENGINE
    with st.container():
        st.markdown("""<div class="section-header">⑦ ACTION ENGINE — corrective action executed</div>""", unsafe_allow_html=True)
        ac1, ac2, ac3, ac4 = st.columns(4)
        decision_str = decision.get("decision", "").replace("_", " ").upper()
        blocked = action_res.get("blocked", False)

        ac1.markdown(f"""
        <div class="component-card card-action">
          <div class="card-title" style="color:#f472b6">Decision</div>
          <div class="card-value">{decision_str}</div>
        </div>""", unsafe_allow_html=True)
        ac2.markdown(f"""
        <div class="component-card card-action">
          <div class="card-title" style="color:#f472b6">Pipeline Blocked</div>
          <div class="card-value">{"🔴 YES" if blocked else "🟢 NO"}</div>
        </div>""", unsafe_allow_html=True)
        ac3.markdown(f"""
        <div class="component-card card-action">
          <div class="card-title" style="color:#f472b6">Urgency</div>
          <div class="card-value">{decision.get('urgency','')}</div>
        </div>""", unsafe_allow_html=True)
        ac4.markdown(f"""
        <div class="component-card card-action">
          <div class="card-title" style="color:#f472b6">Notify Team</div>
          <div class="card-value">{"🔔 YES" if decision.get('notify_team') else "🔕 NO"}</div>
        </div>""", unsafe_allow_html=True)

        st.info(f"**Action message:** {action_res.get('message','')}")

    st.markdown("---")
    st.subheader("📋 Recent Pipeline Events")
    st.dataframe(_recent_df(8), use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — PERSONALITY PROFILES
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.header("Pipeline Personality Profiles")
    st.caption("Each pipeline develops a unique behavioral fingerprint over time")

    pipelines = sorted(st.session_state.sm.get_all_pipelines())
    for pipeline_name in pipelines:
        profile = st.session_state.sm.get_pipeline_profile(pipeline_name)
        if not profile:
            continue
        total_runs     = profile.get("total_runs", 0)
        total_failures = profile.get("total_failures", 0)
        failure_rate   = (total_failures / total_runs * 100.0) if total_runs else 0.0
        trend          = profile.get("trend", "stable")
        trend_icon     = "🔴" if trend == "degrading" else "🟢" if trend == "improving" else "🟡"

        with st.container(border=True):
            h1, h2 = st.columns([3, 1])
            with h1:
                st.subheader(f"📦 {pipeline_name}")
            with h2:
                st.markdown(f"**{trend_icon} {trend.upper()}**")

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Runs", total_runs)
            m2.metric("Failure Rate", f"{failure_rate:.1f}%")
            m3.metric("Risk Score", f"{profile.get('risk_score', 0.0):.2f}")
            m4.metric("Flakiness", f"{profile.get('flakiness_score', 0.0):.2f}")

            d1, d2 = st.columns(2)
            with d1:
                st.markdown(f"🔥 **Most dangerous developer:** `{profile.get('most_dangerous_developer','')}`")
                st.markdown(f"☠️ **Most toxic file:** `{profile.get('most_toxic_file','')}`")
            with d2:
                heatmap = profile.get("failure_heatmap", {}) or {}
                days = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]
                day_rates = {}
                for day in days:
                    m = float(heatmap.get(f"{day}_morning", 0.0))
                    e = float(heatmap.get(f"{day}_evening", 0.0))
                    day_rates[day[:3].upper()] = round((m + e) / 2.0, 4)
                st.caption("Failure rate by day of week")
                st.bar_chart(pd.DataFrame({"failure rate": day_rates}), height=120)

    st.divider()
    st.subheader("👥 Developer Risk Leaderboard")
    st.caption("Sorted by risk score — dev_alice highlighted in red")

    developers = st.session_state.sm.get_all_developers()
    rows = []
    for dev in developers:
        p = st.session_state.sm.get_developer_profile(dev)
        if p:
            pushes = p.get("total_pushes", 0)
            fails  = p.get("total_failures", 0)
            rows.append({
                "Developer": p.get("developer"),
                "Total Pushes": pushes,
                "Failures": fails,
                "Failure Rate": f"{(fails/pushes*100) if pushes else 0:.1f}%",
                "Risk Score": round(p.get("risk_score", 0.0), 2),
                "Most Failed Pipeline": p.get("most_failed_pipeline", ""),
            })

    if rows:
        dev_df = pd.DataFrame(rows).sort_values("Risk Score", ascending=False)
        def _style(row):
            return ["background-color:#3f0808;color:#fca5a5"] * len(row) if row["Developer"] == "dev_alice" else [""] * len(row)
        st.dataframe(dev_df.style.apply(_style, axis=1), use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — AI REASONING + POST MORTEM
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.header("🧠 AI Pipeline Intelligence")
    latest = st.session_state.latest_result

    if not latest:
        st.info("Run a simulation from the sidebar to see AI reasoning")
    else:
        llm_result = latest["llm_result"]
        risk_level = str(llm_result.get("risk_level", "LOW")).upper()
        risk_color = _risk_color(risk_level)

        st.markdown(f"""
        <div style='background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:20px;margin-bottom:20px'>
          <div style='font-size:11px;color:#64748b;font-family:monospace;letter-spacing:0.1em;margin-bottom:8px'>GROQ / LLAMA 3.3 70B — FULL ANALYSIS</div>
          <div style='font-size:15px;color:#e2e8f0;line-height:1.7'>{llm_result.get('personality_summary','')}</div>
        </div>
        """, unsafe_allow_html=True)

        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("#### 🔮 Failure Prediction")
            st.markdown(llm_result.get("prediction", ""))
        with col2:
            st.markdown("#### 🔍 Root Cause")
            st.markdown(llm_result.get("root_cause", ""))
        with col3:
            st.markdown("#### 🛡️ Prevention Rule")
            prev = llm_result.get("prevention_rule", {})
            st.markdown(f"**Condition:** {prev.get('condition','')}")
            st.markdown(f"**Action:** {prev.get('action','')}")
            st.markdown(f"**Confidence:** {prev.get('confidence',0):.0%}")

        st.divider()
        st.subheader("📋 Generate Incident Report")
        st.caption("Triggers post-mortem generator → saves markdown file → extracts new rule → feeds back to rule engine")

        if st.button("📋 Generate Incident Report", type="primary"):
            with st.spinner("Generating post-mortem via LLM..."):
                pm_result = st.session_state.pm.run_full_postmortem(
                    latest["event"], latest["pip_prof"], latest["dev_prof"],
                    latest["triggered"], latest["llm_result"], latest["action_res"])
                st.session_state.latest_pm = pm_result
            st.success("Incident report generated and saved to /docs")

        if "latest_pm" in st.session_state:
            pm = st.session_state.latest_pm
            st.subheader(pm.get("title", "Incident Report"))

            t1, t2 = st.columns([2, 1])
            with t1:
                st.info(pm.get("summary", ""))
                st.markdown("**⏱️ Incident Timeline**")
                timeline_steps = ["T+0min: Push detected", "T+1min: Anomaly detected",
                                  "T+2min: Rules triggered", "T+3min: LLM analyzed", "T+4min: Action taken"]
                for step in timeline_steps:
                    st.markdown(f"→ `{step}`")
            with t2:
                st.markdown("**Incident Report saved to:**")
                st.code(pm.get("file_path", "").split("pipeline-personality-profiler/")[-1])
                learned = pm.get("rule_learned", {})
                st.success(f"✅ **New Rule Learned**\n\n{learned.get('condition','')}\n\n→ {learned.get('action','')}")
                st.caption(f"Rule ID: `{learned.get('rule_id','')}` | Confidence: {learned.get('confidence',0):.0%}")

st.divider()
st.caption("Pipeline Personality Profiler  |  AI Only Project  |  Groq LLM + Streamlit  |  All code generated by Cursor AI")