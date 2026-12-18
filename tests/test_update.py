import json
import os

import pytest

from conftest import base_config
from dynamodbfaker import config, dynamodb, dynamodbfaker


def update_config(row_count=3, **table_overrides):
    table = dict(
        row_count=row_count,
        write_mode="update",
        attributes=[
            {"name": "id", "data": "row_id"},
            {"name": "name", "data": "'n' + str(row_id)"},
            {"name": "status", "data": "'active'"},
        ],
    )
    table.update(table_overrides)
    return base_config(**table)


# ---------- build_update_item_params ----------

def test_params_set_non_key_attributes_with_placeholders():
    item = {"id": {"N": "1"}, "name": {"S": "Ann"}, "status": {"S": "on"}}
    assert dynamodb.build_update_item_params("t", item, ["id"]) == {
        "TableName": "t",
        "Key": {"id": {"N": "1"}},
        "UpdateExpression": "SET #a0 = :v0, #a1 = :v1",
        "ExpressionAttributeNames": {"#a0": "name", "#a1": "status"},
        "ExpressionAttributeValues": {":v0": {"S": "Ann"}, ":v1": {"S": "on"}},
    }


def test_params_with_sort_key_and_only_existing():
    item = {"pk": {"S": "u1"}, "sk": {"N": "2"}, "tags": {"SS": ["a"]}, "gone": {"NULL": True}}
    params = dynamodb.build_update_item_params("t", item, ["pk", "sk"], only_existing=True)
    assert params["Key"] == {"pk": {"S": "u1"}, "sk": {"N": "2"}}
    assert params["UpdateExpression"] == "SET #a0 = :v0, #a1 = :v1"
    assert params["ExpressionAttributeValues"] == {":v0": {"SS": ["a"]}, ":v1": {"NULL": True}}
    assert params["ConditionExpression"] == "attribute_exists(#k0)"
    assert params["ExpressionAttributeNames"] == {"#a0": "tags", "#a1": "gone", "#k0": "pk"}


def test_params_key_only_item():
    assert dynamodb.build_update_item_params("t", {"id": {"S": "x"}}, ["id"]) == {
        "TableName": "t",
        "Key": {"id": {"S": "x"}},
    }
    params = dynamodb.build_update_item_params("t", {"id": {"S": "x"}}, ["id"], only_existing=True)
    assert params == {
        "TableName": "t",
        "Key": {"id": {"S": "x"}},
        "ConditionExpression": "attribute_exists(#k0)",
        "ExpressionAttributeNames": {"#k0": "id"},
    }


@pytest.mark.parametrize(
    "item, message",
    [
        ({"name": {"S": "a"}}, "key attribute id is missing"),
        ({"id": {"NULL": True}}, "must be S, N or B, got NULL"),
        ({"id": {"L": []}}, "must be S, N or B, got L"),
    ],
)
def test_params_bad_key_raises(item, message):
    with pytest.raises(Exception, match=message):
        dynamodb.build_update_item_params("t", item, ["id"])


def test_key_names_from_describe_table_put_hash_first(fake_client):
    fake_client.key_schema = [
        {"AttributeName": "sk", "KeyType": "RANGE"},
        {"AttributeName": "pk", "KeyType": "HASH"},
    ]
    assert dynamodb.get_key_attribute_names("t", dynamodb_client=fake_client) == ["pk", "sk"]
    assert fake_client.describe_calls == ["t"]


def test_is_conditional_check_failed():
    from botocore.exceptions import ClientError

    assert dynamodb.is_conditional_check_failed(
        ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
    )
    assert not dynamodb.is_conditional_check_failed(
        ClientError({"Error": {"Code": "ValidationException"}}, "UpdateItem")
    )
    assert not dynamodb.is_conditional_check_failed(RuntimeError("x"))


# ---------- config ----------

def test_config_defaults_to_put(write_config):
    cfg = config.Config(write_config(base_config()))
    assert cfg.get_write_mode() == "put"
    assert cfg.get_key() is None
    assert cfg.get_if_item_missing() == "CREATE"


