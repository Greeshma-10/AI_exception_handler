# Handles LLM API calls for pipeline event analysis using Groq.

import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import json

from groq import Groq


class LLMHandler:
    """Wrapper for Groq-based CI/CD event analysis."""

    def __init__(self, groq_api_key):
        self.groq_api_key = groq_api_key
        self.client = Groq(api_key=groq_api_key)
        self.model = "llama-3.3-70b-versatile"

    @staticmethod
    def format_failure_rate(runs_list) -> float:
        """Return failure rate percentage for a list of run dictionaries."""
        if not runs_list:
            return 0.0
        failures = sum(1 for run in runs_list if run.get("status") == "failure")
        return round((failures / len(runs_list)) * 100.0, 2)

    def _default_error_response(self, error_message):
        return {
            "error": str(error_message),
            "failure_probability": 0.0,
            "risk_level": "LOW",
            "personality_summary": "",
            "root_cause": "",
            "prediction": "",
            "suggested_actions": [],
            "prevention_rule": {
                "condition": "",
                "action": "",
                "confidence": 0.0,
            },
        }

    def analyze_pipeline_event(
        self,
        event: dict,
        pipeline_profile: dict,
        developer_profile: dict,
        triggered_rules: list,
        rule_summary: str,
    ) -> dict:
        """Analyze event risk and return parsed JSON response from Groq."""
        try:
            total_runs = pipeline_profile.get("total_runs", 0)
            total_failures = pipeline_profile.get("total_failures", 0)
            failure_rate = round((total_failures / total_runs) * 100.0, 2) if total_runs else 0.0

            dev_total_pushes = developer_profile.get("total_pushes", 0)
            dev_total_failures = developer_profile.get("total_failures", 0)
            dev_failure_rate = (
                round((dev_total_failures / dev_total_pushes) * 100.0, 2)
                if dev_total_pushes
                else 0.0
            )

            triggered_rule_names = [rule.get("name", "") for rule in triggered_rules]

            system_prompt = (
                "You are an AI pipeline reliability engineer. You analyze CI/CD "
                "pipeline events and predict failures based on behavioral patterns. "
                "Always respond in valid JSON only. No markdown, no explanation "
                "outside JSON."
            )

            user_prompt = (
                "Analyze this CI/CD pipeline event and provide prediction.\n\n"
                "CURRENT EVENT:\n"
                f"- Pipeline: {event.get('pipeline_name')}\n"
                f"- Developer: {event.get('developer')}\n"
                f"- Files Changed: {event.get('files_changed')}\n"
                f"- Branch: {event.get('branch')}\n"
                f"- Stage: {event.get('stage')}\n"
                f"- Timestamp: {event.get('timestamp')}\n"
                f"- Is Duplicate: {event.get('is_duplicate')}\n"
                f"- Is Delayed: {event.get('is_delayed')}\n"
                f"- Has Conflict: {event.get('has_conflict')}\n\n"
                "PIPELINE PERSONALITY PROFILE:\n"
                f"- Total Runs: {pipeline_profile.get('total_runs', 0)}\n"
                f"- Failure Rate: {failure_rate}%\n"
                f"- Flakiness Score: {pipeline_profile.get('flakiness_score', 0.0)}\n"
                f"- Risk Score: {pipeline_profile.get('risk_score', 0.0)}\n"
                f"- Most Dangerous Developer: {pipeline_profile.get('most_dangerous_developer', '')}\n"
                f"- Most Toxic File: {pipeline_profile.get('most_toxic_file', '')}\n"
                f"- Trend: {pipeline_profile.get('trend', '')}\n\n"
                "DEVELOPER PROFILE:\n"
                f"- Developer: {developer_profile.get('developer', '')}\n"
                f"- Total Pushes: {developer_profile.get('total_pushes', 0)}\n"
                f"- Failure Rate: {dev_failure_rate}%\n"
                f"- Risk Score: {developer_profile.get('risk_score', 0.0)}\n"
                f"- Most Toxic Files: {developer_profile.get('most_toxic_files', [])}\n\n"
                "RULE ENGINE FINDINGS:\n"
                f"{rule_summary}\n"
                f"Triggered Rules: {triggered_rule_names}\n\n"
                "Based on all this context respond with this exact JSON:\n"
                "{\n"
                "  'failure_probability': <float 0.0 to 1.0>,\n"
                "  'risk_level': <'LOW' or 'MEDIUM' or 'HIGH' or 'CRITICAL'>,\n"
                "  'personality_summary': <2-3 sentence behavioral summary of this pipeline>,\n"
                "  'root_cause': <most likely root cause if this fails>,\n"
                "  'prediction': <what will likely happen>,\n"
                "  'suggested_actions': [<list of 2-3 specific actionable suggestions>],\n"
                "  'prevention_rule': {\n"
                "    'condition': <if X then Y format>,\n"
                "    'action': <what to do>,\n"
                "    'confidence': <float 0.0 to 1.0>\n"
                "  }\n"
                "}"
            )

            completion = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
            )
            content = completion.choices[0].message.content
            if not content:
                return self._default_error_response("Groq returned empty response")

            cleaned = content.strip()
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
        except Exception as exc:
            return self._default_error_response(exc)


if __name__ == "__main__":
    import json
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(__file__)))
    from config import GROQ_API_KEY
    from event_simulator import generate_batch, generate_event
    from state_manager import StateManager
    from profiler import Profiler
    from rule_engine import RuleEngine

    sm = StateManager()
    events = generate_batch(100)
    for e in events:
        sm.save_event(e)

    profiler = Profiler(sm)
    profiler.build_all_profiles()

    re = RuleEngine(sm)
    llm = LLMHandler(groq_api_key=GROQ_API_KEY)

    # High risk event
    event = generate_event()
    event["developer"] = "dev_alice"
    event["files_changed"] = ["auth.js", "payment.py"]

    pipeline_profile = profiler.build_full_pipeline_profile(event["pipeline_name"])
    developer_profile = profiler.build_full_developer_profile("dev_alice")

    triggered = re.evaluate_event(event, pipeline_profile, developer_profile)
    rule_summary = re.get_rule_summary(triggered)

    print("Calling Groq API...")
    result = llm.analyze_pipeline_event(
        event, pipeline_profile, developer_profile, triggered, rule_summary
    )

    print("\n=== LLM Analysis ===")
    print(json.dumps(result, indent=2))
