import re

REDACTED = "[REDACTED]"
PATTERNS = [
    re.compile(
        r"(?:sk-(?:proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|"
        r"github_pat_[A-Za-z0-9_]{20,}|gsk_[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16})"
    ),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(
        r"(?i)(?:api[_-]?key|secret|password|access[_-]?token|auth[_-]?token)"
        r"[\"']?[ \t]*[:=][ \t]*[\"']([^\"'\r\n]{4,})[\"']"
    ),
    re.compile(
        r"(?i)(?:api[_-]?key|secret|password|access[_-]?token|auth[_-]?token)"
        r"[ \t]*=[ \t]*([^\s\"']{4,})"
    ),
    re.compile(r"(?i)\bBearer[ \t]+([A-Za-z0-9_.-]{8,})"),
    re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s/:]+:([^\s/@]+)@"),
]
PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL
)


def find_secrets(text: str) -> set[str]:
    values: set[str] = set()
    for pattern in PATTERNS:
        for match in pattern.finditer(text):
            value = match.group(1) if match.lastindex else match.group()
            if value != REDACTED:
                values.add(value)
    values.update(match.group() for match in PRIVATE_KEY.finditer(text))
    return values


class Redactor:
    def __init__(self, initial: str = ""):
        self.secrets = find_secrets(initial)
        # PEM blocks embedded in a diff have a leading marker on each line.
        normalized = "\n".join(
            line[1:] if line.startswith(("+", "-", " ")) else line for line in initial.splitlines()
        )
        for match in PRIVATE_KEY.finditer(normalized):
            self.secrets.update(line for line in match.group().splitlines() if line.strip())

    def redact(self, text: str) -> str:
        self.secrets.update(find_secrets(text))
        for secret in sorted(self.secrets, key=len, reverse=True):
            # Keep line positions stable, including multiline private-key blocks.
            text = text.replace(secret, "\n".join(REDACTED for _ in secret.split("\n")))
        return text
