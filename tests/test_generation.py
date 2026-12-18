import datetime

import pytest
from faker.providers import BaseProvider

from conftest import base_config
from dynamodbfaker import dynamodbfaker


def attrs(*pairs, **table_overrides):
    """Build a config whose attributes are (name, data) pairs; data None means no data key."""
    attributes = []
    for name, data in pairs:
        attribute = {"name": name}
        if data is not None:
            attribute["data"] = data
        attributes.append(attribute)
    return base_config(attributes=attributes, **table_overrides)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("abc", ("S", "abc")),
        ("", ("S", "")),
        (True, ("BOOL", True)),
        (False, ("BOOL", False)),
        (5, ("N", "5")),
        (0, ("N", "0")),
        (-2.5, ("N", "-2.5")),
        (None, ("NULL", True)),
        (b"\x00\x01", ("B", b"\x00\x01")),
        ([1, "a"], ("L", [{"N": "1"}, {"S": "a"}])),
        ({"k": True}, ("M", {"k": {"BOOL": True}})),
        ({"b", "a"}, ("SS", ["a", "b"])),
    ],
)
def test_attribute_type_value(value, expected):
    assert dynamodbfaker.get_attribute_type_value(value, "t", "a") == expected


@pytest.mark.parametrize("value", [object(), 1j, set(), {1, "a"}, {1: "x"}])
def test_attribute_type_value_unsupported_raises(value):
    with pytest.raises(Exception):
        dynamodbfaker.get_attribute_type_value(value, "t", "a")


def test_items_shape_and_row_ids(write_config):
    items = dynamodbfaker.get_item_list(write_config(base_config(row_count=7)))
    assert len(items) == 7
    assert [item["id"] for item in items] == [{"N": str(i)} for i in range(1, 8)]
    for item in items:
        assert set(item) == {"id", "first_name"}
        assert isinstance(item["first_name"]["S"], str)


def test_attribute_without_data_uses_fake_word(write_config):
    items = dynamodbfaker.get_item_list(write_config(attrs(("word", None))))
    assert all(set(item["word"]) == {"S"} and item["word"]["S"] for item in items)


def test_attribute_can_use_previous_attributes(write_config):
    config_path = write_config(attrs(("a", "'x'"), ("b", "row_id * 10"), ("c", "a + str(b)")))
    items = dynamodbfaker.get_item_list(config_path)
    assert [item["c"]["S"] for item in items] == [f"x{i * 10}" for i in range(1, 6)]


def test_dates_are_iso_strings(write_config):
    config_path = write_config(attrs(("d", "fake.date_of_birth()"), ("ts", "fake.date_time()")))
    for item in dynamodbfaker.get_item_list(config_path):
        datetime.date.fromisoformat(item["d"]["S"])
        datetime.datetime.fromisoformat(item["ts"]["S"])


def test_literal_types(write_config):
    config_path = write_config(attrs(("n", "1.5"), ("b", "True"), ("none", "None")))
    item = dynamodbfaker.get_item_list(config_path)[0]
    assert item == {"n": {"N": "1.5"}, "b": {"BOOL": True}, "none": {"NULL": True}}


@pytest.mark.parametrize(
    "row_count, null_percentage, expected_nulls",
    [
        (10, 0.3, 3),
        (100, "29%", 29),  # float rounding must not drop a row
        (100, 30, 30),
        (10, 0, 0),
        (10, 1, 10),
        (500, 0.3, 150),
    ],
)
def test_null_percentage_is_exact(write_config, row_count, null_percentage, expected_nulls):
    data = attrs(("v", "row_id"), row_count=row_count)
    data["dynamodb_table"]["attributes"][0]["null_percentage"] = null_percentage
    items = dynamodbfaker.get_item_list(write_config(data))
    assert sum(1 for item in items if item["v"] == {"NULL": True}) == expected_nulls


def test_python_import(write_config):
    data = attrs(("year", "datetime.date(2020, 1, row_id).year"))
    data["config"] = {"python_import": ["datetime"]}
    items = dynamodbfaker.get_item_list(write_config(data))
    assert all(item["year"] == {"N": "2020"} for item in items)


def test_custom_function_single_and_list(write_config):
    def level():
        return "L1"

    def double(x):
        return x * 2

    config_path = write_config(attrs(("lvl", "level()"), ("d", "double(row_id)")))
    items = dynamodbfaker.get_item_list(config_path, custom_function=[level, double])
    assert items[2] == {"lvl": {"S": "L1"}, "d": {"N": "6"}}

    config_path = write_config(attrs(("lvl", "level()")))
    assert dynamodbfaker.get_item_list(config_path, custom_function=level)[0] == {"lvl": {"S": "L1"}}


