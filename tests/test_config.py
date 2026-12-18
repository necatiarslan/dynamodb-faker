import pytest

from conftest import base_config
from dynamodbfaker import config


def test_defaults(write_config):
    cfg = config.Config(write_config(base_config()))
    assert cfg.get_table() == "person"
    assert cfg.get_rowcount() == 5
    assert cfg.get_locale() == "en_US"
    assert cfg.get_batch() == 1
    assert cfg.get_sleep() == 0
    assert cfg.get_region() is None
    assert cfg.get_profile() is None
    assert cfg.get_on_item_insert_error() == "RAISE_ERROR"
    assert cfg.get_python_import() == []


def test_row_count_defaults_to_10(write_config):
    data = base_config()
    del data["dynamodb_table"]["row_count"]
    assert config.Config(write_config(data)).get_rowcount() == 10


def test_relative_path_is_made_absolute(write_config, tmp_path, monkeypatch):
    file_path = write_config(base_config())
    monkeypatch.chdir(tmp_path)
    cfg = config.Config(file_path.rsplit("/", 1)[-1])
    assert cfg.file_path == file_path


def test_reads_all_options(write_config):
    data = base_config(batch=25, sleep=500)
    data["config"] = {"locale": "de_DE", "on_item_insert_error": "SKIP", "python_import": ["datetime"]}
    data["aws"] = {"region": "eu-west-1", "credentials_profile": "dev"}
    cfg = config.Config(write_config(data))
    assert cfg.get_locale() == "de_DE"
    assert cfg.get_on_item_insert_error() == "SKIP"
    assert cfg.get_python_import() == ["datetime"]
    assert cfg.get_region() == "eu-west-1"
    assert cfg.get_profile() == "dev"
    assert cfg.get_batch() == 25
    assert cfg.get_sleep() == 500


def test_profile_key_fallback(write_config):
    data = base_config()
    data["aws"] = {"profile": "legacy"}
    assert config.Config(write_config(data)).get_profile() == "legacy"


def test_legacy_on_update_item_error_key(write_config):
    data = base_config()
    data["config"] = {"on_update_item_error": "SKIP"}
    assert config.Config(write_config(data)).get_on_item_insert_error() == "SKIP"


def test_new_error_key_wins_over_legacy(write_config):
    data = base_config()
    data["config"] = {"on_update_item_error": "SKIP", "on_item_insert_error": "RAISE_ERROR"}
    assert config.Config(write_config(data)).get_on_item_insert_error() == "RAISE_ERROR"


def test_loading_a_second_file_replaces_the_first(write_config):
    first = config.Config(write_config(base_config(table_name="first")))
    second = config.Config(write_config(base_config(table_name="second")))
    assert first.get_table() == "first"
    assert second.get_table() == "second"
    assert config.Config.get_current() is second


def test_get_current_before_load_raises():
    with pytest.raises(Exception, match="not initialized"):
        config.Config.get_current()


def test_missing_file_raises(tmp_path):
    with pytest.raises(Exception, match="not found"):
        config.Config(str(tmp_path / "nope.yaml"))


@pytest.mark.parametrize(
    "content, message",
    [
        ("", "dynamodb_table"),
        ("version: 1\n", "dynamodb_table"),
        ("dynamodb_table:\n  row_count: 1\n  attributes:\n    - name: a\n", "table_name"),
        ("dynamodb_table:\n  table_name: t\n", "attributes node"),
        ("dynamodb_table:\n  table_name: t\n  attributes: []\n", "at least 1 attribute"),
        ("dynamodb_table:\n  table_name: t\n  attributes:\n    - data: row_id\n", "without a name"),
    ],
)
def test_invalid_config_raises(write_config, content, message):
    with pytest.raises(Exception, match=message):
        config.Config(write_config(content))


def test_invalid_on_item_insert_error_raises(write_config):
    data = base_config()
    data["config"] = {"on_item_insert_error": "IGNORE"}
    with pytest.raises(Exception, match="RAISE_ERROR or SKIP"):
        config.Config(write_config(data))


def test_supported_types_accepted(write_config):
    for attr_type in ["S", "N", "B", "BOOL", "NULL", "SS", "NS", "BS", "L", "M"]:
        data = base_config(attributes=[{"name": "a", "type": attr_type, "data": "None"}])
        config.Config(write_config(data))


def test_unsupported_type_raises(write_config):
    data = base_config(attributes=[{"name": "a", "type": "STRING"}])
    with pytest.raises(Exception, match="unsupported type STRING"):
        config.Config(write_config(data))
