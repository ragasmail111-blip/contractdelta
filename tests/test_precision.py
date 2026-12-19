"""Keep exact JSON decimal values distinct when ordinary floats would collapse them."""
from pathlib import Path
import json
import unittest

from contractdelta.core import Case, ContractError, canonical


class PrecisionTests(unittest.TestCase):
    case = Case("precise", ("demo",), stdout="json")

    def canon(self, text):
        return canonical(text.encode("utf-8"), "json", Path("."), self.case, stdout=True)

    def test_adjacent_high_precision_values_detected(self):
        self.assertNotEqual(self.canon('{"n":1.12345678901234567891}'),
                            self.canon('{"n":1.12345678901234567892}'))

    def test_equivalent_precise_decimal_spelling(self):
        self.assertEqual(self.canon('{"n":1.1234567890123456789100}'),
                         self.canon('{"n":112345678901234567891e-20}'))

    def test_underflow_distinct_from_zero(self):
        self.assertNotEqual(self.canon('1e-999'), self.canon('0.0'))

    def test_ordinary_nested_json_backward_compatible(self):
        obj = {"b":[1.0, 0.01, 1e20, [], {}], "a":{"value":True, "none":None}}
        self.assertEqual(self.canon(json.dumps(obj)),
                         json.dumps(obj, ensure_ascii=True, sort_keys=True, indent=2) + "\n")

    def test_nonfinite_overflow_still_rejected(self):
        with self.assertRaises(ContractError):
            self.canon('1e999')


if __name__ == "__main__":
    unittest.main()
