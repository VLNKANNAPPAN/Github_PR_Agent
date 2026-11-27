"""Conservative intraprocedural checks. Parsed source is data and is never executed.

This module is also a standalone isolated subprocess worker; keep it standard-library only.
"""

import ast
import json
import re
import sys
from pathlib import Path


def name(node):
    return node.id if isinstance(node, ast.Name) else None


def length_of(node):
    if isinstance(node, ast.Call) and name(node.func) == "len" and len(node.args) == 1:
        return name(node.args[0])
    return None


def exits(body):
    return bool(body) and isinstance(body[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break))


class Checks(ast.NodeVisitor):
    def __init__(self, source):
        self.source = source
        self.issues = []
        self.nullable = set()
        self.nonempty = set()
        self.params = set()
        self.values = {}
        self.mapping_names = set()
        self.loop_ranges = {}
        self.valid_bounds = set()
        self.globals = set()
        self.handles = set()
        self.closed = set()
        self.handled_exceptions = set()

    def emit(
        self,
        node,
        rule,
        title,
        description,
        fix,
        *,
        category="BUG",
        severity="MEDIUM",
        related_lines=None,
    ):
        exceptions = {
            "PY001": {"TypeError", "AttributeError"},
            "PY002": {"IndexError"},
            "PY003": {"IndexError"},
            "PY004": {"ZeroDivisionError"},
        }
        if self.handled_exceptions & (exceptions.get(rule, set()) | {"Exception", "BaseException"}):
            return
        key = (node.lineno, rule)
        if any((issue["line"], issue["rule"]) == key for issue in self.issues):
            return
        self.issues.append(
            dict(
                line=node.lineno,
                rule=rule,
                title=title,
                description=description,
                fix=fix,
                category=category,
                severity=severity,
                confidence=0.9,
                related_lines=related_lines or [],
            )
        )

    def block(self, body):
        for statement in body:
            self.visit(statement)
            if isinstance(statement, ast.If) and exits(statement.body):
                nullable, empty = self.guard(statement.test, False)
                self.nullable -= nullable
                self.nonempty |= empty
                test = statement.test
                if (
                    isinstance(test, ast.Compare)
                    and len(test.ops) == 1
                    and isinstance(test.ops[0], ast.GtE)
                ):
                    self.valid_bounds.add((name(test.left), length_of(test.comparators[0])))
            if isinstance(statement, ast.Assert):
                nullable, empty = self.guard(statement.test, True)
                self.nullable -= nullable
                self.nonempty |= empty

    def guard(self, test, truth):
        nonnull, nonempty = set(), set()
        if isinstance(test, ast.Name) and truth:
            nonnull.add(test.id)
            nonempty.add(test.id)
        elif isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            return self.guard(test.operand, not truth)
        elif isinstance(test, ast.Compare) and len(test.ops) == 1:
            left, right, operator = test.left, test.comparators[0], test.ops[0]
            if isinstance(right, ast.Constant) and right.value is None:
                if (isinstance(operator, (ast.IsNot, ast.NotEq)) and truth) or (
                    isinstance(operator, (ast.Is, ast.Eq)) and not truth
                ):
                    nonnull.add(name(left))
            if isinstance(right, ast.Constant) and right.value == 0 and length_of(left):
                if (isinstance(operator, (ast.Gt, ast.NotEq)) and truth) or (
                    isinstance(operator, ast.Eq) and not truth
                ):
                    nonempty.add(length_of(left))
        return nonnull, nonempty

    def visit_FunctionDef(self, node):
        saved = (
            self.nullable,
            self.nonempty,
            self.params,
            self.values,
            self.mapping_names,
            self.loop_ranges,
            self.valid_bounds,
            self.handles,
            self.closed,
        )
        arguments = [*node.args.posonlyargs, *node.args.args]
        defaults = [None] * (len(arguments) - len(node.args.defaults)) + list(node.args.defaults)
        pairs = list(zip(arguments, defaults, strict=True)) + list(
            zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True)
        )
        self.nullable = {
            arg.arg
            for arg, default in pairs
            if isinstance(default, ast.Constant) and default.value is None
        }
        self.params = {arg.arg for arg, _ in pairs}
        self.mapping_names = {
            arg.arg
            for arg, _ in pairs
            if arg.annotation
            and any(
                isinstance(part, ast.Name) and part.id.lower() in {"dict", "mapping", "defaultdict"}
                for part in ast.walk(arg.annotation)
            )
        }
        self.nonempty, self.values, self.loop_ranges, self.valid_bounds, self.handles = (
            set(),
            {},
            {},
            set(),
            set(),
        )
        self.closed = {
            name(call.func.value)
            for call in ast.walk(node)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr == "close"
        }
        self.block(node.body)
        (
            self.nullable,
            self.nonempty,
            self.params,
            self.values,
            self.mapping_names,
            self.loop_ranges,
            self.valid_bounds,
            self.handles,
            self.closed,
        ) = saved

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_If(self, node):
        self.visit(node.test)
        saved = (set(self.nullable), set(self.nonempty), set(self.valid_bounds))
        for truth, body in ((True, node.body), (False, node.orelse)):
            self.nullable, self.nonempty, self.valid_bounds = map(set, saved)
            nonnull, nonempty = self.guard(node.test, truth)
            self.nullable -= nonnull
            self.nonempty |= nonempty
            if truth and isinstance(node.test, ast.Compare) and len(node.test.ops) == 1:
                if isinstance(node.test.ops[0], ast.Lt):
                    self.valid_bounds.add(
                        (name(node.test.left), length_of(node.test.comparators[0]))
                    )
            self.block(body)
        self.nullable, self.nonempty, self.valid_bounds = saved

    def visit_Try(self, node):
        previous = set(self.handled_exceptions)
        for handler in node.handlers:
            if handler.type is None:
                self.handled_exceptions.add("BaseException")
            else:
                self.handled_exceptions.update(
                    part.id for part in ast.walk(handler.type) if isinstance(part, ast.Name)
                )
        self.block(node.body)
        self.handled_exceptions = previous
        for handler in node.handlers:
            self.block(handler.body)
        self.block(node.orelse)
        self.block(node.finalbody)

    def visit_Assign(self, node):
        self.visit(node.value)
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.values[target.id] = node.value
                if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                    self.nullable.discard(target.id)
                if isinstance(node.value, (ast.List, ast.Tuple, ast.Dict, ast.Constant)):
                    if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                        self.nullable.discard(target.id)
                if isinstance(node.value, ast.Dict):
                    self.mapping_names.add(target.id)
                if isinstance(node.value, ast.Call) and name(node.value.func) == "open":
                    self.handles.add(target.id)

    def visit_For(self, node):
        old = dict(self.loop_ranges)
        iterator = node.iter
        if isinstance(iterator, ast.Call) and name(iterator.func) == "range" and iterator.args:
            stop = iterator.args[0] if len(iterator.args) == 1 else iterator.args[1]
            if (
                isinstance(stop, ast.BinOp)
                and isinstance(stop.op, ast.Add)
                and length_of(stop.left)
                and isinstance(stop.right, ast.Constant)
                and isinstance(stop.right.value, int)
                and stop.right.value > 0
            ):
                self.loop_ranges[name(node.target)] = length_of(stop.left)
        self.block(node.body)
        self.loop_ranges = old
        self.block(node.orelse)

    def visit_Subscript(self, node):
        sequence = name(node.value)
        if sequence in self.nullable:
            self.emit(
                node,
                "PY001",
                "Nullable default is dereferenced without a guard",
                "The parameter defaults to None, but this path indexes it without checking None.",
                "Handle None before indexing, or make the parameter required.",
            )
        if sequence and sequence not in self.mapping_names:
            if length_of(node.slice) == sequence:
                self.emit(
                    node,
                    "PY002",
                    "Sequence index equals its length",
                    "Sequence indices stop at len(sequence) - 1; this index is out of bounds.",
                    "Use the last valid index or negative indexing after checking for empty input.",
                )
            index = name(node.slice)
            if (
                index in self.loop_ranges
                and self.loop_ranges[index] == sequence
                and (index, sequence) not in self.valid_bounds
            ):
                self.emit(
                    node,
                    "PY003",
                    "Inclusive loop bound indexes beyond the sequence",
                    "The range includes len(sequence), which is not a valid sequence index.",
                    "Iterate over the sequence directly or use an exclusive upper bound.",
                )
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if name(node.value) in self.nullable:
            self.emit(
                node,
                "PY001",
                "Nullable default is dereferenced without a guard",
                (
                    "The parameter defaults to None but this path accesses an att"
                    "ribute without a guard."
                ),
                "Handle None before accessing the value.",
            )
        self.generic_visit(node)

    def visit_BinOp(self, node):
        denominator = length_of(node.right)
        if (
            isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod))
            and denominator in self.params
            and denominator not in self.nonempty
        ):
            self.emit(
                node,
                "PY004",
                "Empty input can produce a zero divisor",
                "The divisor is the length of an input sequence; empty input makes it zero.",
                "Handle empty input or explicitly enforce a nonempty precondition.",
            )
        self.generic_visit(node)

    def sql_expression(self, expression, depth=0):
        if depth > 5:
            return False
        if isinstance(expression, ast.Name) and expression.id in self.values:
            return self.sql_expression(self.values[expression.id], depth + 1)
        strings = " ".join(
            part.value
            for part in ast.walk(expression)
            if isinstance(part, ast.Constant) and isinstance(part.value, str)
        )
        interpolation = isinstance(expression, (ast.JoinedStr, ast.BinOp)) or (
            isinstance(expression, ast.Call)
            and isinstance(expression.func, ast.Attribute)
            and expression.func.attr == "format"
        )
        return bool(
            interpolation
            and re.search(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", strings, re.I)
            and any(
                isinstance(part, ast.Name) and part.id in self.params
                for part in ast.walk(expression)
            )
        )

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute):
            if node.func.attr in {"execute", "executemany"} and node.args:
                if self.sql_expression(node.args[0]):
                    expression = node.args[0]
                    for _ in range(6):
                        if isinstance(expression, ast.Name) and expression.id in self.values:
                            expression = self.values[expression.id]
                        else:
                            break
                    self.emit(
                        node,
                        "PY005",
                        "Input is interpolated into an executed SQL query",
                        (
                            "A function input reaches SQL string construction used by exe"
                            "cute/executemany."
                        ),
                        "Use parameterized SQL and pass input separately from the query text.",
                        category="SECURITY",
                        severity="HIGH",
                        related_lines=[expression.lineno],
                    )
                query = node.args[0]
                if (
                    isinstance(query, ast.Constant)
                    and isinstance(query.value, str)
                    and re.search(r"\bINSERT\b.*\bpassword\b", query.value, re.I)
                    and len(node.args) > 1
                    and isinstance(node.args[1], (ast.Tuple, ast.List))
                    and any(
                        name(arg) in self.params and name(arg) in {"password", "raw_password"}
                        for arg in node.args[1].elts
                    )
                ):
                    self.emit(
                        node,
                        "PY006",
                        "Raw password parameter reaches database storage",
                        (
                            "An unhashed password parameter is passed directly to an INSE"
                            "RT password column."
                        ),
                        (
                            "Hash passwords with an appropriate password-hashing function"
                            " before storage."
                        ),
                        category="SECURITY",
                        severity="HIGH",
                    )
            if node.func.attr == "append" and name(node.func.value) in self.globals and node.args:
                handle = name(node.args[0])
                if handle in self.handles and handle not in self.closed:
                    self.emit(
                        node,
                        "PY007",
                        "Open file handle is retained globally without closure",
                        (
                            "The opened handle escapes into a global container with no cl"
                            "ose in this function."
                        ),
                        "Use a context manager and retain the data rather than the open handle.",
                        category="PERFORMANCE",
                    )
        self.generic_visit(node)


