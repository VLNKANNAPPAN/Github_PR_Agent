import json
import tomllib
from pathlib import Path

import pytest
from app.agent.tool_registry import ToolRegistry
from app.agent.tools.context_retriever import ContextRequest, ContextRetriever
from app.agent.tools.diff_parser import DiffError, parse_diff
from app.agent.tools.security_scanner import GITLEAKS_CONFIG, SecretScanner
from app.utils.redaction import Redactor

from backend.tests.unit.test_tools import new_file


def test_diff_private_key_material_redacted_line_by_line():
    material = "ABCDEF1234567890privatekeymaterial"
    diff = "+-----BEGIN PRIVATE KEY-----\n+" + material + "\n+-----END PRIVATE KEY-----"
    redactor = Redactor(diff)
    assert material not in redactor.redact(material)


def test_git_metadata_for_empty_files():
    files = parse_diff(
        "diff --git a/old b/old\ndeleted file mode 100644\n"
        "diff --git a/new b/new\nnew file mode 100644\n"
    )
    assert files[0].deleted and files[1].old_path is None


@pytest.mark.parametrize(
    "ending",
    [
        "--- a/a\n",
        "--- a/other\n+++ b/a\n",
        "--- a/a\n+++ b/other\n",
    ],
)
def test_inconsistent_diff_headers_rejected(ending):
    with pytest.raises(DiffError):
        parse_diff("diff --git a/a b/a\n" + ending)


def test_resolved_sensitive_path_excluded_without_symlink_privileges(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    (root / ".env").write_text("PASSWORD=private")
    retriever = ContextRetriever(new_file("alias.py", "x=1"), Redactor(), root)
    original = Path.resolve
    monkeypatch.setattr(
        Path,
        "resolve",
        lambda path, *a, **k: root / ".env" if path.name == "alias.py" else original(path, *a, **k),
    )
    with pytest.raises(ValueError):
        retriever.retrieve(ContextRequest(file_path="alias.py", line_number=1))


async def test_optional_gitleaks_mapping_and_controlled_config(monkeypatch):
    monkeypatch.setattr(
        "app.agent.tools.security_scanner.shutil.which", lambda _: "/trusted/gitleaks"
    )

    async def fake_run(arguments, cwd, timeout):
        config = tomllib.loads((cwd / "rules.toml").read_text())
        assert len(config["rules"]) == 2 and "--redact=100" in arguments
        (cwd / "report.json").write_text(
            json.dumps(
                [
                    {
                        "File": "file_0.txt",
                        "StartLine": 1,
                        "Secret": "raw-scanner-output-must-not-leak",
                    }
                ]
            )
        )
        return 1, ""

    monkeypatch.setattr("app.agent.tools.security_scanner.run_command", fake_run)
    result = await SecretScanner(new_file("a.py", "x=1"), Redactor(), 10).scan()
    assert result.status == "ok" and result.findings[0].line_number == 1
    assert "raw-scanner-output-must-not-leak" not in result.model_dump_json()
    assert tomllib.loads(GITLEAKS_CONFIG)


async def test_tool_timeout_is_safe(settings, monkeypatch):
    import asyncio

    registry = ToolRegistry(new_file("a.py", "x=1"), settings, Redactor())

    async def fail(tool):
        raise TimeoutError("internal-tool-details")

    monkeypatch.setattr(registry.analyzer, "run", fail)
    result = await registry.execute("run_bandit", "{}")
    assert result.status == "error" and "internal-tool-details" not in result.model_dump_json()
    await asyncio.sleep(0)
