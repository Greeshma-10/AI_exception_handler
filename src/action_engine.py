# Decides and executes corrective actions from LLM and rule outputs.

import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import datetime
import json

from state_manager import StateManager


class ActionEngine:
    """Decision and execution layer for pipeline corrective actions."""

    def __init__(self, state_manager: StateManager):
        self.state_manager = state_manager
        self.action_log = []

    def decide_action(self, llm_result: dict, triggered_rules: list) -> dict:
        """Decide next action based on risk and rule signals."""
        risk_level = str(llm_result.get("risk_level", "LOW")).upper()
        suggested_actions = llm_result.get("suggested_actions", []) or []
        rule_actions = [rule.get("action", "") for rule in triggered_rules]
        rule_ids = {rule.get("rule_id") for rule in triggered_rules}
        rule_names = [str(rule.get("name", "")).lower() for rule in triggered_rules]

        has_conflict = "RULE_006" in rule_ids or "halt_and_notify" in rule_actions
        is_duplicate = "RULE_004" in rule_ids or "skip_pipeline" in rule_actions

        text_blob = " ".join(
            [
                json.dumps(suggested_actions),
                str(llm_result.get("personality_summary", "")),
                str(llm_result.get("root_cause", "")),
                str(llm_result.get("prediction", "")),
                " ".join(rule_names),
            ]
        ).lower()
        flakiness_detected = "flaky" in text_blob or "flakiness" in text_blob or "rerun" in text_blob

        if is_duplicate:
            return {
                "decision": "skip_pipeline",
                "reason": "Duplicate event detected; skipping pipeline execution.",
                "urgency": "IMMEDIATE",
                "notify_team": False,
                "block_pipeline": True,
            }

        if has_conflict:
            return {
                "decision": "halt_and_notify",
                "reason": "Conflicting pipeline signals detected and require intervention.",
                "urgency": "IMMEDIATE",
                "notify_team": True,
                "block_pipeline": True,
            }

        if risk_level in ("CRITICAL", "HIGH"):
            return {
                "decision": "halt_and_notify",
                "reason": f"{risk_level} risk from LLM analysis requires immediate halt.",
                "urgency": "IMMEDIATE",
                "notify_team": True,
                "block_pipeline": True,
            }

        if flakiness_detected:
            return {
                "decision": "auto_rerun",
                "reason": "Flakiness indicators detected; rerun pipeline before escalation.",
                "urgency": "BEFORE_MERGE",
                "notify_team": False,
                "block_pipeline": False,
            }

        if risk_level == "MEDIUM":
            return {
                "decision": "warn_developer",
                "reason": "Medium risk detected; developer warning recommended.",
                "urgency": "BEFORE_MERGE",
                "notify_team": False,
                "block_pipeline": False,
            }

        return {
            "decision": "flag_and_continue",
            "reason": "Low risk event; continue pipeline with informational flag.",
            "urgency": "INFORMATIONAL",
            "notify_team": False,
            "block_pipeline": False,
        }

    def execute_action(self, decision: dict, event: dict, llm_result: dict) -> dict:
        """Simulate action execution, print report, and log result."""
        action = decision.get("decision", "flag_and_continue")
        pipeline = event.get("pipeline_name", "unknown")
        developer = event.get("developer", "unknown")
        blocked = bool(decision.get("block_pipeline", False))
        notify_team = bool(decision.get("notify_team", False))
        urgency = decision.get("urgency", "INFORMATIONAL")
        timestamp = datetime.datetime.utcnow().isoformat()

        base_message = {
            "halt_and_notify": f"Pipeline halted. {developer} notified.",
            "warn_developer": f"Warning sent to {developer}.",
            "require_review": "Manual code review required before merge.",
            "auto_rerun": "Pipeline rerun initiated automatically.",
            "flag_and_continue": "Pipeline flagged and continued.",
            "skip_pipeline": "Duplicate signal detected; pipeline skipped.",
        }.get(action, "Action executed.")

        if notify_team:
            base_message += " Team alerted."

        execution_result = {
            "action_taken": action,
            "pipeline": pipeline,
            "developer": developer,
            "message": base_message,
            "timestamp": timestamp,
            "llm_reasoning": llm_result.get("personality_summary", ""),
            "blocked": blocked,
            "urgency": urgency,
            "suggested_actions": llm_result.get("suggested_actions", []) or [],
        }

        print(f"[ACTION] {action} | pipeline={pipeline} | developer={developer} | blocked={blocked}")
        print(f"[REASON] {decision.get('reason', '')}")
        print(f"[MESSAGE] {base_message}")

        self.action_log.append(execution_result)
        return execution_result

    def print_action_report(self, execution_result: dict):
        """Print a formatted action report for console inspection."""
        def fit(text, width=40):
            text = str(text)
            if len(text) <= width:
                return text
            return text[: width - 3] + "..."

        print("+------------------------------------------+")
        print("|          PIPELINE ACTION REPORT          |")
        print("+------------------------------------------+")
        print(f"| Pipeline : {fit(execution_result.get('pipeline', '')):<30} |")
        print(f"| Developer: {fit(execution_result.get('developer', '')):<30} |")
        print(f"| Decision : {fit(str(execution_result.get('action_taken', '')).upper()):<30} |")
        print(f"| Urgency  : {fit(execution_result.get('urgency', '')):<30} |")
        blocked = "YES" if execution_result.get("blocked") else "NO"
        print(f"| Blocked  : {blocked:<30} |")
        print("+------------------------------------------+")
        print("| AI REASONING:                            |")
        print(f"| {fit(execution_result.get('llm_reasoning', ''), 40):<40} |")
        print("+------------------------------------------+")
        print("| SUGGESTED ACTIONS:                       |")
        suggestions = execution_result.get("suggested_actions", []) or []
        if not suggestions:
            print("| 1. None                                  |")
        else:
            for idx, action in enumerate(suggestions[:3], start=1):
                line = f"{idx}. {action}"
                print(f"| {fit(line, 40):<40} |")
        print("+------------------------------------------+")

    def get_action_log(self) -> list:
        """Return actions taken during current session."""
        return self.action_log


if __name__ == "__main__":
    import json
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(__file__)))
    from config import GROQ_API_KEY
    from event_simulator import generate_event, generate_batch
    from state_manager import StateManager
    from profiler import Profiler
    from rule_engine import RuleEngine
    from llm_handler import LLMHandler

    sm = StateManager()
    events = generate_batch(100)
    for e in events:
        sm.save_event(e)

    profiler = Profiler(sm)
    profiler.build_all_profiles()
    re = RuleEngine(sm)
    llm = LLMHandler(groq_api_key=GROQ_API_KEY)
    ae = ActionEngine(sm)

    # High risk scenario
    event = generate_event()
    event["developer"] = "dev_alice"
    event["files_changed"] = ["auth.js", "payment.py"]
    event["has_conflict"] = False
    event["is_duplicate"] = False

    pipeline_profile = profiler.build_full_pipeline_profile(event["pipeline_name"])
    developer_profile = profiler.build_full_developer_profile("dev_alice")
    triggered = re.evaluate_event(event, pipeline_profile, developer_profile)
    rule_summary = re.get_rule_summary(triggered)
    llm_result = llm.analyze_pipeline_event(
        event, pipeline_profile, developer_profile, triggered, rule_summary
    )

    decision = ae.decide_action(llm_result, triggered)
    result = ae.execute_action(decision, event, llm_result)
    ae.print_action_report(result)
