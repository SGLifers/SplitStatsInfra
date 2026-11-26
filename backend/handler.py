"""Lambda entry points. Deployment is explicit; imports never call AWS."""

import json
import os
from splitstats.api import Api
from splitstats.http import Authorizer
from splitstats.service import Service
from splitstats.store import AwsStore

_service = None
_api = None


def components():
    global _service, _api
    if _service is None:
        import boto3
        from botocore.config import Config

        config = Config(
            connect_timeout=2, read_timeout=5, retries={"total_max_attempts": 2}
        )
        table = boto3.resource("dynamodb", config=config).Table(
            os.environ["STATE_TABLE"]
        )
        s3 = boto3.client("s3", config=config)
        sqs = boto3.client("sqs", config=config)
        store = AwsStore(table, os.environ["ARCHIVE_BUCKET"], s3)

        def enqueue(message):
            sqs.send_message(
                QueueUrl=os.environ["QUEUE_URL"], MessageBody=json.dumps(message)
            )

        secrets = boto3.client("secretsmanager", config=config)

        def bot_token():
            return json.loads(
                secrets.get_secret_value(SecretId=os.environ["BOT_SECRET_ARN"])[
                    "SecretString"
                ]
            )["token"]

        values = lambda key: [
            x.strip() for x in os.environ.get(key, "").split(",") if x.strip()
        ]
        auth = Authorizer(
            os.environ["IDENTITY_URL"],
            os.environ["GUILD_ID"],
            bot_token,
            values("HOST_ROLE_IDS"),
            values("ADMIN_ROLE_IDS"),
            values("HOST_IDS"),
            values("ADMIN_IDS"),
        )
        _service = Service(store, os.environ["GUILD_ID"], enqueue)
        _service.enabled = os.environ.get("STATISTICS_ENABLED", "false") == "true"
        _service.initial_paused = os.environ.get("INITIAL_PAUSED", "false") == "true"
        _api = Api(_service, auth, os.environ.get("DISCORD_PUBLIC_KEY", ""))
    return _service, _api


def api(event, context):
    return components()[1].handle(event)


def worker(event, context):
    service, _ = components()
    failures = []
    for record in event.get("Records", []):
        try:
            service.process(json.loads(record["body"]))
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def reconcile(event, context):
    return {"queued": components()[0].reconcile()}
