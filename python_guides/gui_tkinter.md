<!-- keywords: tkinter, gui, window, button, label, entry, frame, grid, pack, canvas, messagebox, filedialog, treeview, ttk, widgets, event, mainloop, after, threading gui, desktop app, customtkinter, listbox, combobox, layout -->
# Desktop apps with tkinter (built in, free)

## Skeleton that works
```python
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

class App(ttk.Frame):
    def __init__(self, master: tk.Tk):
        super().__init__(master, padding=12)
        self.pack(fill="both", expand=True)
        self.name = tk.StringVar()
        ttk.Label(self, text="Your name").grid(row=0, column=0, sticky="w")
        entry = ttk.Entry(self, textvariable=self.name, width=30)
        entry.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(self, text="Greet", command=self.greet).grid(row=2, column=0, sticky="e")
        self.out = ttk.Label(self, text="")
        self.out.grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.columnconfigure(0, weight=1)             # let column 0 stretch when the window is resized
        entry.focus()
        master.bind("<Return>", lambda e: self.greet())

    def greet(self):
        name = self.name.get().strip()
        if not name:
            messagebox.showwarning("Missing name", "Please type your name first.")
            return
        self.out.config(text=f"Hello, {name}!")

if __name__ == "__main__":
    root = tk.Tk()
    root.title("Greeter")
    root.geometry("360x200")
    root.minsize(300, 180)
    App(root)
    root.mainloop()
```

## Rules
- One Tk() root, one mainloop(). Use grid() OR pack() inside the same parent, never both.
- Use ttk widgets (ttk.Button, ttk.Entry, ttk.Treeview, ttk.Combobox) for a modern look; ttk.Style().theme_use("clam") for a cleaner theme.
- Wire buttons with command=function (no parentheses). To pass an argument: command=lambda: do(5).
- Never run slow work in a callback: the window freezes. Start a thread, put results in a queue.Queue, and poll with root.after(100, check_queue). Only touch widgets from the main thread.
- Keep a reference to images (label.image = photo) or they vanish.
- Dialogs: filedialog.askopenfilename(filetypes=[("CSV", "*.csv")]), asksaveasfilename(defaultextension=".csv"), messagebox.askyesno, simpledialog.askstring.
- Table: ttk.Treeview(columns=("name","score"), show="headings"); tree.heading("name", text="Name"); tree.insert("", "end", values=(...)). Add a ttk.Scrollbar.
- Drawing/games: tk.Canvas; animate with root.after(16, step) (about 60 fps), never time.sleep.
- Layout: padding (padx/pady), sticky="nsew", row/columnconfigure(weight=1). Check the window at its minimum size.
- Looks better: customtkinter (free: python -m pip install customtkinter) for modern widgets, or switch to a local web UI.
- Test visually: run it, take a screenshot, check that nothing is cut off, text is readable, tab order and Enter/Escape work. To screenshot in code: PIL.ImageGrab.grab(bbox=(x, y, x + w, y + h)) after root.update().

## Debug
- "TclError: can't invoke 'button' command: application has been destroyed": using a widget after the window closed.
- Window does not appear: forgot mainloop() or an exception happened earlier - run from a terminal.
- Widgets overlap or disappear: mixed pack and grid, or missing weight on rows/columns.
