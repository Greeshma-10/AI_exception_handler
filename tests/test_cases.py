# Contains test cases for profiler workflow components.
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from datetime import datetime, timedelta
from src.event_simulator import (
    generate_event, generate_batch,
    simulate_duplicate, simulate_delayed_event, simulate_conflict
)
from src.state_manager import StateManager
from src.workflow_tracker import WorkflowTracker
from src.profiler import Profiler
from src.rule_engine import RuleEngine


class TestPipelineProfiler(unittest.TestCase):

    def setUp(self):
        self.sm = StateManager()
        events = generate_batch(100)
        for e in events:
            self.sm.save_event(e)
        self.profiler = Profiler(self.sm)
        self.profiler.build_all_profiles()
        self.re = RuleEngine(self.sm)
        self.wt = WorkflowTracker(self.sm)

    def test_event_generation(self):
        event = generate_event()
        required_fields = [
            "event_id", "pipeline_name", "developer",
            "files_changed", "branch", "timestamp",
            "commit_hash", "stage", "status",
            "duration_seconds", "is_duplicate",
            "is_delayed", "has_conflict"
        ]
        for field in required_fields:
            self.assertIn(field, event,
                f"Missing field: {field}")
        self.assertIn(event["status"], ["success", "failure"])
        self.assertIn(event["stage"], ["build", "test", "deploy"])
        print("test_event_generation passed")

    def test_duplicate_detection(self):
        dup1, dup2 = simulate_duplicate()
        self.assertEqual(dup1["commit_hash"], dup2["commit_hash"])
        self.assertTrue(
            dup1["is_duplicate"] or dup2["is_duplicate"]
        )
        print("test_duplicate_detection passed")

    def test_delayed_event_detection(self):
        delayed = simulate_delayed_event()
        self.assertTrue(delayed["is_delayed"])
        event_time = datetime.fromisoformat(delayed["timestamp"])
        now = datetime.now()
        diff = now - event_time
        self.assertGreater(diff.total_seconds(), 3600)
        print("test_delayed_event_detection passed")

    def test_conflict_detection(self):
        c1, c2 = simulate_conflict()
        self.assertEqual(c1["commit_hash"], c2["commit_hash"])
        statuses = {c1["status"], c2["status"]}
        self.assertIn("success", statuses)
        self.assertIn("failure", statuses)
        print("test_conflict_detection passed")

    def test_workflow_stage_order(self):
        commit = "test_order_123"
        stages = ["build", "deploy", "test"]
        violations_found = []
        for stage in stages:
            event = {
                "event_id": f"test_{stage}",
                "pipeline_name": "frontend-service",
                "commit_hash": commit,
                "developer": "dev_bob",
                "stage": stage,
                "status": "success",
                "timestamp": datetime.now().isoformat(),
                "is_duplicate": False,
                "is_delayed": False,
                "has_conflict": False,
                "files_changed": ["api.py"]
            }
            result = self.wt.track_event(event)
            if result["violations"]:
                violations_found.extend(result["violations"])
        self.assertGreater(len(violations_found), 0)
        violation_types = [v["type"] for v in violations_found]
        self.assertTrue(
            any(t in ["stage_skipped", "wrong_order"]
                for t in violation_types)
        )
        print("test_workflow_stage_order passed")

    def test_developer_risk_scoring(self):
        alice = self.profiler.build_full_developer_profile(
            "dev_alice")
        self.assertGreaterEqual(alice["risk_score"], 0.5)
        print("test_developer_risk_scoring passed")

    def test_rule_engine_high_risk(self):
        event = generate_event()
        event["developer"] = "dev_alice"
        event["files_changed"] = ["auth.js", "payment.py"]
        event["is_duplicate"] = False
        event["has_conflict"] = False
        pipeline_profile = \
            self.profiler.build_full_pipeline_profile(
                event["pipeline_name"])
        developer_profile = \
            self.profiler.build_full_developer_profile(
                "dev_alice")
        triggered = self.re.evaluate_event(
            event, pipeline_profile, developer_profile)
        severities = [r["severity"] for r in triggered]
        self.assertIn("HIGH", severities)
        actions = self.re.get_recommended_actions(triggered)
        self.assertTrue(
            any(a in actions for a in [
                "warn_developer",
                "require_review",
                "halt_and_notify"
            ])
        )
        print("test_rule_engine_high_risk passed")

    def test_state_manager_persistence(self):
        event = generate_event()
        event["pipeline_name"] = "frontend-service"
        self.sm.save_event(event)
        # Use a very high limit to ensure we find our event
        runs = self.sm.get_recent_runs("frontend-service", limit=99999)
        event_ids = [r["event_id"] for r in runs]
        self.assertIn(event["event_id"], event_ids)
        print("test_state_manager_persistence passed")

if __name__ == "__main__":
    unittest.main(verbosity=2)