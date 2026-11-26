import json
import sys
import unittest
from pathlib import Path
import jsonschema

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from splitstats.model import validate


class Contracts(unittest.TestCase):
    def test_schema_and_example_agree_with_runtime(self):
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / "contracts/observation-v1.schema.json").read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        for path in (root / "contracts/examples").glob("*.json"):
            value = json.loads(path.read_text())
            jsonschema.Draft202012Validator(
                schema, format_checker=jsonschema.FormatChecker()
            ).validate(value)
            validate(value)
