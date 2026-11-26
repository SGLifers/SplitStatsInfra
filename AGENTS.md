# Working in SplitStatsInfra

For continuation of the cross-repository statistics implementation, read [docs/agent-handoff.md](docs/agent-handoff.md) first. It records current delivery authorization, completed private staging pushes, tested commits, recoverable Git bundles and the separate operator rollout.

This repository owns backend code, contracts, tournament import tooling and AWS infrastructure. SGL owns the Windows collector; SplitStatsWeb owns the frontend; SGL-Discord-Bot owns its thin command adapter. Keep credentials, private logs, runtime databases and generated deployment outputs out of Git.

Local checks: `PYTHONPATH=backend python -m unittest discover -s tests -v` and `cfn-lint -r us-west-2 -t infra/template.json`. Install `requirements-dev.txt` in an isolated environment. `scripts/package.py` builds locally without AWS access. AWS deployment is a distinct operator action; read current task authorization before considering it.
