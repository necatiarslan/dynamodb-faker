import pytest

from dynamodbfaker import util


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, 0.0),
        (0.3, 0.3),
        (1, 1.0),
        (30, 0.3),
        (100, 1.0),
        ("30%", 0.3),
        ("%30", 0.3),
        (" 25% ", 0.25),
        ("1%", 0.01),
        ("100%", 1.0),
        ("0.3", 0.3),
        ("30", 0.3),
    ],
)
def test_parse_null_percentage_valid(value, expected):
    assert util.parse_null_percentge(value) == pytest.approx(expected)


@pytest.mark.parametrize("value", [-1, 101, "150%", "-5%", "abc", "%", None, [], True])
def test_parse_null_percentage_invalid_returns_zero(value):
    assert util.parse_null_percentge(value) == 0.0


@pytest.mark.parametrize(
    "file_type, ext",
    [("json", ".json"), ("csv", ".csv"), ("parquet", ".parquet"), ("excel", ".xlsx"), ("other", ".txt")],
)
def test_get_file_extension(file_type, ext):
    assert util.get_file_extension(file_type) == ext


def test_get_temp_filename_prefix():
    assert util.get_temp_filename().startswith("exported_file_")
    assert util.get_temp_filename("person").startswith("person_")


def test_length_without_color_codes():
    text = util.FOREGROUND_COLOR.RED + "hello" + util.FOREGROUND_COLOR.RESET
    assert util.get_length_without_color_codes(text) == 5


def test_progress_bar_writes_newline_at_end(capsys):
    util.progress_bar(1, 2, "half")
    assert not capsys.readouterr().out.endswith("\n")
    util.progress_bar(2, 2, "done")
    assert capsys.readouterr().out.endswith("\n")
