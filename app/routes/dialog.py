"""Native Windows file/folder picker — uses Python tkinter subprocess (fast)."""
from __future__ import annotations

import subprocess
import sys
from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["dialog"])


def _run_dialog(script: str) -> str:
    r = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True, text=True, timeout=300,
    )
    return r.stdout.strip()


@router.get("/dialog/browse-folder")
def browse_folder(title: str = "Select folder"):
    try:
        path = _run_dialog(f"""
import tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
root.wm_attributes('-topmost', True)
p = filedialog.askdirectory(title={title!r})
root.destroy()
print(p, end='')
""")
        return {"path": path}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/dialog/browse-file")
def browse_file(
    title: str = "Select file",
    filter: str = "All files|*.*",
):
    try:
        filetypes = []
        for part in filter.split("|"):
            parts = filter.split("|")
            filetypes = [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]
            break
        path = _run_dialog(f"""
import tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
root.wm_attributes('-topmost', True)
p = filedialog.askopenfilename(title={title!r}, filetypes={filetypes!r})
root.destroy()
print(p, end='')
""")
        return {"path": path}
    except Exception as e:
        raise HTTPException(500, str(e))
