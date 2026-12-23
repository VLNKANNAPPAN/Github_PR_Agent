"""Bounded, redacted evidence acquired by trusted orchestration, never model assertions."""

import hashlib
import json

from app.core.security import is_sensitive_path
from app.schemas.finding import EvidenceReference


class EvidenceLedger:
    def __init__(self, redactor, max_bytes=600_000):
        self.redactor = redactor
        self.max_bytes = max_bytes
        self.artifacts = {}
        self.events = []
        self.used_bytes = 0
        self.truncated = False
        self.head_revision = None
        self.base_revision = None
        self.observations = {}

    def clean(self, value):
        if isinstance(value, str):
            return self.redactor.redact(value)
        if isinstance(value, list):
            return [self.clean(v) for v in value]
        if isinstance(value, dict):
            return {k: self.clean(v) for k, v in value.items()}
        return value

    def _reserve(self, value):
        size = len(json.dumps(value, sort_keys=True).encode()) + 16
        # Keep room for an explicit truncation notice in the persisted snapshot.
        if self.used_bytes + size > self.max_bytes - 2048:
            self.truncated = True
            return False
        self.used_bytes += size
        return True

    def record(self, kind, **data):
        event = self.clean({"sequence": len(self.events) + 1, "kind": kind, **data})
        if self._reserve(event):
            self.events.append(event)

    def add(
        self,
        artifact_id,
        *,
        kind,
        path=None,
        lines=None,
        payload=None,
        complete=False,
        reason="",
        locator="",
    ):
        if artifact_id in self.artifacts:
            return artifact_id
        value = self.clean(
            {
                "id": artifact_id,
                "kind": kind,
                "path": path,
                "lines": lines or [],
                "payload": payload or {},
                "complete": complete,
                "reason": reason,
                "source_locator": locator,
            }
        )
        value["sha256"] = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
        if not self._reserve(value):
            return None
        self.artifacts[artifact_id] = value
        return artifact_id

    def add_diff(self, files):
        for file in files:
            if is_sensitive_path(file.file_path) or file.binary:
                self.record("exclusion", path=file.file_path, reason="sensitive_or_binary")
                continue
            lines = []
            for line in file.lines:
                if line.new_line is not None:
                    lines.append({"side": "head", "number": line.new_line, "content": line.content})
                if line.old_line is not None:
                    lines.append({"side": "base", "number": line.old_line, "content": line.content})
            self.add(
                f"diff:{file.file_path}",
                kind="diff",
                path=file.file_path,
                lines=lines,
                complete=file.old_path is None and not file.deleted,
                reason="reviewed_change",
                locator=f"provided_diff:{file.file_path}",
            )

    def add_context(self, path, lines, *, artifact_id=None, complete=False, reason="model_bundle"):
        return self.add(
            artifact_id or f"context:{path}",
            kind="context",
            path=path,
            lines=[{"side": "head", **line} for line in lines],
            complete=complete,
            reason=reason,
            locator=f"supplied_head_context:{path}",
        )

    def validate_reference(self, ref: EvidenceReference):
        artifact = self.artifacts.get(ref.artifact_id)
        if artifact is None or artifact["kind"] not in {"diff", "context"}:
            raise ValueError("Evidence must reference acquired source")
        if ref.end_line < ref.start_line or ref.end_line - ref.start_line > 40:
            raise ValueError("Invalid evidence range")
        lines = {
            line["number"]: line["content"]
            for line in artifact["lines"]
            if line["side"] == ref.side
        }
        numbers = range(ref.start_line, ref.end_line + 1)
        if any(n not in lines for n in numbers):
            raise ValueError("Evidence range was not acquired")
        excerpt = "\n".join(lines[n] for n in numbers)
        if self.redactor.redact(ref.quote) not in excerpt:
            raise ValueError("Evidence quote does not match acquired source")
        return artifact

    def snapshot(self):
        return {
            "schema_version": 1,
            "head_revision": self.head_revision,
            "base_revision": self.base_revision,
            "artifacts": list(self.artifacts.values()),
            "events": self.events,
            "truncated": self.truncated,
            "limitations": [
                "Evidence locations and schema checks do not establish semantic correctness.",
                "No witness execution or independent verification was performed.",
                "Base/head revision pinning is incomplete when revision identity is null.",
                "Revision metadata is declared; source hashes identify supplied bytes.",
            ],
        }

    def manifest(self):
        # Model already has the excerpts; avoid repeating their contents in every prompt.
        return [
            {k: a[k] for k in ("id", "kind", "path", "sha256", "complete")}
            for a in self.artifacts.values()
        ]
