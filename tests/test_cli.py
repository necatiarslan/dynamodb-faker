import json
import os
import sys

import pytest

from conftest import base_config
from dynamodbfaker import cli

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["dynamodbfaker", *args])
    cli.main()


def test_default_exports_json_to_current_folder(write_config, tmp_path, monkeypatch):
    config_path = write_config(base_config(row_count=3))
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)
    run_cli(monkeypatch, "--config", config_path)

    [file_name] = os.listdir(work_dir)
    assert json.loads((work_dir / file_name).read_text())["Count"] == 3


def test_target_file(write_config, tmp_path, monkeypatch):
    target = tmp_path / "out.json"
    run_cli(monkeypatch, "--config", write_config(base_config()), "--target", str(target))
    assert json.loads(target.read_text())["Count"] == 5


def test_to_dynamodb_without_target_passes_none(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.dynamodbfaker, "to_dynamodb", lambda *a: calls.append(a))
    run_cli(monkeypatch, "--config", "c.yaml", "--to", "dynamodb")
    assert calls == [("c.yaml", None)]


def test_to_dynamodb_with_target(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.dynamodbfaker, "to_dynamodb", lambda *a: calls.append(a))
    run_cli(monkeypatch, "--config", "c.yaml", "--to", "dynamodb", "--target", "out")
    assert calls == [("c.yaml", "out")]


@pytest.mark.parametrize("args", [[], ["--config", "c.yaml", "--to", "s3"]])
def test_bad_arguments_exit(monkeypatch, args, capsys):
    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, *args)
    assert exc.value.code == 2


@pytest.mark.parametrize("sample", ["tests/test_table.yaml", "tests/test_cli.yaml"])
def test_sample_configs_generate(sample, tmp_path, monkeypatch):
    target = tmp_path / "out.json"
    run_cli(monkeypatch, "--config", os.path.join(REPO_ROOT, sample), "--target", str(target))
    assert json.loads(target.read_text())["Count"] > 0
