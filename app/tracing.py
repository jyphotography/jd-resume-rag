"""JSONL tracing (waku-style): every pipeline step appends one line to a dated
trace file. The dashboard tails these files to animate the pipeline diagram and
build the monitoring views. The tracer's event() matches the observer signature,
so it composes with any UI observer."""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.config import TRACES_DIR


def compose(*observers):
    def notify(kind: str, data: dict) -> None:
        for obs in observers:
            if obs:
                obs(kind, data)

    return notify


class Tracer:
    def __init__(self, traces_dir: Path = TRACES_DIR):
        self.dir = traces_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.run_id: str | None = None

    def _path(self) -> Path:
        return self.dir / f"{datetime.now(timezone.utc):%Y-%m-%d}.jsonl"

    def event(self, kind: str, data: dict) -> None:
        line = {
            "type": kind,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "run_id": self.run_id,
            **data,
        }
        with open(self._path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")

    def start_run(self, meta: dict) -> str:
        self.run_id = uuid.uuid4().hex[:12]
        self._t0 = time.time()
        self.event("run_start", meta)
        return self.run_id

    def end_run(self, meta: dict) -> None:
        self.event("run_end", {**meta, "duration_s": round(time.time() - self._t0, 2)})
        self.run_id = None
