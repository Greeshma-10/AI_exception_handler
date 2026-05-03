# Tracks expected vs actual pipeline stage sequences and violations.

import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import datetime
import json

from state_manager import StateManager


EXPECTED_SEQUENCE = ["build", "test", "deploy"]


class WorkflowTracker:
    """Tracks in-progress workflows and detects stage sequence violations."""

    def __init__(self, state_manager: StateManager):
        self.state_manager = state_manager
        self.active_workflows = {}

    @staticmethod
    def _workflow_key(pipeline_name: str, commit_hash: str) -> str:
        return f"{pipeline_name}:{commit_hash}"

    @staticmethod
    def _parse_timestamp(value: str):
        try:
            return datetime.datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return datetime.datetime.utcnow()

    def check_stage_order(self, workflow_key: str, new_stage: str) -> dict:
        """Check whether incoming stage follows expected sequence."""
        workflow = self.active_workflows.get(workflow_key)
        if workflow is None:
            return {"valid": False, "violation": "wrong_order", "message": "Workflow not found."}

        completed = workflow.get("stages_completed", [])
        current_stage = workflow.get("current_stage")

        if new_stage in completed:
            return {
                "valid": False,
                "violation": "stage_repeated",
                "message": f"Stage '{new_stage}' already completed.",
            }

        if current_stage == new_stage:
            return {
                "valid": False,
                "violation": "stage_repeated",
                "message": f"Stage '{new_stage}' repeated consecutively.",
            }

        if not completed:
            if new_stage != EXPECTED_SEQUENCE[0]:
                return {
                    "valid": False,
                    "violation": "wrong_order",
                    "message": f"First stage must be '{EXPECTED_SEQUENCE[0]}'.",
                }
            return {"valid": True, "violation": None, "message": "Valid first stage."}

        expected_next_index = len(completed)
        if expected_next_index >= len(EXPECTED_SEQUENCE):
            return {
                "valid": False,
                "violation": "stage_repeated",
                "message": "Workflow already completed all expected stages.",
            }

        expected_next_stage = EXPECTED_SEQUENCE[expected_next_index]
        if new_stage == expected_next_stage:
            return {"valid": True, "violation": None, "message": "Stage order valid."}

        if new_stage in EXPECTED_SEQUENCE[expected_next_index + 1 :]:
            return {
                "valid": False,
                "violation": "stage_skipped",
                "message": f"Expected '{expected_next_stage}' before '{new_stage}'.",
            }

        return {
            "valid": False,
            "violation": "wrong_order",
            "message": f"Stage '{new_stage}' does not follow '{current_stage}'.",
        }

    def check_if_stuck(self, workflow_key: str) -> bool:
        """Return True if current stage has run longer than 30 minutes."""
        workflow = self.active_workflows.get(workflow_key)
        if not workflow:
            return False
        last_updated = self._parse_timestamp(workflow.get("last_updated"))
        elapsed = datetime.datetime.utcnow() - last_updated
        return elapsed.total_seconds() > 30 * 60

    def track_event(self, event: dict) -> dict:
        """Track incoming workflow event and compute violation status."""
        pipeline_name = event.get("pipeline_name", "")
        commit_hash = event.get("commit_hash", "")
        stage = event.get("stage", "")
        now = datetime.datetime.utcnow()

        workflow_key = self._workflow_key(pipeline_name, commit_hash)
        workflow = self.active_workflows.get(workflow_key)
        if workflow is None:
            workflow = {
                "pipeline_name": pipeline_name,
                "commit_hash": commit_hash,
                "developer": event.get("developer", ""),
                "stages_completed": [],
                "current_stage": "",
                "started_at": now.isoformat(),
                "last_updated": now.isoformat(),
                "violations": [],
            }
            self.active_workflows[workflow_key] = workflow

        order_check = self.check_stage_order(workflow_key, stage)
        if order_check["valid"]:
            workflow["current_stage"] = stage
            workflow["stages_completed"].append(stage)
            workflow["last_updated"] = now.isoformat()
        else:
            violation = {
                "type": order_check["violation"],
                "message": order_check["message"],
                "stage": stage,
                "timestamp": now.isoformat(),
            }
            workflow["violations"].append(violation)
            workflow["current_stage"] = stage
            workflow["last_updated"] = now.isoformat()

        is_stuck = self.check_if_stuck(workflow_key)
        if is_stuck:
            stuck_violation = {
                "type": "stuck_pipeline",
                "message": "Pipeline appears stuck for more than 30 minutes.",
                "stage": workflow.get("current_stage", ""),
                "timestamp": now.isoformat(),
            }
            if stuck_violation not in workflow["violations"]:
                workflow["violations"].append(stuck_violation)

        started_at = self._parse_timestamp(workflow.get("started_at"))
        elapsed_minutes = (now - started_at).total_seconds() / 60.0

        violation_types = [v.get("type") for v in workflow.get("violations", [])]
        is_out_of_order = any(v in ("stage_skipped", "wrong_order") for v in violation_types)
        is_duplicate_stage = "stage_repeated" in violation_types

        status = "normal"
        if is_stuck or is_out_of_order:
            status = "critical"
        elif is_duplicate_stage:
            status = "warning"

        return {
            "workflow_key": workflow_key,
            "current_stage": workflow.get("current_stage"),
            "stages_completed": list(workflow.get("stages_completed", [])),
            "violations": list(workflow.get("violations", [])),
            "is_stuck": is_stuck,
            "is_out_of_order": is_out_of_order,
            "is_duplicate_stage": is_duplicate_stage,
            "elapsed_minutes": round(elapsed_minutes, 2),
            "status": status,
        }

    def get_active_workflows(self) -> list:
        """Return all currently tracked workflows."""
        return [
            {"workflow_key": key, **value}
            for key, value in self.active_workflows.items()
        ]

    def get_violations_summary(self) -> dict:
        """Return aggregated counts for all known violation types."""
        summary = {
            "stage_skipped": 0,
            "stage_repeated": 0,
            "wrong_order": 0,
            "stuck_pipelines": 0,
            "total_violations": 0,
        }

        for workflow in self.active_workflows.values():
            for violation in workflow.get("violations", []):
                vtype = violation.get("type")
                if vtype == "stage_skipped":
                    summary["stage_skipped"] += 1
                elif vtype == "stage_repeated":
                    summary["stage_repeated"] += 1
                elif vtype == "wrong_order":
                    summary["wrong_order"] += 1
                elif vtype == "stuck_pipeline":
                    summary["stuck_pipelines"] += 1
                summary["total_violations"] += 1
        return summary

    def clear_completed_workflow(self, workflow_key: str):
        """Remove workflow from active tracking dictionary."""
        if workflow_key in self.active_workflows:
            del self.active_workflows[workflow_key]

    def get_workflow_status(self, pipeline_name: str, commit_hash: str) -> dict:
        """Return current status for a specific pipeline + commit hash."""
        workflow_key = self._workflow_key(pipeline_name, commit_hash)
        workflow = self.active_workflows.get(workflow_key)
        if not workflow:
            return {}

        now = datetime.datetime.utcnow()
        started_at = self._parse_timestamp(workflow.get("started_at"))
        elapsed_minutes = (now - started_at).total_seconds() / 60.0
        violation_types = [v.get("type") for v in workflow.get("violations", [])]

        return {
            "workflow_key": workflow_key,
            "pipeline_name": workflow.get("pipeline_name"),
            "commit_hash": workflow.get("commit_hash"),
            "developer": workflow.get("developer"),
            "current_stage": workflow.get("current_stage"),
            "stages_completed": list(workflow.get("stages_completed", [])),
            "violations": list(workflow.get("violations", [])),
            "is_stuck": self.check_if_stuck(workflow_key),
            "is_out_of_order": any(v in ("stage_skipped", "wrong_order") for v in violation_types),
            "is_duplicate_stage": "stage_repeated" in violation_types,
            "elapsed_minutes": round(elapsed_minutes, 2),
        }


