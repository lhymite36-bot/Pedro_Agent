<!-- keywords: example, worked example, tkinter, gui, desktop app, expense tracker, sqlite, treeview, window, screenshot, visual check, end to end, build an app -->
# Worked example 3: a small desktop app (Tkinter expense tracker with SQLite)

**Task:** "Make a small desktop app to track my expenses."

## Plan
- Features: add (category, amount, note), table of expenses, running total, delete selected, data saved between runs.
- Structure: Store class (SQLite, no UI - testable), parse_amount() (validation), App class (the window), main().
- Checks: pytest for Store and parse_amount; run the window and TAKE A SCREENSHOT to verify the layout.

## Complete file expense_tracker.py (ran and screenshot-checked)
```python
"""Expense tracker: add expenses, see them in a table, total updates, data saved in SQLite."""
import sqlite3
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import messagebox, ttk

DB_PATH = Path.home() / "expense_tracker.db"
CATEGORIES = ["Food", "Travel", "Study", "Fun", "Other"]


class Store:
    """All database work lives here, so it can be tested without a window."""

    def __init__(self, path=DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.execute("""CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL,
            category TEXT NOT NULL, note TEXT, amount REAL NOT NULL)""")
        self.conn.commit()

    def add(self, day: str, category: str, note: str, amount: float) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO expenses (day, category, note, amount) VALUES (?, ?, ?, ?)",
                              (day, category, note, amount))

    def delete(self, expense_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))

    def all(self) -> list[tuple]:
        return self.conn.execute("SELECT id, day, category, note, amount FROM expenses ORDER BY day DESC, id DESC").fetchall()

    def total(self) -> float:
        return self.conn.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses").fetchone()[0]


def parse_amount(text: str) -> float:
    """Turn '1,250.50' into a positive float or raise ValueError with a friendly message."""
    try:
        value = float(text.replace(",", "").strip())
    except ValueError:
        raise ValueError("Amount must be a number, like 250 or 99.50") from None
    if value <= 0:
        raise ValueError("Amount must be more than 0")
    return value


class App(ttk.Frame):
    def __init__(self, master: tk.Tk, store: Store):
        super().__init__(master, padding=12)
        self.store = store
        self.pack(fill="both", expand=True)
        self.category = tk.StringVar(value=CATEGORIES[0])
        self.amount = tk.StringVar()
        self.note = tk.StringVar()
        self.total_text = tk.StringVar()

        form = ttk.Frame(self)
        form.pack(fill="x")
        ttk.Label(form, text="Category").grid(row=0, column=0, sticky="w")
        ttk.Combobox(form, textvariable=self.category, values=CATEGORIES, state="readonly", width=12).grid(row=1, column=0, padx=(0, 8))
        ttk.Label(form, text="Amount").grid(row=0, column=1, sticky="w")
        self.amount_entry = ttk.Entry(form, textvariable=self.amount, width=12)
        self.amount_entry.grid(row=1, column=1, padx=(0, 8))
        ttk.Label(form, text="Note").grid(row=0, column=2, sticky="w")
        ttk.Entry(form, textvariable=self.note).grid(row=1, column=2, sticky="ew", padx=(0, 8))
        ttk.Button(form, text="Add", command=self.add).grid(row=1, column=3)
        form.columnconfigure(2, weight=1)

        columns = ("day", "category", "note", "amount")
        self.table = ttk.Treeview(self, columns=columns, show="headings", height=10)
        for name, width in zip(columns, (100, 90, 220, 90)):
            self.table.heading(name, text=name.title())
            self.table.column(name, width=width, anchor="e" if name == "amount" else "w")
        self.table.pack(fill="both", expand=True, pady=10)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x")
        ttk.Label(bottom, textvariable=self.total_text, font=("Segoe UI", 12, "bold")).pack(side="left")
        ttk.Button(bottom, text="Delete selected", command=self.delete).pack(side="right")

        self.master.bind("<Return>", lambda event: self.add())
        self.amount_entry.focus()
        self.refresh()

    def refresh(self) -> None:
        self.table.delete(*self.table.get_children())
        for expense_id, day, category, note, amount in self.store.all():
            self.table.insert("", "end", iid=str(expense_id), values=(day, category, note, f"{amount:,.2f}"))
        self.total_text.set(f"Total: {self.store.total():,.2f}")

    def add(self) -> None:
        try:
            amount = parse_amount(self.amount.get())
        except ValueError as exc:
            messagebox.showwarning("Check the amount", str(exc))
            return
        self.store.add(date.today().isoformat(), self.category.get(), self.note.get().strip(), amount)
        self.amount.set(""); self.note.set("")
        self.amount_entry.focus()
        self.refresh()

    def delete(self) -> None:
        selected = self.table.selection()
        if not selected:
            messagebox.showinfo("Nothing selected", "Click a row first.")
            return
        if messagebox.askyesno("Delete", f"Delete {len(selected)} expense(s)?"):
            for iid in selected:
                self.store.delete(int(iid))
            self.refresh()


def main() -> None:
    root = tk.Tk()
    root.title("Expense tracker")
    root.geometry("560x420")
    root.minsize(480, 320)
    App(root, Store())
    root.mainloop()


if __name__ == "__main__":
    main()
```

## Tests (8 passed)
```python
import pytest
from expense_tracker import Store, parse_amount


def test_store_add_total_delete(tmp_path):
    store = Store(tmp_path / "t.db")
    store.add("2026-12-10", "Food", "lunch", 120.5)
    store.add("2026-12-10", "Study", "book", 300)
    assert store.total() == 420.5
    first_id = store.all()[0][0]
    store.delete(first_id)
    assert len(store.all()) == 1


@pytest.mark.parametrize("text, expected", [("250", 250.0), ("1,250.50", 1250.5), (" 9 ", 9.0)])
def test_parse_amount_ok(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "0", "-5"])
def test_parse_amount_bad(text):
    with pytest.raises(ValueError):
        parse_amount(text)
```

## Visual check (do this for every UI)
Run the app (python expense_tracker.py), screenshot it (pyautogui.screenshot or PIL.ImageGrab after root.update()), and LOOK: Is every label readable and not cut off? Does the table stretch? Is the Add button visible at the minimum size? Do Enter and the buttons work? In this example the screenshot showed the form row, the table with 3 rows, the Total at the bottom-left and Delete selected bottom-right - fine. A header-only table, overlapping widgets or a missing button means fix and rerun.

## Typical bugs and fixes while building it
- Nothing appears -> forgot root.mainloop() or an exception was swallowed: run from a terminal.
- "TclError: ... pack ... grid": do not mix pack and grid in the same parent (here form uses grid inside its own Frame).
- Window freezes -> slow work in a callback: use a thread + queue + root.after.
- Total shows many decimals -> format with :,.2f.
- Database file location: Path.home() so it works from the .exe too; do not write next to the exe.

## Packaging
python -m PyInstaller --noconfirm --onefile --windowed --name ExpenseTracker expense_tracker.py -> dist\ExpenseTracker.exe (see packaging_pyinstaller).

## Report (brief)
"Saved expense_tracker.py in C:\Users\Pedro\Projects\expenses. Run: python expense_tracker.py. Data is stored in expense_tracker.db in your user folder. Tests pass; I checked the window with a screenshot."
