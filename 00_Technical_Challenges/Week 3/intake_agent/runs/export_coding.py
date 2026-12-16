"""Export the Coding tab of error_analysis/Axial_Coding.xlsx to error_analysis/axial_coding.csv.

    uv run python -m intake_agent.runs.export_coding

The workbook stays the place where coding is edited; the CSV is a plain-text copy so changes show up in git diffs and
scripts can read the coding without Excel. Re-run after every edit to the workbook. Columns: xlsx_row (the row number
in the Coding tab, for finding a row again), test_case, failure_mode, notes. Notes keep their line breaks.
"""
import csv
import sys
from collections import Counter

import openpyxl

from . import ROOT

XLSX = ROOT / "error_analysis/Axial_Coding.xlsx"
CSV = ROOT / "error_analysis/axial_coding.csv"
HEADER = ["Test Case", "Failure Mode", "Notes"]


def main() -> int:
    ws = openpyxl.load_workbook(XLSX, read_only=True)["Coding"]
    rows = ws.iter_rows(values_only=True)
    header = [c for c in next(rows)][:3]
    if header != HEADER:
        print(f"unexpected Coding header {header}, expected {HEADER}", file=sys.stderr)
        return 1
    out = []
    for i, r in enumerate(rows, start=2):
        case, mode, notes = (r + (None, None, None))[:3]
        if not any((case, mode, notes)):
            continue
        out.append([i, (case or "").strip(), (mode or "").strip(), (notes or "").strip()])
    with CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["xlsx_row", "test_case", "failure_mode", "notes"])
        w.writerows(out)
    modes = Counter(r[2] for r in out)
    print(f"wrote {CSV.relative_to(ROOT)}: {len(out)} rows, {len(modes)} modes")
    for m, n in modes.most_common():
        print(f"  {n:3}  {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
