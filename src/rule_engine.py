# Evaluates hardcoded and learned rules for failure pattern detection.

import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import datetime
import json
import uuid

from state_manager import StateManager


class RuleEngine:
    """Runs rule checks against events and profile context."""

    def __init__(self, state_manager: StateManager):
        self.state_manager = state_manager
        self.hardcoded_rules = [
            {
                "rule_id": "RULE_001",
                "name": "High Risk Developer Push",
                "condition": "developer_risk_score > 0.7",
                "action": "warn_developer",
                "severity": "HIGH",
            },
            {
                "rule_id": "RULE_002",
                "name": "Toxic File Combination",
                "condition": "auth.js AND payment.py in files_changed",
                "action": "require_review",
                "severity": "HIGH",
            },
            {
                "rule_id": "RULE_003",
                "name": "Friday Evening Push",
                "condition": "day=friday AND hour>=17",
                "action": "warn_developer",
                "severity": "MEDIUM",
            },
            {
                "rule_id": "RULE_004",
                "name": "Duplicate Event Detected",
                "condition": "is_duplicate=true",
                "action": "skip_pipeline",
                "severity": "MEDIUM",
            },
            {
                "rule_id": "RULE_005",
                "name": "Delayed Event Detected",
                "condition": "is_delayed=true",
                "action": "flag_and_continue",
                "severity": "LOW",
            },
            {
                "rule_id": "RULE_006",
                "name": "Conflicting Signals",
                "condition": "has_conflict=true",
                "action": "halt_and_notify",
                "severity": "HIGH",
            },
            {
                "rule_id": "RULE_007",
                "name": "Pipeline Degrading Trend",
                "condition": "pipeline_trend=degrading",
                "action": "notify_team",
                "severity": "MEDIUM",
            },
            {
                "rule_id": "RULE_008",
                "name": "High Pipeline Risk Score",
                "condition": "pipeline_risk_score > 0.7",
                "action": "require_review",
                "severity": "HIGH",
            },
        ]

    @staticmethod
    def _parse_timestamp(value):
        try:
            return datetime.datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _as_float(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _evaluate_condition(self, condition, event, pipeline_profile, developer_profile):
        """Evaluate known condition formats and return triggered/reason."""
        files_changed = event.get("files_changed") or []
        developer = event.get("developer", "unknown")
        ts = self._parse_timestamp(event.get("timestamp"))
        developer_risk = self._as_float(developer_profile.get("risk_score"))
        pipeline_risk = self._as_float(pipeline_profile.get("risk_score"))
        trend = str(pipeline_profile.get("trend", ""))

        if condition == "developer_risk_score > 0.7":
            triggered = developer_risk > 0.7
            return triggered, f"{developer} has risk score {round(developer_risk, 4)}"

        if condition == "auth.js AND payment.py in files_changed":
            triggered = "auth.js" in files_changed and "payment.py" in files_changed
            return triggered, f"files_changed={files_changed}"

        if condition == "day=friday AND hour>=17":
            triggered = bool(ts and ts.weekday() == 4 and ts.hour >= 17)
            if ts:
                return triggered, f"event time is {ts.strftime('%A %H:%M')}"
            return False, "event timestamp missing or invalid"

        if condition == "is_duplicate=true":
            triggered = bool(event.get("is_duplicate"))
            return triggered, f"is_duplicate={bool(event.get('is_duplicate'))}"

        if condition == "is_delayed=true":
            triggered = bool(event.get("is_delayed"))
            return triggered, f"is_delayed={bool(event.get('is_delayed'))}"

        if condition == "has_conflict=true":
            triggered = bool(event.get("has_conflict"))
            return triggered, f"has_conflict={bool(event.get('has_conflict'))}"

        if condition == "pipeline_trend=degrading":
            triggered = trend == "degrading"
            return triggered, f"pipeline trend is {trend or 'unknown'}"

        if condition == "pipeline_risk_score > 0.7":
            triggered = pipeline_risk > 0.7
            return triggered, f"pipeline risk score {round(pipeline_risk, 4)}"

        # Learned-rule fallback: support contains syntax: "field contains value".
        # This keeps learned rules simple and deterministic without eval.
        lowered = condition.lower()
        if " contains " in lowered:
            field, value = lowered.split(" contains ", 1)
            field = field.strip()
            value = value.strip().strip("'\"")
            candidate = ""
            if field == "developer":
                candidate = str(event.get("developer", "")).lower()
            elif field == "pipeline_name":
                candidate = str(event.get("pipeline_name", "")).lower()
            elif field == "stage":
                candidate = str(event.get("stage", "")).lower()
            triggered = value in candidate
            return triggered, f"{field}={candidate}"

        return False, f"unsupported condition: {condition}"

    def evaluate_event(self, event: dict, pipeline_profile: dict, developer_profile: dict) -> list:
        """Evaluate hardcoded and learned rules and return triggered rules."""
        triggered_rules = []

        for rule in self.hardcoded_rules:
            triggered, reason = self._evaluate_condition(
                rule["condition"], event, pipeline_profile, developer_profile
            )
            if triggered:
                triggered_rules.append(
                    {
                        "rule_id": rule["rule_id"],
                        "name": rule["name"],
                        "triggered": True,
                        "severity": rule["severity"],
                        "action": rule["action"],
                        "reason": reason,
                    }
                )

        learned_rules = self.state_manager.get_all_learned_rules()
        for rule in learned_rules:
            condition = rule.get("condition", "")
            triggered, reason = self._evaluate_condition(
                condition, event, pipeline_profile, developer_profile
            )
            if triggered:
                triggered_rules.append(
                    {
                        "rule_id": rule.get("rule_id", ""),
                        "name": f"Learned Rule ({rule.get('rule_id', '')})",
                        "triggered": True,
                        "severity": "MEDIUM",
                        "action": rule.get("action", "notify_team"),
                        "reason": reason,
                    }
                )

        return triggered_rules

    def get_highest_severity(self, triggered_rules: list) -> str:
        """Return highest severity in HIGH > MEDIUM > LOW > NONE order."""
        if not triggered_rules:
            return "NONE"
        priorities = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
        highest = 0
        highest_label = "NONE"
        for rule in triggered_rules:
            severity = str(rule.get("severity", "NONE")).upper()
            score = priorities.get(severity, 0)
            if score > highest:
                highest = score
                highest_label = severity
        return highest_label

    def get_recommended_actions(self, triggered_rules: list) -> list:
        """Return deduplicated action list from triggered rules."""
        actions = []
        seen = set()
        for rule in triggered_rules:
            action = rule.get("action")
            if action and action not in seen:
                seen.add(action)
                actions.append(action)
        return actions

    def add_learned_rule(self, condition: str, action: str, confidence: float) -> dict:
        """Create and persist a learned rule, then return it."""
        rule = {
            "rule_id": f"LRN_{uuid.uuid4().hex[:8].upper()}",
            "condition": condition,
            "action": action,
            "confidence": float(confidence),
            "times_triggered": 0,
            "created_at": datetime.datetime.utcnow().isoformat(),
        }
        self.state_manager.save_learned_rule(rule)
        return rule

    def get_rule_summary(self, triggered_rules: list) -> str:
        """Return plain English summary of triggered rules."""
        if not triggered_rules:
            return "No rules were triggered."

        grouped = {"HIGH": [], "MEDIUM": [], "LOW": []}
        for rule in triggered_rules:
            sev = str(rule.get("severity", "LOW")).upper()
            if sev not in grouped:
                grouped[sev] = []
            grouped[sev].append(rule.get("name", "Unnamed Rule"))

        for severity in ("HIGH", "MEDIUM", "LOW"):
            names = grouped.get(severity, [])
            if names:
                return (
                    f"{len(names)} {severity} severity rules triggered: "
                    + ", ".join(names)
                )
        return "No rules were triggered."


if __name__ == "__main__":
    from event_simulator import generate_event, simulate_conflict
    from profiler import Profiler
    import json

    sm = StateManager()
    profiler = Profiler(sm)

    # Generate events first
    from event_simulator import generate_batch

    events = generate_batch(100)
    for e in events:
        sm.save_event(e)

    profiler.build_all_profiles()

    re = RuleEngine(sm)

    # Test with a high risk event
    event = generate_event()
    event["developer"] = "dev_alice"
    event["files_changed"] = ["auth.js", "payment.py"]
    event["is_duplicate"] = False
    event["has_conflict"] = False

    pipeline_profile = profiler.build_full_pipeline_profile(event["pipeline_name"])
    developer_profile = profiler.build_full_developer_profile(event["developer"])

    triggered = re.evaluate_event(event, pipeline_profile, developer_profile)

    print("=== Triggered Rules ===")
    for rule in triggered:
        print(f"[{rule['severity']}] {rule['name']} -> {rule['action']}")

    print("\n=== Highest Severity ===")
    print(re.get_highest_severity(triggered))

    print("\n=== Recommended Actions ===")
    print(re.get_recommended_actions(triggered))

    print("\n=== Rule Summary ===")
    print(re.get_rule_summary(triggered))