class ColorProvider(BaseProvider):
    def favorite_color(self):
        return "teal"


class ShapeProvider(BaseProvider):
    def favorite_shape(self):
        return "circle"


def test_fake_provider_single_and_list(write_config):
    config_path = write_config(attrs(("c", "fake.favorite_color()")))
    assert dynamodbfaker.get_item_list(config_path, fake_provider=ColorProvider)[0] == {"c": {"S": "teal"}}

    config_path = write_config(attrs(("c", "fake.favorite_color()"), ("s", "fake.favorite_shape()")))
    item = dynamodbfaker.get_item_list(config_path, fake_provider=[ColorProvider, ShapeProvider])[0]
    assert item == {"c": {"S": "teal"}, "s": {"S": "circle"}}


def test_locale_is_used(write_config):
    data = attrs(("name", "fake.first_name()"))
    data["config"] = {"locale": "ja_JP"}
    items = dynamodbfaker.get_item_list(write_config(data))
    # Japanese first names are written in kana or kanji, never ASCII
    assert all(not item["name"]["S"].isascii() for item in items)


def test_bad_expression_raises(write_config):
    with pytest.raises(NameError):
        dynamodbfaker.get_item_list(write_config(attrs(("x", "undefined_name + 1"))))


def test_unsupported_value_type_raises(write_config):
    with pytest.raises(Exception, match="person/x row 1: type object is not supported"):
        dynamodbfaker.get_item_list(write_config(attrs(("x", "object()"))))


def test_collection_types_from_yaml(write_config):
    config_path = write_config(
        attrs(
            ("tags", "set(['b', 'a'])"),
            ("scores", "{3, 1, 2}"),
            ("blobs", "{b'y', b'x'}"),
            ("raw", "bytes([row_id])"),
            ("history", "[row_id, 'x', None]"),
            ("address", "{'city': 'Paris', 'zip': '75001', 'geo': {'lat': 1.5}}"),
        )
    )
    item = dynamodbfaker.get_item_list(config_path)[1]
    assert item == {
        "tags": {"SS": ["a", "b"]},
        "scores": {"NS": ["1", "2", "3"]},
        "blobs": {"BS": [b"x", b"y"]},
        "raw": {"B": b"\x02"},
        "history": {"L": [{"N": "2"}, {"S": "x"}, {"NULL": True}]},
        "address": {"M": {"city": {"S": "Paris"}, "zip": {"S": "75001"}, "geo": {"M": {"lat": {"N": "1.5"}}}}},
    }


def test_declared_set_type_turns_list_into_set(write_config):
    data = attrs(("tags", "['b', 'a', 'b']"), ("nums", "[2, 1]"))
    data["dynamodb_table"]["attributes"][0]["type"] = "SS"
    data["dynamodb_table"]["attributes"][1]["type"] = "NS"
    item = dynamodbfaker.get_item_list(write_config(data))[0]
    assert item == {"tags": {"SS": ["a", "b"]}, "nums": {"NS": ["1", "2"]}}


def test_declared_type_mismatch_raises(write_config):
    data = attrs(("age", "'forty'"))
    data["dynamodb_table"]["attributes"][0]["type"] = "N"
    with pytest.raises(Exception, match="declared type N but the value is S"):
        dynamodbfaker.get_item_list(write_config(data))


def test_declared_type_allows_nulls(write_config):
    data = attrs(("tags", "['a']"), row_count=10)
    data["dynamodb_table"]["attributes"][0].update({"type": "SS", "null_percentage": 0.5})
    items = dynamodbfaker.get_item_list(write_config(data))
    assert sorted(str(item["tags"]) for item in items) == sorted(["{'NULL': True}"] * 5 + ["{'SS': ['a']}"] * 5)


def test_faker_collection_providers(write_config):
    config_path = write_config(
        attrs(
            ("words", "fake.words(3, unique=True)"),
            ("profile", "fake.simple_profile()"),
            ("blob", "fake.binary(length=16)"),
            ("misc", "fake.pydict(5, value_types=[str, int, float, bool])"),
        )
    )
    for item in dynamodbfaker.get_item_list(config_path):
        assert len(item["words"]["L"]) == 3
        assert item["profile"]["M"]["birthdate"]["S"]  # date nested in a map becomes an ISO string
        assert len(item["blob"]["B"]) == 16
        assert "M" in item["misc"]
