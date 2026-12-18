import json
import os

import pytest

from conftest import base_config
from dynamodbfaker import dynamodbfaker


def test_to_json_into_folder(write_config, tmp_path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    result = dynamodbfaker.to_json(write_config(base_config(row_count=4)), str(out_dir))

    assert os.path.dirname(result) == str(out_dir)
    assert os.path.basename(result).startswith("exported_file_") and result.endswith(".json")
    data = json.loads(open(result).read())
    assert data["Count"] == 4
    assert len(data["Items"]) == 4
    assert data["Items"][0]["id"] == {"N": "1"}


def test_to_json_into_file(write_config, tmp_path):
    target = tmp_path / "people.json"
    result = dynamodbfaker.to_json(write_config(base_config(row_count=2)), str(target))
    assert result == str(target)
    assert json.loads(target.read_text())["Count"] == 2


def test_to_json_defaults_to_current_folder(write_config, tmp_path, monkeypatch):
    config_path = write_config(base_config())
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)
    result = dynamodbfaker.to_json(config_path)
    assert os.path.dirname(os.path.abspath(result)) == str(work_dir)
    assert len(os.listdir(work_dir)) == 1


def test_to_target_rejects_unknown_file_type(write_config, tmp_path):
    with pytest.raises(Exception, match="Wrong file_type"):
        dynamodbfaker.to_target("csv", write_config(base_config()), str(tmp_path))


def test_exported_nulls_are_valid_dynamodb_json(write_config, tmp_path):
    data = base_config(attributes=[{"name": "h", "data": "None"}])
    result = dynamodbfaker.to_json(write_config(data), str(tmp_path / "out.json"))
    item = json.loads(open(result).read())["Items"][0]
    assert item == {"h": {"NULL": True}}
