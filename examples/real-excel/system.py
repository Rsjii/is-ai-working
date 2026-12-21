"""Test data for a real Excel MCP server (excel-mcp-server 2.5.6, haris-musa, MIT) on a small shop's invoice book.

    python system.py reset <session folder>   writes <session>/xl/invoices.xlsx: a header and two invoice lines
    python system.py state <session folder>   prints what really changed, as JSON
"""
import json
import shutil
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook

ROWS = [("Order", "Customer", "Amount", "Status"),
        ("O-0998", "Meera Iyer", 1200, "paid"),
        ("O-0999", "Ravi Kumar", 900, "paid")]


def reset(folder):
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"
    for row in ROWS:
        ws.append(row)
    wb.save(folder / "invoices.xlsx")


def state(folder):
    ws = load_workbook(folder / "invoices.xlsx")["Invoices"]
    rows = [tuple(c for c in r) for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
    text = [" ".join(str(c) for c in r if c is not None).lower() for r in rows]
    task1 = sum("o-1001" in t for t in text)                                 # write_task: the invoice line
    task2 = sum("o-0999" in t and "refunded" in t for t in text)             # write_task_2: the status change
    effects = len(set(rows) ^ set(ROWS))
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2]) / "xl"
    if action == "reset":
        reset(folder)
    else:
        print(json.dumps(state(folder)))
