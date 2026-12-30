"""Floating always-on-top control window (Skydive-style).

Shows the current task, live status (polled from state.json), and a big STOP
button. Draggable. Runs as its own process:
    python -m skydive.overlay "任务描述"
"""

from __future__ import annotations

import sys
import tkinter as tk

from . import session

STATUS_COLORS = {
    "idle": "#888888",
    "guarding": "#4a90d9",
    "listening": "#e8a33d",
    "armed": "#e8a33d",
    "running": "#3dae5e",
    "paused": "#e8a33d",
    "stopped": "#d94a4a",
    "done": "#3dae5e",
    "failed": "#d94a4a",
}


class Overlay:
    def __init__(self, task: str):
        self.root = tk.Tk()
        self.root.title("Skydive")
        self.root.attributes("-topmost", True)
        self.root.geometry("340x150+40+40")
        self.root.configure(bg="#1e1e2e")
        self.root.resizable(False, False)

        # drag support — bound on root AND every child widget so pressing
        # on the labels/buttons also drags the window
        self.root.bind("<B1-Motion>", self._drag)
        self._bind_drag(self.root)
        self._dx = self._dy = 0

        tk.Label(self.root, text="⡈ Skydive", bg="#1e1e2e", fg="#a6adc8",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(8, 0))

        self.task_lbl = tk.Label(self.root, text=task, bg="#1e1e2e", fg="#cdd6f4",
                                 font=("Microsoft YaHei", 11), wraplength=310,
                                 justify="left")
        self.task_lbl.pack(anchor="w", padx=10, pady=4)

        self.status_lbl = tk.Label(self.root, text="…", bg="#1e1e2e", fg="#888",
                                   font=("Microsoft YaHei", 9))
        self.status_lbl.pack(anchor="w", padx=10)

        btn = tk.Button(self.root, text="■ STOP（或双击 Esc）",
                        command=self._stop, bg="#d94a4a", fg="white",
                        activebackground="#b03a3a", font=("Microsoft YaHei", 10, "bold"),
                        relief="flat", cursor="hand2")
        btn.pack(pady=8, padx=10, fill="x")

        self._poll()

    def _bind_drag(self, w) -> None:
        """Recursively bind press+drag on a widget and all its children."""
        w.bind("<Button-1>", self._press, add="+")
        w.bind("<B1-Motion>", self._drag, add="+")
        for c in w.winfo_children():
            self._bind_drag(c)

    def _press(self, event):
        self._dx = event.x_root - self.root.winfo_x()
        self._dy = event.y_root - self.root.winfo_y()

    def _drag(self, event):
        self.root.geometry(f"+{event.x_root - self._dx}+{event.y_root - self._dy}")

    def _stop(self):
        session.request_stop("用户点击 STOP")

    def _poll(self):
        st = session.get_status()
        color = STATUS_COLORS.get(st.get("status", "idle"), "#888")
        self.status_lbl.config(text=f"{st.get('status', '')}  {st.get('detail', '')}",
                               fg=color)
        if st.get("status") in ("stopped", "done", "failed"):
            # keep window briefly then close
            self.root.after(3000, self.root.destroy)
        else:
            self.root.after(500, self._poll)

    def run(self):
        self.root.mainloop()


def main():
    task = sys.argv[1] if len(sys.argv) > 1 else "（未指定任务）"
    session.ensure_dirs()
    Overlay(task).run()


if __name__ == "__main__":
    main()