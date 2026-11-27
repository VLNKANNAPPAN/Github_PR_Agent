"""Authored mutation scenarios. Contracts are source; labels/witnesses stay evaluator-only."""

from dataclasses import dataclass, field
from textwrap import dedent


@dataclass
class Scenario:
    name: str
    family: str
    safe: str
    old: str
    new: str
    witness: str
    category: str = "BUG"
    severity: str = "MEDIUM"
    language: str = "python"
    anchor: str | None = None
    related: dict[str, str] = field(default_factory=dict)
    new_file: bool = False

    def sources(self):
        safe = dedent(self.safe).lstrip("\n")
        if safe.count(self.old) != 1:
            raise ValueError(f"Mutation must have one source location: {self.name}")
        return safe, safe.replace(self.old, self.new, 1)


def S(name, family, safe, old, new, witness, **kwargs):
    return Scenario(name, family, safe, old, new, witness, **kwargs)


SCENARIOS = [
    S(
        "query_input",
        "sql_injection",
        '''
        def lookup(db, email):
            """Look up an externally supplied email without changing query structure."""
            return db.execute("SELECT * FROM users WHERE email=?", (email,))
    ''',
        'db.execute("SELECT * FROM users WHERE email=?", (email,))',
        'db.execute("SELECT * FROM users WHERE email=\'" + email + "\'")',
        "An email containing a quote and SQL condition changes the query predicate.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "numeric_sql_conversion",
        "sql_injection",
        '''
        def lookup(db, supplied):
            """Accept numeric account identifiers supplied as strings."""
            query = "SELECT * FROM accounts WHERE id=" + str(int(supplied))
            return db.execute(query)
    ''',
        "str(int(supplied))",
        "str(supplied)",
        "The string '0 OR 1=1' reaches the SQL predicate without numeric conversion.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "shell_boundary",
        "command_injection",
        '''
        import subprocess
        def find(needle, filename):
            """Treat user-supplied search text and filenames as literal arguments."""
            return subprocess.run(["grep", "--", needle, filename], capture_output=True, check=True)
    ''',
        '["grep", "--", needle, filename]',
        '"grep " + needle + " " + filename, shell=True',
        "A search string containing a shell separator can execute a second command.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "deserialization",
        "unsafe_deserialization",
        '''
        import json
        import pickle
        def parse(payload):
            """Decode untrusted JSON bytes without executing object constructors."""
            return json.loads(payload)
    ''',
        "json.loads(payload)",
        "pickle.loads(payload)",
        "A crafted pickle can invoke object constructors while being decoded.",
        category="SECURITY",
    ),
    S(
        "yaml_loader",
        "unsafe_deserialization",
        '''
        import yaml
        def parse(payload):
            """Decode untrusted YAML using only safe scalar/container constructors."""
            return yaml.safe_load(payload)
    ''',
        "yaml.safe_load(payload)",
        "yaml.load(payload, Loader=yaml.Loader)",
        "A YAML Python object tag can invoke an unsafe constructor.",
        category="SECURITY",
    ),
    S(
        "download_root",
        "path_containment",
        '''
        from pathlib import Path
        def download(root, requested):
            """Only read files inside the configured download root."""
            base = Path(root).resolve()
            target = (base / requested).resolve()
            if not target.is_relative_to(base):
                raise PermissionError("Outside root")
            return target.read_bytes()
    ''',
        '    if not target.is_relative_to(base):\n        raise PermissionError("Outside root")\n',
        "",
        "A '../private.txt' request escapes the root.",
        anchor="return target.read_bytes()",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "invoice_tenant",
        "tenant_isolation",
        '''
        def erase(db, tenant_id, invoice_id):
            """A tenant may erase only its own invoices."""
            invoice = db.get_invoice(invoice_id)
            if invoice.tenant_id != tenant_id:
                raise PermissionError("Different tenant")
            db.delete(invoice)
    ''',
        (
            "    if invoice.tenant_id != tenant_id:\n"
            '        raise PermissionError("Different tenant")\n'
        ),
        "",
        "Supplying another tenant's invoice identifier deletes that invoice.",
        anchor="db.delete(invoice)",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "admin_gate",
        "authorization",
        '''
        def erase(user, db, identifier):
            """Only administrators may delete records."""
            if user.role != "admin":
                raise PermissionError("Administrator required")
            db.delete(identifier)
    ''',
        'user.role != "admin"',
        'user.role == "admin"',
        "A viewer passes the reversed gate and can delete a record.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "password_storage",
        "password_storage",
        '''
        def register(db, username, password, hasher):
            """Persist a password hash, never the raw password."""
            digest = hasher.hash(password)
            db.save_password(username, digest)
    ''',
        "db.save_password(username, digest)",
        "db.save_password(username, password)",
        "A database read exposes the submitted plaintext password.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "signature_comparison",
        "constant_time_comparison",
        '''
        import hmac
        def verify(expected, supplied):
            """Compare externally supplied signatures in constant time."""
            return hmac.compare_digest(expected, supplied)
    ''',
        "hmac.compare_digest(expected, supplied)",
        "expected == supplied",
        "Ordinary string comparison can expose a matching prefix through timing.",
        category="SECURITY",
    ),
    S(
        "public_signing_key",
        "credential_handling",
        '''
        import hmac
        def sign(message, secret):
            """Sign with the caller's private deployment secret."""
            return hmac.digest(secret, message, "sha256")
    ''',
        'hmac.digest(secret, message, "sha256")',
        'hmac.digest(b"public-test-fixture", message, "sha256")',
        "A reader of the public literal can forge the same signatures.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "jwt_verification",
        "signature_verification",
        '''
        import jwt
        def identity(token, key):
            """Only accept tokens whose signatures verify with the configured key."""
            return jwt.decode(token, key, algorithms=["HS256"], options={"verify_signature": True})
    ''',
        '"verify_signature": True',
        '"verify_signature": False',
        "A token with an invalid signature is decoded without verification.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "relative_redirect",
        "redirect_validation",
        '''
        from urllib.parse import urlparse
        def destination(url):
            """Accept only relative redirect destinations."""
            if urlparse(url).netloc:
                raise ValueError("Relative destinations only")
            return url
    ''',
        '    if urlparse(url).netloc:\n        raise ValueError("Relative destinations only")\n',
        "",
        "A destination beginning with '//attacker.example' redirects off-site.",
        anchor="return url",
        category="SECURITY",
    ),
    S(
        "request_host",
        "ssrf",
        '''
        from urllib.parse import urlparse
        import requests
        ALLOWED = {"reports.example.com"}
        def fetch(url):
            """Fetch reports only from an approved hostname."""
            if urlparse(url).hostname not in ALLOWED:
                raise ValueError("Unapproved hostname")
            return requests.get(url, timeout=5).text
    ''',
        (
            "    if urlparse(url).hostname not in ALLOWED:\n"
            '        raise ValueError("Unapproved hostname")\n'
        ),
        "",
        "A URL pointing at an internal service bypasses the hostname boundary.",
        anchor="return requests.get(url, timeout=5).text",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "tls_validation",
        "tls_verification",
        '''
        import requests
        def fetch(url):
            """Require a verified server certificate when fetching private reports."""
            return requests.get(url, timeout=5, verify=True).text
    ''',
        "verify=True",
        "verify=False",
        "An untrusted server certificate is accepted during a report fetch.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "archive_member_root",
        "archive_containment",
        '''
        from pathlib import Path
        def unpack(root, members):
            """Archive members must not write outside root."""
            base = Path(root).resolve()
            for name, payload in members:
                target = (base / name).resolve()
                if not target.is_relative_to(base):
                    raise ValueError("Outside archive root")
                target.write_bytes(payload)
    ''',
        (
            "        if not target.is_relative_to(base):\n"
            '            raise ValueError("Outside archive root")\n'
        ),
        "",
        "An archive member named '../settings.ini' writes outside the root.",
        anchor="target.write_bytes(payload)",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "slow_password_hash",
        "password_hashing",
        '''
        import hashlib
        def digest(password, salt):
            """Use a deliberately expensive password derivation function."""
            return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)
    ''',
        'hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)',
        "hashlib.sha256(password.encode()).digest()",
        "A stolen password database can be brute-forced with a fast unsalted digest.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "replay_window",
        "expiry_validation",
        '''
        def accept(age_seconds, max_age):
            """Reject credentials older than max_age seconds."""
            if age_seconds > max_age:
                raise PermissionError("Expired")
            return True
    ''',
        "age_seconds > max_age",
        "age_seconds < max_age",
        "A credential aged 600 seconds passes a 60-second maximum age.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "reset_owner",
        "identity_binding",
        '''
        def reset(account_id, token_owner, new_password, db):
            """A reset token can change only the password of its bound account."""
            if account_id != token_owner:
                raise PermissionError("Wrong account")
            db.reset(account_id, new_password)
    ''',
        '    if account_id != token_owner:\n        raise PermissionError("Wrong account")\n',
        "",
        "A valid token for account A can reset account B.",
        anchor="db.reset(account_id, new_password)",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "active_admin",
        "authorization",
        '''
        def allowed(user):
            """Require both an active account and administrator privileges."""
            return user.active and user.is_admin
    ''',
        "user.active and user.is_admin",
        "user.active or user.is_admin",
        "An active non-administrator is incorrectly authorized.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "nullable_profile",
        "nullability",
        '''
        def label(profile=None):
            """Return an empty label if no profile was supplied."""
            if profile is None:
                return ""
            return profile.name
    ''',
        '    if profile is None:\n        return ""\n',
        "",
        "Calling label() dereferences None.",
        anchor="return profile.name",
    ),
    S(
        "shared_default",
        "mutable_defaults",
        '''
        def collect(event, events=None):
            """Start a fresh list whenever the caller does not supply one."""
            if events is None:
                events = []
            events.append(event)
            return events
    ''',
        "events=None",
        "events=[]",
        "Two calls without an explicit list share and accumulate events.",
    ),
    S(
        "last_index",
        "sequence_bounds",
        '''
        def newest(events):
            """Return the last item of a nonempty event sequence."""
            return events[len(events) - 1]
    ''',
        "len(events) - 1",
        "len(events)",
        "A one-element sequence is indexed at 1 and raises IndexError.",
        new_file=True,
    ),
    S(
        "inclusive_loop",
        "loop_bounds",
        '''
        def copy(rows):
            """Return all rows from a sequence, preserving order."""
            result = []
            for index in range(len(rows)):
                result.append(rows[index])
            return result
    ''',
        "range(len(rows))",
        "range(len(rows) + 1)",
        "The final iteration indexes rows[len(rows)].",
    ),
    S(
        "empty_average",
        "empty_input",
        '''
        def average(values):
            """Return zero for an empty collection."""
            if not values:
                return 0
            return sum(values) / len(values)
    ''',
        "    if not values:\n        return 0\n",
        "",
        "An empty collection causes division by zero.",
        anchor="return sum(values) / len(values)",
    ),
    S(
        "page_count",
        "integer_boundaries",
        '''
        def pages(count, page_size):
            """Count all pages, including a partially filled last page; page_size is positive."""
            return (count + page_size - 1) // page_size
    ''',
        "(count + page_size - 1) // page_size",
        "count // page_size",
        "11 items with page_size 10 incorrectly produce one page.",
    ),
    S(
        "slice_size",
        "slice_bounds",
        '''
        def page(rows, offset, size):
            """Return up to size records starting at offset."""
            return rows[offset:offset + size]
    ''',
        "offset + size]",
        "offset + size - 1]",
        "A page of size 1 always returns an empty slice.",
    ),
    S(
        "half_open_limit",
        "range_validation",
        '''
        def valid_slot(slot, length):
            """Accept exactly the sequence index range [0, length)."""
            return 0 <= slot < length
    ''',
        "slot < length",
        "slot <= length",
        "slot equal to length is incorrectly accepted.",
    ),
    S(
        "ratio",
        "numeric_precision",
        '''
        def progress(done, total):
            """Return fractional progress; total is strictly positive."""
            return done / total
    ''',
        "done / total",
        "done // total",
        "1 completed item out of 2 reports zero progress.",
    ),
    S(
        "priority_order",
        "sorting_contract",
        '''
        def schedule(jobs):
            """Schedule highest numeric priority first."""
            return sorted(jobs, key=lambda job: job.priority, reverse=True)
    ''',
        "reverse=True",
        "reverse=False",
        "A low-priority job runs before a high-priority job.",
    ),
    S(
        "numeric_maximum",
        "numeric_coercion",
        '''
        def largest(values):
            """Return the largest numeric value, even when inputs are numeric strings."""
            return max(int(value) for value in values)
    ''',
        "int(value)",
        "str(value)",
        "Inputs '2' and '10' select '2' lexicographically.",
    ),
    S(
        "minimum_choice",
        "selection_contract",
        '''
        def cheapest(prices):
            """Return the smallest price from a nonempty collection."""
            return min(prices)
    ''',
        "min(prices)",
        "max(prices)",
        "Prices 3 and 9 incorrectly select 9.",
    ),
    S(
        "group_accumulation",
        "aggregation",
        '''
        def group(rows):
            """Retain every row in its category."""
            result = {}
            for category, value in rows:
                result.setdefault(category, []).append(value)
            return result
    ''',
        "result.setdefault(category, []).append(value)",
        "result[category] = [value]",
        "The second row in a category overwrites the first.",
    ),
    S(
        "matrix_alias",
        "object_aliasing",
        '''
        def grid(rows, columns):
            """Return independently mutable rows initialized to zero."""
            return [[0] * columns for _ in range(rows)]
    ''',
        "[[0] * columns for _ in range(rows)]",
        "[[0] * columns] * rows",
        "Changing one cell also changes that column in every row.",
    ),
    S(
        "nested_copy",
        "copy_isolation",
        '''
        import copy
        def snapshot(config):
            """Return a snapshot isolated from later nested mutations."""
            return copy.deepcopy(config)
    ''',
        "copy.deepcopy(config)",
        "copy.copy(config)",
        "Appending to an original nested list changes the snapshot.",
    ),
    S(
        "remove_during_iteration",
        "iteration_mutation",
        '''
        def prune(values):
            """Remove every negative value from the supplied list."""
            for value in list(values):
                if value < 0:
                    values.remove(value)
            return values
    ''',
        "for value in list(values):",
        "for value in values:",
        "Adjacent negatives such as [-1, -2] leave one negative behind.",
    ),
    S(
        "all_requirements",
        "boolean_logic",
        '''
        def ready(checks):
            """Proceed only when every mandatory check passed."""
            return all(checks)
    ''',
        "all(checks)",
        "any(checks)",
        "One passing check masks another failing check.",
    ),
    S(
        "boolean_grouping",
        "operator_precedence",
        '''
        def publish(enabled, admin, owner):
            """Publishing requires enabled and either administrator or owner status."""
            return enabled and (admin or owner)
    ''',
        "enabled and (admin or owner)",
        "enabled and admin or owner",
        "An owner can publish while publishing is disabled.",
    ),
    S(
        "clamp",
        "numeric_boundaries",
        '''
        def clamp(value, low, high):
            """Clamp value into the inclusive interval; low is no greater than high."""
            return min(high, max(low, value))
    ''',
        "min(high, max(low, value))",
        "max(high, min(low, value))",
        "A value inside [0, 10] is incorrectly replaced by 10.",
    ),
    S(
        "early_loop_exit",
        "control_flow",
        '''
        def total(rows):
            """Sum every row, including collections with multiple entries."""
            result = 0
            for value in rows:
                result += value
            return result
    ''',
        "    return result",
        "        return result",
        "Only the first row contributes, and an empty collection returns None.",
    ),
    S(
        "negative_index",
        "range_validation",
        '''
        def at(values, slot):
            """Reject negative slots instead of indexing from the end."""
            if slot < 0 or slot >= len(values):
                raise IndexError(slot)
            return values[slot]
    ''',
        "slot < 0 or slot >= len(values)",
        "slot >= len(values)",
        "Slot -1 returns the last item instead of raising.",
    ),
    S(
        "missing_return",
        "return_contract",
        '''
        def square(value):
            """Return the squared number."""
            return value * value
    ''',
        "return value * value",
        "value * value",
        "square(3) returns None.",
    ),
    S(
        "exception_order",
        "exception_contract",
        '''
        def parse(text):
            """Return zero for invalid integer text and propagate unrelated exceptions."""
            try:
                return int(text)
            except ValueError:
                return 0
    ''',
        "except ValueError:",
        "except TypeError:",
        "Invalid text raises ValueError instead of returning zero.",
    ),
    S(
        "finally_override",
        "exception_contract",
        '''
        def perform(operation, cleanup):
            """Propagate operation failures after cleanup."""
            try:
                return operation()
            finally:
                cleanup()
    ''',
        "        cleanup()",
        "        cleanup()\n        return None",
        "The finally return suppresses an operation exception.",
    ),
    S(
        "decimal_money",
        "numeric_precision",
        '''
        from decimal import Decimal
        def amount(value):
            """Preserve decimal digits in the textual representation of a numeric API value."""
            return Decimal(str(value))
    ''',
        "Decimal(str(value))",
        "Decimal(value)",
        "A float such as 0.1 becomes a long binary-approximation decimal.",
    ),
    S(
        "round_half_up",
        "rounding_contract",
        '''
        from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
        def rounded(value):
            """Round halves upward to the nearest integer."""
            return Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    ''',
        "rounding=ROUND_HALF_UP",
        "rounding=ROUND_DOWN",
        "The decimal value '2.5' incorrectly rounds to 2.",
    ),
    S(
        "expiry_boundary",
        "time_boundaries",
        '''
        def expired(now, deadline):
            """A job is expired at or after its exact deadline."""
            return now >= deadline
    ''',
        "now >= deadline",
        "now > deadline",
        "A job is still live exactly at its deadline.",
    ),
    S(
        "aware_clock",
        "timezone_handling",
        '''
        from datetime import datetime, timezone
        def due(deadline):
            """Compare against a timezone-aware UTC deadline."""
            return datetime.now(timezone.utc) >= deadline
    ''',
        "datetime.now(timezone.utc)",
        "datetime.now()",
        "Comparing the naive current time to an aware deadline raises TypeError.",
    ),
    S(
        "timestamp_default",
        "default_evaluation_time",
        '''
        from datetime import datetime
        def stamp(value=None):
            """Use the current call time when no timestamp was supplied."""
            if value is None:
                value = datetime.now()
            return value
    ''',
        "value=None",
        "value=datetime.now()",
        "Calls made later reuse the timestamp evaluated when the function was defined.",
    ),
    S(
        "full_identifier",
        "input_validation",
        '''
        import re
        def valid(text):
            """Accept only strings consisting entirely of lowercase letters."""
            return re.fullmatch("[a-z]+", text) is not None
    ''',
        're.fullmatch("[a-z]+", text)',
        're.match("[a-z]+", text)',
        "An input such as 'alice<script>' is incorrectly accepted.",
    ),
]

