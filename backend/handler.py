"""Lambda entry points. Deployment is explicit; imports never call AWS."""

import json
import os
import time
from splitstats.api import Api
from splitstats.http import Authorizer
from splitstats.service import Service
from splitstats.store import AwsStore
from splitstats.model import Problem

_service = None
_api = None
_interaction_queue = None


def enqueue_interaction(message):
    global _interaction_queue
    if _interaction_queue is None:
        import boto3
        from botocore.config import Config

        _interaction_queue = boto3.client("sqs", config=Config(connect_timeout=1, read_timeout=1, retries={"total_max_attempts": 1}))
    _interaction_queue.send_message(QueueUrl=os.environ["QUEUE_URL"], MessageBody=json.dumps(message))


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
    if event.get("rawPath") == "/v1/stats/discord/interactions" and event.get("requestContext", {}).get("http", {}).get("method") == "POST":
        from splitstats.interactions import accept

        values = lambda key: [x.strip() for x in os.environ.get(key, "").split(",") if x.strip()]
        return accept(event, os.environ.get("DISCORD_PUBLIC_KEY", ""), os.environ["GUILD_ID"], values("ADMIN_ROLE_IDS"), values("ADMIN_IDS"), enqueue_interaction, enabled=os.environ.get("STATISTICS_ENABLED", "false") == "true")
    return components()[1].handle(event)


def worker(event, context):
    service, command_api = components()
    failures = []
    for record in event.get("Records", []):
        try:
            message = json.loads(record["body"])
            if message.get("kind") == "discord_interaction":
                from splitstats.interactions import deliver

                deliver(message["event"], command_api)
            else:
                # The log and its scoreboard arrive independently and can share
                # a guild index lease. Retry that transient contention here so
                # normal enrichment does not wait a full SQS visibility period.
                for attempt in range(6):
                    try:
                        service.process(message)
                        break
                    except Problem as error:
                        delay = min(2 ** attempt, 8)
                        if (error.status != 503 or str(error) != "Index is busy."
                                or attempt == 5
                                or (context is not None and context.get_remaining_time_in_millis() < (delay + 10) * 1000)):
                            raise
                        time.sleep(delay)
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def reconcile(event, context):
    return {"queued": components()[0].reconcile()}
