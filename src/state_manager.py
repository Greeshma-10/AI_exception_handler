# Handles SQLite database operations for pipeline profiling state.

import datetime
import json
import sqlite3


class StateManager:
    """Manages persistence for pipeline events, profiles, and learned rules."""

    def __init__(self):
        self.db_path = "database.db"
        self._initialize_tables()

    def _initialize_tables(self):
        """Create required tables if they do not exist."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE,
                pipeline_name TEXT,
                developer TEXT,
                files_changed TEXT,
                branch TEXT,
                timestamp TEXT,
                commit_hash TEXT,
                stage TEXT,
                status TEXT,
                duration_seconds INTEGER,
                is_duplicate BOOLEAN,
                is_delayed BOOLEAN,
                has_conflict BOOLEAN,
                created_at TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS pipeline_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_name TEXT UNIQUE,
                total_runs INTEGER DEFAULT 0,
                total_failures INTEGER DEFAULT 0,
                flakiness_score REAL DEFAULT 0.0,
                risk_score REAL DEFAULT 0.0,
                most_dangerous_developer TEXT,
                most_toxic_file TEXT,
                failure_heatmap TEXT,
                trend TEXT,
                last_updated TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS developer_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                developer TEXT UNIQUE,
                total_pushes INTEGER DEFAULT 0,
                total_failures INTEGER DEFAULT 0,
                risk_score REAL DEFAULT 0.0,
                most_failed_pipeline TEXT,
                most_toxic_files TEXT,
                last_updated TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS learned_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_id TEXT UNIQUE,
                condition TEXT,
                action TEXT,
                confidence REAL,
                times_triggered INTEGER DEFAULT 0,
                created_at TEXT
            )
            """
        )

        conn.commit()
        conn.close()

    def _row_to_dict(self, row):
        if row is None:
            return None
        result = dict(row)
        if "files_changed" in result and result["files_changed"]:
            result["files_changed"] = json.loads(result["files_changed"])
        if "failure_heatmap" in result and result["failure_heatmap"]:
            result["failure_heatmap"] = json.loads(result["failure_heatmap"])
        if "most_toxic_files" in result and result["most_toxic_files"]:
            result["most_toxic_files"] = json.loads(result["most_toxic_files"])
        return result

    def save_event(self, event: dict):
        """Save a pipeline run event."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        created_at = datetime.datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT OR IGNORE INTO pipeline_runs (
                event_id, pipeline_name, developer, files_changed, branch,
                timestamp, commit_hash, stage, status, duration_seconds,
                is_duplicate, is_delayed, has_conflict, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.get("event_id"),
                event.get("pipeline_name"),
                event.get("developer"),
                json.dumps(event.get("files_changed", [])),
                event.get("branch"),
                event.get("timestamp"),
                event.get("commit_hash"),
                event.get("stage"),
                event.get("status"),
                event.get("duration_seconds"),
                bool(event.get("is_duplicate", False)),
                bool(event.get("is_delayed", False)),
                bool(event.get("has_conflict", False)),
                created_at,
            ),
        )
        conn.commit()
        conn.close()

    def get_recent_runs(self, pipeline_name, limit=50):
        """Return the last N runs for a pipeline."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM pipeline_runs
            WHERE pipeline_name = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (pipeline_name, limit),
        )
        result = [self._row_to_dict(row) for row in cursor.fetchall()]
        conn.commit()
        conn.close()
        return result

    def get_developer_runs(self, developer, limit=30):
        """Return the last N runs for a developer."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM pipeline_runs
            WHERE developer = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (developer, limit),
        )
        result = [self._row_to_dict(row) for row in cursor.fetchall()]
        conn.commit()
        conn.close()
        return result

    def get_all_pipelines(self):
        """Return unique pipeline names from stored runs."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT DISTINCT pipeline_name FROM pipeline_runs
            WHERE pipeline_name IS NOT NULL AND pipeline_name != ''
            ORDER BY pipeline_name
            """
        )
        result = [row["pipeline_name"] for row in cursor.fetchall()]
        conn.commit()
        conn.close()
        return result

    def get_all_developers(self):
        """Return unique developer names from stored runs."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT DISTINCT developer FROM pipeline_runs
            WHERE developer IS NOT NULL AND developer != ''
            ORDER BY developer
            """
        )
        result = [row["developer"] for row in cursor.fetchall()]
        conn.commit()
        conn.close()
        return result

    def save_pipeline_profile(self, profile: dict):
        """Upsert a pipeline profile."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        last_updated = profile.get("last_updated") or datetime.datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT INTO pipeline_profiles (
                pipeline_name, total_runs, total_failures, flakiness_score,
                risk_score, most_dangerous_developer, most_toxic_file,
                failure_heatmap, trend, last_updated
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(pipeline_name) DO UPDATE SET
                total_runs = excluded.total_runs,
                total_failures = excluded.total_failures,
                flakiness_score = excluded.flakiness_score,
                risk_score = excluded.risk_score,
                most_dangerous_developer = excluded.most_dangerous_developer,
                most_toxic_file = excluded.most_toxic_file,
                failure_heatmap = excluded.failure_heatmap,
                trend = excluded.trend,
                last_updated = excluded.last_updated
            """,
            (
                profile.get("pipeline_name"),
                profile.get("total_runs", 0),
                profile.get("total_failures", 0),
                profile.get("flakiness_score", 0.0),
                profile.get("risk_score", 0.0),
                profile.get("most_dangerous_developer"),
                profile.get("most_toxic_file"),
                json.dumps(profile.get("failure_heatmap", {})),
                profile.get("trend", "stable"),
                last_updated,
            ),
        )
        conn.commit()
        conn.close()

    def save_developer_profile(self, profile: dict):
        """Upsert a developer profile."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        last_updated = profile.get("last_updated") or datetime.datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT INTO developer_profiles (
                developer, total_pushes, total_failures, risk_score,
                most_failed_pipeline, most_toxic_files, last_updated
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(developer) DO UPDATE SET
                total_pushes = excluded.total_pushes,
                total_failures = excluded.total_failures,
                risk_score = excluded.risk_score,
                most_failed_pipeline = excluded.most_failed_pipeline,
                most_toxic_files = excluded.most_toxic_files,
                last_updated = excluded.last_updated
            """,
            (
                profile.get("developer"),
                profile.get("total_pushes", 0),
                profile.get("total_failures", 0),
                profile.get("risk_score", 0.0),
                profile.get("most_failed_pipeline"),
                json.dumps(profile.get("most_toxic_files", [])),
                last_updated,
            ),
        )
        conn.commit()
        conn.close()

    def get_pipeline_profile(self, pipeline_name):
        """Return a pipeline profile dict or None."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM pipeline_profiles WHERE pipeline_name = ?",
            (pipeline_name,),
        )
        result = self._row_to_dict(cursor.fetchone())
        conn.commit()
        conn.close()
        return result

    def get_developer_profile(self, developer):
        """Return a developer profile dict or None."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM developer_profiles WHERE developer = ?",
            (developer,),
        )
        result = self._row_to_dict(cursor.fetchone())
        conn.commit()
        conn.close()
        return result

    def save_learned_rule(self, rule: dict):
        """Save a learned rule; existing rule_id rows are ignored."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        created_at = rule.get("created_at") or datetime.datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT OR IGNORE INTO learned_rules (
                rule_id, condition, action, confidence, times_triggered, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                rule.get("rule_id"),
                rule.get("condition"),
                rule.get("action"),
                rule.get("confidence"),
                rule.get("times_triggered", 0),
                created_at,
            ),
        )
        conn.commit()
        conn.close()

    def get_all_learned_rules(self):
        """Return all learned rules."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM learned_rules ORDER BY id ASC")
        result = [self._row_to_dict(row) for row in cursor.fetchall()]
        conn.commit()
        conn.close()
        return result

    def get_file_failure_correlation(self, filename):
        """Return count of failing runs where filename appears in files_changed."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT files_changed FROM pipeline_runs
            WHERE status = 'failure'
            """
        )
        count = 0
        for row in cursor.fetchall():
            files = json.loads(row["files_changed"]) if row["files_changed"] else []
            if filename in files:
                count += 1
        conn.commit()
        conn.close()
        return count


if __name__ == "__main__":
    from event_simulator import generate_batch

    sm = StateManager()
    events = generate_batch(10)
    for e in events:
        sm.save_event(e)
    print("Saved 10 events")
    print("Pipelines:", sm.get_all_pipelines())
    print("Developers:", sm.get_all_developers())
    recent = sm.get_recent_runs("frontend-service", limit=5)
    print(f"Recent frontend-service runs: {len(recent)}")
