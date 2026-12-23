from datetime import date, datetime

import openpyxl

from scripts.import_sheet import read_sheet


def test_sheet_sunday_is_the_day_after_the_week(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2026"
    ws["L1"], ws["N1"] = "Clayton", "Ashley"
    ws["C3"], ws["F3"] = "=if(B3<>\"\", iferror(B3/12000, \"\"),\"\")", "=IF(E3<>\"\", iferror(E3/10500, \"\"), \"\")"
    ws["A3"], ws["B3"], ws["E3"] = datetime(2026, 12, 6), 116052, 99436     # the sheet's "Sun Dec 6" row
    path = tmp_path / "s.xlsx"
    wb.save(path)
    sheet = read_sheet(str(path))[2026]
    assert sheet["divisors"] == [12000, 10500]
    assert sheet["rows"][0]["week_end"] == date(2026, 12, 5)            # Fitbit week Sun Nov 29 – Sat Dec 5
    assert sheet["rows"][0]["steps"] == (116052, 99436)
