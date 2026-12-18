"""Manual example: generate fake data from tests/test_table.yaml into tests/exports.

Run from anywhere:  python examples/generate_json.py
"""
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from faker import Faker
from faker_education import SchoolProvider

from dynamodbfaker import dynamodbfaker

fake = Faker()


def get_level():
    return f"level {fake.random_int(1, 5)}"


if __name__ == "__main__":
    export_dir = os.path.join(REPO_ROOT, "tests", "exports")
    os.makedirs(export_dir, exist_ok=True)

    dynamodbfaker.to_json(
        os.path.join(REPO_ROOT, "tests", "test_table.yaml"),
        export_dir,
        fake_provider=SchoolProvider,
        custom_function=get_level,
    )
    # dynamodbfaker.to_dynamodb(os.path.join(REPO_ROOT, "tests", "test_table.yaml"))
