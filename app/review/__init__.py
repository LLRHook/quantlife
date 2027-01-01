"""Compare two closed-record exports without importing the trading application."""

import csv
import io
import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024
HEADERS = ("Symbol", "Entry Date", "Exit Date", "Entry Price", "Exit Price",
           "Shares", "P&L", "Hold Days")
FIELDS = ("Entry date", "Exit date", "Entry price", "Exit price",
          "Entry quantity", "Exit quantity", "P&L", "Hold days")
TIME = re.compile(
    r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)?)?"
)


@dataclass(frozen=True)
class Record:
    symbol: str
    ref: str
    values: tuple
    note: str = ""

    @property
    def key(self):
        return self.symbol, self.values[0]


@dataclass
class Archive:
    kind: str
    pairs: list
    unmatched: list


def _symbol(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 60
            or not value.isprintable() or value.strip() != value):
        raise ValueError("invalid symbol")
    return value


def _amount(value, signed=False):
    if (not isinstance(value, str) or len(value) > 64
            or not re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", value)):
        raise ValueError("expected decimal text")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal") from exc
    if not signed and number <= 0:
        raise ValueError("prices and quantities must be positive")
    if number.adjusted() > 32 or number.as_tuple().exponent < -32:
        raise ValueError("number out of range")
    if not number:
        return "0"
    text = format(number, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _time(text):
    if not isinstance(text, str) or not TIME.fullmatch(text):
        raise ValueError("expected an ISO date or timestamp")
    try:
        stamp = datetime.fromisoformat(text)
        if stamp.tzinfo is not None:
            return stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return stamp.isoformat()
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid timestamp") from exc


def _pair(symbol, ref, entry, exit_, opening, closing, bought, sold, extra=()):
    values = (
        _time(entry), _time(exit_), _amount(opening), _amount(closing),
        _amount(bought), _amount(sold), *extra,
    )
    notes = []
    if values[4] != values[5]:
        notes.append("Entry and exit quantities differ")
    if values[0].endswith("Z") != values[1].endswith("Z"):
        notes.append("Mixed timestamp conventions")
    elif values[0].rstrip("Z") > values[1].rstrip("Z"):
        notes.append("Exit precedes entry")
    return Record(_symbol(symbol), ref, values, " · ".join(notes))


def read_csv(text):
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    columns = next(rows, [])
    if sorted(columns) != sorted(HEADERS):
        raise ValueError("Expected the eight columns from trade_log.csv")
    indices = [columns.index(name) for name in HEADERS]
    output = []
    for line, row in enumerate(rows, 2):
        try:
            if len(row) != len(columns):
                raise ValueError("wrong column count")
            symbol, start, end, entry, exit_, shares, pnl, days = (row[i] for i in indices)
            if not re.fullmatch(r"-?[0-9]{1,9}", days):
                raise ValueError("invalid hold days")
            extra = (_amount(pnl, signed=True), str(int(days)))
            output.append(_pair(symbol, str(line), start, end, entry, exit_, shares, shares, extra))
        except ValueError as exc:
            raise ValueError(f"CSV record {line}: {exc}") from exc
    return Archive("QuantLife", output, [])


def _unique(items):
    row = dict(items)
    if len(row) != len(items):
        raise ValueError("Repeated field name")
    return row


def read_json(text):
    doc = json.loads(text, object_pairs_hook=_unique)
    if not isinstance(doc, dict) or doc.get("format") != "longinvest/history-v1":
        raise ValueError("Expected a Longinvest history review")
    pairs, remaining = doc.get("pairs"), doc.get("unmatched")
    if not isinstance(pairs, list) or not isinstance(remaining, list):
        raise ValueError("Missing pairs or unmatched records")
    total = doc.get("records")
    if type(total) is not int or total != len(pairs) * 2 + len(remaining):
        raise ValueError("History count does not match its contents")
    seen = set()

    def source(index):
        if type(index) is not int or not 1 <= index <= total or index in seen:
            raise ValueError("Missing, repeated or invalid source record")
        seen.add(index)
        return index

    output, unmatched = [], []
    for index, item in enumerate(pairs, 1):
        try:
            buy, sell = source(item["buyRow"]), source(item["sellRow"])
            if buy >= sell:
                raise ValueError("Invalid pair order")
            output.append(_pair(
                item["symbol"], f"{buy} + {sell}", item["entered"], item["exited"],
                item["entryPrice"], item["exitPrice"], item["entryQuantity"], item["exitQuantity"],
            ))
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"Invalid history pair {index}: {exc}") from exc
    for index, item in enumerate(remaining, 1):
        try:
            ref = str(source(item["row"]))
            side = item["side"]
            if side not in ("buy", "sell"):
                raise ValueError("Invalid side")
            values = [""] * 6
            offset = int(side == "sell")
            values[offset] = _time(item["time"])
            values[offset + 2] = _amount(item["price"])
            values[offset + 4] = _amount(item["quantity"])
            unmatched.append(Record(_symbol(item["symbol"]), ref, tuple(values), "Unpaired " + side))
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"Invalid unmatched item {index}: {exc}") from exc
    return Archive("Longinvest", output, unmatched)


def load(path):
    path = Path(path)
    reader = {".csv": read_csv, ".json": read_json}.get(path.suffix.lower())
    if not reader:
        raise ValueError("Choose a CSV trade log or JSON history review")
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise ValueError("Select an export up to 64 MiB")
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size:
        raise ValueError("Export changed size during the read")
    return reader(data.decode("utf-8-sig"))


def compare(left, right):
    """Use equality first inside repeated keys. Never guess a remaining many-to-one match."""
    fields = FIELDS if left.kind == right.kind == "QuantLife" else FIELDS[:6]
    width = len(fields)
    groups = {}
    for side, entries in enumerate((left.pairs, right.pairs)):
        for item in entries:
            groups.setdefault(item.key, ([], []))[side].append(item)
    rows = []

    def add(status, a=None, b=None):
        note = " · ".join(
            label + ": " + row.note for label, row in (("A", a), ("B", b)) if row and row.note
        )
        rows.append([
            status, (a or b).symbol, a.ref if a else "", b.ref if b else "",
            a.values[:width] if a else [], b.values[:width] if b else [], note,
        ])

    for first, second in groups.values():
        if len(first) == len(second) == 1:
            a, b = first[0], second[0]
            add("same" if a.values[:width] == b.values[:width] else "changed", a, b)
            continue
        # Use queues so even identical duplicates keep their individual source rows.
        available = defaultdict(deque)
        for b in second:
            available[b.values[:width]].append(b)
        rest = []
        for a in first:
            bucket = available.get(a.values[:width])
            if bucket:
                add("same", a, bucket.popleft())
            else:
                rest.append(a)
        other = [row for bucket in available.values() for row in bucket]
        if len(rest) == len(other) == 1:
            add("changed", rest[0], other[0])
        else:
            ambiguous = bool(rest and other)
            for row in rest:
                add("ambiguous" if ambiguous else "left", a=row)
            for row in other:
                add("ambiguous" if ambiguous else "right", b=row)
    for row in left.unmatched:
        add("unpaired", a=row)
    for row in right.unmatched:
        add("unpaired", b=row)

    return {
        "fields": fields, "sources": [left.kind, right.kind],
        "counts": [len(left.pairs), len(right.pairs)], "rows": rows,
    }
