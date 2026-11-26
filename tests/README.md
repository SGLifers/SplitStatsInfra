# Local validation

Install `requirements-dev.txt`, then run:

```sh
PYTHONPATH=backend python -m unittest discover -s tests -v
cfn-lint -r us-west-2 -t infra/template.json
python scripts/package.py --output artifacts/splitstats.zip
```

The suite exercises the domain service with both MemoryStore and Moto-backed DynamoDB/S3. It covers duplicate intake, revisions, out-of-order enrichment, conflicts, bot exclusion, aliases/collisions/effective intervals, bounded backfills, manual participant repair, interrupted indexing, twelve-match totals versus ten public entries, authorization and signed Discord commands. Separate tests cover contract fixtures, tournament conversion, budget latches/reconciliation and deployment-plan/pause preservation using mocked AWS clients.

Fixtures are synthetic. No test requires AWS credentials, a Discord token or game-save access. Local emulation does not validate live IAM, notifications, game process identity or backup restoration; those are explicit pilot checks in [the deployment handoff](../docs/deployment.md).