if __name__ == "__main__":
    from datetime import datetime as dt
    import json
    from event_simulator import generate_batch
    from state_manager import StateManager

    sm = StateManager()
    wt = WorkflowTracker(sm)

    # Simulate normal workflow
    print("=== Normal Workflow ===")
    commit = "abc1234"
    for stage in ["build", "test", "deploy"]:
        event = {
            "event_id": f"test_{stage}",
            "pipeline_name": "frontend-service",
            "commit_hash": commit,
            "developer": "dev_bob",
            "stage": stage,
            "status": "success",
            "timestamp": dt.now().isoformat(),
            "is_duplicate": False,
            "is_delayed": False,
            "has_conflict": False,
            "files_changed": ["api.py"],
        }
        result = wt.track_event(event)
        print(f"Stage: {stage} -> Status: {result['status']}")
        print(f"Violations: {result['violations']}")

    # Simulate out of order workflow
    print("\n=== Out of Order Workflow ===")
    commit2 = "xyz9999"
    for stage in ["build", "deploy", "test"]:
        event = {
            "event_id": f"test2_{stage}",
            "pipeline_name": "auth-service",
            "commit_hash": commit2,
            "developer": "dev_alice",
            "stage": stage,
            "status": "success",
            "timestamp": dt.now().isoformat(),
            "is_duplicate": False,
            "is_delayed": False,
            "has_conflict": False,
            "files_changed": ["auth.js"],
        }
        result = wt.track_event(event)
        print(f"Stage: {stage} -> Status: {result['status']}")
        print(f"Violations: {result['violations']}")

    print("\n=== Violations Summary ===")
    print(json.dumps(wt.get_violations_summary(), indent=2))
