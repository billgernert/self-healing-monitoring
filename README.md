# Self-healing monitoring

Exported from AutomationLab on 2026-08-27

[Read the matching project story](https://billgernert.com/projects/self-healing-monitoring/).

AutomationLab gathers evidence for unhealthy monitored hosts and prepares a bounded repair plan. This
curated repository publishes the classification, report-only, approval, operating-system split, allowlist, and
result-state logic. The live Zabbix, inventory, Ansible, and database adapters remain private. This
generated repository is overwritten by the next reviewed export.

## Safety boundary

A red host starts an investigation. It does not authorize a change. Unmanaged hosts, unknown operating
systems, unreachable targets, unknown errors, and maintenance-suppressed services remain report-only.
Approval has an expiry and contains the digest of the exact plan.

TLS and allowlist drift use narrow monitoring-side methods. Agent reconciliation dispatches separate
Linux or Windows methods. The one restart action is allowlisted and capped at two attempts. Recorded
outcomes say `applied`, `dispatched`, or `escalated`; dispatch never claims that monitoring has verified
recovery.

## Code map

- `src/self_healing_monitoring/engine.py` contains evidence classification, plan binding, action
  allowlists, and outcome recording.
- `examples/evidence.json` is a sanitized detector result.
- `tests/test_engine.py` covers report-only, expired and mismatched approval, OS dispatch, unknown
  evidence, maintenance suppression, attempt caps, and result wording.

## Run the tests

```text
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Limits

The private pipeline resolves managed hosts from committed inventory, reads Zabbix interface evidence,
builds generated Ansible inventories, and stores results in PostgreSQL. This slice has no live target
resolver and no post-repair verification loop. That remaining limitation is kept explicit.

Licensed under the Apache License, Version 2.0. See `LICENSE`.
