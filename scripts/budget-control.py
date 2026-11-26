"""Explicit operator coordination for sharing and statistics; never invoked by CI."""

import argparse
import json
import sys


def coordinate(functions, names, action, acknowledge=False):
    if action == "resume" and not acknowledge:
        raise ValueError("Resume requires --acknowledge-budget-overrun.")
    results = {}
    failures = []

    def invoke(name, command):
        r = functions.invoke(
            FunctionName=name,
            Payload=json.dumps(
                {"action": command, "acknowledgeBudgetOverrun": acknowledge}
            ).encode(),
        )
        body = json.load(r["Payload"])
        if r.get("FunctionError"):
            raise RuntimeError("Guard rejected the operation.")
        return body

    for name in names:
        try:
            results[name] = invoke(name, action)
        except Exception:
            failures.append(name)
    if failures:
        if action == "resume":
            for name in names:
                try:
                    invoke(name, "pause")
                except Exception:
                    pass
        raise RuntimeError(
            "Budget operation incomplete; inspect both guards and their alarms."
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", required=True)
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--region", default="us-west-2")
    parser.add_argument("--sharing-stack", default="sgl-sharing")
    parser.add_argument("--statistics-stack", default="splitstats")
    parser.add_argument(
        "--action", choices=["status", "pause", "resume"], required=True
    )
    parser.add_argument("--acknowledge-budget-overrun", action="store_true")
    args = parser.parse_args()
    import boto3

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    if session.client("sts").get_caller_identity()["Account"] != args.account_id:
        raise SystemExit("AWS account mismatch.")
    cfn = session.client("cloudformation")
    names = []
    for stack in (args.sharing_stack, args.statistics_stack):
        outputs = {
            v["OutputKey"]: v["OutputValue"]
            for v in cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
        }
        names.append(outputs["BudgetControlFunctionName"])
    print(
        json.dumps(
            coordinate(
                session.client("lambda"),
                names,
                args.action,
                args.acknowledge_budget_overrun,
            ),
            indent=2,
        )
    )
