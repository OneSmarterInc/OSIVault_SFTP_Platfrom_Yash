"""
Additional WinSCP-Grade Modals for OneSmarter SFTP Desktop Client:
  - FindFilesDialog (Recursive remote search with Navigate / Download)
  - TransferSettingsDialog (Overwrite policy, Bandwidth throttle, Concurrency, Keepalive)
  - BookmarksDialog (Saved Local+Remote Workspace Directory Pairs)
  - HelpShortcutsDialog (Keyboard Shortcuts & Zero-Trust Architecture Summary)
"""

import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, List
import customtkinter as ctk

from ..core.preferences import OVERWRITE_MODES, DirectoryBookmark, PreferencesStore, TransferSettings
from ..core.sftp_engine import RemoteEntry, SFTPClientSession
from .dialogs import _center_modal


def _fmt_kb_size(num: int) -> str:
    val = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} GB"


class FindFilesDialog(ctk.CTkToplevel):
    """WinSCP-style recursive Find Remote Files modal with Go-To and Download."""

    def __init__(
        self,
        parent: tk.Misc,
        session: SFTPClientSession,
        start_dir: str,
        on_navigate: Callable[[str], None],
        on_download_entries: Callable[[List[RemoteEntry]], None],
    ):
        super().__init__(parent)
        self.title("Find Files on Remote Vault")
        self.session = session
        self.on_navigate = on_navigate
        self.on_download_entries = on_download_entries
        self._results: List[RemoteEntry] = []

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 8))
        top.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(top, text="File mask:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.pat_var = tk.StringVar(value="*")
        pat_entry = ctk.CTkEntry(top, textvariable=self.pat_var, placeholder_text="*.834, *report*, invoice*")
        pat_entry.grid(row=0, column=1, sticky="ew", pady=4)
        pat_entry.bind("<Return>", lambda _e: self._run_search())

        ctk.CTkLabel(top, text="Search in:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.dir_var = tk.StringVar(value=start_dir or "/")
        ctk.CTkEntry(top, textvariable=self.dir_var).grid(row=1, column=1, sticky="ew", pady=4)

        self.search_btn = ctk.CTkButton(top, text="Start Search", width=115, fg_color="#4f46e5", command=self._run_search)
        self.search_btn.grid(row=0, column=2, rowspan=2, padx=(10, 0), sticky="ns", pady=4)

        self.status_lbl = ctk.CTkLabel(self, text="Enter a wildcard mask (e.g. *.csv or *.834) and click Start Search.", font=ctk.CTkFont(size=11))
        self.status_lbl.pack(anchor="w", padx=16, pady=(0, 4))

        wrap = ctk.CTkFrame(self)
        wrap.pack(fill="both", expand=True, padx=16, pady=4)
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        cols = ("name", "path", "size", "modified")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="extended")
        for cid, lbl, w in [("name", "Name", 170), ("path", "Remote Path", 280), ("size", "Size", 85), ("modified", "Date Modified", 130)]:
            self.tree.heading(cid, text=lbl)
            self.tree.column(cid, width=w, anchor="e" if cid == "size" else "w")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<Double-1>", lambda _e: self._go_to_folder())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(btns, text="Download Selected", fg_color="#059669", hover_color="#047857", command=self._download_selected).pack(side="left")
        ctk.CTkButton(btns, text="Go to Folder", command=self._go_to_folder).pack(side="left", padx=8)
        ctk.CTkButton(btns, text="Close", fg_color="gray45", command=self.destroy).pack(side="right")

        _center_modal(self, parent, 740, 470)

    def _run_search(self):
        if not self.session.is_connected:
            messagebox.showinfo("Disconnected", "Connect to an SFTP server first.", parent=self)
            return
        pat = self.pat_var.get().strip() or "*"
        root_dir = self.dir_var.get().strip() or "/"
        self.search_btn.configure(state="disabled")
        self.status_lbl.configure(text=f"Searching '{root_dir}' for '{pat}'...")

        def _w():
            try:
                hits = self.session.find_files(root_dir, pat)
                self.after(0, lambda: self._show_hits(hits))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def _on_err(self, msg: str):
        self.search_btn.configure(state="normal")
        self.status_lbl.configure(text=f"Search failed: {msg}")

    def _show_hits(self, hits: List[RemoteEntry]):
        self.search_btn.configure(state="normal")
        self._results = hits
        for item in self.tree.get_children():
            self.tree.delete(item)
        for idx, ent in enumerate(hits):
            dt = time.strftime("%Y-%m-%d %H:%M", time.localtime(ent.mtime)) if ent.mtime else ""
            self.tree.insert("", "end", iid=str(idx), values=(ent.name, ent.full_path, _fmt_kb_size(ent.size), dt))
        self.status_lbl.configure(text=f"Found {len(hits)} matching file(s).")

    def _selected_entries(self) -> List[RemoteEntry]:
        return [self._results[int(iid)] for iid in self.tree.selection() if iid.isdigit() and int(iid) < len(self._results)]

    def _go_to_folder(self):
        sel = self._selected_entries()
        if not sel:
            return
        parent_dir = sel[0].full_path.rsplit("/", 1)[0] or "/"
        self.on_navigate(parent_dir)
        self.destroy()

    def _download_selected(self):
        sel = self._selected_entries()
        if not sel:
            messagebox.showinfo("Select Files", "Select one or more search results to download.", parent=self)
            return
        self.on_download_entries(sel)
        self.destroy()


class TransferSettingsDialog(ctk.CTkToplevel):
    """WinSCP-style Transfer & Connection Preferences Modal."""

    def __init__(self, parent: tk.Misc, current: TransferSettings, on_save: Callable[[TransferSettings], None]):
        super().__init__(parent)
        self.title("Transfer Settings & Performance")
        self.on_save = on_save

        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=20, pady=16)

        ctk.CTkLabel(wrap, text="File Overwrite Policy", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", pady=(0, 4))
        self.ov_var = tk.StringVar(value=current.overwrite_mode)
        ctk.CTkOptionMenu(wrap, variable=self.ov_var, values=list(OVERWRITE_MODES)).pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(wrap, text="Speed Limit per Worker (KB/s, 0 = Unlimited)", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", pady=(0, 4))
        self.kbps_entry = ctk.CTkEntry(wrap)
        self.kbps_entry.insert(0, str(current.speed_limit_kbps))
        self.kbps_entry.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(wrap, text="Concurrent Queue Workers (1 - 4)", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", pady=(0, 4))
        self.workers_var = tk.StringVar(value=str(current.max_workers))
        ctk.CTkOptionMenu(wrap, variable=self.workers_var, values=["1", "2", "3", "4"]).pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(wrap, text="SSH Keepalive Interval (seconds)", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", pady=(0, 4))
        self.ka_entry = ctk.CTkEntry(wrap)
        self.ka_entry.insert(0, str(current.keepalive_sec))
        self.ka_entry.pack(fill="x", pady=(0, 12))

        self.mtime_chk = ctk.CTkCheckBox(wrap, text="Preserve source modification timestamps (utime)")
        if current.preserve_mtime:
            self.mtime_chk.select()
        self.mtime_chk.pack(anchor="w", pady=(4, 8))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(0, 14))
        ctk.CTkButton(btns, text="Cancel", fg_color="gray45", command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Apply Settings", fg_color="#4f46e5", command=self._save).pack(side="right")
        _center_modal(self, parent, 440, 410)

    def _save(self):
        try:
            kbps = max(0, int(self.kbps_entry.get().strip() or "0"))
            ka = max(5, min(300, int(self.ka_entry.get().strip() or "30")))
        except ValueError:
            messagebox.showwarning("Invalid Value", "Speed limit and Keepalive must be integers.", parent=self)
            return
        cfg = TransferSettings(
            overwrite_mode=self.ov_var.get(),
            speed_limit_kbps=kbps,
            max_workers=int(self.workers_var.get()),
            preserve_mtime=bool(self.mtime_chk.get()),
            keepalive_sec=ka,
        )
        self.on_save(cfg)
        self.destroy()


class BookmarksDialog(ctk.CTkToplevel):
    """Manage favorite paired Local <-> Remote directories (WinSCP Bookmarks)."""

    def __init__(
        self,
        parent: tk.Misc,
        prefs: PreferencesStore,
        cur_local: str,
        cur_remote: str,
        on_open_bookmark: Callable[[DirectoryBookmark], None],
    ):
        super().__init__(parent)
        self.title("Directory Bookmarks — Local & Remote Pairs")
        self.prefs = prefs
        self.cur_local = cur_local
        self.cur_remote = cur_remote
        self.on_open_bookmark = on_open_bookmark
        self._items: List[DirectoryBookmark] = []

        add_bar = ctk.CTkFrame(self, fg_color="transparent")
        add_bar.pack(fill="x", padx=16, pady=(14, 8))
        self.name_var = tk.StringVar()
        ctk.CTkEntry(add_bar, textvariable=self.name_var, placeholder_text="Bookmark name for current Local & Remote paths").pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ctk.CTkButton(add_bar, text="+ Add Current Pair", fg_color="#059669", hover_color="#047857", command=self._add_current).pack(side="right")

        self.listbox = tk.Listbox(self, bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10), selectbackground="#4f46e5", relief="flat")
        self.listbox.pack(fill="both", expand=True, padx=16, pady=4)
        self.listbox.bind("<Double-1>", lambda _e: self._open_selected())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(btns, text="Open Pair", fg_color="#4f46e5", command=self._open_selected).pack(side="left")
        ctk.CTkButton(btns, text="Delete", fg_color="#dc2626", hover_color="#b91c1c", command=self._delete_selected).pack(side="left", padx=8)
        ctk.CTkButton(btns, text="Close", fg_color="gray45", command=self.destroy).pack(side="right")

        self._reload()
        _center_modal(self, parent, 660, 400)

    def _reload(self):
        self.listbox.delete(0, "end")
        self._items = self.prefs.list_bookmarks()
        for b in self._items:
            self.listbox.insert("end", f"{b.name}  |  Local: {b.local_dir}  <->  Remote: {b.remote_dir}")

    def _add_current(self):
        self.prefs.add_bookmark(self.name_var.get(), self.cur_local, self.cur_remote)
        self.name_var.set("")
        self._reload()

    def _open_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        self.on_open_bookmark(self._items[sel[0]])
        self.destroy()

    def _delete_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        if self.prefs.delete_bookmark(self._items[sel[0]].id):
            self._reload()


class HelpShortcutsDialog(ctk.CTkToplevel):
    """Displays WinSCP-style keyboard shortcuts and security posture overview."""

    def __init__(self, parent: tk.Misc):
        super().__init__(parent)
        self.title("Keyboard Shortcuts & Zero-Trust Security Architecture")

        txt = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=11))
        txt.pack(fill="both", expand=True, padx=16, pady=(14, 10))
        txt.insert(
            "1.0",
            "ONESMARTER SECURE SFTP CLIENT — KEYBOARD SHORTCUTS\n"
            "==================================================\n"
            "  F4              Edit selected text file (Local or Remote)\n"
            "  F5              Transfer selected files/folders (Upload / Download)\n"
            "  F2              Rename selected item\n"
            "  F7              Create new folder\n"
            "  F9              Properties / Octal Chmod / SHA-256 Checksum\n"
            "  Delete          Delete selected files/folders\n"
            "  Ctrl + A        Select all entries in active pane\n"
            "  Ctrl + F        Find files recursively on remote server\n"
            "  Ctrl + R        Refresh active directory\n"
            "  Ctrl + T / W    New session tab / Close active tab\n\n"
            "ZERO-TRUST SECURITY CONTROLS\n"
            "==================================================\n"
            "  * Strict TOFU SHA-256 host key pinning + MITM block\n"
            "  * Path-traversal & symlink download rejection (safe_local_join)\n"
            "  * Atomic temporary downloads (.osipart) + SHA-256 integrity hash\n"
            "  * OS Keyring credential storage (zero plaintext passwords in JSON)\n"
            "  * Tamper-evident hash-chained client audit log (~/.onesmarter_sftp)\n",
        )
        txt.configure(state="disabled")
        ctk.CTkButton(self, text="Close", width=110, fg_color="gray45", command=self.destroy).pack(pady=(0, 12))
        _center_modal(self, parent, 640, 440)


class OverwritePromptDialog(ctk.CTkToplevel):
    """Thread-marshaled WinSCP conflict modal when Overwrite Policy is 'ask'."""

    def __init__(self, parent: tk.Misc, direction: str, filename: str, src_size: int, dst_size: int):
        super().__init__(parent)
        self.title("Confirm File Overwrite")
        self.choice = "cancel"

        ctk.CTkLabel(
            self,
            text=f"Destination file already exists ({direction}):",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w", padx=18, pady=(14, 6))

        box = ctk.CTkFrame(self, corner_radius=8)
        box.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(box, text=f"File: {filename}", font=ctk.CTkFont(family="Consolas", size=12, weight="bold")).pack(anchor="w", padx=12, pady=(8, 2))
        ctk.CTkLabel(box, text=f"Source size: {_fmt_kb_size(src_size)}   |   Existing target size: {_fmt_kb_size(dst_size)}").pack(anchor="w", padx=12, pady=(0, 8))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=14)
        ctk.CTkButton(btns, text="Overwrite", width=95, fg_color="#dc2626", hover_color="#b91c1c", command=lambda: self._pick("overwrite")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btns, text="Auto Rename", width=105, fg_color="#4f46e5", command=lambda: self._pick("rename_auto")).pack(side="left", padx=6)
        ctk.CTkButton(btns, text="Skip", width=80, fg_color="gray45", command=lambda: self._pick("skip")).pack(side="left", padx=6)
        ctk.CTkButton(btns, text="Cancel", width=80, fg_color="gray30", command=lambda: self._pick("cancel")).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", lambda: self._pick("cancel"))
        _center_modal(self, parent, 490, 200)

    def _pick(self, val: str):
        self.choice = val
        self.destroy()
