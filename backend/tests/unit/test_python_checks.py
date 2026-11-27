import pytest
from app.agent.tools.python_checks import analyze_source


@pytest.mark.parametrize(
    "source,rule",
    [
        ("def f(record=None):\n    return record.name\n", "PY001"),
        ("def f(values):\n    return values[len(values)]\n", "PY002"),
        ("def f(rows):\n    for slot in range(len(rows)+1):\n        print(rows[slot])\n", "PY003"),
        ("def f(values):\n    return sum(values)/len(values)\n", "PY004"),
        ('def f(db, supplied):\n    db.execute(f"SELECT * FROM x WHERE id={supplied}")\n', "PY005"),
        (
            (
                'def f(db,password):\n    db.execute("INSERT INTO users (passw'
                'ord) VALUES (?)",(password,))\n'
            ),
            "PY006",
        ),
        ("SAVED=[]\ndef f(path):\n    stream=open(path)\n    SAVED.append(stream)\n", "PY007"),
    ],
)
def test_structural_findings_are_not_tied_to_fixture_names(source, rule):
    findings, warnings = analyze_source(source)
    assert not warnings and any(finding["rule"] == rule for finding in findings)


@pytest.mark.parametrize(
    "source",
    [
        (
            "def f(record=None):\n    if record is None:\n        return No"
            "ne\n    return record.name\n"
        ),
        "def f(record=None):\n    if record is not None:\n        return record.name\n",
        "def f(rows):\n    return rows[len(rows)-1]\n",
        "def f(rows:dict):\n    return rows[len(rows)]\n",
        "def f(rows):\n    for n in range(len(rows)):\n        print(rows[n])\n",
        (
            "def f(rows):\n    for n in range(len(rows)+1):\n        if n <"
            " len(rows):\n            print(rows[n])\n"
        ),
        (
            "def f(values):\n    if not values:\n        return 0\n    retur"
            "n sum(values)/len(values)\n"
        ),
        "def f(values):\n    assert len(values)>0\n    return sum(values)/len(values)\n",
        'def f(db,user):\n    db.execute("SELECT * FROM x WHERE id=?",(user,))\n',
        (
            'def f(db,password):\n    db.execute("INSERT INTO users (passw'
            'ord) VALUES (?)",(hash_password(password),))\n'
        ),
        (
            "SAVED=[]\ndef f(path):\n    with open(path) as stream:\n       "
            " SAVED.append(stream.read())\n"
        ),
        (
            "SAVED=[]\ndef f(path):\n    stream=open(path)\n    try:\n       "
            " SAVED.append(stream)\n    finally:\n        stream.close()\n"
        ),
    ],
)
def test_guarded_safe_variants_do_not_trigger(source):
    findings, warnings = analyze_source(source)
    assert not findings and not warnings


def test_malformed_code_is_a_coverage_warning():
    findings, warnings = analyze_source("return (")
    assert not findings and warnings
