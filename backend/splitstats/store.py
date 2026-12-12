"""Storage adapters. JSON document values keep numeric wire types intact in DynamoDB."""

import copy
import json
import threading
import time
import uuid
from contextlib import contextmanager
from .model import Problem, canonical


class MemoryStore:
    def __init__(self):
        self.items = {}
        self.blobs = {}
        self.mutex = threading.RLock()

    def get(self, pk, sk="META"):
        return copy.deepcopy(self.items.get((pk, sk)))

    def get_many(self, keys):
        return {key: self.get(*key) for key in dict.fromkeys(keys)}

    def put(self, pk, sk, value, absent=False):
        if absent and (pk, sk) in self.items:
            return False
        self.items[pk, sk] = copy.deepcopy(value)
        return True

    def delete(self, pk, sk):
        self.items.pop((pk, sk), None)

    def query(self, pk, prefix=""):
        return [
            (sk, copy.deepcopy(v))
            for (p, sk), v in sorted(self.items.items())
            if p == pk and sk.startswith(prefix)
        ]

    def transact(self, operations):
        with self.mutex:
            for op, pk, sk, value in operations:
                if op == "put":
                    self.put(pk, sk, value)
                else:
                    self.delete(pk, sk)

    def query_page(self, pk, after="", limit=50):
        rows = [(sk, value) for sk, value in self.query(pk) if sk > after]
        page = rows[:limit]
        return page, page[-1][0] if len(rows) > limit else None

    @contextmanager
    def lock(self, guild):
        with self.mutex:
            yield

    def archive(self, key, body):
        if key in self.blobs and self.blobs[key] != body:
            raise Problem(409, "Archive conflict.")
        self.blobs[key] = body

    def read_archive(self, key):
        return self.blobs[key]


class AwsStore:
    def __init__(self, table, bucket, s3):
        self.table, self.bucket, self.s3 = table, bucket, s3
        self.owner = None
        self.lock_key = None

    def get(self, pk, sk="META"):
        item = self.table.get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True).get(
            "Item"
        )
        return json.loads(item["data"]) if item else None

    def get_many(self, keys):
        """Bounded consistent batch reads; retain missing keys as unknown."""
        keys = list(dict.fromkeys(keys))
        values = {key: None for key in keys}
        for offset in range(0, len(keys), 100):
            pending = {self.table.name: {
                "Keys": [{"pk": pk, "sk": sk} for pk, sk in keys[offset:offset + 100]],
                "ConsistentRead": True,
            }}
            for attempt in range(6):
                response = self.table.meta.client.batch_get_item(RequestItems=pending)
                for item in response.get("Responses", {}).get(self.table.name, []):
                    values[(item["pk"], item["sk"])] = json.loads(item["data"])
                pending = response.get("UnprocessedKeys", {})
                if not pending:
                    break
                if attempt == 5:
                    raise Problem(503, "Profile batch read is busy.")
                time.sleep(min(.05 * 2 ** attempt, .5))
        return values

    def _check(self):
        if not self.owner:
            return []
        return [
            {
                "ConditionCheck": {
                    "TableName": self.table.name,
                    "Key": {"pk": self.lock_key, "sk": "META"},
                    "ConditionExpression": "#owner = :owner AND leaseUntil >= :now",
                    "ExpressionAttributeNames": {"#owner": "owner"},
                    "ExpressionAttributeValues": {
                        ":owner": self.owner,
                        ":now": int(time.time()),
                    },
                }
            }
        ]

    def put(self, pk, sk, value, absent=False):
        record = {"pk": pk, "sk": sk, "data": canonical(value).decode()}
        args = {"Item": record}
        if absent:
            args["ConditionExpression"] = "attribute_not_exists(pk)"
        try:
            if self.owner:
                self.transact([("put", pk, sk, value)])
            else:
                self.table.put_item(**args)
            return True
        except Exception as error:
            if (
                absent
                and getattr(error, "response", {}).get("Error", {}).get("Code")
                == "ConditionalCheckFailedException"
            ):
                return False
            raise

    def delete(self, pk, sk):
        if self.owner:
            self.transact([("delete", pk, sk, None)])
        else:
            self.table.delete_item(Key={"pk": pk, "sk": sk})

    def query(self, pk, prefix=""):
        from boto3.dynamodb.conditions import Key

        condition = Key("pk").eq(pk)
        if prefix:
            condition = condition & Key("sk").begins_with(prefix)
        args = {"KeyConditionExpression": condition, "ConsistentRead": True}
        rows = []
        while True:
            r = self.table.query(**args)
            rows.extend((x["sk"], json.loads(x["data"])) for x in r.get("Items", []))
            if not r.get("LastEvaluatedKey"):
                return rows
            args["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def transact(self, operations):
        actions = self._check()
        for op, pk, sk, value in operations:
            if op == "put":
                actions.append(
                    {
                        "Put": {
                            "TableName": self.table.name,
                            "Item": {
                                "pk": pk,
                                "sk": sk,
                                "data": canonical(value).decode(),
                            },
                        }
                    }
                )
            else:
                actions.append(
                    {
                        "Delete": {
                            "TableName": self.table.name,
                            "Key": {"pk": pk, "sk": sk},
                        }
                    }
                )
        self.table.meta.client.transact_write_items(TransactItems=actions)

    def query_page(self, pk, after="", limit=50):
        from boto3.dynamodb.conditions import Key

        args = {
            "KeyConditionExpression": Key("pk").eq(pk),
            "ConsistentRead": True,
            "Limit": limit,
        }
        if after:
            args["ExclusiveStartKey"] = {"pk": pk, "sk": after}
        result = self.table.query(**args)
        return [
            (x["sk"], json.loads(x["data"])) for x in result.get("Items", [])
        ], result.get("LastEvaluatedKey", {}).get("sk")

    @contextmanager
    def lock(self, guild):
        key = "LOCK#" + guild
        owner = uuid.uuid4().hex
        try:
            self.table.put_item(
                Item={
                    "pk": key,
                    "sk": "META",
                    "owner": owner,
                    "leaseUntil": int(time.time()) + 180,
                },
                ConditionExpression="attribute_not_exists(pk) OR leaseUntil < :now",
                ExpressionAttributeValues={":now": int(time.time())},
            )
        except Exception as error:
            if (
                getattr(error, "response", {}).get("Error", {}).get("Code")
                == "ConditionalCheckFailedException"
            ):
                raise Problem(503, "Index is busy.") from None
            raise
        self.owner, self.lock_key = owner, key
        try:
            yield
        finally:
            self.owner = self.lock_key = None
            self.table.delete_item(
                Key={"pk": key, "sk": "META"},
                ConditionExpression="#owner = :owner",
                ExpressionAttributeNames={"#owner": "owner"},
                ExpressionAttributeValues={":owner": owner},
            )

    def archive(self, key, body):
        try:
            self.s3.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=body,
                ContentType="application/json",
                IfNoneMatch="*",
            )
        except Exception as error:
            if (
                getattr(error, "response", {}).get("Error", {}).get("Code")
                not in ("PreconditionFailed", "412")
                or self.read_archive(key) != body
            ):
                raise

    def read_archive(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()
