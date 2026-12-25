# Power bank Wh check

An offline energy notebook: turn a battery's **mAh and matching nominal voltage** into exact watt-hours. The command line reads several batteries from CSV; the single-file browser page calculates one at a time and keeps an optional comparison list in memory.

**Energy groups are mathematics, not permission to fly.** The groups `<100 Wh`, `100–160 Wh`, and `>160 Wh` are numerical buckets. Exactly 100 and exactly 160 Wh belong to the middle bucket in this software only. For every result, check the original printed battery label and the latest regulator and actual operating carrier rules specifically for power banks. A calculation cannot replace a required legible rating or establish acceptance. The tool contains no current airline policy database and makes no claims about baggage, quantity, use or acceptance.

## Run locally

Python 3.10 or newer. Standard library only; no installation, account, keys or network connection.

```powershell
python -B powerbank_wh_check.py examples/batteries.csv
python -B -m unittest discover -s . -p 'test_*.py' -v
```

Output is JSON on standard output. `energy_wh` is a **string**, preserving the exact decimal rather than converting it to a binary floating point number. Exit code `0` means all rows calculated, `1` means at least one invalid row (valid rows are retained), and `2` means a fatal input error such as a missing file or wrong header. Fatal errors are JSON on standard error. `-` as the path reads standard input. The CLI does not create or overwrite files.

Open [docs/index.html](docs/index.html) directly in a modern browser supporting BigInt. No web server or build step is needed. All styling and code are inline, with no automatic network requests. The optional guide and printable-checklist links open online references only when selected. The page has no cookies or persistent storage. Comparison rows disappear on reload; up to 50 fit in a session. Keyboard access, labelled inputs, visible focus, live results, error announcements, a skip link and a print layout are included.

## Online notebook

[Open the energy notebook in your browser](https://portable-power-care.github.io/powerbank-wh-check/) to compare batteries, or use the local HTML file when you are offline.

The [Power Bank Wh Conversion & Label Reference](docs/reference.html) collects exact example values, airline source links and a USB-C cable marking table.

For the distinction between cell energy and rated USB output capacity, see [Portable Power Care’s capacity guide](https://portablepowercare.com/guides/power-bank-rated-capacity/).

## CSV contract

Required header, in this order:

```csv
battery_id,capacity_mah,nominal_voltage_v
example-37wh,10000,3.7
example-74wh,20000,3.7
```

- `battery_id`: unique, nonempty, 1–80 characters, no control characters. Quote a name containing a CSV comma.
- `capacity_mah`: a **positive whole number** of 1–12 digits. No decimal or thousands separators. `20,000`, `20.000`, `20 000` and `20000.5` are rejected, even if quoted. Write `20000` for twenty thousand mAh.
- `nominal_voltage_v`: a positive plain decimal with up to 12 whole digits and 8 fractional digits. A dot or comma is a decimal point; a comma value must be quoted in CSV, for example `example,10000,"3,7"`. No thousands separators, exponent notation, units, signs, NaN or Infinity.
- Leading/trailing whitespace is trimmed. UTF-8 with or without BOM and LF/CRLF are supported. Missing values, duplicate IDs, wrong column counts, malformed quoting and incorrect headers are reported. Blank physical lines are explicitly ignored; a header without battery rows is an error.

## What it calculates

`Wh = capacity_mAh × nominal_voltage_V / 1000`

Pair the capacity and voltage from the same cells or whole pack. Do not combine a cell capacity with an unrelated pack voltage or substitute USB output voltage. Prefer an original printed Wh rating where available. Do not guess an unreadable or missing specification.

The provided hypothetical examples are `10000 × 3.7 / 1000 = 37 Wh` and `20000 × 3.7 / 1000 = 74 Wh`. They do not certify a particular product. Conversion losses, rated USB output capacity, device consumption and actual full charges are outside this tool's calculation.

Python uses `Decimal` with a local precision of 64, enough for the bounded input grammar without rounding. The browser uses scaled integers and `BigInt`; energy classification compares integers before formatting. No rounding near a boundary changes the category. The input bounds are software limits, not assertions about real batteries.

## Formula reference and checklist integration

Anker's official [mAh-to-Wh explanation](https://www.anker.com/uk/blogs/power-banks/mah-to-wh) describes the formula, the need for the matching nominal voltage, and the 37/74 Wh arithmetic examples. This tool uses those mathematical relationships; it does not treat a manufacturer's travel summary as current operating-carrier policy.

Keep the Python script and your CSV together for batch calculations, or copy the self-contained `docs/index.html` to a device for offline use. The printable checklist linked from the notebook is optional. Calculations and comparisons work offline.

Licensed under [MIT](LICENSE).
