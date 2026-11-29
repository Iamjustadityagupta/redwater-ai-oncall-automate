# Local runbook
Start with `python -m oncall doctor` (Docker optional for trusted fixture). Run `python -m oncall demo`; inspect `runs/<id>/report.html`. A bad patch must escalate before candidate deployment. A latency or injected deployment fault must roll back. Low traffic must remain inconclusive. If the demo fails, inspect audit and logs; do not bypass verification gates.
