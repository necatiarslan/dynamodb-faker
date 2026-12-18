"""Convert Python values into DynamoDB attribute values ({"S": "abc"}, {"L": [...]}, ...).

Type inference:
    str                      -> S
    bool                     -> BOOL
    int, float, Decimal      -> N   (sent as a string, as DynamoDB requires)
    None                     -> NULL
    bytes, bytearray         -> B
    date, datetime, time     -> S   (ISO 8601)
    list, tuple              -> L
    dict (str keys)          -> M
    set, frozenset           -> SS, NS or BS, depending on the elements

An attribute can also declare a `type` to make the intent explicit or to turn a
list into a set (e.g. `type: SS` with `data: fake.words(3, unique=True)`).
"""
import datetime
import math
from decimal import Decimal

SCALAR_TYPES = ["S", "N", "B", "BOOL", "NULL"]
SET_TYPES = ["SS", "NS", "BS"]
DOCUMENT_TYPES = ["L", "M"]
SUPPORTED_TYPES = SCALAR_TYPES + SET_TYPES + DOCUMENT_TYPES


class AttributeTypeError(Exception):
    pass


def _is_number(value):
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def _number_to_str(value, path):
    if isinstance(value, float) and not math.isfinite(value):
        raise AttributeTypeError(f"{path}: DynamoDB numbers can not be NaN or infinity")
    if isinstance(value, Decimal) and not value.is_finite():
        raise AttributeTypeError(f"{path}: DynamoDB numbers can not be NaN or infinity")
    return str(value)


def _set_value(values, path, set_type=None):
    """Build an SS/NS/BS value. set_type forces the kind; otherwise it is inferred."""
    try:
        unique = set(values)
    except TypeError:
        raise AttributeTypeError(f"{path}: set elements must be strings, numbers or bytes")

    if len(unique) == 0:
        raise AttributeTypeError(f"{path}: DynamoDB does not allow empty sets")

    if set_type is None:
        if all(isinstance(v, str) for v in unique):
            set_type = "SS"
        elif all(_is_number(v) for v in unique):
            set_type = "NS"
        elif all(isinstance(v, (bytes, bytearray)) for v in unique):
            set_type = "BS"
        else:
            raise AttributeTypeError(
                f"{path}: set elements must be all strings, all numbers or all bytes, got {_type_names(unique)}"
            )

    if set_type == "SS":
        if not all(isinstance(v, str) for v in unique):
            raise AttributeTypeError(f"{path}: SS elements must be strings, got {_type_names(unique)}")
        return {"SS": sorted(unique)}
    if set_type == "NS":
        if not all(_is_number(v) for v in unique):
            raise AttributeTypeError(f"{path}: NS elements must be numbers, got {_type_names(unique)}")
        # sort numerically for stable output, then send as strings
        return {"NS": [_number_to_str(v, path) for v in sorted(unique)]}
    if set_type == "BS":
        if not all(isinstance(v, (bytes, bytearray)) for v in unique):
            raise AttributeTypeError(f"{path}: BS elements must be bytes, got {_type_names(unique)}")
        return {"BS": sorted(bytes(v) for v in unique)}

    raise AttributeTypeError(f"{path}: {set_type} is not a set type")


def _type_names(values):
    return ", ".join(sorted({type(v).__name__ for v in values}))


def to_attribute_value(value, path="value"):
    """Infer the DynamoDB type of a Python value and return its attribute value dict."""
    if value is None:
        return {"NULL": True}
    if isinstance(value, bool):
        return {"BOOL": value}
    if isinstance(value, str):
        return {"S": value}
    if _is_number(value):
        return {"N": _number_to_str(value, path)}
    if isinstance(value, (bytes, bytearray)):
        return {"B": bytes(value)}
    if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
        return {"S": value.isoformat()}
    if isinstance(value, (set, frozenset)):
        return _set_value(value, path)
    if isinstance(value, (list, tuple)):
        return {"L": [to_attribute_value(v, f"{path}[{i}]") for i, v in enumerate(value)]}
    if isinstance(value, dict):
        result = {}
        for key, v in value.items():
            if not isinstance(key, str):
                raise AttributeTypeError(f"{path}: map keys must be strings, got {type(key).__name__}")
            result[key] = to_attribute_value(v, f"{path}.{key}")
        return {"M": result}

    raise AttributeTypeError(f"{path}: type {type(value).__name__} is not supported")


def to_typed_attribute_value(value, attr_type=None, path="value"):
    """Like to_attribute_value, but checks or coerces the value to a declared type.

    None is always allowed and becomes NULL, so null_percentage works with any type.
    For SS/NS/BS a list or tuple is turned into a set.
    """
    if attr_type is None or value is None:
        return to_attribute_value(value, path)

    if attr_type not in SUPPORTED_TYPES:
        raise AttributeTypeError(f"{path}: unknown type {attr_type}, supported: {', '.join(SUPPORTED_TYPES)}")

    if attr_type in SET_TYPES:
        if not isinstance(value, (set, frozenset, list, tuple)):
            raise AttributeTypeError(f"{path}: type {attr_type} needs a set or list, got {type(value).__name__}")
        return _set_value(value, path, attr_type)

    result = to_attribute_value(value, path)
    actual_type = next(iter(result))
    if actual_type != attr_type:
        raise AttributeTypeError(f"{path}: declared type {attr_type} but the value is {actual_type} ({value!r})")
    return result
