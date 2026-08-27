import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from self_healing_monitoring.engine import Approval, Evidence, RemediationError, apply_plan, make_plan


NOW = datetime(2026, 8, 27, 12, tzinfo=timezone.utc)


class Fakes:
    def __init__(self):
        self.calls = []
        self.records = []

    def __getattr__(self, name):
        if name.startswith(("update_", "reconcile_", "restart_")):
            return lambda host: self.calls.append((name, host))
        raise AttributeError(name)

    def record(self, host, outcome, action):
        self.records.append((host, outcome, action))


def evidence(os_name="linux", error="agent connection failed", **values):
    defaults = dict(host="example-host", operating_system=os_name, managed=True,
                    reachable=True, error=error)
    defaults.update(values)
    return Evidence(**defaults)


class EngineTests(unittest.TestCase):
    def approve(self, plan, delta=timedelta(minutes=30)):
        return Approval(plan.digest(), NOW + delta)

    def test_report_only_records_evidence_and_changes_nothing(self):
        fakes = Fakes()
        plan = make_plan(evidence(), report_only=True)
        self.assertEqual(apply_plan(plan, None, fakes, fakes, NOW), "escalated")
        self.assertEqual(fakes.calls, [])

    def test_approval_is_bounded_and_bound_to_exact_plan(self):
        plan = make_plan(evidence(), report_only=False)
        with self.assertRaises(RemediationError):
            apply_plan(plan, self.approve(plan, timedelta(minutes=-1)), Fakes(), Fakes(), NOW)
        wrong = replace(plan, host="different-host")
        with self.assertRaises(RemediationError):
            apply_plan(wrong, self.approve(plan), Fakes(), Fakes(), NOW)

    def test_operating_system_queues_dispatch_separately(self):
        for os_name, method in (("linux", "reconcile_linux_agent"),
                                ("windows", "reconcile_windows_agent")):
            fakes = Fakes()
            plan = make_plan(evidence(os_name), report_only=False)
            self.assertEqual(apply_plan(plan, self.approve(plan), fakes, fakes, NOW), "dispatched")
            self.assertEqual(fakes.calls[0][0], method)

    def test_unmanaged_and_unknown_evidence_escalates(self):
        self.assertTrue(make_plan(evidence(managed=False), report_only=False).report_only)
        self.assertTrue(make_plan(evidence(error="unknown failure"), report_only=False).report_only)

    def test_maintenance_suppression_prevents_restart(self):
        plan = make_plan(evidence(error="stateless-service failed", maintenance_suppressed=True), False)
        self.assertTrue(plan.report_only)

    def test_restart_attempt_cap_is_hard(self):
        plan = make_plan(evidence(error="stateless-service failed"), False)
        with self.assertRaises(RemediationError):
            apply_plan(plan, self.approve(plan), Fakes(), Fakes(), NOW, restart_attempt=3)

    def test_dispatch_does_not_claim_verified_health(self):
        fakes = Fakes()
        plan = make_plan(evidence(), False)
        apply_plan(plan, self.approve(plan), fakes, fakes, NOW)
        self.assertEqual(fakes.records[0][1], "dispatched")


if __name__ == "__main__":
    unittest.main()
