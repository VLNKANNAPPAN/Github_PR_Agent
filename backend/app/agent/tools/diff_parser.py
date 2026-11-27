import ast
import re
from dataclasses import dataclass, field
from typing import Literal

from app.core.security import validate_file_path

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?:.*)$")
HEADER = re.compile(r'^diff --git ("(?:\\.|[^"])*"|a/.*?) ("(?:\\.|[^"])*"|b/.*)$')


class DiffError(ValueError):
    pass


@dataclass(frozen=True)
class DiffLine:
    kind: Literal["added", "removed", "context"]
    content: str
    old_line: int | None
    new_line: int | None


@dataclass
class ChangedFile:
    old_path: str | None
    file_path: str
    deleted: bool = False
    binary: bool = False
    lines: list[DiffLine] = field(default_factory=list)

    @property
    def added_lines(self) -> set[int]:
        return {
            line.new_line
            for line in self.lines
            if line.kind == "added" and line.new_line is not None
        }

    @property
    def changed_ranges(self) -> list[list[int]]:
        ranges: list[list[int]] = []
        for number in sorted(self.added_lines):
            if ranges and number == ranges[-1][1] + 1:
                ranges[-1][1] = number
            else:
                ranges.append([number, number])
        return ranges

    def new_lines(self) -> dict[int, str]:
        return {line.new_line: line.content for line in self.lines if line.new_line is not None}


def decode_path(value: str, prefix: bool = False) -> str | None:
    value = value.split("\t", 1)[0]
    if value.startswith('"'):
        try:
            value = ast.literal_eval(value)
            try:
                value = value.encode("latin1").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
        except (SyntaxError, ValueError) as exc:
            raise DiffError("Malformed quoted diff path") from exc
    if value == "/dev/null":
        return None
    if prefix:
        if not value.startswith(("a/", "b/")):
            raise DiffError("Diff paths must use a/ and b/ prefixes")
        value = value[2:]
    try:
        return validate_file_path(value)
    except ValueError as exc:
        raise DiffError("Unsafe diff path") from exc


def parse_diff(text: str, max_files: int = 100) -> list[ChangedFile]:
    files: list[ChangedFile] = []
    current: ChangedFile | None = None
    old_remaining = new_remaining = old_number = new_number = 0
    old_end = new_end = 0
    in_hunk = False
    saw_old = saw_new = False

    def finish_hunk():
        if old_remaining or new_remaining:
            raise DiffError("Truncated or inconsistent hunk")
        if saw_old != saw_new:
            raise DiffError("Incomplete file headers")

    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            finish_hunk()
            match = HEADER.fullmatch(raw)
            if not match:
                raise DiffError("Malformed Git diff header")
            old_path = decode_path(match[1], prefix=True)
            new_path = decode_path(match[2], prefix=True)
            if not old_path or not new_path:
                raise DiffError("Missing Git diff path")
            current = ChangedFile(old_path, new_path)
            files.append(current)
            if len(files) > max_files:
                raise DiffError("Too many changed files")
            in_hunk = saw_old = saw_new = False
            old_end = new_end = 0
            continue
        if current is None:
            if raw.strip():
                raise DiffError("Expected a unified Git diff")
            continue
        # Hunk content takes precedence over file header-looking source lines.
        if in_hunk and (old_remaining or new_remaining):
            if raw == "\\ No newline at end of file":
                continue
            if not raw or raw[0] not in " +-":
                raise DiffError("Invalid hunk line")
            marker = raw[0]
            consumes_old = marker != "+"
            consumes_new = marker != "-"
            if (consumes_old and not old_remaining) or (consumes_new and not new_remaining):
                raise DiffError("Hunk line count exceeded")
            kind = {"+": "added", "-": "removed", " ": "context"}[marker]
            current.lines.append(
                DiffLine(
                    kind,
                    raw[1:],
                    old_number if consumes_old else None,
                    new_number if consumes_new else None,
                )
            )
            old_number += consumes_old
            new_number += consumes_new
            old_remaining -= consumes_old
            new_remaining -= consumes_new
            continue
        if raw.startswith("@@"):
            finish_hunk()
            match = HUNK.fullmatch(raw)
            if not match or not (saw_old and saw_new) or current.binary:
                raise DiffError("Malformed or unsupported hunk header")
            old_number, old_remaining, new_number, new_remaining = (
                int(match[1]),
                int(match[2]) if match[2] is not None else 1,
                int(match[3]),
                int(match[4]) if match[4] is not None else 1,
            )
            if max(old_number + old_remaining, new_number + new_remaining) > 1_000_000:
                raise DiffError("Hunk exceeds line limit")
            if (
                (old_remaining and old_number < 1)
                or (new_remaining and new_number < 1)
                or old_number < old_end
                or new_number < new_end
            ):
                raise DiffError("Invalid or overlapping hunk ranges")
            old_end = old_number + old_remaining
            new_end = new_number + new_remaining
            in_hunk = True
        elif raw.startswith("--- "):
            if saw_old or in_hunk:
                raise DiffError("Repeated file header")
            path = decode_path(raw[4:], prefix=True)
            if path is not None and path != old_path:
                raise DiffError("Old-file path does not match Git header")
            current.old_path = path
            saw_old = True
        elif raw.startswith("+++ "):
            if not saw_old or saw_new or in_hunk:
                raise DiffError("Unexpected new-file header")
            path = decode_path(raw[4:], prefix=True)
            if path is not None and path != new_path:
                raise DiffError("New-file path does not match Git header")
            current.deleted = path is None
            if path:
                current.file_path = path
            saw_new = True
        elif raw.startswith("rename from "):
            path = decode_path(raw[12:])
            if path != old_path:
                raise DiffError("Rename path does not match Git header")
            current.old_path = path
        elif raw.startswith("rename to "):
            path = decode_path(raw[10:])
            if path != new_path:
                raise DiffError("Rename path does not match Git header")
            current.file_path = path
        elif raw.startswith("deleted file mode "):
            current.deleted = True
        elif raw.startswith("new file mode "):
            current.old_path = None
        elif raw.startswith(("Binary files ", "GIT binary patch")):
            current.binary = True
        elif raw == "\\ No newline at end of file":
            if not in_hunk:
                raise DiffError("Unexpected newline marker")
        elif raw.startswith(
            (
                "index ",
                "new file mode ",
                "deleted file mode ",
                "old mode ",
                "new mode ",
                "similarity index ",
                "dissimilarity index ",
            )
        ):
            pass
        elif current.binary:
            pass  # Binary patches are metadata only and never scanned as source.
        elif raw:
            raise DiffError("Unexpected diff content")
    finish_hunk()
    if not files or len({f.file_path for f in files}) != len(files):
        raise DiffError("Empty diff or duplicate file sections")
    return files
