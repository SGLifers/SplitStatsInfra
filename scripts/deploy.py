"""Explicit deployment on an operator machine. CI only validates/packages code."""

import argparse
import json
from pathlib import Path

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--profile", required=True)
    p.add_argument("--account-id", required=True)
    p.add_argument("--region", default="us-west-2")
    p.add_argument("--stack", default="splitstats")
    p.add_argument("--sharing-stack", default="sgl-sharing")
    p.add_argument("--code-bucket", required=True)
    p.add_argument("--package", type=Path, required=True)
    p.add_argument("--parameters", type=Path, required=True)
    p.add_argument("--plan-only", action="store_true")
    a = p.parse_args()
    import boto3

    session = boto3.Session(profile_name=a.profile, region_name=a.region)
    if session.client("sts").get_caller_identity()["Account"] != a.account_id:
        raise SystemExit("AWS account mismatch.")
    cfn = session.client("cloudformation")
    template = json.dumps(
        json.loads(
            (Path(__file__).resolve().parents[1] / "infra/template.json").read_text()
        ),
        separators=(",", ":"),
    )
    cfn.validate_template(TemplateBody=template)
    supplied = json.loads(a.parameters.read_text())
    # A new statistics stack must inherit a previously latched sharing pause.
    sharing = cfn.describe_stacks(StackName=a.sharing_stack)["Stacks"][0]
    sharing_outputs = {x["OutputKey"]: x["OutputValue"] for x in sharing["Outputs"]}
    functions = session.client("lambda")
    result = functions.invoke(
        FunctionName=sharing_outputs["BudgetControlFunctionName"],
        Payload=b'{"action":"status"}',
    )
    state = json.load(result["Payload"])
    if result.get("FunctionError") or type(state.get("paused")) is not bool:
        raise RuntimeError("Sharing budget status unavailable; refusing deployment.")
    paused = (
        state["paused"]
        or str(supplied.get("StatisticsPaused", "false")).lower() == "true"
    )
    previous_parameters = {}
    try:
        stack = cfn.describe_stacks(StackName=a.stack)["Stacks"][0]
        outputs = {x["OutputKey"]: x["OutputValue"] for x in stack.get("Outputs", [])}
        previous_parameters = {
            x["ParameterKey"]: x["ParameterValue"] for x in stack.get("Parameters", [])
        }
        r = session.client("lambda").invoke(
            FunctionName=outputs["BudgetControlFunctionName"],
            Payload=b'{"action":"status"}',
        )
        status = json.load(r["Payload"])
        if r.get("FunctionError") or type(status.get("paused")) is not bool:
            raise RuntimeError("Budget status unavailable; refusing to reset pause.")
        paused = paused or status["paused"]
        exists = True
    except cfn.exceptions.ClientError as error:
        if "does not exist" not in error.response["Error"]["Message"]:
            raise
        exists = False
    if str(
        {**previous_parameters, **supplied}.get("StatisticsEnabled", "false")
    ).lower() == "true" and not any(
        {**previous_parameters, **supplied}.get(k)
        for k in ("HostRoleIds", "HostIds", "AdminRoleIds", "AdminIds")
    ):
        raise SystemExit(
            "Configure authorized hosts/admins before enabling statistics."
        )
    key = (
        "splitstats/"
        + __import__("hashlib").sha256(a.package.read_bytes()).hexdigest()
        + ".zip"
    )
    supplied.update(
        CodeBucket=a.code_bucket, CodeKey=key, StatisticsPaused=str(paused).lower()
    )
    declared = json.loads(template)["Parameters"]
    if set(supplied) - set(declared):
        raise SystemExit("Unknown deployment parameter.")
    parameters = [
        {"ParameterKey": k, "ParameterValue": str(v)} for k, v in supplied.items()
    ]
    if exists:
        parameters.extend(
            {"ParameterKey": key, "UsePreviousValue": True}
            for key in previous_parameters
            if key in declared and key not in supplied
        )
    s3 = session.client("s3")
    s3.head_bucket(Bucket=a.code_bucket, ExpectedBucketOwner=a.account_id)
    if a.plan_only:
        print(
            json.dumps(
                {
                    "stack": a.stack,
                    "account": a.account_id,
                    "region": a.region,
                    "preservedPause": paused,
                    "parameterNames": sorted(supplied),
                    "packageBytes": a.package.stat().st_size,
                }
            )
        )
        raise SystemExit(0)
    s3.upload_file(
        str(a.package),
        a.code_bucket,
        key,
        ExtraArgs={
            "ServerSideEncryption": "AES256",
            "ExpectedBucketOwner": a.account_id,
        },
    )
    kwargs = {
        "StackName": a.stack,
        "TemplateBody": template,
        "Parameters": parameters,
        "Capabilities": ["CAPABILITY_IAM"],
    }
    submitted = True
    if exists:
        try:
            cfn.update_stack(**kwargs)
        except cfn.exceptions.ClientError as error:
            if "No updates are to be performed" not in str(error):
                raise
            submitted = False
    else:
        cfn.create_stack(**kwargs)
    if submitted:
        cfn.get_waiter(
            "stack_update_complete" if exists else "stack_create_complete"
        ).wait(StackName=a.stack)
    outputs = {
        x["OutputKey"]: x["OutputValue"]
        for x in cfn.describe_stacks(StackName=a.stack)["Stacks"][0]["Outputs"]
    }
    functions = session.client("lambda")
    for action in ("reconcile", "status"):
        result = functions.invoke(
            FunctionName=outputs["BudgetControlFunctionName"],
            Payload=json.dumps({"action": action}).encode(),
        )
        state = json.load(result["Payload"])
        if (
            result.get("FunctionError")
            or action == "status"
            and state.get("paused") != paused
        ):
            raise RuntimeError(
                "Deployment finished, but budget controls need operator review."
            )
    print(
        json.dumps(
            {"stack": a.stack, "outputs": outputs, "preservedPause": paused}, indent=2
        )
    )
