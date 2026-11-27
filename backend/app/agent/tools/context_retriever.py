from pathlib import Path

from app.agent.tools.diff_parser import ChangedFile
from app.core.security import is_sensitive_path, validate_file_path
from app.utils.redaction import Redactor
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_path: str
    line_number: int = Field(ge=1, strict=True)
    _path = field_validator("file_path")(validate_file_path)


class ContextResult(BaseModel):
    file_path: str
    lines: list[dict[str, int | str]]
    imports: list[str]
    scope: list[str]
    partial: bool


class ContextRetriever:
    """The root is injected by trusted application code, never supplied by the model/API."""

    def __init__(
        self,
        files: list[ChangedFile],
        redactor: Redactor,
        root: Path | None = None,
        max_file_bytes: int = 200_000,
        contents: dict[str, str] | None = None,
    ):
        self.files = {file.file_path: file for file in files}
        self.redactor = redactor
        self.root = root.resolve() if root else None
        self.max_file_bytes = max_file_bytes
        self.contents = {
            path: redactor.redact(text)
            for path, text in (contents or {}).items()
            if validate_file_path(path)
            and not is_sensitive_path(path)
            and len(text.encode()) <= max_file_bytes
        }

    def retrieve(self, request: ContextRequest) -> ContextResult:
        path = request.file_path
        if (path not in self.files and path not in self.contents) or is_sensitive_path(path):
            raise ValueError("Context path is unavailable or excluded")
        file = self.files.get(path)
        if file and (file.deleted or file.binary):
            raise ValueError("No text context available")
        partial = self.root is None and path not in self.contents
        if path in self.contents:
            lines = dict(enumerate(self.contents[path].splitlines(), 1))
        elif self.root:
            target = (self.root / path).resolve()
            if (
                not target.is_relative_to(self.root)
                or is_sensitive_path(target.relative_to(self.root).as_posix())
                or not target.is_file()
            ):
                raise ValueError("Context path escapes repository root")
            with target.open("rb") as stream:
                raw = stream.read(self.max_file_bytes + 1)
            if len(raw) > self.max_file_bytes or b"\0" in raw:
                raise ValueError("Context file too large or non-text")
            lines = dict(enumerate(raw.decode("utf-8").splitlines(), 1))
        else:
            lines = file.new_lines()
        if request.line_number not in lines:
            raise ValueError("Requested line is unavailable")
        selected = {
            number: text
            for number, text in lines.items()
            if abs(number - request.line_number) <= 12
        }
        imports = [text for text in lines.values() if text.startswith(("import ", "from "))][:30]
        scope = [
            text
            for number, text in sorted(lines.items())
            if number <= request.line_number
            and text.lstrip().startswith(("def ", "async def ", "class "))
        ][-5:]
        return ContextResult(
            file_path=path,
            lines=[{"number": n, "content": self.redactor.redact(t)} for n, t in selected.items()],
            imports=[self.redactor.redact(t) for t in imports],
            scope=[self.redactor.redact(t) for t in scope],
            partial=partial,
        )