def analyze_source(source: str) -> tuple[list[dict], list[str]]:
    try:
        tree = ast.parse(source)
        if sum(1 for _ in ast.walk(tree)) > 20_000:
            return [], ["Python analysis skipped a file exceeding the AST node limit."]
        checks = Checks(source)
        checks.globals = {
            target.id
            for statement in tree.body
            if isinstance(statement, ast.Assign)
            and isinstance(statement.value, (ast.List, ast.Dict, ast.Set))
            for target in statement.targets
            if isinstance(target, ast.Name)
        }
        checks.visit(tree)
        return checks.issues, []
    except (SyntaxError, RecursionError, MemoryError):
        return [], ["Python analysis could not safely parse a complete file."]


if __name__ == "__main__":
    with Path(sys.argv[1]).open("rb") as stream:
        raw = stream.read(5_000_001)
    if len(raw) > 5_000_000:
        raise SystemExit(2)
    manifest = json.loads(raw)
    issues, warnings = [], []
    for filename, data in manifest.items():
        if not data["complete"]:
            warnings.append(
                "Python semantic checks require complete file context; a partial file was skipped."
            )
            continue
        found, limitations = analyze_source(data["source"])
        issues.extend({**issue, "filename": filename} for issue in found)
        warnings.extend(limitations)
    print(json.dumps({"issues": issues, "warnings": sorted(set(warnings))}))
