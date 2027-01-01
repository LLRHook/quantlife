"""Comparison checks that run without pandas, application config or account setup."""

import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from app.review import HEADERS, compare, load, read_csv, read_json
from app.review.__main__ import main, render


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
HEADER = ",".join(HEADERS) + "\n"


def table(*prices, name="INK", stamp="2023-01-01", pnl="0.0"):
    return read_csv(HEADER + "".join(
        f"{name},{stamp},2023-01-04,10,{value},1,{pnl},3\n" for value in prices
    ))


class ReviewTest(unittest.TestCase):
    def test_example(self):
        report = compare(load(EXAMPLES / "history.json"), load(EXAMPLES / "trade_log.csv"))
        self.assertEqual(len(report["fields"]), 6)
        self.assertEqual(report["counts"], [7, 7])
        self.assertEqual(Counter(row[0] for row in report["rows"]), {
            "same": 3, "changed": 3, "left": 1, "right": 1, "unpaired": 2
        })
        row = next(row for row in report["rows"] if row[1] == "MOSS")
        self.assertEqual(row[:4], ["changed", "MOSS", "4 + 9", "4"])
        self.assertEqual((row[4][5], row[5][5]), ("5", "8"))
        self.assertIn("quantities differ", row[6])

    def test_native_comparison_includes_calculated_fields(self):
        report = compare(table(10), table(10, pnl="0.001"))
        self.assertEqual(len(report["fields"]), 8)
        self.assertEqual(report["rows"][0][0], "changed")
        self.assertEqual(report["rows"][0][5][-2], "0.001")

    def test_duplicates_pair_by_value_before_order(self):
        result = compare(table(2, 10, 2, 3), table(2, 2, 3, 9))
        self.assertEqual([r[:4] for r in result["rows"]], [
            ["same", "INK", "2", "2"],
            ["same", "INK", "4", "3"],
            ["same", "INK", "5", "4"],
            ["changed", "INK", "3", "5"],
        ])

    def test_duplicate_keys_do_not_guess_or_drop_rows(self):
        result = compare(table(2, 3, 4), table(5, 6))
        self.assertEqual(len(result["rows"]), 5)
        self.assertEqual({row[0] for row in result["rows"]}, {"ambiguous"})
        self.assertEqual(sum(bool(row[2]) for row in result["rows"]), 3)

    def test_repeated_exact_matches_preserve_cardinality(self):
        result = compare(table(*[9] * 1200), table(*[9] * 1201))
        self.assertEqual(Counter(r[0] for r in result["rows"]), {"same": 1200, "right": 1})

    def test_decimal_comparisons_do_not_round_to_binary(self):
        a = table("1.000000000000000001")
        b = table("1.000000000000000002")
        self.assertEqual(compare(a, b)["rows"][0][0], "changed")
        self.assertEqual(compare(table("1.0"), table("100e-2"))["rows"][0][0], "same")

    def test_clock_and_symbol_keys(self):
        a = table(1, stamp="2023-01-01T12:30:00+01:00")
        b = table(1, stamp="2023-01-01T11:30:00Z")
        self.assertEqual(compare(a, b)["rows"][0][0], "same")
        self.assertIn("Mixed timestamp", compare(a, b)["rows"][0][6])
        self.assertEqual(len(compare(a, table(1, stamp="2023-01-01T11:30:00"))["rows"]), 2)
        self.assertEqual(len(compare(table(1), table(1, name="ink"))["rows"]), 2)

    def test_exits_before_entry_are_flagged(self):
        result = compare(table(1, stamp="2023-02-01"), table())
        self.assertIn("precedes", result["rows"][0][6])

    def test_empty_inputs_are_supported(self):
        self.assertEqual(compare(table(), table())["rows"], [])

    def test_bad_csv(self):
        for text in ("", HEADER.replace("Shares", "P&L"), HEADER + "1,2,3\n"):
            with self.assertRaises(ValueError):
                read_csv(text)
        for value in ("-1", "0", "NaN", "inf", "1e999999999", "1e-89"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "record 2"):
                table(value)

    def test_archive_schema_and_row_accounting(self):
        for change in ("missing", "count", "id", "repeat", "badSide", "negative", "date", "values"):
            data = json.loads((EXAMPLES / "history.json").read_text(encoding="utf-8"))
            first = data["pairs"][0]
            if change == "missing":
                data.pop("format")
            elif change == "count":
                data["records"] = 346
            elif change == "id":
                first["buyRow"] = True
            elif change == "repeat":
                data["unmatched"][1]["row"] = first["buyRow"]
            elif change == "badSide":
                data["unmatched"][1]["side"] = "edit"
            elif change == "negative":
                first["exitQuantity"] = "-1"
            elif change == "date":
                first["exited"] = "2024-02-01T12:00:00.1234567"
            else:
                first["entryPrice"] = 8
            with self.subTest(change=change), self.assertRaises(ValueError):
                read_json(json.dumps(data))

    def test_repeated_keys(self):
        with self.assertRaisesRegex(ValueError, "Repeated field"):
            read_json('{"format":"x","format":"y"}')

    def test_values_cannot_create_html_elements(self):
        text = '</script><img src=x>'
        result = compare(table(10, name=text), table())
        page = render(result)
        self.assertNotIn(text, page)
        payload = page.split('id="data" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(payload)["rows"][0][1], text)
        self.assertNotIn(str(EXAMPLES), page)

    def test_cli_input_limit_and_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "new.html"
            args = [str(EXAMPLES / "history.json"), str(EXAMPLES / "trade_log.csv"), str(file)]
            with patch("app.review.MAX_BYTES", 1), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args)
            self.assertFalse(file.exists())
            with redirect_stdout(io.StringIO()):
                main(args)
            self.assertIn("Trade log review", file.read_text(encoding="utf-8"))
            file.write_text("keep", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args)
            self.assertEqual(file.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
