<!-- keywords: excel, openpyxl, xlsx, workbook, worksheet, cell, formula, formatting, conditional formatting, chart, xlsxwriter, pandas to_excel, read excel, merge cells, column width, freeze panes, number format, autofit, spreadsheet, vlookup, pivot -->
# Excel from Python (openpyxl, pandas)

Install: python -m pip install openpyxl pandas   (xlsxwriter is a nice extra for writing fancy files)

## pandas for quick read/write
```python
import pandas as pd
df = pd.read_excel("in.xlsx", sheet_name=None)          # None = dict of ALL sheets
sheet = pd.read_excel("in.xlsx", sheet_name="Sales", header=1, usecols="A:E", skiprows=0)
with pd.ExcelWriter("out.xlsx") as xw:
    df_a.to_excel(xw, sheet_name="Summary", index=False)
    df_b.to_excel(xw, sheet_name="Data", index=False)
```

## openpyxl: control cells, formulas, styles
```python
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule

wb = Workbook(); ws = wb.active; ws.title = "Sales"
ws.append(["Item", "Qty", "Price", "Total"])
for i, (item, qty, price) in enumerate([("Pen", 10, 5.5), ("Book", 3, 120)], start=2):
    ws.append([item, qty, price, f"=B{i}*C{i}"])               # write formulas as text starting with =
ws["A8"] = "Grand total"; ws["D8"] = "=SUM(D2:D7)"

header_fill = PatternFill("solid", fgColor="1F4E78")
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF"); cell.fill = header_fill
    cell.alignment = Alignment(horizontal="center")
for row in ws.iter_rows(min_row=2, min_col=3, max_col=4):
    for c in row: c.number_format = "#,##0.00"
ws.freeze_panes = "A2"                                          # keep header visible
ws.auto_filter.ref = ws.dimensions
for col in ws.columns:                                          # rough autofit
    ws.column_dimensions[get_column_letter(col[0].column)].width = max(len(str(c.value or "")) for c in col) + 3

ws.conditional_formatting.add("D2:D100", CellIsRule(operator="greaterThan", formula=["1000"], fill=PatternFill("solid", bgColor="C6EFCE")))

chart = BarChart(); chart.title = "Total by item"
chart.add_data(Reference(ws, min_col=4, min_row=1, max_row=3), titles_from_data=True)
chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=3))
ws.add_chart(chart, "G2")
wb.save("report.xlsx")
```

## Reading and editing an existing file
```python
wb = load_workbook("report.xlsx")                     # formulas kept as text
wbv = load_workbook("report.xlsx", data_only=True)    # cached VALUES of formulas (only exist if Excel saved the file)
ws = wb["Sales"]
for row in ws.iter_rows(min_row=2, values_only=True): print(row)
ws["B2"] = 99; wb.save("report_v2.xlsx")              # save under a NEW name to keep the original
```
- openpyxl cannot calculate formulas; Excel does when the file opens. To get numbers in Python, compute them in pandas.
- PermissionError on save: the file is open in Excel - close it.
- .xls (old format): read with pandas + xlrd, or convert to .xlsx first.
- Large files: load_workbook(read_only=True) and write_only=True.
- Do not overwrite the user's original workbook; write a copy.
