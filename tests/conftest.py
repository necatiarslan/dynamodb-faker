import os
import sys

import pytest
import yaml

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
    def __init__(self, fail_on=()):
        self.calls = []
        self.fail_on = set(fail_on)

    def put_item(self, TableName, Item):
        self.calls.append((TableName, Item))
        if len(self.calls) in self.fail_on:
            raise RuntimeError(f"put_item failed on call {len(self.calls)}")
        return {}


@pytest.fixture
def fake_client(monkeypatch):
    """Replace the boto3 DynamoDB client; set .fail_on to make given call numbers fail."""
    client = FakeDynamoClient()
    monkeypatch.setattr(dynamodb, "get_dynamodb_client", lambda: client)
    return client
