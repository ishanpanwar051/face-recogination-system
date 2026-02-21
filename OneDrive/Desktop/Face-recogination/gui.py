import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pandas as pd

from database import Database
from camera import (
    start_attendance_threaded,
    load_encodings,
    get_available_cameras,
)

# ================= GLOBALS =================
db = Database()

_stop_event = threading.Event()
_to_gui = None
_from_gui = None
_thread = None

_root = None
_status = None
_tree = None
_register_open = False


# ================= QUEUE POLL =================
def _poll():
    global _register_open
    try:
        while True:
            msg = _to_gui.get_nowait()

            if msg == "request_registration":
                _status.set("Unknown detected")
                _register_popup()

            elif msg == "attendance_stopped":
                _status.set("Stopped")

            elif isinstance(msg, tuple) and msg[0] == "marked":
                _, name, status = msg
                _status.set(f"{name} → {status}")
                _update_viewer(name, status)

    except queue.Empty:
        pass

    if _root:
        _root.after(150, _poll)


# ================= REGISTER POPUP =================
def _register_popup():
    global _register_open
    if _register_open:
        return
    _register_open = True

    win = tk.Toplevel(_root)
    win.title("Register New Face")
    win.geometry("300x160")
    win.grab_set()

    enr = tk.StringVar()
    nm = tk.StringVar()

    ttk.Label(win, text="Enrollment").pack(pady=2)
    ttk.Entry(win, textvariable=enr).pack()

    ttk.Label(win, text="Name").pack(pady=2)
    ttk.Entry(win, textvariable=nm).pack()

    def done(ok):
        global _register_open
        _register_open = False
        win.destroy()
        try:
            if ok and enr.get().strip() and nm.get().strip():
                _from_gui.put(("register", enr.get().strip(), nm.get().strip()))
            else:
                _from_gui.put(("skip",))
        except Exception:
            pass

    ttk.Button(win, text="Register", command=lambda: done(True)).pack(pady=5)
    ttk.Button(win, text="Skip", command=lambda: done(False)).pack()


# ================= START / STOP =================
def start():
    global _to_gui, _from_gui, _thread

    encs, _, _ = load_encodings()
    if not encs:
        if not messagebox.askyesno("Warning", "No trained faces found.\nContinue anyway?"):
            return

    cams = get_available_cameras()
    cam_index = cams[0] if cams else 0

    _to_gui = queue.Queue()
    _from_gui = queue.Queue()
    _stop_event.clear()

    _thread = start_attendance_threaded(
        _stop_event,
        _to_gui,
        _from_gui,
        cam_index
    )

    _status.set("Attendance running...")
    _poll()


def stop():
    _stop_event.set()
    try:
        _from_gui.put(("skip",))
    except Exception:
        pass


# ================= EXPORT =================
def export_excel():
    path = filedialog.asksaveasfilename(
        defaultextension=".xlsx",
        filetypes=[("Excel Files", "*.xlsx")]
    )
    if not path:
        return

    rows = db.get_attendance_for_export()
    if not rows:
        messagebox.showinfo("Export", "No data found")
        return

    df = pd.DataFrame(rows)
    df = df[["date", "enrollment", "name", "status", "time"]]
    df.to_excel(path, index=False)

    messagebox.showinfo("Export", f"Excel saved:\n{path}")


# ================= VIEWER =================
def _update_viewer(name, status):
    tag = "present" if "Present" in status else "absent"
    _tree.insert("", "end", values=(name, status), tags=(tag,))
    _tree.tag_configure("present", foreground="green")
    _tree.tag_configure("absent", foreground="red")


# ================= MAIN GUI =================
def start_gui():
    global _root, _status, _tree

    _root = tk.Tk()
    _root.title("Face Recognition Attendance")
    _root.geometry("520x420")

    ttk.Label(
        _root,
        text="Face Recognition Attendance",
        font=("Segoe UI", 14, "bold")
    ).pack(pady=10)

    btn_frame = ttk.Frame(_root)
    btn_frame.pack(pady=5)

    ttk.Button(btn_frame, text="Start", command=start).grid(row=0, column=0, padx=5)
    ttk.Button(btn_frame, text="Stop", command=stop).grid(row=0, column=1, padx=5)
    ttk.Button(btn_frame, text="Export Excel", command=export_excel).grid(row=0, column=2, padx=5)

    _status = tk.StringVar(value="Idle")
    ttk.Label(_root, textvariable=_status, foreground="blue").pack(pady=10)

    _tree = ttk.Treeview(
        _root,
        columns=("Name", "Status"),
        show="headings",
        height=10
    )
    _tree.heading("Name", text="Name")
    _tree.heading("Status", text="Status")
    _tree.pack(fill="both", expand=True, padx=10, pady=10)

    _root.protocol("WM_DELETE_WINDOW", stop)
    _root.mainloop()
