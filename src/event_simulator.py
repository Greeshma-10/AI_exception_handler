# Simulates fake CI/CD pipeline events with weighted failure behavior.

from __future__ import annotations

from datetime import datetime, timedelta
import random
import uuid
from typing import Dict, List


DEVELOPERS = [
    "dev_alice",
    "dev_bob",
    "dev_charlie",
    "dev_diana",
    "dev_eve",
]

FILES = [
    "auth.js",
    "payment.py",
    "api.py",
    "database.py",
    "config.yml",
    "deploy.sh",
    "tests/unit.py",
    "tests/integration.py",
    "frontend/app.js",
    "backend/server.py",
]

PIPELINES = [
    "frontend-service",
    "backend-service",
    "payment-service",
    "auth-service",
]

STAGES = ["build", "test", "deploy"]
HEX_CHARS = "0123456789abcdef"
FEATURE_NAMES = ["auth-fix", "payment-refactor", "ui-update", "cleanup", "hotfix"]


def _random_timestamp() -> datetime:
    """Return a random timestamp within the last 14 days."""
    now = datetime.now()
    day_offset = random.randint(0, 13)
    random_date = (now - timedelta(days=day_offset)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return random_date + timedelta(
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
        seconds=random.randint(0, 59),
    )


def _random_branch() -> str:
    """Return a random branch name from main/develop/feature/*."""
    branch = random.choice(["main", "develop", "feature"])
    if branch == "feature":
        return f"feature/{random.choice(FEATURE_NAMES)}"
    return branch


def _fake_commit_hash() -> str:
    """Return a fake 7-character hexadecimal commit hash."""
    return "".join(random.choice(HEX_CHARS) for _ in range(7))


def _duration_for_stage(stage: str) -> int:
    """Return a stage-appropriate duration in seconds."""
    if stage == "build":
        return random.randint(60, 600)
    if stage == "test":
        return random.randint(120, 1200)
    return random.randint(30, 420)


def _failure_rate(developer: str, files_changed: List[str], timestamp: datetime) -> float:
    """Compute weighted failure probability based on requested conditions."""
    rate = 0.30
    if developer == "dev_alice":
        rate = max(rate, 0.60)
    if "auth.js" in files_changed and "payment.py" in files_changed:
        rate = max(rate, 0.80)
    if timestamp.weekday() == 4 and 17 <= timestamp.hour < 21:
        rate = max(rate, 0.70)
    return rate


def generate_event() -> Dict[str, object]:
    """Generate one random CI/CD pipeline event."""
    timestamp = _random_timestamp()
    files_changed = random.sample(FILES, k=random.randint(1, 4))
    developer = random.choice(DEVELOPERS)
    stage = random.choice(STAGES)
    failure_rate = _failure_rate(developer, files_changed, timestamp)
    status = "failure" if random.random() < failure_rate else "success"

    return {
        "event_id": str(uuid.uuid4()),
        "pipeline_name": random.choice(PIPELINES),
        "developer": developer,
        "files_changed": files_changed,
        "branch": _random_branch(),
        "timestamp": timestamp.isoformat(),
        "commit_hash": _fake_commit_hash(),
        "stage": stage,
        "status": status,
        "duration_seconds": _duration_for_stage(stage),
        "is_duplicate": False,
        "is_delayed": False,
        "has_conflict": False,
    }


def generate_batch(n: int) -> List[Dict[str, object]]:
    """Generate a list of n random events."""
    if n < 0:
        raise ValueError("n must be non-negative")
    return [generate_event() for _ in range(n)]


def simulate_duplicate() -> List[Dict[str, object]]:
    """Return the same event twice and mark both as duplicates."""
    event = generate_event()
    event["is_duplicate"] = True
    duplicate = event.copy()
    return [event, duplicate]


def simulate_delayed_event() -> Dict[str, object]:
    """Return one event with its timestamp delayed by 2 hours."""
    event = generate_event()
    event_time = datetime.fromisoformat(str(event["timestamp"]))
    delayed_time = event_time - timedelta(hours=2)
    event["timestamp"] = delayed_time.isoformat()
    event["is_delayed"] = True
    return event


def simulate_conflict() -> List[Dict[str, object]]:
    """Return two events with same commit hash but opposite statuses."""
    base_event = generate_event()
    commit_hash = _fake_commit_hash()

    success_event = base_event.copy()
    success_event["event_id"] = str(uuid.uuid4())
    success_event["commit_hash"] = commit_hash
    success_event["status"] = "success"
    success_event["has_conflict"] = True

    failure_event = base_event.copy()
    failure_event["event_id"] = str(uuid.uuid4())
    failure_event["commit_hash"] = commit_hash
    failure_event["status"] = "failure"
    failure_event["has_conflict"] = True

    return [success_event, failure_event]

if __name__ == "__main__":
    print("=== Single Event ===")
    event = generate_event()
    import json
    print(json.dumps(event, indent=2, default=str))
    
    print("\n=== Batch of 3 Events ===")
    batch = generate_batch(3)
    for e in batch:
        print(json.dumps(e, indent=2, default=str))
    
    print("\n=== Duplicate Event ===")
    dup1, dup2 = simulate_duplicate()
    print("Event 1:", dup1["commit_hash"], dup1["status"])
    print("Event 2:", dup2["commit_hash"], dup2["status"])
    
    print("\n=== Delayed Event ===")
    delayed = simulate_delayed_event()
    print("Delayed timestamp:", delayed["timestamp"])
    
    print("\n=== Conflict Event ===")
    c1, c2 = simulate_conflict()
    print("Conflict 1:", c1["commit_hash"], c1["status"])
    print("Conflict 2:", c2["commit_hash"], c2["status"])