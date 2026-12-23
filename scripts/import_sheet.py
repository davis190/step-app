"""One-time import of the "Step Challenge" spreadsheet (one tab per year).

Reads only typed values: column A date, B Clayton's steps, E Ashley's steps (header row 1 names the two people
in L1 / N1). Weeks are Fitbit weeks (Sunday–Saturday); column A holds the Sunday AFTER each week (the sheet
began as Monday–Sunday and its dates were never shifted), so the week's Saturday = column A − 1 day. Scores, winners and margins are recomputed by the app — the sheet's Clayton margin
used 12,500 instead of 12,000. Season goals are taken from the score formulas (C3 = B3/12000, F3 = E3/10500).

  .venv/bin/python -m scripts.import_sheet "Step Challenge 2025.xlsx" --dry-run     # in-memory, prints stats
  AWS_PROFILE=444138913354_AWSAdministratorAccess AWS_REGION=us-east-1 \
    .venv/bin/python -m scripts.import_sheet "Step Challenge 2025.xlsx"             # writes to the stack
Safe to re-run: each entry's op id is import/<week>/<person>, so a repeat changes nothing.
"""

from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timedelta


def read_sheet(path: str) -> dict[int, dict]:
    import openpyxl

    wb = openpyxl.load_workbook(path)
    vals = openpyxl.load_workbook(path, data_only=True)      # cached results, for cells typed as formulas
    out = {}
    for ws in wb:
        wv = vals[ws.title]
        if not re.fullmatch(r"\d{4}", ws.title.strip()):
            continue
        names = (str(ws["L1"].value).strip(), str(ws["N1"].value).strip())
        divs = []
        for col in ("C3", "F3"):
            m = re.search(r"/\s*(\d+)", str(ws[col].value))
            divs.append(int(m.group(1)) if m else None)
        rows = []
        for r in range(3, ws.max_row + 1):
            d = ws[f"A{r}"].value
            if not isinstance(d, (date, datetime)):
                continue
            a, b = ws[f"B{r}"].value, ws[f"E{r}"].value
            for col, v in (("B", a), ("E", b)):
                if isinstance(v, str) and v.startswith("="):
                    print(f"note: {ws.title}!{col}{r} is a formula {v} → using its saved value "
                          f"{wv[f'{col}{r}'].value}")
            a, b = wv[f"B{r}"].value, wv[f"E{r}"].value
            if a in (None, "") and b in (None, ""):
                continue
            d = d.date() if isinstance(d, datetime) else d
            if d.weekday() != 6:
                raise SystemExit(f"{ws.title}!A{r}: {d} is not a Sunday")
            rows.append({"week_end": d - timedelta(days=1), "sheet_date": d,
                         "steps": (None if a in (None, "") else int(a), None if b in (None, "") else int(b))})
        out[int(ws.title)] = {"names": names, "divisors": divs, "rows": rows}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--dry-run", action="store_true", help="in-memory tables; print what would be written")
    a = ap.parse_args()
    data = read_sheet(a.path)
    if not a.dry_run:
        from scripts._stack import use_stack

        use_stack()
    from stepchallenge import people
    from stepchallenge.domain import ledger, weeks

    if a.dry_run:
        names = next(iter(data.values()))["names"]
        divs = next(iter(data.values()))["divisors"]
        for i, (n, d) in enumerate(zip(names, divs, strict=True)):
            people.put(people.Person(key=n.lower(), name=n, divisor=d, order=i))
    ppl = people.all_people()
    n_written = 0
    for year, sheet in sorted(data.items()):
        keys = []
        for n in sheet["names"]:
            p = people.by_name(n, ppl)
            if not p:
                raise SystemExit(f"{year}: no participant named {n!r} — run scripts.setup_people first")
            keys.append(p.key)
        ledger.set_divisors(year, dict(zip(keys, sheet["divisors"], strict=True)))
        for row in sheet["rows"]:
            w = row["week_end"]
            if weeks.week_end(w) != w:
                raise SystemExit(f"{year}: {w} is not a Saturday")
            if weeks.season_of(w) != year:
                print(f"note: {w} is on the {year} tab but belongs to season {weeks.season_of(w)}")
            for k, steps in zip(keys, row["steps"], strict=True):
                if steps is None:
                    continue
                r = ledger.set_entry(k, w, steps, source="sheet", by="import", op=f"import/{w}/{k}")
                n_written += r.changed
        print(f"{year}: {len(sheet['rows'])} weeks, goals {dict(zip(keys, sheet['divisors'], strict=True))}")
    print(f"{n_written} entries written")
    if a.dry_run:
        from stepchallenge import stats_service

        for year in ledger.seasons():
            s = stats_service.season(year)
            st = s["standings"]
            print(year, {k: (v["wins"], v["losses"], v["ties"], v["total_steps"], v["season_score"])
                         for k, v in st.items()}, "streak", s["current_streak"])


if __name__ == "__main__":
    main()
