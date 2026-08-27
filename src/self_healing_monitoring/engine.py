"""Turn monitoring evidence into an exact report-only or approved plan."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Protocol


class RemediationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Evidence:
    host: str
    operating_system: str
    managed: bool
    reachable: bool
    error: str
    maintenance_suppressed: bool = False


@dataclass(frozen=True)
class Plan:
    host: str
    operating_system: str
    classification: str
    action: str
    report_only: bool

    def digest(self) -> str:
        value = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Approval:
    plan_digest: str
    expires_at: datetime


class Recorder(Protocol):
    def record(self, host: str, outcome: str, action: str) -> None: ...


class Remediator(Protocol):
    def update_tls(self, host: str) -> None: ...
    def update_allowlist(self, host: str) -> None: ...
    def reconcile_linux_agent(self, host: str) -> None: ...
    def reconcile_windows_agent(self, host: str) -> None: ...
    def restart_allowlisted_service(self, host: str) -> None: ...


def classify(error: str, reachable: bool) -> tuple[str, str]:
    lowered = error.lower()
    if not reachable:
        return "network", "escalate"
    if "certificate" in lowered or "tls" in lowered:
        return "tls-drift", "update-tls"
    if "allowlist" in lowered or "denied" in lowered:
        return "allowlist-drift", "update-allowlist"
    if "agent" in lowered:
        return "agent-drift", "reconcile-agent"
    if "stateless-service" in lowered:
        return "allowlisted-service", "restart-service"
    return "unknown", "escalate"


def make_plan(evidence: Evidence, report_only: bool = True) -> Plan:
    if not evidence.managed:
        return Plan(evidence.host, evidence.operating_system, "unmanaged", "escalate", True)
    if evidence.operating_system not in {"linux", "windows"}:
        return Plan(evidence.host, "unknown", "unknown-os", "escalate", True)
    classification, action = classify(evidence.error, evidence.reachable)
    if evidence.maintenance_suppressed or action == "escalate":
        report_only = True
    return Plan(evidence.host, evidence.operating_system, classification, action, report_only)


def apply_plan(
    plan: Plan,
    approval: Approval | None,
    remediator: Remediator,
    recorder: Recorder,
    now: datetime | None = None,
    restart_attempt: int = 1,
) -> str:
    instant = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if plan.report_only:
        recorder.record(plan.host, "escalated", plan.action)
        return "escalated"
    if approval is None or approval.expires_at.astimezone(timezone.utc) < instant:
        raise RemediationError("approval is missing or expired")
    if approval.plan_digest != plan.digest():
        raise RemediationError("approval does not match the plan")
    if plan.action == "update-tls":
        remediator.update_tls(plan.host)
        outcome = "applied"
    elif plan.action == "update-allowlist":
        remediator.update_allowlist(plan.host)
        outcome = "applied"
    elif plan.action == "reconcile-agent":
        if plan.operating_system == "linux":
            remediator.reconcile_linux_agent(plan.host)
        else:
            remediator.reconcile_windows_agent(plan.host)
        outcome = "dispatched"
    elif plan.action == "restart-service" and restart_attempt <= 2:
        remediator.restart_allowlisted_service(plan.host)
        outcome = "dispatched"
    else:
        raise RemediationError("action is not allowlisted or attempt cap is exceeded")
    recorder.record(plan.host, outcome, plan.action)
    return outcome
