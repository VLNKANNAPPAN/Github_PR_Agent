"""A single bounded transport limit for reports/checkpoints containing evidence ledgers."""

from pathlib import Path

MAX_REPORT_BYTES = 32_000_000


def read_report_bytes(path: Path, *, max_bytes: int = MAX_REPORT_BYTES) -> bytes:
    # Bound the read itself, including a file that grows after any metadata check.
    with path.open("rb") as stream:
        content = stream.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise ValueError("Report exceeds the bounded evidence-report size limit")
    return content
