import datetime
from decimal import Decimal

import pytest

from dynamodbfaker.attribute_value import (
    SUPPORTED_TYPES,
    AttributeTypeError,
    to_attribute_value,
    to_typed_attribute_value,
)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("x", {"S": "x"}),
        (True, {"BOOL": True}),
        (7, {"N": "7"}),
        (2.5, {"N": "2.5"}),
        (Decimal("10.01"), {"N": "10.01"}),
        (None, {"NULL": True}),
        (b"ab", {"B": b"ab"}),
        (bytearray(b"ab"), {"B": b"ab"}),
        (datetime.date(2024, 2, 29), {"S": "2024-02-29"}),
        (datetime.datetime(2024, 2, 29, 13, 5), {"S": "2024-02-29T13:05:00"}),
        (datetime.time(8, 30), {"S": "08:30:00"}),
    ],
)
def test_scalars(value, expected):
    assert to_attribute_value(value) == expected


def test_list_and_tuple():
    expected = {"L": [{"N": "1"}, {"S": "a"}, {"NULL": True}, {"L": []}]}
    assert to_attribute_value([1, "a", None, []]) == expected
    assert to_attribute_value((1, "a", None, ())) == expected


def test_map_nested():
    value = {"name": "Ann", "tags": {"x"}, "address": {"zip": "1", "when": datetime.date(2020, 1, 1)}, "empty": {}}
    assert to_attribute_value(value) == {
        "M": {
            "name": {"S": "Ann"},
            "tags": {"SS": ["x"]},
            "address": {"M": {"zip": {"S": "1"}, "when": {"S": "2020-01-01"}}},
            "empty": {"M": {}},
        }
    }


@pytest.mark.parametrize(
    "value, expected",
    [
        ({"b", "a", "c"}, {"SS": ["a", "b", "c"]}),
        (frozenset({"a"}), {"SS": ["a"]}),
        ({10, 2, 1.5}, {"NS": ["1.5", "2", "10"]}),
        ({Decimal("1.1"), 3}, {"NS": ["1.1", "3"]}),
        ({b"b", b"a"}, {"BS": [b"a", b"b"]}),
    ],
)
def test_sets(value, expected):
    assert to_attribute_value(value) == expected


@pytest.mark.parametrize(
    "value, message",
    [
        (set(), "empty sets"),
        ({1, "a"}, "all strings, all numbers or all bytes"),
        ({True, False}, "all strings, all numbers or all bytes"),  # bools are not numbers here
        ({1: "a"}, "map keys must be strings"),
        (float("nan"), "NaN or infinity"),
        (float("inf"), "NaN or infinity"),
        (Decimal("NaN"), "NaN or infinity"),
        ({float("inf")}, "NaN or infinity"),
        (object(), "type object is not supported"),
        (1j, "type complex is not supported"),
    ],
)
def test_invalid_values(value, message):
    with pytest.raises(AttributeTypeError, match=message):
        to_attribute_value(value)


def test_error_path_points_at_nested_value():
    with pytest.raises(AttributeTypeError, match=r"item\.address\.lines\[1\]: type object"):
        to_attribute_value({"address": {"lines": ["a", object()]}}, "item")


@pytest.mark.parametrize(
    "value, attr_type, expected",
    [
        (["b", "a", "b"], "SS", {"SS": ["a", "b"]}),
        (("x",), "SS", {"SS": ["x"]}),
        ([3, 1], "NS", {"NS": ["1", "3"]}),
        ([b"z"], "BS", {"BS": [b"z"]}),
        ({"a"}, "SS", {"SS": ["a"]}),
        ("x", "S", {"S": "x"}),
        (5, "N", {"N": "5"}),
        ([1], "L", {"L": [{"N": "1"}]}),
        ({"a": 1}, "M", {"M": {"a": {"N": "1"}}}),
        (b"x", "B", {"B": b"x"}),
        (None, "SS", {"NULL": True}),
        (None, "N", {"NULL": True}),
        (None, "NULL", {"NULL": True}),
        ("x", None, {"S": "x"}),
    ],
)
def test_declared_types(value, attr_type, expected):
    assert to_typed_attribute_value(value, attr_type) == expected


@pytest.mark.parametrize(
    "value, attr_type, message",
    [
        ("5", "N", "declared type N but the value is S"),
        ([1, 2], "M", "declared type M but the value is L"),
        ({"a"}, "L", "declared type L but the value is SS"),
        ([1, 2], "SS", "SS elements must be strings"),
        (["a"], "NS", "NS elements must be numbers"),
        (["a"], "BS", "BS elements must be bytes"),
        ([], "SS", "empty sets"),
        ([[1]], "SS", "set elements must be strings, numbers or bytes"),
        ("abc", "SS", "needs a set or list"),
        ("x", "STRING", "unknown type STRING"),
    ],
)
def test_declared_type_errors(value, attr_type, message):
    with pytest.raises(AttributeTypeError, match=message):
        to_typed_attribute_value(value, attr_type)


def test_supported_types_list():
    assert set(SUPPORTED_TYPES) == {"S", "N", "B", "BOOL", "NULL", "SS", "NS", "BS", "L", "M"}
