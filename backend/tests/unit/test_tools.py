import asyncio
import sys
from pathlib import Path

import pytest
from app.agent.tools.context_retriever import ContextRequest, ContextRetriever
from app.agent.tools.diff_parser import parse_diff
from app.agent.tools.security_scanner import SecretScanner
from app.agent.tools.static_analyzer import StaticAnalyzer, run_command
from app.utils.redaction import Redactor, find_secrets
from pydantic import ValidationError


def new_file(path, text):
    lines = text.splitlines()
    return parse_diff(
        f"diff --git a/{path} b/{path}\n--- /dev/null\n+++ b/{path}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n" + "".join(f"+{line}\n" for line in lines)
    )


@pytest.mark.parametrize(
    "secret",
    [
        "sk-" + "a" * 32,
        "ghp_" + "b" * 32,
        "AKIA" + "C" * 16,
        'api_key="example-secret-value"',
        "PASSWORD=secret-value",
        "Authorization: Bearer abcdefghijklmnop",
        "postgresql://user:dbpassword@localhost/db",
        "-----BEGIN PRIVATE KEY-----\nmaterial\n-----END PRIVATE KEY-----",
    ],
)
def test_redaction(secret):
    values = find_secrets(secret)
    assert values
    redactor = Redactor(secret)
    result = redactor.redact(secret)
    assert all(value not in result for value in values)
    assert result.count("\n") == secret.count("\n")
    for value in values:
        assert value not in redactor.redact("evidence: " + value)


def test_context_and_secret_exclusion(tmp_path):
    content = "import os\ndef example():\n    return 1\n"
    files = new_file("code.py", content)
    retriever = ContextRetriever(files, Redactor())
    result = retriever.retrieve(ContextRequest(file_path="code.py", line_number=3))
    assert result.partial and result.imports == ["import os"]
    assert result.scope == ["def example():"]
    (tmp_path / "code.py").write_text(content)
    assert (
        not ContextRetriever(files, Redactor(), tmp_path)
        .retrieve(ContextRequest(file_path="code.py", line_number=1))
        .partial
    )
    with pytest.raises(ValueError):
        retriever.retrieve(ContextRequest(file_path="other.py", line_number=1))
    for sensitive in [".env", ".aws/credentials", "server.key", ".ssh/id_rsa"]:
        with pytest.raises(ValueError):
            ContextRetriever(new_file(sensitive, "secret"), Redactor()).retrieve(
                ContextRequest(file_path=sensitive, line_number=1)
            )


@pytest.mark.parametrize("path", ["../x", "/etc/passwd", "C:/x", "a\\x", "a/../x", "a//b", "a\0b"])
def test_path_traversal(path):
    with pytest.raises(ValidationError):
        ContextRequest(file_path=path, line_number=1)


def test_context_size_limit(tmp_path):
    (tmp_path / "code.py").write_text("x" * 200)
    retriever = ContextRetriever(new_file("code.py", "x"), Redactor(), tmp_path, 100)
    with pytest.raises(ValueError):
        retriever.retrieve(ContextRequest(file_path="code.py", line_number=1))


def test_symlink_escape(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("secret")
    try:
        (root / "link.py").symlink_to(outside)
    except OSError:
        pytest.skip("Host does not grant symlink creation privileges")
    retriever = ContextRetriever(new_file("link.py", "x"), Redactor(), root)
    with pytest.raises(ValueError):
        retriever.retrieve(ContextRequest(file_path="link.py", line_number=1))


async def test_real_ruff_and_bandit():
    diff = Path("backend/tests/fixtures/security.diff").read_text()
    analyzer = StaticAnalyzer(parse_diff(diff), Redactor(diff), 15, 200_000)
    bandit = await analyzer.run("bandit")
    assert bandit.status == "ok"
    assert any("B301" in finding.title and finding.line_number == 3 for finding in bandit.findings)
    ruff = await StaticAnalyzer(
        new_file("code.py", "def f():\n    return absent\n"), Redactor(), 15, 200_000
    ).run("ruff")
    assert ruff.status == "ok"
    # Undefined variables cannot be inferred safely from partial diff snapshots.
    assert not ruff.findings
    ruff = await StaticAnalyzer(
        new_file("code.py", "def f():\n    break\n"), Redactor(), 15, 200_000
    ).run("ruff")
    assert any("F701" in finding.title for finding in ruff.findings)


async def test_secret_scan_fallback_redacts(monkeypatch):
    monkeypatch.setattr("app.agent.tools.security_scanner.shutil.which", lambda _: None)
    text = 'api_key="' + "sk-" + "a" * 32 + '"'
    scanner = SecretScanner(new_file("demo.py", text), Redactor(text), 15)
    result = await scanner.scan()
    assert len(result.findings) == 1 and result.status == "partial"
    assert "sk-" not in result.model_dump_json()


async def test_command_timeout(tmp_path):
    with pytest.raises(TimeoutError):
        await run_command([sys.executable, "-c", "import time; time.sleep(5)"], tmp_path, 0.05)


async def test_command_cancellation(tmp_path):
    task = asyncio.create_task(
        run_command([sys.executable, "-c", "import time; time.sleep(5)"], tmp_path, 10)
    )
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
