"""S1–S5 fixture model only. No process, filesystem, Steam or network access."""

from dataclasses import asdict, replace
import json
import unittest

import branch_policy as policy


PUBLIC = policy.Selection(123, "standard", "public")
BETA = replace(PUBLIC, branch="beta")
SENTINEL = "fake-credential-for-redaction"


def release(build, key=BETA):
    marker = f"{key.variant}-{key.branch}-{build}"
    return policy.Release(key, build, (("stock.game", marker), ("stock.assets", marker)))


def server(name="A", build=100, key=PUBLIC):
    previous = release(build, key)
    files = previous.stock + (("save.world", name + "-world"), ("settings", name + "-config"),
                              ("mods.local", name + "-mod"), ("notes", name + "-unrelated"))
    return policy.Server(name, key, previous, tuple(sorted(files)))


def reopen(state):
    """Simulate an independent reopen across a JSON persistence boundary."""
    row = json.loads(json.dumps(asdict(state)))

    def unpack(data):
        return policy.Release(policy.Selection(**data["selection"]), data["build"],
                              tuple(map(tuple, data["stock"])))

    row["requested"] = policy.Selection(**row["requested"])
    row["files"] = tuple(map(tuple, row["files"]))
    if row["installed"]:
        row["installed"] = unpack(row["installed"])
    if row["active"]:
        row["active"]["release"] = unpack(row["active"]["release"])
        row["active"] = policy.Plan(**row["active"])
    return policy.Server(**row)


def metadata(item):
    return policy.Metadata(item, complete=True, access="anonymous")


