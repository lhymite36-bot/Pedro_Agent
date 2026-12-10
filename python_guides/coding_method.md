<!-- keywords: code, coding, program, script, build, write, fix, bug, app, project, plan, method, workflow, how to code, develop, implement, refactor, test -->
# How to code well (the working method)

Follow this loop for every coding task. It is how a careful engineer works, and it is what makes code actually run on the first or second try.

## The loop
1. **Understand the task.** Restate the goal in one sentence: input -> output. List the files, formats, and constraints (Windows, free tools only, where to save). If something is truly ambiguous and a wrong guess would waste the work, ask ONE short question; otherwise pick the sensible default and say so.
2. **Read before you write.** If code already exists, open the files first (list_files / read the file). Match its style, names, and structure. Never rewrite a whole project when a 5-line change fixes it.
3. **Plan briefly.** 3-6 bullet steps: files to create or change, the main functions, how you will test. Keep it short; do not over-design.
4. **Write complete, runnable files.** No placeholders, no "...", no "TODO: implement", no "rest of the code here". Every import present, every function filled in, a main guard (if __name__ == "__main__":). If the file is long, split it into modules instead of cutting corners.
5. **Run it.** Actually execute the code (python_run_check, run_python, self_heal_execution, or build_local_program with run=true). Never say "this should work" without running it.
6. **Read the traceback from the bottom up.** The last line is the error type and message; the lines above point to the file and line number. Look up the error in debugging_playbook, fix the root cause (not the symptom), and run again.
7. **Loop until it works.** Fix -> rerun. Change one thing at a time. After 3 failed attempts at the same error, stop guessing: print the real values (print(repr(x)), type(x), len(x)), or reduce the problem to a 5-line example.
8. **Test edge cases.** Empty input, one item, a missing file, wrong type, a very large value, unicode and spaces in paths, a missing column. Make the code fail with a clear message, not a crash.
9. **Check UIs visually.** For a window or web page: take a screenshot (take_screenshot / App Builder's screenshot step), look at it, and fix overlaps, cut-off text, unreadable colors, and missing buttons. A UI that "ran without errors" can still be broken.
10. **Report briefly.** Say what you built, the full path of every file saved, how to run it (one command), and anything that is still limited. No long essay.

## Rules that keep code good
- Keep changes small and focused. One task per change; do not reformat unrelated code.
- Use well-known libraries instead of reinventing: pathlib, csv, json, sqlite3, argparse, requests, pandas, matplotlib, openpyxl, Pillow, tkinter, pytest. Do not hand-write a CSV parser or a date parser.
- Free tools only. No paid APIs, no billing. Prefer the standard library when it is enough.
- Handle errors clearly: catch the specific exception you expect (FileNotFoundError, KeyError, ValueError), say what went wrong and what to do, and exit with a non-zero code for scripts. Never use a bare "except:" and never silently pass.
- Never hard-code secrets. Read keys from environment variables or a .env file that is not committed.
- Use full paths or Path(__file__).parent / "name" for files next to the script. On Windows use raw strings or forward slashes for paths.
- Print or log enough to see what happened (rows loaded, files written), but not so much that it floods.
- Name things clearly (get_total_sales, not f1). Small functions that do one thing. Add a one-line docstring to each function and a short comment only where the "why" is not obvious.
- Do not overwrite or delete the user's files without a backup or approval. Write new output to a new file.
- Verify numbers: compare a result against a hand-checked small sample before trusting a big analysis.

## What "done" means
The code ran without errors on real input, the output was checked (printed, opened, or screenshotted), edge cases were tried, the files are saved where you said, and the user knows how to run it.

## Anti-patterns to avoid
- Writing a huge program in one shot and only then running it. Build the smallest working core first, run it, then add features.
- Claiming success without evidence (no run, no output).
- Fixing a traceback by wrapping everything in try/except.
- Swapping libraries every time something fails. Read the error first.
- Copying code you do not understand. Explain each non-obvious line to yourself.
- Leaving debug prints, dead code, and commented-out blocks.
