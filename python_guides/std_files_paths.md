<!-- keywords: file, path, pathlib, Path, os, shutil, open, read, write, json, csv, folder, directory, glob, rename, copy, move, delete, listdir, walk, tempfile, encoding, utf-8, excel csv, read file, write file, DictReader, DictWriter, text file, zip, zipfile, pickle, os.path, rglob -->
# Files, paths, JSON, CSV (pathlib, os, shutil, json, csv)

## pathlib (use this for all paths)
```python
from pathlib import Path

p = Path("C:/Users/Pedro/Documents") / "reports" / "sales.csv"   # / joins parts, works on Windows
p.name; p.stem; p.suffix; p.parent          # 'sales.csv' 'sales' '.csv' folder
p.exists(); p.is_file(); p.is_dir()
Path.home(); Path.cwd(); Path(__file__).resolve().parent
p.parent.mkdir(parents=True, exist_ok=True)  # create folders
text = p.read_text(encoding="utf-8"); p.write_text("hi", encoding="utf-8")
for f in Path("data").glob("*.csv"): ...     # rglob("*.csv") searches sub-folders too
p.with_suffix(".txt"); p.rename(new); p.unlink(missing_ok=True)
```
- Windows paths: use forward slashes or raw strings r"C:\Users\Pedro"; a normal "C:\new" breaks because \n is a newline.
- Desktop: Path.home() / "Desktop" (OneDrive may redirect it to Path.home() / "OneDrive" / "Desktop").

## open() text and binary
```python
with open("notes.txt", "w", encoding="utf-8") as f:   # modes: r read, w overwrite, a append, rb/wb binary
    f.write("line 1\n")
with open("notes.txt", encoding="utf-8") as f:
    for line in f:                                     # reads lazily, one line at a time
        print(line.rstrip())
```
Always give encoding="utf-8" (Windows defaults to cp1252). Use newline="" when writing CSV.

## JSON
```python
import json
data = {"name": "Pedro", "scores": [1, 2, 3]}
Path("data.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
loaded = json.loads(Path("data.json").read_text(encoding="utf-8"))
# json.dump(obj, fileobj) / json.load(fileobj) work with open file objects
```
JSON keys become strings; tuples become lists; datetime and Decimal are not serializable (use default=str).

## CSV
```python
import csv

with open("people.csv", newline="", encoding="utf-8-sig") as f:    # utf-8-sig removes Excel's BOM
    for row in csv.DictReader(f):                                   # each row is a dict by header name
        print(row["name"], int(row["age"]))

with open("out.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["name", "age"])
    w.writeheader()
    w.writerow({"name": "Pedro", "age": 20})
    w.writerows([{"name": "A", "age": 1}, {"name": "B", "age": 2}])
```
All CSV values are strings - convert them. For anything bigger or analytical use pandas (read_csv).

## os, shutil, tempfile, zip
```python
import os, shutil, tempfile, zipfile
os.environ.get("USERNAME"); os.getenv("API_KEY", "")
os.listdir("."); os.walk("data")             # for root, dirs, files in os.walk(top)
shutil.copy2(src, dst); shutil.move(src, dst); shutil.rmtree(folder)   # rmtree deletes EVERYTHING - be careful
shutil.make_archive("backup", "zip", "folder")
with tempfile.TemporaryDirectory() as tmp: ...
with zipfile.ZipFile("a.zip") as z: z.extractall("out")
```

## Example: organize a Downloads folder by file type
```python
from pathlib import Path
import shutil

KINDS = {".jpg": "Images", ".png": "Images", ".pdf": "Documents", ".docx": "Documents",
         ".xlsx": "Spreadsheets", ".csv": "Spreadsheets", ".mp4": "Videos", ".zip": "Archives"}

def organize(folder: Path) -> int:
    moved = 0
    for f in folder.iterdir():
        if not f.is_file():
            continue
        dest_dir = folder / KINDS.get(f.suffix.lower(), "Other")
        dest_dir.mkdir(exist_ok=True)
        target = dest_dir / f.name
        n = 1
        while target.exists():                       # never overwrite
            target = dest_dir / f"{f.stem}_{n}{f.suffix}"
            n += 1
        shutil.move(str(f), str(target))
        moved += 1
    return moved

if __name__ == "__main__":
    print(organize(Path.home() / "Downloads"), "files moved")
```
Safety: test on a copy first and print what you would do before moving or deleting.
