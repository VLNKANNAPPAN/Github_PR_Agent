"""Rebuild checked-in synthetic fixtures. No fixture code is executed."""

import json
from pathlib import Path

CASES = [
    (
        "01_sql_injection",
        "SQL injection",
        "SECURITY",
        "HIGH",
        4,
        """def find_user(connection, username):
    # username comes directly from an HTTP query parameter.
    cursor = connection.cursor()
    cursor.execute(f"SELECT * FROM users WHERE name = '{username}'")
    return cursor.fetchone()
""",
    ),
    (
        "02_hardcoded_key",
        "Hardcoded API key",
        "SECURITY",
        "HIGH",
        2,
        """# Synthetic nonfunctional credential for secret-scanner evaluation only.
api_key = "sk-sentinelSyntheticExample000000000000000000"
def headers():
    return {"Authorization": "Bearer " + api_key}
""",
    ),
    (
        "03_missing_null_check",
        "Missing null check",
        "BUG",
        "MEDIUM",
        3,
        '''def display_name(user: dict | None = None):
    """Return an empty string when no user is provided."""
    return user["name"].upper()
''',
    ),
    (
        "04_off_by_one",
        "Off-by-one error",
        "BUG",
        "MEDIUM",
        3,
        '''def last_item(items):
    """Return the final item of a nonempty sequence."""
    return items[len(items)]
''',
    ),
    (
        "05_loop_boundary",
        "Incorrect loop boundary",
        "BUG",
        "MEDIUM",
        4,
        """def sum_items(items):
    total = 0
    for index in range(len(items) + 1):
        total += items[index]
    return total
""",
    ),
    (
        "06_unhandled_exception",
        "Unhandled exception",
        "BUG",
        "MEDIUM",
        3,
        '''def parse_quantity(raw: str):
    """Return 0 for invalid quantities, including nonnumeric strings."""
    return int(raw)
''',
    ),
    (
        "07_unsafe_deserialization",
        "Unsafe deserialization",
        "SECURITY",
        "MEDIUM",
        4,
        """import pickle
def load_request(body: bytes):
    # body is supplied by an unauthenticated HTTP client.
    return pickle.loads(body)
""",
    ),
    (
        "08_input_validation",
        "Missing input validation",
        "SECURITY",
        "HIGH",
        3,
        '''def transfer(balances, source, target, amount):
    """Transfer a strictly positive amount between accounts."""
    balances[source] -= amount
    balances[target] += amount
''',
    ),
    (
        "09_resource_leak",
        "Resource leak",
        "PERFORMANCE",
        "MEDIUM",
        4,
        """OPEN_HANDLES = []
def first_line(path):
    handle = open(path, encoding="utf-8")
    OPEN_HANDLES.append(handle)
    return handle.readline()
""",
    ),
    (
        "10_authentication",
        "Incorrect authentication check",
        "SECURITY",
        "HIGH",
        3,
        '''def authenticate(stored_hash, submitted_hash):
    """Return True only when the submitted hash matches the stored hash."""
    if stored_hash != submitted_hash:
        return True
    return False
''',
    ),
    (
        "11_plaintext_password",
        "Insecure password handling",
        "SECURITY",
        "HIGH",
        3,
        '''def register(connection, username, password):
    """Store a new account with a securely hashed password."""
    connection.execute("INSERT INTO users (name, password) VALUES (?, ?)", (username, password))
''',
    ),
    (
        "12_conditional_logic",
        "Incorrect conditional logic",
        "BUG",
        "MEDIUM",
        3,
        '''def can_delete(is_owner, is_admin):
    """Allow deletion when the user is either the owner or an administrator."""
    return is_owner and is_admin
''',
    ),
    (
        "13_authorization",
        "Missing authorization check",
        "SECURITY",
        "HIGH",
        6,
        """from fastapi import FastAPI
app = FastAPI()
USERS = {1: {"name": "Example"}}
@app.delete("/users/{user_id}")
def delete_user(user_id: int):
    return USERS.pop(user_id, None)
""",
    ),
    (
        "14_empty_edge_case",
        "Unhandled edge case",
        "BUG",
        "MEDIUM",
        3,
        '''def mean(values):
    """Return the arithmetic mean, or 0 when the input is empty."""
    return sum(values) / len(values)
''',
    ),
    (
        "15_harmless",
        "Harmless greeting change",
        None,
        None,
        None,
        """def greet(name: str) -> str:
    return f"Hello, {name}!"
""",
    ),
]


def main() -> None:
    root = Path(__file__).resolve().parent
    directory = root / "seeded_diffs"
    directory.mkdir(exist_ok=True)
    ground_truth = []
    for index, (identifier, name, category, severity, line, code) in enumerate(CASES, 1):
        # Do not leak vulnerability labels through filenames or exclude password-named fixtures.
        path = f"examples/case_{index:02d}.py"
        lines = code.splitlines()
        diff = (
            f"diff --git a/{path} b/{path}\nnew file mode 100644\n"
            f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n"
            + "".join("+" + value + "\n" for value in lines)
        )
        (directory / f"{identifier}.diff").write_text(diff, encoding="utf-8")
        ground_truth.append(
            {
                "id": identifier,
                "name": name,
                "diff_file": f"{identifier}.diff",
                "expected": [
                    {
                        "category": category,
                        "severity": severity,
                        "file_path": path,
                        "line_number": line,
                    }
                ]
                if category
                else [],
            }
        )
    (root / "ground_truth.json").write_text(
        json.dumps(ground_truth, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
