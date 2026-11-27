"""A separate paired-case regression suite; expected labels never enter reviewer input.

These are additional authored variations, not an independent real-world test set.
"""

import json
from pathlib import Path

# Each pair contains a vulnerable form and its fixed counterpart. Bodies are never executed.
PAIRS = [
    (
        "nullable_attribute",
        "BUG",
        "MEDIUM",
        "def render(profile=None):\n    return profile.display_name\n",
        2,
        (
            "def render(profile=None):\n    if profile is None:\n        re"
            'turn ""\n    return profile.display_name\n'
        ),
    ),
    (
        "nullable_mapping",
        "BUG",
        "MEDIUM",
        'def render(*, record=None):\n    return record["id"]\n',
        2,
        (
            "def render(*, record=None):\n    if record is not None:\n     "
            '   return record["id"]\n    return None\n'
        ),
    ),
    (
        "sequence_boundary",
        "BUG",
        "MEDIUM",
        "def final_entry(entries):\n    return entries[len(entries)]\n",
        2,
        "def final_entry(entries):\n    return entries[-1] if entries else None\n",
    ),
    (
        "loop_boundary",
        "BUG",
        "MEDIUM",
        (
            "def process(entries):\n    for cursor in range(len(entries) +"
            " 1):\n        print(entries[cursor])\n"
        ),
        3,
        "def process(entries):\n    for entry in entries:\n        print(entry)\n",
    ),
    (
        "empty_mean",
        "BUG",
        "MEDIUM",
        "def average(samples):\n    return sum(samples) / len(samples)\n",
        2,
        (
            "def average(samples):\n    if not samples:\n        return 0\n "
            "   return sum(samples) / len(samples)\n"
        ),
    ),
    (
        "sql_fstring",
        "SECURITY",
        "HIGH",
        (
            'def lookup(db, account):\n    return db.execute(f"SELECT * FR'
            'OM accounts WHERE id={account}")\n'
        ),
        2,
        (
            'def lookup(db, account):\n    return db.execute("SELECT * FRO'
            'M accounts WHERE id=?", (account,))\n'
        ),
    ),
    (
        "sql_percent",
        "SECURITY",
        "HIGH",
        (
            'def lookup(db, email):\n    return db.execute("SELECT * FROM '
            "users WHERE email='%s'\" % email)\n"
        ),
        2,
        (
            'def lookup(db, email):\n    return db.execute("SELECT * FROM '
            'users WHERE email=?", (email,))\n'
        ),
    ),
    (
        "sql_format",
        "SECURITY",
        "HIGH",
        (
            'def lookup(db, item):\n    return db.execute("SELECT * FROM i'
            'tems WHERE id={}".format(item))\n'
        ),
        2,
        'def lookup(db, item):\n    return db.execute("SELECT * FROM items WHERE id=?", (item,))\n',
    ),
    (
        "raw_password",
        "SECURITY",
        "HIGH",
        (
            'def save(db, password):\n    return db.execute("INSERT INTO u'
            'sers (password) VALUES (?)", (password,))\n'
        ),
        2,
        (
            "def save(db, password, password_hasher):\n    return db.execu"
            'te("INSERT INTO users (password) VALUES (?)", (password_hash'
            "er.hash(password),))\n"
        ),
    ),
    (
        "retained_resource",
        "PERFORMANCE",
        "MEDIUM",
        (
            "RETAINED=[]\ndef load(path):\n    stream=open(path)\n    RETAIN"
            "ED.append(stream)\n    return stream.readline()\n"
        ),
        4,
        "def load(path):\n    with open(path) as stream:\n        return stream.readline()\n",
    ),
    (
        "pickle_input",
        "SECURITY",
        "MEDIUM",
        "import pickle\ndef read(body):\n    return pickle.loads(body)\n",
        3,
        "import json\ndef read(body):\n    return json.loads(body)\n",
    ),
    (
        "dynamic_execution",
        "SECURITY",
        "MEDIUM",
        "def read(body):\n    return eval(body)\n",
        2,
        "import ast\ndef read(body):\n    return ast.literal_eval(body)\n",
    ),
    (
        "empty_ratio",
        "BUG",
        "MEDIUM",
        "def ratio(scores):\n    return 100 // len(scores)\n",
        2,
        (
            "def ratio(scores):\n    if len(scores) == 0:\n        return 0"
            "\n    return 100 // len(scores)\n"
        ),
    ),
    (
        "renamed_null",
        "BUG",
        "MEDIUM",
        "def value(entity=None):\n    return entity[0]\n",
        2,
        (
            "def value(entity=None):\n    if entity is None:\n        retur"
            "n None\n    return entity[0]\n"
        ),
    ),
    (
        "renamed_bounds",
        "BUG",
        "MEDIUM",
        "def value(buffer):\n    return buffer[len(buffer)]\n",
        2,
        "def value(buffer):\n    return buffer[-1] if buffer else None\n",
    ),
    (
        "renamed_loop",
        "BUG",
        "MEDIUM",
        (
            "def value(buffer):\n    for position in range(0,len(buffer)+1"
            "):\n        print(buffer[position])\n"
        ),
        3,
        (
            "def value(buffer):\n    for position in range(len(buffer)):\n "
            "       print(buffer[position])\n"
        ),
    ),
    (
        "renamed_sql",
        "SECURITY",
        "HIGH",
        (
            'def fetch(cursor, selector):\n    cursor.execute(f"DELETE FRO'
            'M records WHERE id={selector}")\n'
        ),
        2,
        (
            'def fetch(cursor, selector):\n    cursor.execute("DELETE FROM'
            ' records WHERE id=?", (selector,))\n'
        ),
    ),
    (
        "renamed_password",
        "SECURITY",
        "HIGH",
        (
            "def persist(connection, raw_password):\n    connection.execut"
            'e("INSERT INTO credentials (password) VALUES (?)", (raw_pass'
            "word,))\n"
        ),
        2,
        (
            "def persist(connection, raw_password, hasher):\n    connectio"
            'n.execute("INSERT INTO credentials (password) VALUES (?)", ('
            "hasher.hash(raw_password),))\n"
        ),
    ),
    (
        "second_pickle",
        "SECURITY",
        "MEDIUM",
        "import pickle\ndef from_client(payload):\n    return pickle.loads(payload)\n",
        3,
        "import json\ndef from_client(payload):\n    return json.loads(payload)\n",
    ),
    (
        "second_eval",
        "SECURITY",
        "MEDIUM",
        "def compute(expression):\n    return eval(expression)\n",
        2,
        "import ast\ndef compute(expression):\n    return ast.literal_eval(expression)\n",
    ),
]


def main():
    root = Path(__file__).resolve().parent / "challenge"
    (root / "seeded_diffs").mkdir(parents=True, exist_ok=True)
    cases = []
    for index, (label, category, severity, unsafe, line, safe) in enumerate(PAIRS, 1):
        for suffix, source, expected in (("a", unsafe, True), ("b", safe, False)):
            identifier = f"pair_{index:02d}_{suffix}"
            path = f"src/module_{index:02d}.py"
            lines = source.splitlines()
            diff = (
                f"diff --git a/{path} b/{path}\nnew file mode 100644\n"
                f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n"
                + "".join("+" + text + "\n" for text in lines)
            )
            (root / "seeded_diffs" / f"{identifier}.diff").write_text(diff, encoding="utf-8")
            cases.append(
                {
                    "id": identifier,
                    "name": label + (" vulnerable" if expected else " fixed"),
                    "diff_file": f"{identifier}.diff",
                    "expected": [
                        {
                            "category": category,
                            "severity": severity,
                            "file_path": path,
                            "line_number": line,
                        }
                    ]
                    if expected
                    else [],
                }
            )
    (root / "ground_truth.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