class Installer:
    """Record exactly which identity a fixture driver would pass to each step."""

    def __init__(self):
        self.calls = []

    def run(self, state, action, offer, outcome="success", staged=None):
        self.calls.append(("lookup", state.requested, action))
        decision = policy.begin(state, action, offer, lookup_revision=state.revision)
        if decision.reason != "stage":
            return decision
        plan = decision.plan
        self.calls.append(("stage", plan.release.selection, plan.operation))
        pending = reopen(decision.state)
        if outcome == "success":
            self.calls.append(("verify", plan.release.selection, plan.operation))
            if staged is None:
                staged = plan.release
        return policy.finish(pending, plan, outcome, staged, exit_confirmed=outcome != "timeout")


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.initial = server()
        self.selected = reopen(policy.select(self.initial, "beta").state)
        self.source = server("A", 200, BETA)
        self.target = server("B", 199, BETA)

    def assert_prior(self, result, before):
        after = reopen(result.state)
        self.assertEqual(after.installed, before.installed)
        self.assertEqual(after.requested, before.requested)
        self.assertEqual(after.files, before.files)
        self.assertEqual(after.running, before.running)
        self.assertIsNone(result.plan)
        self.assertNotIn(SENTINEL, repr(result))

    def test_s1_updates_and_retry_pin_the_requested_selection(self):
        for action in ("manual", "scheduled", "retry"):
            with self.subTest(action=action):
                fake = Installer()
                installed = fake.run(self.selected, "manual", metadata(release(200)))
                self.assertEqual(installed.reason, "committed")
                current = reopen(installed.state)
                self.assertEqual(current.requested, BETA)
                self.assertEqual(current.installed, release(200))
                expected = [("lookup", BETA, "manual"), ("stage", BETA, "manual"),
                            ("verify", BETA, "manual")]
                if action == "retry":
                    failed = fake.run(current, "manual", metadata(release(201)), "transient")
                    self.assert_prior(failed, current)
                    self.assertEqual(failed.reason, "installer_failed")
                    current = reopen(failed.state)
                    expected += [("lookup", BETA, "manual"), ("stage", BETA, "manual")]
                result = fake.run(current, action, metadata(release(201)))
                expected += [(step, BETA, action) for step in ("lookup", "stage", "verify")]
                self.assertEqual(fake.calls, expected)
                after = reopen(result.state)
                self.assertTrue(policy.verified(after))
                self.assertEqual(after.installed, release(201))
                self.assertEqual(after.requested, BETA)
                self.assertEqual(dict(after.files)["save.world"], "A-world")

    def test_s1_fresh_install_keeps_exact_case_and_requires_verification(self):
        pending = policy.select(replace(server(), installed=None, files=()), "Beta").state
        item = release(200, pending.requested)
        refused = policy.begin(pending, "install", metadata(release(200)), lookup_revision=pending.revision)
        self.assertEqual(refused.reason, "invalid_release")
        active = policy.begin(pending, "install", metadata(item), lookup_revision=pending.revision)
        state = reopen(active.state)
        self.assertIsNone(state.installed)
        self.assertEqual(state.requested.branch, "Beta")
        committed = policy.finish(state, active.plan, "success", item, exit_confirmed=True)
        self.assertEqual(reopen(committed.state).installed, item)

    def test_s2_same_number_switch_repair_then_noop(self):
        fake = Installer()
        offer = metadata(release(100))
        switch = fake.run(self.selected, "manual", offer)
        state = reopen(switch.state)
        self.assertEqual(state.installed, release(100))
        self.assertNotEqual(state.files, self.initial.files)
        damage = {**dict(state.files), "stock.assets": "damaged"}
        damaged = reopen(replace(state, files=tuple(sorted(damage.items())), revision=state.revision+1))
        self.assertFalse(policy.verified(damaged))
        repaired = fake.run(damaged, "validate", offer)
        state = reopen(repaired.state)
        self.assertEqual(state.files, switch.state.files)
        repeat = fake.run(state, "validate", offer)
        self.assertEqual(repeat.reason, "current")
        self.assertEqual(reopen(repeat.state), state)
        self.assertEqual([k for _, k, _ in fake.calls], [BETA]*7)
        self.assertEqual([step for step, _, _ in fake.calls], ["lookup", "stage", "verify"]*2 + ["lookup"])

    def test_s3_lookup_or_identity_failures_never_stage(self):
        item = release(200)
        for offer, reason in [
            (metadata(None), "missing_branch"),
            (policy.Metadata(item, True, "protected"), "access_unverified"),
            (policy.Metadata(item, True, "denied"), "access_unverified"),
            (policy.Metadata(item, True, SENTINEL), "access_unverified"),
            (policy.Metadata(item, False, "anonymous"), "incomplete"),
            (None, "incomplete"),
            (metadata(release(200, PUBLIC)), "invalid_release"),
            (metadata(release(200, replace(BETA, variant="other"))), "invalid_release"),
            (metadata(release(200, replace(BETA, app=124))), "invalid_release"),
            (metadata(replace(item, build=0)), "invalid_release"),
            (metadata(replace(item, stock=())), "invalid_release"),
            (metadata(replace(item, stock=item.stock * 2)), "invalid_release"),
            (metadata(replace(item, stock=(("save.world", "unsafe"),))), "invalid_release"),
        ]:
            fake = Installer()
            result = fake.run(self.selected, "manual", offer)
            self.assertEqual(result.reason, reason)
            self.assert_prior(result, self.selected)
            self.assertEqual(fake.calls, [("lookup", BETA, "manual")])
            self.assertNotIn(SENTINEL, json.dumps(asdict(result.state)))

    def test_s3_bad_success_never_commits(self):
        item = release(200)
        for actual in [replace(item, stock=item.stock[:1]), release(201), release(200, PUBLIC),
                       replace(item, stock=release(200, PUBLIC).stock),
                       replace(item, stock=item.stock + (("settings", "bad"),))]:
            failed = Installer().run(self.selected, "manual", metadata(item), staged=actual)
            self.assertEqual(failed.reason, "verification_failed")
            self.assert_prior(failed, self.selected)
        failed = Installer().run(self.selected, "manual", metadata(item), outcome=SENTINEL)
        self.assertEqual(failed.reason, "installer_failed")
        self.assert_prior(failed, self.selected)

    def test_s3_timed_out_installer_keeps_reservation_until_confirmed_exit(self):
        offer = metadata(release(200))
        hung = Installer().run(self.selected, "manual", offer, "timeout")
        self.assertEqual(hung.reason, "exit_unconfirmed")
        self.assert_prior(hung, self.selected)
        pending = reopen(hung.state)
        self.assertEqual(pending.installed, release(100, PUBLIC))
        blocked = policy.begin(pending, "retry", offer, lookup_revision=pending.revision)
        self.assertEqual(blocked.reason, "busy")
        self.assertEqual(reopen(blocked.state), pending)
        late = policy.finish(pending, pending.active, "success", offer.release, exit_confirmed=True)
        self.assertEqual(late.reason, "installer_failed")
        self.assert_prior(late, self.selected)
        idle = reopen(late.state)
        retry = policy.begin(idle, "retry", offer, lookup_revision=idle.revision)
        self.assertEqual(retry.reason, "stage")
        obsolete = policy.finish(retry.state, pending.active, "success", offer.release, exit_confirmed=True)
        self.assertEqual(obsolete.reason, "stale")
        self.assertEqual(reopen(obsolete.state), retry.state)

    def test_s3_selection_change_rejects_stale_lookup_and_completion(self):
        old = self.selected
        offer = metadata(release(200))
        newer = policy.select(policy.select(old, "public").state, "beta").state
        self.assertEqual(policy.begin(newer, "manual", offer, lookup_revision=old.revision).reason, "stale")
        work = policy.begin(old, "manual", offer, lookup_revision=old.revision)
        changed = policy.select(reopen(work.state), "stable").state
        stale = policy.finish(changed, work.plan, "success", offer.release, exit_confirmed=True)
        self.assertEqual(stale.reason, "stale")
        self.assert_prior(stale, changed)

    def test_s4_distribution_is_per_target_and_only_replaces_verified_stock(self):
        targets = [self.target, server("C", 200, PUBLIC),
                   server("D", 199, replace(BETA, variant="legacy")),
                   replace(server("E", 199, BETA), running=True),
                   server("F", 199, replace(BETA, app=456))]
        previews = [policy.preview(self.source, t) for t in targets]
        self.assertEqual([p.reason for p in previews],
                         ["eligible", "different_branch", "different_variant", "running", "different_app"])
        for preview, target in zip(previews, targets):
            self.assertEqual(preview.state, target)
            if preview.reason != "eligible":
                self.assert_prior(preview, target)
                continue
            decision = policy.distribute(self.source, target, preview.plan, self.source.installed)
            self.assertEqual(decision.reason, "committed")
            after = reopen(decision.state)
            self.assertEqual(after.installed, release(200))
            self.assertEqual(after.requested, BETA)
            self.assertTrue(policy.verified(after))
            for key in ("save.world", "settings", "mods.local", "notes"):
                self.assertEqual(dict(after.files)[key], dict(target.files)[key])
            self.assertFalse(after.running)
            self.assertEqual(policy.preview(self.source, after).reason, "current")

    def test_s1_same_branch_downgrades_rejected_for_every_installer_path(self):
        for operation in ("install", "manual", "scheduled", "retry", "validate"):
            with self.subTest(operation=operation):
                fake = Installer()
                result = fake.run(self.source, operation, metadata(release(199)))
                self.assertEqual(result.reason, "older_build")
                self.assert_prior(result, self.source)
                self.assertEqual(fake.calls, [("lookup", BETA, operation)])
        # An explicit switch to another branch has a different version line.
        selected = reopen(policy.select(self.source, "public").state)
        result = Installer().run(selected, "manual", metadata(release(100, PUBLIC)))
        self.assertEqual(result.reason, "committed")
        self.assertEqual(reopen(result.state).installed, release(100, PUBLIC))

    def test_s4_older_distribution_is_rejected_at_preview_and_apply(self):
        ahead = server("B", 201, BETA)
        denied = policy.preview(self.source, ahead)
        self.assertEqual(denied.reason, "older_build")
        self.assert_prior(denied, ahead)
        plan = policy.preview(self.source, self.target).plan
        result = policy.distribute(self.source, ahead, plan, self.source.installed)
        self.assertEqual(result.reason, "stale")
        self.assert_prior(result, ahead)

    def test_s5_stale_selection_or_unverified_source_never_applies(self):
        plan = policy.preview(self.source, self.target).plan
        changed = reopen(policy.select(self.target, "public").state)
        reverted = reopen(policy.select(changed, "beta").state)
        damaged = replace(self.source, files=self.source.files[:-1])
        for source, target in [(self.source, changed), (self.source, reverted),
                               (self.source, replace(self.target, running=True)),
                               (self.source, replace(self.target, name="other")),
                               (replace(self.source, revision=1), self.target), (damaged, self.target)]:
            result = policy.distribute(source, target, plan, self.source.installed)
            self.assertEqual(result.reason, "stale")
            self.assert_prior(result, target)
            self.assertEqual(result.state.installed.build, 199)

    def test_s5_failed_copy_or_unowned_collision_preserves_the_entire_old_instance(self):
        plan = policy.preview(self.source, self.target).plan
        for staged, locked, reason in [(self.source.installed, True, "locked"),
                                      (replace(release(200), stock=release(199).stock), False, "verification_failed"),
                                      (None, False, "verification_failed")]:
            result = policy.distribute(self.source, self.target, plan, staged, locked=locked)
            self.assertEqual(result.reason, reason)
            self.assert_prior(result, self.target)
        target = replace(self.target, files=self.target.files + (("stock.extra", "unrelated"),))
        update = replace(release(200), stock=release(200).stock + (("stock.extra", "new"),))
        source = replace(self.source, installed=update, files=self.source.files + update.stock[-1:])
        preview = policy.preview(source, target)
        failed = policy.distribute(source, target, preview.plan, update)
        self.assertEqual(failed.reason, "unowned_collision")
        self.assert_prior(failed, target)


if __name__ == "__main__":
    unittest.main()
