"""
Bottom Enterprise Transfer Queue & Session Activity Console Panel.
Zero-lag native tab selector, flat action bar, live throughput, ETA, SHA-256 verification status.
"""

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, List, Optional

from ..core.transfer_queue import TransferQueue, TransferStatus
from .file_pane_base import get_theme, make_flat_btn


def _fmt_bytes(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.1f} {unit}" if unit != "B" else f"{int(num)} B"
        num /= 1024.0
    return f"{num:.1f} GB"


class QueuePanel(tk.Frame):
    """Lightweight tabbed bottom panel displaying live transfer queue and session console logs."""

    def __init__(self, parent: tk.Misc, queue_getter: Callable[[], Optional[TransferQueue]], is_dark: bool = True):
        pal = get_theme(is_dark)
        super().__init__(parent, bg=pal["surface"], highlightbackground=pal["border"], highlightthickness=1)
        self._queue_getter = queue_getter
        self._is_dark = is_dark
        self._active_tab = "queue"
        self._themed_btns: List[tk.Button] = []

        self._build_ui(pal)

    def _build_ui(self, pal: Dict[str, str]):
        self.tab_bar = tk.Frame(self, bg=pal["toolbar"], height=28)
        self.tab_bar.pack(fill="x")

        self.btn_tab_q = make_flat_btn(self.tab_bar, "Transfer Queue", lambda: self._switch_tab("queue"), bg=pal["tab_active"], fg=pal["fg"], hover=pal["btn_hover"], padx=10, bold=True)
        self.btn_tab_q.pack(side="left", padx=(4, 2), pady=2)
        self.btn_tab_log = make_flat_btn(self.tab_bar, "Session Console", lambda: self._switch_tab("log"), bg=pal["toolbar"], fg=pal["muted"], hover=pal["btn_hover"], padx=10)
        self.btn_tab_log.pack(side="left", padx=2, pady=2)

        self.ctrl = tk.Frame(self.tab_bar, bg=pal["toolbar"])
        self.ctrl.pack(side="right", padx=6)
        for txt, cmd in [
            ("Pause", self._pause_sel),
            ("Resume", self._resume_sel),
            ("Pause All", lambda: self._call_q("pause_all")),
            ("Resume All", lambda: self._call_q("resume_all")),
            ("Retry", self._retry_sel),
            ("Cancel", self._cancel_sel),
            ("Clear Done", self._clear_done),
        ]:
            b = make_flat_btn(self.ctrl, txt, cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=7, pady=2)
            b.pack(side="left", padx=2, pady=2)
            self._themed_btns.append(b)

        self.body = tk.Frame(self, bg=pal["surface"])
        self.body.pack(fill="both", expand=True)

        self.q_frame = tk.Frame(self.body, bg=pal["surface"])
        self.q_frame.pack(fill="both", expand=True)
        cols = ("dir", "file", "progress", "speed", "eta", "status", "sha", "info")
        self.tree = ttk.Treeview(self.q_frame, columns=cols, show="headings", height=5)
        for cid, title, w in [
            ("dir", "Dir", 78),
            ("file", "File", 190),
            ("progress", "Progress", 140),
            ("speed", "Speed", 90),
            ("eta", "ETA", 65),
            ("status", "Status", 90),
            ("sha", "SHA-256", 120),
            ("info", "Notes / Error", 210),
        ]:
            self.tree.heading(cid, text=title)
            self.tree.column(cid, width=w, anchor="w")
        q_sb = ttk.Scrollbar(self.q_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=q_sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        q_sb.pack(side="right", fill="y")

        self.log_frame = tk.Frame(self.body, bg=pal["surface"])
        self.log_box = tk.Text(self.log_frame, height=6, bg=pal["tree_bg"], fg=pal["fg"], relief="flat", font=("Consolas", 9), state="disabled", wrap="none")
        log_sb = ttk.Scrollbar(self.log_frame, orient="vertical", command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=log_sb.set)
        self.log_box.pack(side="left", fill="both", expand=True)
        log_sb.pack(side="right", fill="y")

    def _switch_tab(self, tab: str):
        self._active_tab = tab
        pal = get_theme(self._is_dark)
        if tab == "queue":
            self.log_frame.pack_forget()
            self.q_frame.pack(fill="both", expand=True)
            self.btn_tab_q._normal_bg = pal["tab_active"]  # type: ignore[attr-defined]
            self.btn_tab_q.configure(bg=pal["tab_active"], fg="#ffffff" if self._is_dark else pal["fg"], font=("Segoe UI", 9, "bold"))
            self.btn_tab_log._normal_bg = pal["toolbar"]  # type: ignore[attr-defined]
            self.btn_tab_log.configure(bg=pal["toolbar"], fg=pal["muted"], font=("Segoe UI", 9, "normal"))
        else:
            self.q_frame.pack_forget()
            self.log_frame.pack(fill="both", expand=True)
            self.btn_tab_log._normal_bg = pal["tab_active"]  # type: ignore[attr-defined]
            self.btn_tab_log.configure(bg=pal["tab_active"], fg="#ffffff" if self._is_dark else pal["fg"], font=("Segoe UI", 9, "bold"))
            self.btn_tab_q._normal_bg = pal["toolbar"]  # type: ignore[attr-defined]
            self.btn_tab_q.configure(bg=pal["toolbar"], fg=pal["muted"], font=("Segoe UI", 9, "normal"))

    def apply_theme(self, dark: bool):
        self._is_dark = dark
        pal = get_theme(dark)
        self.configure(bg=pal["surface"], highlightbackground=pal["border"])
        self.tab_bar.configure(bg=pal["toolbar"])
        self.ctrl.configure(bg=pal["toolbar"])
        for w in (self.body, self.q_frame, self.log_frame):
            w.configure(bg=pal["surface"])
        self.log_box.configure(bg=pal["tree_bg"], fg=pal["fg"])
        for b in self._themed_btns:
            b._normal_bg = pal["btn_bg"]  # type: ignore[attr-defined]
            b._hover_bg = pal["btn_hover"]  # type: ignore[attr-defined]
            b.configure(bg=pal["btn_bg"], fg=pal["btn_fg"], activebackground=pal["btn_hover"], activeforeground=pal["btn_fg"])
        self._switch_tab(self._active_tab)

    def append_log(self, line: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line.rstrip() + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def refresh_tasks(self):
        q = self._queue_getter()
        if not q:
            return
        tasks = q.list_tasks()
        selected = set(self.tree.selection())
        existing = set(self.tree.get_children())
        seen = set()

        for t in tasks:
            seen.add(t.id)
            prog = f"{t.percent:.0f}% ({_fmt_bytes(t.transferred_bytes)}/{_fmt_bytes(t.total_bytes)})"
            spd = f"{_fmt_bytes(t.speed_bps)}/s" if t.status == TransferStatus.RUNNING else "-"
            sha_short = (t.sha256[:12] + "...") if t.sha256 else "-"
            note = t.error or ("Moved & Verified" if (t.move_source and t.status == TransferStatus.COMPLETED) else ("Verified" if t.status == TransferStatus.COMPLETED else t.remote_path))
            vals = (t.direction, t.filename, prog, spd, t.eta_str, t.status.value, sha_short, note)
            if t.id in existing:
                self.tree.item(t.id, values=vals)
            else:
                self.tree.insert("", "end", iid=t.id, values=vals)

        for stale in existing - seen:
            self.tree.delete(stale)
        for sid in selected:
            if sid in seen:
                self.tree.selection_add(sid)

    def _selected_id(self) -> Optional[str]:
        sel = self.tree.selection()
        return sel[0] if sel else None

    def _pause_sel(self):
        tid, q = self._selected_id(), self._queue_getter()
        if tid and q:
            q.pause(tid)

    def _resume_sel(self):
        tid, q = self._selected_id(), self._queue_getter()
        if tid and q:
            q.resume(tid)

    def _retry_sel(self):
        tid, q = self._selected_id(), self._queue_getter()
        if tid and q:
            q.retry(tid)

    def _cancel_sel(self):
        tid, q = self._selected_id(), self._queue_getter()
        if tid and q:
            q.cancel(tid)

    def _call_q(self, method_name: str):
        q = self._queue_getter()
        if q:
            getattr(q, method_name)()

    def _clear_done(self):
        q = self._queue_getter()
        if q:
            q.clear_finished()
            self.refresh_tasks()
