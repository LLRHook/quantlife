"""Render a portable comparison. All data stays in the requested output file."""

import argparse
import csv
import json
from pathlib import Path

from . import compare, load


def render(result):
    root = Path(__file__).parent
    page = (root / "template.html").read_text(encoding="utf-8")
    css = (root / "style.css").read_text(encoding="utf-8")
    script = (root / "view.js").read_text(encoding="utf-8")
    payload = json.dumps(result, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return page.replace("/* css */", css).replace("/* view */", script).replace("__DATA__", payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path, help="first trade_log.csv or history review JSON")
    parser.add_argument("second", type=Path, help="second trade_log.csv or history review JSON")
    parser.add_argument("output", type=Path, help="new HTML file")
    args = parser.parse_args(argv)
    if args.output.suffix.lower() != ".html":
        parser.error("Choose a new .html file")
    try:
        result = compare(load(args.first), load(args.second))
        document = render(result)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(document)
    except (ValueError, OSError, csv.Error, RecursionError) as exc:
        parser.error(str(exc))
    print(f"Wrote {len(result['rows'])} comparison rows to {args.output.name}")


if __name__ == "__main__":
    main()
