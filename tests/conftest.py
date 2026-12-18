import os
import sys

import pytest
import yaml
from botocore.exceptions import ClientError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dynamodbfaker import config, dynamodb  # noqa: E402


def base_config(**table_overrides):
    """A small valid config dict; table_overrides replace keys under dynamodb_table."""
    table = {
        "table_name": "person",
        "row_count": 5,
        "attributes": [
            {"name": "id", "data": "row_id"},
            {"name": "first_name", "data": "fake.first_name()"},
        ],
    }
    table.update(table_overrides)
    return {"version": 1, "dynamodb_table": table}


@pytest.fixture
def write_config(tmp_path):
    """Write a config dict (or raw text) to a yaml file and return its path."""
    counter = {"n": 0}

    def _write(content):
        counter["n"] += 1
        file_path = tmp_path / f"config_{counter['n']}.yaml"
        if isinstance(content, str):
            file_path.write_text(content)
        else:
            file_path.write_text(yaml.safe_dump(content))
        return str(file_path)

    return _write


@pytest.fixture(autouse=True)
def reset_config():
    config.Config._instance = None
    yield
    config.Config._instance = None


class FakeDynamoClient:
    """Stands in for the boto3 client.

    calls / update_calls record put_item / update_item arguments. fail_on holds attempt
    numbers (1-based, put and update together) that raise. existing_keys, when set, holds the
    partition key values that exist, so conditional updates on other keys fail like DynamoDB.
    """

    def __init__(self, fail_on=()):
        self.calls = []
        self.update_calls = []
        self.describe_calls = []
        self.fail_on = set(fail_on)
        self.existing_keys = None
        self.key_schema = [{"AttributeName": "id", "KeyType": "HASH"}]
        self.attempts = 0

    def _attempt(self, operation):
        self.attempts += 1
        if self.attempts in self.fail_on:
            raise RuntimeError(f"{operation} failed on call {self.attempts}")

    def put_item(self, TableName, Item):
        self.calls.append((TableName, Item))
        self._attempt("put_item")
        return {}

    def update_item(self, **kwargs):
        self.update_calls.append(kwargs)
        self._attempt("update_item")
        if "ConditionExpression" in kwargs and self.existing_keys is not None:
            partition_key = next(iter(kwargs["Key"].values()))
            if next(iter(partition_key.values())) not in self.existing_keys:
                raise ClientError(
                    {"Error": {"Code": "ConditionalCheckFailedException", "Message": "The conditional request failed"}},
                    "UpdateItem",
                )
        return {}

    def describe_table(self, TableName):
        self.describe_calls.append(TableName)
        return {"Table": {"TableName": TableName, "KeySchema": self.key_schema}}


@pytest.fixture
def fake_client(monkeypatch):
    """Replace the boto3 DynamoDB client; set .fail_on to make given call numbers fail."""
    client = FakeDynamoClient()
    monkeypatch.setattr(dynamodb, "get_dynamodb_client", lambda: client)
    return client
