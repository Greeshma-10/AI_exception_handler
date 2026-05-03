# Auto-generates failure postmortems and learns prevention rules.

import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import datetime
import json
import uuid

from llm_handler import LLMHandler
from rule_engine import RuleEngine
from state_manager import StateManager


class PostMortemGenerator:
    """Generates postmortems and feeds learned rules back into rule engine."""

    def __init__(self, state_manager: StateManager, rule_engine: RuleEngine, llm_handler: LLMHandler):
        self.state_manager = state_manager
        self.rule_engine = rule_engine
        self.llm_handler = llm_handler

    @staticmethod
    def _safe_json_parse(text):
        cleaned = (text or "").strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.replace("json", "", 1).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(cleaned[start : end + 1])
            raise

    def _default_postmortem(self, event, pipeline_profile, llm_result, action_result):
        pipeline_name = event.get("pipeline_name", "unknown-pipeline")
        return {
            "title": f"Postmortem: {pipeline_name} failure",
            "summary": "Automatic fallback report generated because LLM postmortem generation failed.",
            "timeline": [
                {"time": "T+0min", "event": "Push detected"},
                {"time": "T+1min", "event": "Anomaly detected"},
                {"time": "T+2min", "event": "Rules triggered"},
                {"time": "T+3min", "event": "LLM analyzed"},
                {"time": "T+4min", "event": "Action taken"},
            ],
            "root_cause": llm_result.get("root_cause", "Insufficient data"),
            "impact": f"Pipeline action: {action_result.get('action_taken', 'unknown')}",
            "what_went_wrong": f"Pipeline trend: {pipeline_profile.get('trend', 'unknown')}",
            "prevention_steps": [
                "Require additional review for risky file combinations.",
                "Alert team earlier for high-risk pushes.",
                "Add rerun policy for flaky stages.",
            ],
            "new_rule": {
                "condition": "if failure_probability > 0.8 then require_review",
                "action": "require_review",
                "confidence": 0.7,
            },
        }

    def generate_postmortem(
        self,
        event,
        pipeline_profile,
        developer_profile,
        triggered_rules,
        llm_result,
        action_result,
    ) -> dict:
        """Generate postmortem JSON using LLM and return parsed dict."""
        try:
            system_prompt = (
                "You are a senior DevOps engineer writing a "
                "post-mortem report. Respond in valid JSON only."
            )

            user_prompt = (
                "Generate a post-mortem for this pipeline failure.\n\n"
                f"Pipeline: {event.get('pipeline_name')}\n"
                f"Developer: {event.get('developer')}\n"
                f"Files: {event.get('files_changed')}\n"
                f"Failure Stage: {event.get('stage')}\n"
                f"Risk Level: {llm_result.get('risk_level', 'UNKNOWN')}\n"
                f"Root Cause: {llm_result.get('root_cause', '')}\n"
                f"Actions Taken: {action_result.get('action_taken', '')}\n"
                f"Pipeline Trend: {pipeline_profile.get('trend', 'stable')}\n\n"
                "Respond with this exact JSON:\n"
                "{\n"
                "  'title': <short title for this incident>,\n"
                "  'summary': <2-3 sentence summary>,\n"
                "  'timeline': [\n"
                "    {'time': 'T+0min', 'event': 'Push detected'},\n"
                "    {'time': 'T+1min', 'event': 'Anomaly detected'},\n"
                "    {'time': 'T+2min', 'event': 'Rules triggered'},\n"
                "    {'time': 'T+3min', 'event': 'LLM analyzed'},\n"
                "    {'time': 'T+4min', 'event': 'Action taken'}\n"
                "  ],\n"
                "  'root_cause': <detailed root cause>,\n"
                "  'impact': <what was the impact>,\n"
                "  'what_went_wrong': <technical explanation>,\n"
                "  'prevention_steps': [<3 specific prevention steps>],\n"
                "  'new_rule': {\n"
                "    'condition': <specific if/then condition>,\n"
                "    'action': <what to do>,\n"
                "    'confidence': <0.0 to 1.0>\n"
                "  }\n"
                "}"
            )

            completion = self.llm_handler.client.chat.completions.create(
                model=self.llm_handler.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
            )
            content = completion.choices[0].message.content if completion.choices else ""
            postmortem = self._safe_json_parse(content)

            # Ensure required top-level keys exist.
            defaults = self._default_postmortem(event, pipeline_profile, llm_result, action_result)
            for key, value in defaults.items():
                postmortem.setdefault(key, value)
            return postmortem
        except Exception:
            return self._default_postmortem(event, pipeline_profile, llm_result, action_result)

    def save_postmortem(self, postmortem: dict, pipeline_name: str) -> str:
        """Save postmortem as markdown file in docs directory and return filepath."""
        timestamp = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_pipeline = str(pipeline_name or "unknown").replace("/", "_").replace(" ", "_")
        filename = f"incident_report_{safe_pipeline}_{timestamp}.md"

        src_dir = __file__.replace("\\", "/").rsplit("/", 1)[0]
        docs_dir = f"{src_dir}/../docs"
        filepath = f"{docs_dir}/{filename}"

        timeline = postmortem.get("timeline", [])
        prevention_steps = postmortem.get("prevention_steps", [])
        new_rule = postmortem.get("new_rule", {})

        lines = [
            f"# {postmortem.get('title', 'Postmortem')}",
            "",
            f"Generated: {datetime.datetime.utcnow().isoformat()}",
            "",
            "## Summary",
            postmortem.get("summary", ""),
            "",
            "## Timeline",
        ]

        if timeline:
            for entry in timeline:
                lines.append(f"- **{entry.get('time', '')}**: {entry.get('event', '')}")
        else:
            lines.append("- Timeline not available.")

        lines.extend(
            [
                "",
                "## Root Cause",
                postmortem.get("root_cause", ""),
                "",
                "## Impact",
                postmortem.get("impact", ""),
                "",
                "## What Went Wrong",
                postmortem.get("what_went_wrong", ""),
                "",
                "## Prevention Steps",
            ]
        )

        if prevention_steps:
            for step in prevention_steps:
                lines.append(f"- {step}")
        else:
            lines.append("- Not provided.")

        lines.extend(
            [
                "",
                "## Learned Rule",
                f"- Condition: {new_rule.get('condition', '')}",
                f"- Action: {new_rule.get('action', '')}",
                f"- Confidence: {new_rule.get('confidence', 0.0)}",
                "",
            ]
        )

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return filepath

    def extract_and_learn_rule(self, postmortem: dict) -> dict:
        """Extract postmortem rule and add it to rule engine as learned rule."""
        new_rule = postmortem.get("new_rule", {}) or {}
        condition = new_rule.get("condition", "")
        action = new_rule.get("action", "notify_team")
        confidence = float(new_rule.get("confidence", 0.0))

        learned_rule = self.rule_engine.add_learned_rule(condition, action, confidence)
        print(f"New rule learned: {condition}")
        return learned_rule

    def run_full_postmortem(
        self,
        event,
        pipeline_profile,
        developer_profile,
        triggered_rules,
        llm_result,
        action_result,
    ) -> dict:
        """Generate, save, and learn from a postmortem; return summary."""
        postmortem = self.generate_postmortem(
            event,
            pipeline_profile,
            developer_profile,
            triggered_rules,
            llm_result,
            action_result,
        )
        filepath = self.save_postmortem(postmortem, event.get("pipeline_name", "unknown"))
        learned_rule = self.extract_and_learn_rule(postmortem)

        return {
            "postmortem_id": str(uuid.uuid4()),
            "pipeline": event.get("pipeline_name"),
            "file_path": filepath,
            "rule_learned": learned_rule,
            "title": postmortem.get("title", ""),
        }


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
    from action_engine import ActionEngine

    sm = StateManager()
    events = generate_batch(100)
    for e in events:
        sm.save_event(e)

    profiler = Profiler(sm)
    profiler.build_all_profiles()
    re = RuleEngine(sm)
    llm = LLMHandler(groq_api_key=GROQ_API_KEY)
    ae = ActionEngine(sm)
    pm = PostMortemGenerator(sm, re, llm)

    event = generate_event()
    event["developer"] = "dev_alice"
    event["files_changed"] = ["auth.js", "payment.py"]
    event["status"] = "failure"

    pipeline_profile = profiler.build_full_pipeline_profile(event["pipeline_name"])
    developer_profile = profiler.build_full_developer_profile("dev_alice")
    triggered = re.evaluate_event(event, pipeline_profile, developer_profile)
    rule_summary = re.get_rule_summary(triggered)
    llm_result = llm.analyze_pipeline_event(
        event, pipeline_profile, developer_profile, triggered, rule_summary
    )
    decision = ae.decide_action(llm_result, triggered)
    action_result = ae.execute_action(decision, event, llm_result)

    print("=== Running Full Post Mortem ===")
    result = pm.run_full_postmortem(
        event, pipeline_profile, developer_profile, triggered, llm_result, action_result
    )

    print(json.dumps(result, indent=2))
    print("\nCheck /docs folder for the markdown postmortem file!")
