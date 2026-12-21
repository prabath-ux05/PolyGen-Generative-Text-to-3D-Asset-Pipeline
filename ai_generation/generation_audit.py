"""Store and retrieve generation audit events."""

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class GenerationAuditEvent:
    """Represent one generation event."""

    run_id: str
    event_type: str
    status: str
    stage: str
    timestamp_utc: str
    prompt: str = None
    output_path: str = None
    error_code: str = None
    error_message: str = None

    def to_dict(self):
        """Return a JSON-friendly event."""
        return asdict(self)


class GenerationAuditLog:
    """Append and query generation audit events."""

    VALID_EVENT_TYPES = {"generation_started", "generation_completed", "generation_failed"}
    VALID_STATUSES = {"started", "success", "failed"}

    def __init__(self, log_path):
        self.log_path = Path(log_path)
        self._lock = threading.Lock()

    @staticmethod
    def create_event(
        run_id,
        event_type,
        status,
        stage,
        prompt=None,
        output_path=None,
        error_code=None,
        error_message=None,
    ):
        """Create an event with a UTC timestamp."""
        return GenerationAuditEvent(
            run_id=str(run_id),
            event_type=event_type,
            status=status,
            stage=stage,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            prompt=prompt,
            output_path=(
                str(output_path) if output_path is not None else None
            ),
            error_code=error_code,
            error_message=error_message,
        )

    def append(self, event):
        """Append one event as a JSON Lines record."""
        if isinstance(event, GenerationAuditEvent):
            data = event.to_dict()
        elif isinstance(event, dict):
            data = dict(event)
        else:
            raise TypeError("event must be a GenerationAuditEvent or dict")

        required = {
            "run_id",
            "event_type",
            "status",
            "stage",
            "timestamp_utc",
        }

        missing = required.difference(data)

        if missing:
            raise ValueError(
                f"Missing required event fields: {sorted(missing)}"
            )

        if not str(data["run_id"]).strip():
            raise ValueError("run_id cannot be empty")

        if data["event_type"] not in self.VALID_EVENT_TYPES:
            raise ValueError("Unsupported audit event type")

        if data["status"] not in self.VALID_STATUSES:
            raise ValueError("Unsupported audit status")

        serialized = json.dumps(
            data,
            ensure_ascii=False,
            allow_nan=False,
        )

        with self._lock:
            self.log_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with self.log_path.open(
                "a",
                encoding="utf-8",
                newline="\n",
            ) as file:
                file.write(serialized + "\n")

        return data

    def read_all(self):
        """Read all audit events in insertion order."""
        if not self.log_path.exists():
            return []

        events = []

        with self._lock:
            with self.log_path.open(
                "r",
                encoding="utf-8",
            ) as file:
                for line_number, line in enumerate(file, start=1):
                    if not line.strip():
                        continue

                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise ValueError(
                            f"Invalid audit JSON at line {line_number}"
                        ) from exc

                    if not isinstance(event, dict):
                        raise ValueError(
                            f"Audit event at line {line_number} "
                            "must be a JSON object"
                        )

                    events.append(event)

        return events

    def filter_by_run_id(self, run_id):
        """Return all events belonging to a particular run."""
        return [
            event
            for event in self.read_all()
            if event.get("run_id") == str(run_id)
        ]