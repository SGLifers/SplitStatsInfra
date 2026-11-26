"""Read-only plans and pause preservation using fake AWS clients only."""

import contextlib
import io
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]


class Deployment(unittest.TestCase):
    def run_deploy(
        self,
        sharing_paused=False,
        stats_paused=False,
        exists=True,
        plan=True,
        supplied=None,
    ):
        cfn, functions, s3, sts = Mock(), Mock(), Mock(), Mock()
        cfn.exceptions.ClientError = ClientError
        sts.get_caller_identity.return_value = {"Account": "123456789012"}
        sharing = {
            "Outputs": [
                {
                    "OutputKey": "BudgetControlFunctionName",
                    "OutputValue": "sharing-guard",
                }
            ]
        }
        stack = {
            "Outputs": [
                {"OutputKey": "BudgetControlFunctionName", "OutputValue": "stats-guard"}
            ],
            "Parameters": [{"ParameterKey": "HostRoleIds", "ParameterValue": "555555"}],
        }

        def describe(StackName):
            if StackName == "sgl-sharing":
                return {"Stacks": [sharing]}
            if not exists:
                raise ClientError(
                    {
                        "Error": {
                            "Code": "ValidationError",
                            "Message": "Stack does not exist",
                        }
                    },
                    "DescribeStacks",
                )
            return {"Stacks": [stack]}

        cfn.describe_stacks.side_effect = describe

        def invoke(FunctionName, Payload):
            paused = (
                sharing_paused
                if FunctionName == "sharing-guard"
                else stats_paused or sharing_paused
            )
            return {"Payload": io.BytesIO(json.dumps({"paused": paused}).encode())}

        functions.invoke.side_effect = invoke
        clients = {"cloudformation": cfn, "lambda": functions, "s3": s3, "sts": sts}
        session = Mock()
        session.client.side_effect = clients.__getitem__
        with tempfile.TemporaryDirectory() as temp:
            package, parameters = (
                Path(temp) / "test.zip",
                Path(temp) / "parameters.json",
            )
            package.write_bytes(b"synthetic-package")
            parameters.write_text(json.dumps(supplied or {"GuildId": "123456"}))
            args = [
                "deploy.py",
                "--profile",
                "test",
                "--account-id",
                "123456789012",
                "--code-bucket",
                "artifacts",
                "--package",
                str(package),
                "--parameters",
                str(parameters),
            ]
            if plan:
                args.append("--plan-only")
            output = io.StringIO()
            with patch("boto3.Session", return_value=session), patch.object(
                sys, "argv", args
            ), contextlib.redirect_stdout(output):
                if plan:
                    with self.assertRaises(SystemExit) as end:
                        runpy.run_path(
                            str(ROOT / "scripts/deploy.py"), run_name="__main__"
                        )
                    self.assertEqual(end.exception.code, 0)
                else:
                    runpy.run_path(str(ROOT / "scripts/deploy.py"), run_name="__main__")
        return cfn, functions, s3, json.loads(output.getvalue())

    def test_plan_never_mutates_and_inherits_sharing_pause_for_new_stack(self):
        cfn, functions, s3, plan = self.run_deploy(sharing_paused=True, exists=False)
        self.assertTrue(plan["preservedPause"])
        cfn.create_stack.assert_not_called()
        cfn.update_stack.assert_not_called()
        s3.upload_file.assert_not_called()
        self.assertTrue(
            all(
                json.loads(call.kwargs["Payload"])["action"] == "status"
                for call in functions.invoke.call_args_list
            )
        )

    def test_update_preserves_stats_pause_and_unsupplied_policy(self):
        cfn, _, _, _ = self.run_deploy(stats_paused=True, plan=False)
        values = {
            v["ParameterKey"]: v
            for v in cfn.update_stack.call_args.kwargs["Parameters"]
        }
        self.assertEqual(values["StatisticsPaused"]["ParameterValue"], "true")
        self.assertTrue(values["HostRoleIds"]["UsePreviousValue"])
        cfn.get_waiter.return_value.wait.assert_called_once()

    def test_new_stack_respects_explicit_initial_pause(self):
        _, _, _, plan = self.run_deploy(
            exists=False, supplied={"StatisticsPaused": "true"}
        )
        self.assertTrue(plan["preservedPause"])
