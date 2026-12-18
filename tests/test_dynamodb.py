import json
import os

import pytest

from conftest import base_config
from dynamodbfaker import config, dynamodb, dynamodbfaker


def test_inserts_every_item(write_config, fake_client):
    dynamodbfaker.to_dynamodb(write_config(base_config(row_count=6, table_name="people")))
    assert len(fake_client.calls) == 6
    assert all(table == "people" for table, _ in fake_client.calls)
    assert [item["id"] for _, item in fake_client.calls] == [{"N": str(i)} for i in range(1, 7)]


def test_raise_error_stops_on_first_failure(write_config, fake_client):
    fake_client.fail_on = {3}
    with pytest.raises(Exception, match="put_item error"):
        dynamodbfaker.to_dynamodb(write_config(base_config(row_count=6)))
    assert len(fake_client.calls) == 3


def test_skip_continues_and_reports_failures(write_config, fake_client, capsys):
    fake_client.fail_on = {2, 4}
    data = base_config(row_count=6)
    data["config"] = {"on_item_insert_error": "SKIP"}
    dynamodbfaker.to_dynamodb(write_config(data))

    assert len(fake_client.calls) == 6
    out = capsys.readouterr().out
    assert "4 item(s) inserted" in out
    assert "2 item(s) failed" in out
    assert out.count("after put_item error") == 2


def test_sleeps_after_each_batch(write_config, fake_client, monkeypatch):
    sleeps = []
    monkeypatch.setattr(dynamodbfaker.time, "sleep", sleeps.append)
    dynamodbfaker.to_dynamodb(write_config(base_config(row_count=10, batch=3, sleep=250)))
    assert sleeps == [0.25, 0.25, 0.25]  # after items 3, 6 and 9


def test_no_sleep_by_default(write_config, fake_client, monkeypatch):
    sleeps = []
    monkeypatch.setattr(dynamodbfaker.time, "sleep", sleeps.append)
    dynamodbfaker.to_dynamodb(write_config(base_config(row_count=4)))
    assert sleeps == []


def test_writes_no_file_without_target(write_config, fake_client, tmp_path, monkeypatch):
    config_path = write_config(base_config())
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)
    dynamodbfaker.to_dynamodb(config_path)
    assert os.listdir(work_dir) == []


def test_exports_inserted_items_to_target_folder(write_config, fake_client, tmp_path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    dynamodbfaker.to_dynamodb(write_config(base_config(row_count=3, table_name="people")), str(out_dir))

    [file_name] = os.listdir(out_dir)
    assert file_name.startswith("people_") and file_name.endswith(".json")
    data = json.loads((out_dir / file_name).read_text())
    assert data["Items"] == [item for _, item in fake_client.calls]


class FakeSession:
    created = []

    def __init__(self, profile_name=None, region_name=None):
        self.profile_name = profile_name
        self.region_name = region_name or "us-west-2"
        FakeSession.created.append(self)

    def client(self, service):
        return ("client", service, self.profile_name, self.region_name)


@pytest.fixture
def fake_session(monkeypatch):
    FakeSession.created = []
    monkeypatch.setattr(dynamodb.boto3, "Session", FakeSession)
    return FakeSession


def test_client_uses_configured_profile_and_region(write_config, fake_session):
    data = base_config()
    data["aws"] = {"region": "eu-central-1", "credentials_profile": "dev"}
    config.Config(write_config(data))
    assert dynamodb.get_dynamodb_client() == ("client", "dynamodb", "dev", "eu-central-1")


def test_client_without_aws_node_uses_default_chain(write_config, fake_session):
    config.Config(write_config(base_config()))
    assert dynamodb.get_dynamodb_client() == ("client", "dynamodb", None, "us-west-2")


def test_put_item_passes_table_and_item(write_config):
    calls = []

    class Client:
        def put_item(self, **kwargs):
            calls.append(kwargs)
            return {"ok": True}

    assert dynamodb.put_item("t", {"id": {"N": "1"}}, dynamodb_client=Client()) == {"ok": True}
    assert calls == [{"TableName": "t", "Item": {"id": {"N": "1"}}}]


def test_binary_values_are_sent_as_bytes(write_config, fake_client, tmp_path):
    data = base_config(row_count=1, attributes=[{"name": "raw", "data": "b'hi'"}, {"name": "s", "data": "{b'a'}"}])
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    dynamodbfaker.to_dynamodb(write_config(data), str(out_dir))
    # boto3 base64-encodes bytes itself, so the client must get raw bytes
    assert fake_client.calls[0][1] == {"raw": {"B": b"hi"}, "s": {"BS": [b"a"]}}