def test_config_reads_update_options(write_config):
    cfg = config.Config(write_config(update_config(key="id", if_item_missing="SKIP")))
    assert cfg.get_write_mode() == "update"
    assert cfg.get_key() == ["id"]
    assert cfg.get_if_item_missing() == "SKIP"
    assert config.Config(write_config(update_config(key=["id", "name"]))).get_key() == ["id", "name"]


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"write_mode": "upsert"}, "write_mode should be put or update"),
        ({"if_item_missing": "FAIL"}, "if_item_missing should be CREATE or SKIP"),
        ({"key": "nope"}, "key attribute nope is not in attributes"),
        ({"key": []}, "1 or 2 attribute names"),
        ({"key": ["id", "name", "status"]}, "1 or 2 attribute names"),
        ({"key": [1]}, "1 or 2 attribute names"),
    ],
)
def test_config_invalid_update_options(write_config, overrides, message):
    with pytest.raises(Exception, match=message):
        config.Config(write_config(update_config(**overrides)))


# ---------- to_dynamodb in update mode ----------

def test_update_mode_uses_update_item_with_configured_key(write_config, fake_client, capsys):
    dynamodbfaker.to_dynamodb(write_config(update_config(key="id")))

    assert fake_client.calls == []  # no put_item
    assert fake_client.describe_calls == []  # key came from the config
    assert [c["Key"] for c in fake_client.update_calls] == [{"id": {"N": str(i)}} for i in range(1, 4)]
    first = fake_client.update_calls[0]
    assert first["TableName"] == "person"
    assert first["ExpressionAttributeNames"] == {"#a0": "name", "#a1": "status"}
    assert first["ExpressionAttributeValues"] == {":v0": {"S": "n1"}, ":v1": {"S": "active"}}
    assert "ConditionExpression" not in first  # CREATE upserts
    assert "3 item(s) updated in person" in capsys.readouterr().out


def test_update_mode_reads_key_from_table(write_config, fake_client):
    dynamodbfaker.to_dynamodb(write_config(update_config()))
    assert fake_client.describe_calls == ["person"]
    assert fake_client.update_calls[0]["Key"] == {"id": {"N": "1"}}


def test_update_mode_key_from_table_must_be_generated(write_config, fake_client):
    fake_client.key_schema = [{"AttributeName": "user_id", "KeyType": "HASH"}]
    with pytest.raises(Exception, match="user_id must be generated"):
        dynamodbfaker.to_dynamodb(write_config(update_config()))
    assert fake_client.update_calls == []


def test_if_item_missing_skip_only_updates_existing(write_config, fake_client, capsys):
    fake_client.existing_keys = {"1", "3"}
    dynamodbfaker.to_dynamodb(write_config(update_config(row_count=4, key="id", if_item_missing="SKIP")))

    assert all(c["ConditionExpression"] == "attribute_exists(#k0)" for c in fake_client.update_calls)
    assert len(fake_client.update_calls) == 4
    out = capsys.readouterr().out
    assert "2 item(s) updated in person" in out
    assert "2 item(s) skipped because they do not exist" in out
    assert "failed" not in out


def test_missing_items_are_not_errors_even_with_raise_error(write_config, fake_client):
    fake_client.existing_keys = set()
    data = update_config(key="id", if_item_missing="SKIP")
    data["config"] = {"on_item_insert_error": "RAISE_ERROR"}
    dynamodbfaker.to_dynamodb(write_config(data))  # does not raise
    assert len(fake_client.update_calls) == 3


def test_update_errors_follow_on_item_insert_error(write_config, fake_client, capsys):
    fake_client.fail_on = {2}
    with pytest.raises(Exception, match="update_item error"):
        dynamodbfaker.to_dynamodb(write_config(update_config(key="id")))

    fake_client.update_calls.clear()
    fake_client.attempts = 0
    data = update_config(key="id")
    data["config"] = {"on_item_insert_error": "SKIP"}
    dynamodbfaker.to_dynamodb(write_config(data))
    out = capsys.readouterr().out
    assert "2 item(s) updated" in out
    assert "1 item(s) failed" in out


def test_null_key_value_is_an_item_error(write_config, fake_client):
    data = update_config(key="id")
    data["dynamodb_table"]["attributes"][0]["null_percentage"] = 1
    with pytest.raises(Exception, match="must be S, N or B, got NULL"):
        dynamodbfaker.to_dynamodb(write_config(data))


def test_update_mode_sleeps_and_exports(write_config, fake_client, monkeypatch, tmp_path):
    sleeps = []
    monkeypatch.setattr(dynamodbfaker.time, "sleep", sleeps.append)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    dynamodbfaker.to_dynamodb(write_config(update_config(row_count=4, key="id", batch=2, sleep=100)), str(out_dir))

    assert sleeps == [0.1, 0.1]
    [file_name] = os.listdir(out_dir)
    data = json.loads((out_dir / file_name).read_text())
    assert data["Count"] == 4
