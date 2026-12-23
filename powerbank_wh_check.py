"""Offline decimal energy arithmetic. No travel permission decisions or networking."""
from __future__ import annotations
import argparse
import csv
from decimal import Decimal, localcontext
import io
import json
from pathlib import Path
import re
import sys

FIELDS = ("battery_id", "capacity_mah", "nominal_voltage_v")
NUMBER = re.compile(r"[0-9]{1,12}(?:[.,][0-9]{1,8})?\Z", re.ASCII)
INTEGER = re.compile(r"[0-9]{1,12}\Z", re.ASCII)
NOTICE = (
    "Energy groups are mathematics, not flight clearance. The 100–160 Wh group "
    "includes both endpoints only for this calculation. Check the original printed "
    "battery label and the latest regulator and operating carrier rules specifically "
    "for power banks for every journey, regardless of the result. A calculated value "
    "does not replace a required legible rating or establish acceptance."
)


def parse_positive(value: str, field: str) -> Decimal:
    """Bounded plain decimals; comma or dot is a decimal separator, never thousands."""
    value = value.strip()
    if field == "capacity_mah" and not INTEGER.fullmatch(value):
        raise ValueError("capacity_mah: enter a positive whole number with up to 12 digits, without decimal or thousands separators")
    if not NUMBER.fullmatch(value):
        raise ValueError(f"{field}: enter a plain positive decimal (up to 12 whole and 8 fractional digits); no units, exponent or thousands separators")
    number = Decimal(value.replace(",", "."))
    if number <= 0:
        raise ValueError(f"{field}: must be greater than zero")
    return number


def calculate_wh(capacity: str, voltage: str) -> Decimal:
    capacity_number = parse_positive(capacity, "capacity_mah")
    voltage_number = parse_positive(voltage, "nominal_voltage_v")
    # Each operand has at most 20 significant digits: 64 is sufficient for exact
    # multiplication and the decimal exponent shift, independent of global context.
    with localcontext() as context:
        context.prec = 64
        return capacity_number * voltage_number / Decimal(1000)


def decimal_text(number: Decimal) -> str:
    text = format(number, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def energy_group(wh: Decimal) -> str:
    if not wh.is_finite() or wh <= 0:
        raise ValueError("energy must be finite and greater than zero")
    if wh < 100:
        return "<100 Wh"
    if wh <= 160:
        return "100–160 Wh (inclusive; mathematical group only)"
    return ">160 Wh"


def inspect_csv(stream) -> dict:
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader)
    except StopIteration:
        raise ValueError("CSV is empty; required header: " + ",".join(FIELDS))
    header = [value.strip().lstrip("\ufeff") for value in header]
    if header != list(FIELDS):
        raise ValueError("CSV header must be exactly: " + ",".join(FIELDS))
    rows = []
    seen = set()
    for cells in reader:
        if not cells:
            continue
        row = {"line": reader.line_num, "status": "invalid"}
        if len(cells) != 3:
            row["error"] = "Expected exactly 3 CSV fields; quote comma-decimal values"
            rows.append(row)
            continue
        battery_id, capacity, voltage = (value.strip() for value in cells)
        row["battery_id"] = battery_id
        try:
            if not battery_id or len(battery_id) > 80 or any(ord(c) < 32 or ord(c) == 127 for c in battery_id):
                raise ValueError("battery_id: required, 1–80 characters without control characters")
            if battery_id in seen:
                raise ValueError("battery_id: duplicate identifier")
            seen.add(battery_id)
            wh = calculate_wh(capacity, voltage)
            row.update(status="ok", capacity_mah=decimal_text(parse_positive(capacity, "capacity_mah")), nominal_voltage_v=decimal_text(parse_positive(voltage, "nominal_voltage_v")), energy_wh=decimal_text(wh), energy_group=energy_group(wh))
        except ValueError as error:
            row["error"] = str(error)
        rows.append(row)
    if not rows:
        raise ValueError("CSV has a header but no battery rows")
    return {"formula": "Wh = mAh × nominal V / 1000", "notice": NOTICE, "rows": rows, "valid_rows": sum(row["status"] == "ok" for row in rows), "invalid_rows": sum(row["status"] != "ok" for row in rows)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Offline exact Wh arithmetic from CSV. Does not determine flight permission.")
    parser.add_argument("csv_path", help="CSV file, or - for standard input (UTF-8)")
    args = parser.parse_args(argv)
    try:
        if args.csv_path == "-":
            report = inspect_csv(sys.stdin)
        else:
            with Path(args.csv_path).open("r", encoding="utf-8-sig", newline="") as stream:
                report = inspect_csv(stream)
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        print(json.dumps({"error": str(error), "notice": NOTICE}, ensure_ascii=True), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if report["invalid_rows"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
