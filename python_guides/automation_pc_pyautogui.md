<!-- keywords: pyautogui, pc automation, mouse, keyboard, click, type, screenshot, hotkey, screen, window, pygetwindow, pywinauto, pynput, clipboard, pyperclip, gui automation, rpa, image recognition, locateOnScreen, failsafe, sleep, wait, desktop, windows app, open program, os.startfile, playwright -->
# PC automation basics (pyautogui and friends)

Install: python -m pip install pyautogui pillow pyperclip pygetwindow
```python
import time, pyautogui, pyperclip

pyautogui.FAILSAFE = True            # slam the mouse into the top-left corner to ABORT a runaway script
pyautogui.PAUSE = 0.3                # small pause after every call so apps can keep up

w, h = pyautogui.size(); x, y = pyautogui.position()
pyautogui.moveTo(500, 300, duration=0.4)       # human-like move
pyautogui.click(500, 300); pyautogui.doubleClick(); pyautogui.rightClick(); pyautogui.scroll(-300)
pyautogui.write("hello", interval=0.03)         # types ASCII only
pyautogui.press("enter"); pyautogui.hotkey("ctrl", "s"); pyautogui.hotkey("alt", "tab")
pyautogui.screenshot("shot.png")                # full screen; region=(left, top, width, height)

pyperclip.copy("नमस्ते / emoji text"); pyautogui.hotkey("ctrl", "v")    # paste for unicode text (write() cannot)
```

## Reliable automation rules
1. Prefer APIs, files, and libraries over clicking. Only automate the GUI when there is no other way.
2. Prefer keyboard shortcuts and window focus over fixed pixel coordinates (screens and scaling differ - Windows display scaling 125%/150% shifts coordinates).
3. Wait for things instead of blind sleeps: poll for the window or image:
```python
def wait_for(image, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        try:
            box = pyautogui.locateOnScreen(image, confidence=0.9)   # needs opencv-python for confidence
            if box: return pyautogui.center(box)
        except pyautogui.ImageNotFoundException:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"{image} not found on screen")
```
4. Verify after every important step (take a screenshot, check the window title, read the field) and stop with a clear message if it is not as expected.
5. Never type passwords or card numbers; never click Send/Buy/Delete/Pay without the user's approval. Pause before irreversible steps.
6. Keep the script stoppable (FAILSAFE, a hotkey, or a max-steps counter).

## Windows and apps
```python
import os, subprocess, pygetwindow as gw
os.startfile(r"C:\Users\Pedro\Documents\report.xlsx")        # open with the default app
subprocess.Popen(["notepad.exe"])
win = gw.getWindowsWithTitle("Notepad")[0]; win.activate(); win.maximize()
```
- Controls by name (more robust than coordinates): python -m pip install pywinauto -> Application(backend="uia").connect(title_re=".*Notepad").
- Global hotkeys/listeners: pynput (keyboard.Listener).
- Browser automation (free): python -m pip install playwright ; python -m playwright install chromium. Example: page.goto(url); page.fill("#q", "text"); page.click("text=Search"); page.screenshot(path="a.png"). Use it instead of pyautogui for websites.
- Screenshots in a loop: mss is faster than pyautogui.screenshot.
- Admin windows ignore input from non-admin scripts; secure desktop (UAC) cannot be automated.
