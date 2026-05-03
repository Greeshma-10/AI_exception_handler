# Calculates behavioral profiles for pipelines and developers.

import sys, os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import datetime
import json

from state_manager import StateManager


class Profiler:
    """Builds risk and behavior profiles from stored pipeline events."""

    def __init__(self, state_manager: StateManager):
        self.state_manager = state_manager

    @staticmethod
    def _safe_rate(numerator, denominator):
        if denominator <= 0:
            return 0.0
        return numerator / denominator

    @staticmethod
    def _clip_score(score):
        return max(0.0, min(1.0, round(score, 4)))

    @staticmethod
    def _parse_timestamp(value):
        try:
            return datetime.datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _files_key(files_changed):
        if not isinstance(files_changed, list):
            return ""
        return json.dumps(sorted(files_changed))

    def _get_all_runs_for_pipeline(self, pipeline_name):
        return self.state_manager.get_recent_runs(pipeline_name, limit=100)

    def _get_failing_runs_for_pipeline(self, pipeline_name):
        runs = self.state_manager.get_recent_runs(pipeline_name, limit=100)
        return [run for run in runs if run.get("status") == "failure"]

    def calculate_flakiness_score(self, pipeline_name) -> float:
        """Compute alternating-status instability without file changes."""
        runs = self.state_manager.get_recent_runs(pipeline_name, limit=50)
        runs = list(reversed(runs))
        if len(runs) < 3:
            return 0.0

        alternating_windows = 0
        total_windows = len(runs) - 2
        for idx in range(total_windows):
            first = runs[idx]
            second = runs[idx + 1]
            third = runs[idx + 2]
            same_files = (
                self._files_key(first.get("files_changed"))
                == self._files_key(second.get("files_changed"))
                == self._files_key(third.get("files_changed"))
            )
            s1 = first.get("status")
            s2 = second.get("status")
            s3 = third.get("status")
            if same_files and s1 in ("success", "failure") and s1 == s3 and s1 != s2:
                alternating_windows += 1

        return self._clip_score(self._safe_rate(alternating_windows, total_windows))

    def calculate_developer_risk_score(self, developer) -> float:
        """Compute weighted developer risk from recent runs."""
        runs = self.state_manager.get_developer_runs(developer, limit=50)
        total = len(runs)
        if total == 0:
            return 0.0

        failures = [run for run in runs if run.get("status") == "failure"]
        base_risk = self._safe_rate(len(failures), total)
        score = base_risk

        critical_touches = 0
        for run in runs:
            changed = run.get("files_changed") or []
            if "auth.js" in changed or "payment.py" in changed:
                critical_touches += 1
        if self._safe_rate(critical_touches, total) >= 0.4:
            score += 0.2

        friday_evening_failures = 0
        for run in failures:
            ts = self._parse_timestamp(run.get("timestamp"))
            if ts and ts.weekday() == 4 and 17 <= ts.hour < 21:
                friday_evening_failures += 1
        if failures and self._safe_rate(friday_evening_failures, len(failures)) > 0.5:
            score += 0.1

        conflict_runs = sum(1 for run in runs if run.get("has_conflict"))
        if self._safe_rate(conflict_runs, total) >= 0.2:
            score += 0.1

        return self._clip_score(score)

    def calculate_pipeline_risk_score(self, pipeline_name) -> float:
        """Compute weighted pipeline risk from recent runs."""
        runs = self.state_manager.get_recent_runs(pipeline_name, limit=50)
        total = len(runs)
        if total == 0:
            return 0.0

        failures = sum(1 for run in runs if run.get("status") == "failure")
        score = self._safe_rate(failures, total)

        if len(runs) >= 20:
            latest_10 = runs[:10]
            previous_10 = runs[10:20]
            latest_rate = self._safe_rate(
                sum(1 for run in latest_10 if run.get("status") == "failure"), 10
            )
            previous_rate = self._safe_rate(
                sum(1 for run in previous_10 if run.get("status") == "failure"), 10
            )
            if latest_rate > previous_rate:
                score += 0.2

        delayed_rate = self._safe_rate(sum(1 for run in runs if run.get("is_delayed")), total)
        if delayed_rate >= 0.2:
            score += 0.1

        duplicate_rate = self._safe_rate(
            sum(1 for run in runs if run.get("is_duplicate")), total
        )
        if duplicate_rate >= 0.2:
            score += 0.1

        return self._clip_score(score)

    def build_failure_heatmap(self, pipeline_name) -> dict:
        """Build failure rates for day/time slots across last 100 runs."""
        runs = self.state_manager.get_recent_runs(pipeline_name, limit=100)
        day_names = [
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ]

        slot_totals = {}
        slot_failures = {}
        for day in day_names:
            for part in ("morning", "evening"):
                key = f"{day}_{part}"
                slot_totals[key] = 0
                slot_failures[key] = 0

        for run in runs:
            ts = self._parse_timestamp(run.get("timestamp"))
            if ts is None:
                continue
            day = day_names[ts.weekday()]
            part = "morning" if ts.hour < 12 else "evening"
            slot = f"{day}_{part}"
            slot_totals[slot] += 1
            if run.get("status") == "failure":
                slot_failures[slot] += 1

        heatmap = {}
        for key in slot_totals:
            heatmap[key] = round(self._safe_rate(slot_failures[key], slot_totals[key]), 4)
        return heatmap

    def find_most_toxic_file(self, pipeline_name) -> str:
        """Find file most commonly present in failing commits."""
        failing_runs = self._get_failing_runs_for_pipeline(pipeline_name)
        counts = {}
        for run in failing_runs:
            for filename in run.get("files_changed") or []:
                counts[filename] = counts.get(filename, 0) + 1
        if not counts:
            return ""
        return max(counts, key=counts.get)

    def find_most_dangerous_developer(self, pipeline_name) -> str:
        """Find developer with highest failure count on pipeline."""
        failing_runs = self._get_failing_runs_for_pipeline(pipeline_name)
        counts = {}
        for run in failing_runs:
            dev = run.get("developer")
            if not dev:
                continue
            counts[dev] = counts.get(dev, 0) + 1
        if not counts:
            return ""
        return max(counts, key=counts.get)

    def calculate_trend(self, pipeline_name) -> str:
        """Calculate trend by comparing recent and previous 10-run failure rates."""
        runs = self.state_manager.get_recent_runs(pipeline_name, limit=20)
        if len(runs) < 20:
            return "stable"

        latest_10 = runs[:10]
        previous_10 = runs[10:20]
        latest_rate = self._safe_rate(
            sum(1 for run in latest_10 if run.get("status") == "failure"), 10
        )
        previous_rate = self._safe_rate(
            sum(1 for run in previous_10 if run.get("status") == "failure"), 10
        )

        delta = latest_rate - previous_rate
        if delta > 0.10:
            return "degrading"
        if delta < -0.10:
            return "improving"
        return "stable"

    def build_full_pipeline_profile(self, pipeline_name) -> dict:
        """Build and persist complete pipeline profile."""
        runs = self.state_manager.get_recent_runs(pipeline_name, limit=50)
        total_runs = len(runs)
        total_failures = sum(1 for run in runs if run.get("status") == "failure")

        profile = {
            "pipeline_name": pipeline_name,
            "total_runs": total_runs,
            "total_failures": total_failures,
            "flakiness_score": self.calculate_flakiness_score(pipeline_name),
            "risk_score": self.calculate_pipeline_risk_score(pipeline_name),
            "most_dangerous_developer": self.find_most_dangerous_developer(pipeline_name),
            "most_toxic_file": self.find_most_toxic_file(pipeline_name),
            "failure_heatmap": self.build_failure_heatmap(pipeline_name),
            "trend": self.calculate_trend(pipeline_name),
            "last_updated": datetime.datetime.utcnow().isoformat(),
        }

        self.state_manager.save_pipeline_profile(profile)
        return profile

    def _get_developer_most_failed_pipeline(self, developer):
        runs = self.state_manager.get_developer_runs(developer, limit=50)
        counts = {}
        for run in runs:
            if run.get("status") != "failure":
                continue
            name = run.get("pipeline_name")
            if not name:
                continue
            counts[name] = counts.get(name, 0) + 1
        if not counts:
            return ""
        return max(counts, key=counts.get)

    def _get_developer_toxic_files(self, developer):
        runs = self.state_manager.get_developer_runs(developer, limit=50)
        counts = {}
        for run in runs:
            if run.get("status") != "failure":
                continue
            for filename in run.get("files_changed") or []:
                counts[filename] = counts.get(filename, 0) + 1
        if not counts:
            return []
        ranked = sorted(counts, key=counts.get, reverse=True)
        return ranked[:3]

    def build_full_developer_profile(self, developer) -> dict:
        """Build and persist complete developer profile."""
        runs = self.state_manager.get_developer_runs(developer, limit=50)
        total_pushes = len(runs)
        total_failures = sum(1 for run in runs if run.get("status") == "failure")

        profile = {
            "developer": developer,
            "total_pushes": total_pushes,
            "total_failures": total_failures,
            "risk_score": self.calculate_developer_risk_score(developer),
            "most_failed_pipeline": self._get_developer_most_failed_pipeline(developer),
            "most_toxic_files": self._get_developer_toxic_files(developer),
            "last_updated": datetime.datetime.utcnow().isoformat(),
        }

        self.state_manager.save_developer_profile(profile)
        return profile

    def build_all_profiles(self) -> dict:
        """Build and save all pipeline and developer profiles."""
        pipelines = self.state_manager.get_all_pipelines()
        developers = self.state_manager.get_all_developers()

        built_pipeline_profiles = []
        for pipeline_name in pipelines:
            built_pipeline_profiles.append(self.build_full_pipeline_profile(pipeline_name))

        built_developer_profiles = []
        for developer in developers:
            built_developer_profiles.append(self.build_full_developer_profile(developer))

        return {
            "pipelines_processed": len(built_pipeline_profiles),
            "developers_processed": len(built_developer_profiles),
            "pipeline_names": pipelines,
            "developer_names": developers,
        }


if __name__ == "__main__":
    from event_simulator import generate_batch

    sm = StateManager()

    # Generate good amount of events first
    events = generate_batch(100)
    for e in events:
        sm.save_event(e)

    profiler = Profiler(sm)

    print("=== Building All Profiles ===")
    summary = profiler.build_all_profiles()
    print(json.dumps(summary, indent=2))

    print("\n=== Frontend Service Profile ===")
    import json

    profile = profiler.build_full_pipeline_profile("frontend-service")
    print(json.dumps(profile, indent=2))

    print("\n=== Dev Alice Profile ===")
    alice = profiler.build_full_developer_profile("dev_alice")
    print(json.dumps(alice, indent=2))
