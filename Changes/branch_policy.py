"""Offline decision model for FORK-TEST-PLAN S1–S5. No installer or I/O.

A caller supplies an independently trusted release manifest and the inventory
observed in isolation. Logical stock.* names and opaque markers stand in for
stock files and digests. Other names represent private or unrelated content.
A future adapter must establish provenance, inspect actual files, serialize
decisions and commit a returned state atomically. Only reason codes belong in
diagnostics. Revisions advance on selection, reservation and file changes.
"""

from dataclasses import dataclass, field, replace
import re


Inventory = tuple[tuple[str, str], ...]
_ACTIONS = ("install", "manual", "scheduled", "retry", "validate")


@dataclass(frozen=True)
class Selection:
    app: int
    variant: str
    branch: str


@dataclass(frozen=True)
class Release:
    selection: Selection
    build: int
    stock: Inventory = field(repr=False)


@dataclass(frozen=True)
class Metadata:
    release: Release | None
    complete: bool
    access: str


@dataclass(frozen=True)
class Plan:
    target: str
    revision: int
    release: Release
    operation: str
    source: str | None = None
    source_revision: int | None = None


@dataclass(frozen=True)
class Server:
    name: str
    requested: Selection
    installed: Release | None
    files: Inventory = field(repr=False)
    revision: int = 0
    running: bool = False
    active: Plan | None = None
    abandoned: bool = False


@dataclass(frozen=True)
class Decision:
    state: Server = field(repr=False)
    reason: str
    plan: Plan | None = field(default=None, repr=False)


def _positive(value):
    return type(value) is int and value > 0


def _key(key):
    return (isinstance(key, Selection) and _positive(key.app) and
            all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", v)
                for v in (key.variant, key.branch)))


def _inventory(items, *, stock=False):
    """Reject ambiguous names, paths and attempts to claim nonstock content."""
    if not isinstance(items, tuple) or (stock and not items):
        return False
    known = set()
    for item in items:
        if not isinstance(item, tuple) or len(item) != 2:
            return False
        name, marker = item
        if not isinstance(name, str) or not isinstance(marker, str) or not marker:
            return False
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", name) or name in known:
            return False
        if stock and not re.fullmatch(r"stock\.[a-z0-9][a-z0-9_-]*", name):
            return False
        known.add(name)
    return True


def _valid(release):
    return (isinstance(release, Release) and _key(release.selection) and
            _positive(release.build) and _inventory(release.stock, stock=True))


def _same(left, right):
    return (_valid(left) and _valid(right) and left.selection == right.selection
            and left.build == right.build and dict(left.stock) == dict(right.stock))


def _downgrade(installed, candidate):
    # Build numbers are compared only within the same app, variant and
    # explicitly selected branch. A branch switch can have an older build.
    return (installed is not None and installed.selection == candidate.selection
            and installed.build > candidate.build)


def verified(server):
    """The last recorded build may survive damage to the actual inventory."""
    if not _valid(server.installed) or not _inventory(server.files):
        return False
    files = dict(server.files)
    return all(files.get(k) == v for k, v in server.installed.stock)


def select(server, branch):
    """Save the exact request immediately, independently of installed state."""
    key = replace(server.requested, branch=branch)
    if not _key(key):
        return Decision(server, "invalid_selection")
    if key == server.requested:
        return Decision(server, "unchanged")
    return Decision(replace(server, requested=key, revision=server.revision + 1), "selected")


def _blocked(server):
    if server.active is not None or server.abandoned:
        return "busy"
    if server.running is not False:
        return "running"
    if not _key(server.requested) or not _inventory(server.files):
        return "invalid_state"
    if server.installed is not None:
        if not _valid(server.installed):
            return "invalid_state"
        old = server.installed.selection
        if (old.app, old.variant) != (server.requested.app, server.requested.variant):
            return "identity_changed"
    return None


def begin(server, operation, metadata, *, lookup_revision):
    """Reserve a single installer after looking up server.requested verbatim."""
    blocked = _blocked(server)
    if blocked:
        return Decision(server, blocked)
    if operation not in _ACTIONS or server.revision != lookup_revision:
        return Decision(server, "stale")
    if not isinstance(metadata, Metadata) or metadata.complete is not True:
        return Decision(server, "incomplete")
    if metadata.access != "anonymous":
        return Decision(server, "access_unverified")
    release = metadata.release
    if release is None:
        return Decision(server, "missing_branch")
    if not _valid(release) or release.selection != server.requested:
        return Decision(server, "invalid_release")
    if _downgrade(server.installed, release):
        return Decision(server, "older_build")
    if _same(server.installed, release) and verified(server):
        return Decision(server, "current")
    plan = Plan(server.name, server.revision + 1, release, operation)
    reserved = replace(server, revision=plan.revision, active=plan)
    return Decision(reserved, "stage", plan)


def _commit(server, release, staged, locked):
    # Only exact observed stock markers may replace the previous owned set.
    if locked is not False:
        return Decision(server, "locked")
    if not _same(release, staged):
        return Decision(server, "verification_failed")
    if _downgrade(server.installed, release):
        return Decision(server, "older_build")
    old = dict(server.installed.stock) if server.installed else {}
    kept = {k: v for k, v in server.files if k not in old}
    incoming = dict(release.stock)
    if kept.keys() & incoming.keys():
        return Decision(server, "unowned_collision")
    files = tuple(sorted((kept | incoming).items()))
    result = replace(server, files=files, installed=release, revision=server.revision + 1)
    return Decision(result, "committed")


def finish(server, plan, outcome, staged=None, *, exit_confirmed, locked=False):
    """Keep a timed-out operation reserved until its own exit is confirmed."""
    if not isinstance(plan, Plan) or server.active != plan or plan.target != server.name:
        return Decision(server, "stale")
    if exit_confirmed is not True:
        return Decision(replace(server, abandoned=True), "exit_unconfirmed")
    idle = replace(server, active=None, abandoned=False)
    if (plan.revision != server.revision or plan.release.selection != server.requested
            or _blocked(idle)):
        return Decision(idle, "stale")
    if server.abandoned or outcome != "success":
        return Decision(idle, "installer_failed")
    return _commit(idle, plan.release, staged, locked)


def preview(source, target):
    """Call independently for each candidate. Never copy a running instance."""
    if source.name == target.name:
        return Decision(target, "same_server")
    if (_blocked(source) or not verified(source) or
            source.installed.selection != source.requested):
        return Decision(target, "source_unverified")
    blocked = _blocked(target)
    if blocked:
        return Decision(target, blocked)
    for attr in ("app", "variant", "branch"):
        if getattr(source.requested, attr) != getattr(target.requested, attr):
            return Decision(target, "different_" + attr)
    if not verified(target) or target.installed.selection != target.requested:
        return Decision(target, "target_unverified")
    if _downgrade(target.installed, source.installed):
        return Decision(target, "older_build")
    if _same(source.installed, target.installed):
        return Decision(target, "current")
    plan = Plan(target.name, target.revision, source.installed, "distribute",
                source.name, source.revision)
    return Decision(target, "eligible", plan)


def distribute(source, target, approval, staged, *, locked=False):
    """Recompute the preview immediately before the modeled atomic promotion."""
    current = preview(source, target)
    if current.plan is None or current.plan != approval:
        return Decision(target, "stale")
    return _commit(target, current.plan.release, staged, locked)