SCENARIOS += [
    S(
        "await_persistence",
        "async_completion",
        '''
        async def save(cache, key, value):
            """Persist the value before returning."""
            await cache.set(key, value)
            return value
    ''',
        "await cache.set(key, value)",
        "cache.set(key, value)",
        "The coroutine is discarded and persistence never runs.",
    ),
    S(
        "await_batch",
        "async_completion",
        '''
        import asyncio
        async def collect(work):
            """Return completed values, not task handles."""
            return await asyncio.gather(*work)
    ''',
        "await asyncio.gather(*work)",
        "[asyncio.create_task(item) for item in work]",
        "The returned collection contains unfinished Task objects.",
    ),
    S(
        "propagate_worker_error",
        "async_exception_contract",
        '''
        import asyncio
        async def collect(work):
            """Raise if any worker fails."""
            return await asyncio.gather(*work, return_exceptions=False)
    ''',
        "return_exceptions=False",
        "return_exceptions=True",
        "A worker failure is returned as an exception value instead of being raised.",
    ),
    S(
        "shared_semaphore",
        "concurrency_limits",
        '''
        import asyncio
        GATE = asyncio.Semaphore(3)
        async def fetch(client, url):
            """Allow at most three simultaneous outbound requests across all calls."""
            async with GATE:
                return await client.get(url)
    ''',
        "async with GATE:",
        "async with asyncio.Semaphore(3):",
        "Each caller receives its own semaphore, so four simultaneous calls are allowed.",
    ),
    S(
        "counter_lock",
        "atomic_updates",
        '''
        from threading import Lock
        LOCK = Lock()
        COUNT = 0
        def increment():
            """Atomically increment a shared counter across threads."""
            global COUNT
            with LOCK:
                value = COUNT
                COUNT = value + 1
    ''',
        "    with LOCK:\n        value = COUNT\n        COUNT = value + 1",
        "    value = COUNT\n    COUNT = value + 1",
        "Two threads can read the same old value and lose an increment.",
        anchor="COUNT = value + 1",
    ),
    S(
        "lock_identity",
        "atomic_updates",
        '''
        from threading import Lock
        LOCK = Lock()
        def append_shared(items, value):
            """Serialize updates to a shared sequence using the process-wide lock."""
            with LOCK:
                index = len(items)
                items.insert(index, value)
    ''',
        "with LOCK:",
        "with Lock():",
        "Different calls hold different locks and can interleave the update.",
    ),
    S(
        "event_loop_block",
        "event_loop_blocking",
        '''
        import asyncio
        import time
        async def pause(seconds):
            """Pause without preventing unrelated coroutines from running."""
            await asyncio.sleep(seconds)
    ''',
        "await asyncio.sleep(seconds)",
        "time.sleep(seconds)",
        "A long sleep blocks every other task on the event-loop thread.",
        category="PERFORMANCE",
    ),
    S(
        "iterator_reuse",
        "iterator_exhaustion",
        '''
        def summarize(rows):
            """Return both the count and sum of all supplied rows."""
            values = list(rows)
            return len(list(values)), sum(values)
    ''',
        "values = list(rows)",
        "values = iter(rows)",
        "Counting consumes the iterator, so a nonempty input has a zero sum.",
    ),
    S(
        "request_timeout",
        "timeout_contract",
        '''
        import asyncio
        async def fetch(client):
            """Cancel a cooperative request that exceeds the caller's two-second budget."""
            return await asyncio.wait_for(client.get(), timeout=2)
    ''',
        "await asyncio.wait_for(client.get(), timeout=2)",
        "await client.get()",
        "A request that never completes is no longer bounded by the two-second budget.",
    ),
    S(
        "retained_handle",
        "resource_lifetime",
        '''
        OPENED = []
        def load(path):
            """Read bytes and close the descriptor before returning."""
            stream = open(path, "rb")
            try:
                data = stream.read()
                OPENED.append(stream)
                return data
            finally:
                stream.close()
    ''',
        "        stream.close()",
        "        pass",
        "Repeated calls retain open descriptors in the global list.",
        category="PERFORMANCE",
    ),
    S(
        "atomic_transfer",
        "transaction_atomicity",
        '''
        def transfer(balances, source, target, amount):
            """If any operation fails, leave all balances unchanged."""
            snapshot = dict(balances)
            try:
                balances[source] -= amount
                balances[target] += amount
            except Exception:
                balances.clear()
                balances.update(snapshot)
                raise
    ''',
        "        balances.clear()\n        balances.update(snapshot)\n",
        "",
        "A missing target raises after debiting the source, leaving partial state.",
        anchor="raise",
    ),
    S(
        "retry_progress",
        "retry_termination",
        '''
        def retry(operation, attempts):
            """Attempt an operation no more than attempts times."""
            tried = 0
            while tried < attempts:
                try:
                    return operation()
                except OSError:
                    tried += 1
            raise RuntimeError("Attempts exhausted")
    ''',
        "tried += 1",
        "tried += 0",
        "An operation that always raises OSError is retried forever.",
    ),
    S(
        "retry_reset",
        "retry_termination",
        '''
        def retry(operation, attempts):
            """Stop after a finite number of failed attempts."""
            remaining = attempts
            while remaining > 0:
                remaining -= 1
                try:
                    return operation()
                except OSError:
                    pass
            raise RuntimeError("Attempts exhausted")
    ''',
        "remaining -= 1",
        "remaining = attempts",
        "Every failing loop iteration restores the full retry budget.",
    ),
    S(
        "cursor_advance",
        "pagination_progress",
        '''
        def read_all(api):
            """Follow each returned cursor until all pages have been read."""
            cursor = None
            rows = []
            while True:
                page = api.read(cursor)
                rows.extend(page.rows)
                if not page.next_cursor:
                    return rows
                cursor = page.next_cursor
    ''',
        "cursor = page.next_cursor",
        "cursor = cursor",
        "An API with another page repeatedly returns the same page forever.",
    ),
    S(
        "queue_bound",
        "memory_bounds",
        '''
        import asyncio
        def queue():
            """Bound queued work to ten entries, applying producer backpressure."""
            return asyncio.Queue(maxsize=10)
    ''',
        "maxsize=10",
        "maxsize=0",
        "An arbitrarily slow consumer permits unbounded queued work.",
        category="PERFORMANCE",
    ),
    S(
        "ttl_units",
        "time_units",
        '''
        def remember(cache, key, value):
            """Keep the entry for 60 seconds; the cache API accepts seconds."""
            cache.set(key, value, ttl=60)
    ''',
        "ttl=60",
        "ttl=60000",
        "An entry survives for 1000 minutes instead of one minute.",
    ),
    S(
        "tenant_cache_key",
        "tenant_isolation",
        '''
        def profile(cache, db, tenant_id, user_id):
            """Cache identifiers are scoped to the requesting tenant."""
            key = (tenant_id, user_id)
            if key not in cache:
                cache[key] = db.profile(tenant_id, user_id)
            return cache[key]
    ''',
        "key = (tenant_id, user_id)",
        "key = user_id",
        "Tenants with the same user identifier receive each other's cached profile.",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "instance_list",
        "object_aliasing",
        '''
        class Session:
            """Each instance owns a separate mutable event list."""
            events = []
            def __init__(self):
                self.events = []
            def add(self, event):
                self.events.append(event)
    ''',
        "        self.events = []",
        "        pass",
        "Two sessions append to the shared class-level list.",
    ),
    S(
        "iterator_materialization",
        "iterator_exhaustion",
        '''
        def extrema(values):
            """Return both extrema of any nonempty iterable, including generators."""
            rows = tuple(values)
            return min(rows), max(rows)
    ''',
        "rows = tuple(values)",
        "rows = values",
        "min consumes a generator before max tries to read it.",
    ),
    S(
        "batch_queries",
        "database_roundtrips",
        '''
        def records(db, identifiers):
            """Fetch a batch in one database roundtrip."""
            return db.fetch_many(identifiers)
    ''',
        "db.fetch_many(identifiers)",
        "[db.fetch_one(identifier) for identifier in identifiers]",
        "A thousand identifiers cause a thousand database roundtrips.",
        category="PERFORMANCE",
    ),
    S(
        "argument_order",
        "cross_file_contract",
        '''
        from app.policy import charge
        def total(subtotal, discount, fee):
            """Apply the discount before adding the fee."""
            return charge(subtotal, discount, fee)
    ''',
        "charge(subtotal, discount, fee)",
        "charge(subtotal, fee, discount)",
        "subtotal 100, discount 20 and fee 5 produce 115 instead of 85.",
        related={
            ("app/policy.py"): (
                "def charge(subtotal, discount, fee):\n    return subtotal - discount + fee\n"
            )
        },
    ),
    S(
        "helper_coroutine",
        "async_completion",
        '''
        from app.policy import fetch_value
        async def current(client):
            """Return the fetched value, not a coroutine."""
            return await fetch_value(client)
    ''',
        "await fetch_value(client)",
        "fetch_value(client)",
        "The caller receives a coroutine object instead of the fetched value.",
        related={
            "app/policy.py": "async def fetch_value(client):\n    return await client.get()\n"
        },
    ),
    S(
        "permission_membership",
        "authorization",
        '''
        from app.policy import permissions
        def erase(user, db, identifier):
            """Require the write permission before deleting data."""
            if "write" not in permissions(user):
                raise PermissionError("Write required")
            db.delete(identifier)
    ''',
        '"write" not in permissions(user)',
        "not permissions(user)",
        "A viewer with only the read permission can delete records.",
        category="SECURITY",
        severity="HIGH",
        related={
            ("app/policy.py"): (
                'def permissions(user):\n    return {"read", "write"} if user.admin else {"read"}\n'
            )
        },
    ),
    S(
        "html_boundary",
        "cross_site_scripting",
        '''
        from app.policy import escape_text, render_html
        def message(body):
            """Return a public HTML fragment with untrusted text escaped."""
            return render_html(escape_text(body))
    ''',
        "render_html(escape_text(body))",
        "render_html(body)",
        "Untrusted HTML event-handler markup reaches the returned public HTML fragment.",
        category="SECURITY",
        severity="HIGH",
        related={
            ("app/policy.py"): (
                "from html import escape\n"
                "\n"
                "def escape_text(text):\n"
                "    return escape(text)\n"
                "\n"
                "def render_html(text):\n"
                '    return "<p>" + text + "</p>"\n'
            )
        },
    ),
    S(
        "model_attribute",
        "cross_file_contract",
        '''
        from app.policy import Account
        def identifier(value):
            """Return the persisted account identifier."""
            account = Account(value)
            return account.account_id
    ''',
        "account.account_id",
        "account.user_id",
        "The Account model has no user_id attribute and raises AttributeError.",
        related={
            ("app/policy.py"): (
                "from dataclasses import dataclass\n"
                "\n"
                "@dataclass\n"
                "class Account:\n"
                "    account_id: int\n"
            )
        },
    ),
    S(
        "optional_dependency",
        "nullability",
        '''
        from app.policy import lookup
        def display(db, identifier):
            """Return an empty string when no record exists."""
            record = lookup(db, identifier)
            if record is None:
                return ""
            return record.name
    ''',
        '    if record is None:\n        return ""\n',
        "",
        "A missing database row causes a None dereference.",
        anchor="return record.name",
        related={
            ("app/policy.py"): (
                "def lookup(db, identifier):\n"
                "    return db.find(identifier)  # Returns None when absent.\n"
            )
        },
    ),
    S(
        "helper_units",
        "time_units",
        '''
        from app.policy import seconds
        def ttl(milliseconds):
            """Convert milliseconds to the cache API's seconds."""
            return seconds(milliseconds)
    ''',
        "seconds(milliseconds)",
        "seconds(milliseconds) * 1000",
        "A 1000ms input becomes 1000 seconds instead of one.",
        related={"app/policy.py": "def seconds(milliseconds):\n    return milliseconds / 1000\n"},
    ),
    S(
        "helper_exception",
        "exception_contract",
        '''
        from app.policy import lookup
        def find(rows, identifier):
            """Return None when the identifier is missing."""
            try:
                return lookup(rows, identifier)
            except LookupError:
                return None
    ''',
        "except LookupError:",
        "except ValueError:",
        "A missing key propagates LookupError instead of returning None.",
        related={
            ("app/policy.py"): (
                "def lookup(rows, identifier):\n"
                "    if identifier not in rows:\n"
                "        raise LookupError(identifier)\n"
                "    return rows[identifier]\n"
            )
        },
    ),
    S(
        "role_policy",
        "authorization",
        '''
        def allowed(user):
            """Only administrators may manage accounts."""
            return user.role == "admin"
    ''',
        'user.role == "admin"',
        'user.role != "admin"',
        "A viewer is allowed to execute an account-management operation.",
        category="SECURITY",
        severity="HIGH",
        related={
            ("app/caller.py"): (
                "from app.service import allowed\n"
                "\n"
                "def erase(user, db, key):\n"
                "    if not allowed(user):\n"
                "        raise PermissionError()\n"
                "    db.delete(key)\n"
            )
        },
    ),
    S(
        "dedup_identity",
        "identity_selection",
        (
            "\n"
            "        def unique(accounts):\n"
            '            """Deduplicate by persistent identifier, preserv'
            'ing accounts with equal display names."""\n'
            "            result = {}\n"
            "            for account in accounts:\n"
            "                result[account.account_id] = account\n"
            "            return list(result.values())\n"
            "    "
        ),
        "result[account.account_id]",
        "result[account.display_name]",
        "Two distinct accounts with the same display name collapse into one.",
        related={
            ("app/models.py"): (
                "from dataclasses import dataclass\n"
                "\n"
                "@dataclass\n"
                "class Account:\n"
                "    account_id: int\n"
                "    display_name: str\n"
            )
        },
    ),
    S(
        "js_nullable",
        "nullability",
        """
        export function label(profile) {
          // A missing profile must produce an empty label.
          return profile?.name ?? "";
        }
    """,
        'profile?.name ?? ""',
        "profile.name",
        "Passing null throws instead of returning an empty label.",
        language="javascript",
        new_file=True,
    ),
    S(
        "js_fetch_await",
        "async_completion",
        """
        export async function load(url) {
          // Return parsed JSON after the response has arrived.
          const response = await fetch(url);
          return response.json();
        }
    """,
        "await fetch(url)",
        "fetch(url)",
        "The Promise has no json method and the function throws.",
        language="javascript",
    ),
    S(
        "js_array_index",
        "sequence_bounds",
        """
        export function newest(events) {
          // events is nonempty; return its final element.
          return events[events.length - 1];
        }
    """,
        "events.length - 1",
        "events.length",
        "Every nonempty array returns undefined instead of its last value.",
        language="javascript",
    ),
    S(
        "js_numeric_sort",
        "sorting_contract",
        """
        export function sorted(values) {
          // Sort numeric values in increasing numeric order without changing the input.
          return values.slice().sort((left, right) => left - right);
        }
    """,
        ".sort((left, right) => left - right)",
        ".sort()",
        "The values [2, 10] sort lexicographically as [10, 2].",
        language="javascript",
    ),
    S(
        "js_async_iteration",
        "async_completion",
        """
        export async function saveAll(rows, store) {
          // All rows must be persisted before this promise resolves.
          for (const row of rows) {
            await store.save(row);
          }
        }
    """,
        "for (const row of rows) {\n    await store.save(row);\n  }",
        "rows.forEach(async (row) => {\n    await store.save(row);\n  });",
        "forEach does not await async callbacks, so the outer function resolves early.",
        language="javascript",
    ),
    S(
        "js_dom_text",
        "cross_site_scripting",
        """
        export function show(element, untrusted) {
          // Render external input as literal text.
          element.textContent = untrusted;
        }
    """,
        "element.textContent",
        "element.innerHTML",
        "An HTML element with an event handler executes attacker-controlled code.",
        language="javascript",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "js_query",
        "sql_injection",
        """
        export async function find(db, email) {
          // An external email must be passed separately from SQL text.
          return db.query("SELECT * FROM users WHERE email=$1", [email]);
        }
    """,
        'db.query("SELECT * FROM users WHERE email=$1", [email])',
        'db.query("SELECT * FROM users WHERE email=\'" + email + "\'")',
        "A quote and SQL predicate in email alter the query structure.",
        language="javascript",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "js_map_return",
        "return_contract",
        """
        export function doubled(values) {
          // Return an array containing twice each numeric input.
          return values.map((value) => value * 2);
        }
    """,
        "(value) => value * 2",
        "(value) => { value * 2; }",
        "Every result element becomes undefined.",
        language="javascript",
    ),
    S(
        "js_prototype_boundary",
        "prototype_pollution",
        """
        export function merge(target, input) {
          // input is parsed untrusted JSON and cannot modify target's prototype.
          for (const key of Object.keys(input)) {
            if (key === "__proto__" || key === "constructor" || key === "prototype") continue;
            target[key] = input[key];
          }
          return target;
        }
    """,
        '    if (key === "__proto__" || key === "constructor" || key === "prototype") continue;\n',
        "",
        "An own JSON __proto__ property changes the target prototype.",
        anchor="target[key] = input[key];",
        language="javascript",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "js_zero_option",
        "falsy_values",
        """
        export function timeout(options) {
          // Zero is a valid explicit immediate timeout.
          return options.timeoutMs ?? 5000;
        }
    """,
        "options.timeoutMs ?? 5000",
        "options.timeoutMs || 5000",
        "A timeout of zero is silently replaced by five seconds.",
        language="javascript",
    ),
    S(
        "ts_role_gate",
        "authorization",
        """
        type Role = "admin" | "viewer";
        export function allowed(role: Role): boolean {
          // Only administrators can manage records.
          return role === "admin";
        }
    """,
        'role === "admin"',
        'role !== "admin"',
        "Viewers are granted administrator permissions.",
        language="typescript",
        category="SECURITY",
        severity="HIGH",
    ),
    S(
        "ts_money_units",
        "numeric_units",
        """
        export function cents(dollars: number): number {
          // Convert whole dollars into cents.
          return dollars * 100;
        }
    """,
        "dollars * 100",
        "dollars * 10",
        "Two dollars become 20 cents instead of 200.",
        language="typescript",
    ),
    S(
        "ts_batch_results",
        "async_completion",
        """
        export async function collect(jobs: Array<() => Promise<number>>): Promise<number[]> {
          // Resolve every job into a numeric result.
          return await Promise.all(jobs.map((job) => job()));
        }
    """,
        "await Promise.all(jobs.map((job) => job()))",
        "jobs.map((job) => job())",
        "The function returns an array of promises, not numeric results.",
        language="typescript",
    ),
    S(
        "ts_array_guard",
        "type_narrowing",
        """
        export function accepts(value: unknown): boolean {
          // Return false for null and all non-array inputs.
          return Array.isArray(value) && value.includes("allowed");
        }
    """,
        "Array.isArray(value)",
        'typeof value === "object"',
        "null passes the object check and then causes a method call on null.",
        language="typescript",
    ),
    S(
        "ts_discriminator",
        "type_narrowing",
        """
        type Event = {kind: "created"; payload: string} | {kind: "deleted"; id: number};
        export function label(event: Event): string {
          // Created events have a payload; deleted events do not.
          if (event.kind === "created") return event.payload.toUpperCase();
          return "";
        }
    """,
        'event.kind === "created"',
        'event.kind === "deleted"',
        "A deleted event has no payload and the branch attempts to dereference it.",
        language="typescript",
    ),
    S(
        "ts_epoch_units",
        "time_units",
        """
        export function date(seconds: number): Date {
          // Input is a Unix timestamp in seconds.
          return new Date(seconds * 1000);
        }
    """,
        "seconds * 1000",
        "seconds",
        "A current Unix timestamp becomes a date near the start of 1970.",
        language="typescript",
    ),
    S(
        "ts_abort",
        "cancellation_propagation",
        """
        export async function load(url: string, signal: AbortSignal): Promise<Response> {
          // The caller's abort signal must cancel the network request.
          return fetch(url, {signal});
        }
    """,
        "fetch(url, {signal})",
        "fetch(url)",
        "Aborting the supplied signal no longer cancels the request.",
        language="typescript",
    ),
    S(
        "ts_throw_error",
        "exception_contract",
        """
        export async function body(response: Response): Promise<string> {
          // Reject on an unsuccessful response.
          if (!response.ok) throw new Error("Request failed");
          return response.text();
        }
    """,
        'throw new Error("Request failed")',
        'return new Error("Request failed")',
        "An HTTP failure resolves with an Error object instead of rejecting.",
        language="typescript",
    ),
    S(
        "ts_reverse_copy",
        "iteration_mutation",
        """
        export function newestFirst(events: number[]): number[] {
          // Return reverse order without modifying the caller's array.
          return [...events].reverse();
        }
    """,
        "[...events].reverse()",
        "events.reverse()",
        "The caller's original array is reversed in place.",
        language="typescript",
    ),
    S(
        "ts_save_completion",
        "async_completion",
        """
        interface Store { save(value: string): Promise<void>; }
        export async function save(store: Store, value: string): Promise<void> {
          // Do not resolve until persistence completes.
          await store.save(value);
        }
    """,
        "await store.save(value)",
        "store.save(value)",
        "The function resolves before persistence completes.",
        language="typescript",
    ),
]
