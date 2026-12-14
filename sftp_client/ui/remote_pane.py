"""
WinSCP-Grade Remote SFTP Explorer Pane (Zero-Lag Native Flat Toolbar + Zebra/Folder/Diff Tags).
Provides Back/Forward/Root navigation, Find Files (Ctrl+F), Bookmarks, Vault Quota telemetry,
Download (F5) / Move (F6), Remote Editor (F4), Duplicate, Recursive Delete, Octal Chmod + SHA-256 Properties (F9),
Exact WinSCP Columns (Name | Size | Date modified | Rights | Owner), Live Byte Counter & Context Menu.
"""

import sys
import time
import posixpath
import threading
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from typing import Callable, Dict, List, Optional, Set

from ..core.sftp_engine import RemoteEntry, SFTPClientSession
from ..security.path_guard import sanitize_remote_entry_name, sanitize_remote_path
from .dialogs import PropertiesDialog, RemoteEditorDialog
from .file_pane_base import (
    NavHistory,
    fmt_size,
    format_selection_stats,
    get_theme,
    invert_tree_selection,
    make_flat_btn,
    safe_after,
    select_by_mask,
    style_treeview_tags,
    update_sort_headings,
)


class RemotePane(tk.Frame):
    """Right Explorer Pane representing the Authenticated Remote SFTP Chroot."""

    def __init__(
        self,
        parent: tk.Misc,
        session: SFTPClientSession,
        initial_dir: str,
        on_download: Callable[[bool], None],
        on_find_files: Callable[[], None],
        on_bookmarks: Callable[[], None],
        on_dir_changed: Callable[[str, bool], None],
        on_status: Callable[[str], None],
        on_log: Callable[[str], None],
        is_dark: bool = True,
    ):
        pal = get_theme(is_dark)
        super().__init__(parent, bg=pal["surface"], highlightbackground=pal["border"], highlightthickness=1)
        self.session = session
        self.on_download = on_download
        self.on_find_files = on_find_files
        self.on_bookmarks = on_bookmarks
        self.on_dir_changed = on_dir_changed
        self.on_status = on_status
        self.on_log = on_log
        self._is_dark = is_dark

        self.remote_dir = sanitize_remote_path(initial_dir or "/")
        self._history = NavHistory(self.remote_dir)
        self._remote_map: Dict[str, RemoteEntry] = {}
        self._diff_names: Set[str] = set()
        self._sort = ("name", False)
        self._total_bytes = 0
        self._total_count = 0
        self._filter_after_id: Optional[str] = None
        self._themed_btns: List[tk.Button] = []

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build_ui(pal)

    def _build_ui(self, pal: Dict[str, str]):
        self.hdr = tk.Frame(self, bg=pal["toolbar"], height=30)
        self.hdr.grid(row=0, column=0, sticky="ew")
        self.hdr_lbl = tk.Label(self.hdr, text=" REMOTE SFTP VAULT", bg=pal["toolbar"], fg=pal["fg"], font=("Segoe UI", 9, "bold"))
        self.hdr_lbl.pack(side="left", padx=(6, 8), pady=4)

        b_bm = make_flat_btn(self.hdr, "★ Bookmarks", self.on_bookmarks, bg=pal["toolbar"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        b_bm.pack(side="right", padx=(2, 6), pady=2)
        self._themed_btns.append(b_bm)
        b_ff = make_flat_btn(self.hdr, "🔍 Find Files", self.on_find_files, bg="#0284c7", fg="#ffffff", hover="#0369a1", padx=8, bold=True)
        b_ff.pack(side="right", padx=3, pady=2)
        self.quota_label = tk.Label(self.hdr, text="Not connected", bg=pal["toolbar"], fg=pal["muted"], font=("Segoe UI", 8))
        self.quota_label.pack(side="right", padx=6)

        self.bar = tk.Frame(self, bg=pal["surface"])
        self.bar.grid(row=1, column=0, sticky="ew", padx=6, pady=(5, 2))
        self.bar.grid_columnconfigure(4, weight=1)
        for col_i, (lbl, cmd) in enumerate([("←", self.go_back), ("→", self.go_forward), ("Up", self.go_up), ("/", lambda: self.navigate("/"))]):
            b = make_flat_btn(self.bar, lbl, cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=6)
            b.grid(row=0, column=col_i, padx=(0, 2))
            self._themed_btns.append(b)
        self.path_var = tk.StringVar(value=self.remote_dir)
        self.path_entry = tk.Entry(self.bar, textvariable=self.path_var, bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"], relief="solid", bd=1, font=("Segoe UI", 9))
        self.path_entry.grid(row=0, column=4, sticky="ew", padx=3, ipady=3)
        self.path_entry.bind("<Return>", lambda _e: self.navigate(self.path_var.get()))
        b_ref = make_flat_btn(self.bar, "↻ Refresh", self.refresh, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        b_ref.grid(row=0, column=5, padx=(2, 0))
        self._themed_btns.append(b_ref)

        self.act = tk.Frame(self, bg=pal["surface"])
        self.act.grid(row=2, column=0, sticky="ew", padx=6, pady=(3, 5))
        make_flat_btn(self.act, "← Download", lambda: self.on_download(False), bg=pal["green"], fg="#ffffff", hover=pal["green_hover"], padx=9, bold=True).pack(side="left", padx=(0, 3))
        make_flat_btn(self.act, "← Move", lambda: self.on_download(True), bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=7).pack(side="left", padx=(0, 4))

        for txt, cmd in [("Edit", self.edit_selected), ("New ▾", self._popup_new_menu), ("Rename", self.rename_selected), ("Props", self.properties_selected)]:
            b = make_flat_btn(self.act, txt, cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=7)
            b.pack(side="left", padx=(0, 2))
            self._themed_btns.append(b)
        make_flat_btn(self.act, "Delete", self.delete_selected, bg=pal["danger"], fg="#ffffff", hover=pal["danger_hover"], padx=7).pack(side="left", padx=(2, 4))

        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *_: self._schedule_filter())
        self.filter_entry = tk.Entry(self.act, textvariable=self.filter_var, bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"], relief="solid", bd=1, width=14, font=("Segoe UI", 9))
        self.filter_entry.pack(side="right", ipady=2)
        self.filter_lbl = tk.Label(self.act, text="Filter:", bg=pal["surface"], fg=pal["muted"], font=("Segoe UI", 8))
        self.filter_lbl.pack(side="right", padx=(4, 3))
        for sym, tip_cmd in [("∀", self.invert_selection), ("-", self.deselect_mask), ("+", self.select_mask)]:
            b = make_flat_btn(self.act, sym, tip_cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=6)
            b.pack(side="right", padx=(0, 2))
            self._themed_btns.append(b)

        self.tree_wrap = tk.Frame(self, bg=pal["surface"])
        self.tree_wrap.grid(row=3, column=0, sticky="nsew", padx=6, pady=(0, 2))
        self.tree_wrap.grid_rowconfigure(0, weight=1)
        self.tree_wrap.grid_columnconfigure(0, weight=1)

        cols = ("name", "size", "modified", "rights", "owner")
        self.tree = ttk.Treeview(self.tree_wrap, columns=cols, show="headings", selectmode="extended")
        for cid, lbl, w in [
            ("name", "Name", 205),
            ("size", "Size", 76),
            ("modified", "Date modified", 122),
            ("rights", "Rights", 82),
            ("owner", "Owner", 55),
        ]:
            self.tree.heading(cid, text=lbl, command=lambda c=cid: self._toggle_sort(c))
            self.tree.column(cid, width=w, anchor="e" if cid in ("size", "owner") else "w")
        sb = ttk.Scrollbar(self.tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        style_treeview_tags(self.tree, self._is_dark)

        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_footer())
        self.tree.bind("<Double-1>", self._on_dbl)
        self.tree.bind("<F4>", lambda _e: self.edit_selected())
        self.tree.bind("<Shift-F4>", lambda _e: self.new_file())
        self.tree.bind("<F5>", lambda _e: self.on_download(False))
        self.tree.bind("<F6>", lambda _e: self.on_download(True))
        self.tree.bind("<F2>", lambda _e: self.rename_selected())
        self.tree.bind("<F7>", lambda _e: self.mkdir())
        self.tree.bind("<F9>", lambda _e: self.properties_selected())
        self.tree.bind("<Alt-Return>", lambda _e: self.properties_selected())
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())
        self.tree.bind("<BackSpace>", lambda _e: self.go_up())
        self.tree.bind("<Control-a>", lambda _e: self.select_all())
        self.tree.bind("<Control-f>", lambda _e: self.on_find_files())
        self.tree.bind("<Button-3>", self._show_menu)
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._show_menu)

        self.footer = tk.Label(self, text=" Disconnected", anchor="w", bg=pal["toolbar"], fg=pal["muted"], font=("Segoe UI", 8))
        self.footer.grid(row=4, column=0, sticky="ew")

    def apply_theme(self, dark: bool):
        self._is_dark = dark
        pal = get_theme(dark)
        self.configure(bg=pal["surface"], highlightbackground=pal["border"])
        self.hdr.configure(bg=pal["toolbar"])
        self.hdr_lbl.configure(bg=pal["toolbar"], fg=pal["fg"])
        self.quota_label.configure(bg=pal["toolbar"], fg=pal["muted"])
        for w in (self.bar, self.act, self.tree_wrap):
            w.configure(bg=pal["surface"])
        self.filter_lbl.configure(bg=pal["surface"], fg=pal["muted"])
        self.path_entry.configure(bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"])
        self.filter_entry.configure(bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"])
        self.footer.configure(bg=pal["toolbar"], fg=pal["muted"])
        for b in self._themed_btns:
            bg = pal["toolbar"] if b.master is self.hdr else pal["btn_bg"]
            b._normal_bg = bg  # type: ignore[attr-defined]
            b._hover_bg = pal["btn_hover"]  # type: ignore[attr-defined]
            b.configure(bg=bg, fg=pal["btn_fg"], activebackground=pal["btn_hover"], activeforeground=pal["btn_fg"])
        style_treeview_tags(self.tree, dark)
        if self.session.is_connected:
            self._render_entries()

    def _schedule_filter(self):
        if self._filter_after_id:
            self.after_cancel(self._filter_after_id)
        self._filter_after_id = self.after(90, self._render_entries)

    def go_back(self):
        prev = self._history.back()
        if prev:
            self._apply_dir(prev, record_history=False, sync_notify=False)

    def go_forward(self):
        nxt = self._history.forward()
        if nxt:
            self._apply_dir(nxt, record_history=False, sync_notify=False)

    def go_up(self):
        if self.remote_dir == "/":
            return
        parent = posixpath.dirname(self.remote_dir.rstrip("/")) or "/"
        self._apply_dir(parent, record_history=True, sync_notify=True, went_up=True)

    def navigate(self, path: str, sync_notify: bool = True):
        clean = sanitize_remote_path(path)
        self._apply_dir(clean, record_history=True, sync_notify=sync_notify, went_up=False)

    def _apply_dir(self, clean: str, record_history: bool, sync_notify: bool, went_up: bool = False):
        folder_name = posixpath.basename(clean.rstrip("/"))
        self.remote_dir = clean
        self._diff_names.clear()
        if record_history:
            self._history.push(clean)
        self.path_var.set(clean)
        self.refresh()
        if sync_notify:
            self.on_dir_changed(folder_name, went_up)

    def has_child_dir(self, name: str) -> bool:
        ent = self._remote_map.get(name)
        return bool(ent and ent.is_dir and not ent.is_link)

    def highlight_diffs(self, names: Set[str]):
        self._diff_names = set(names)
        if self.session.is_connected:
            self._render_entries()

    def refresh(self):
        if not self.session.is_connected:
            for item in self.tree.get_children():
                self.tree.delete(item)
            self._remote_map.clear()
            self.quota_label.configure(text="Disconnected")
            self.footer.configure(text=" Disconnected")
            return
        target = self.remote_dir
        self.footer.configure(text=" Loading remote directory...")

        def _worker():
            try:
                entries = self.session.list_dir(target)
                quota = self.session.statvfs_summary(target)
                safe_after(self, lambda: self._apply_refresh(entries, quota))
            except Exception as exc:
                safe_after(self, lambda e=exc: self._on_err(f"List failed: {e}"))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_refresh(self, entries: List[RemoteEntry], quota: Optional[Dict[str, int]]):
        self._remote_map = {e.name: e for e in entries}
        self._render_entries()
        if quota:
            self.quota_label.configure(text=f"Used {fmt_size(quota['used_bytes'])} / Free {fmt_size(quota['free_bytes'])}")
        else:
            self.quota_label.configure(text=f"Connected ({self.session.auth_method_used})")

    def _toggle_sort(self, col: str):
        cur_col, cur_desc = self._sort
        self._sort = (col, not cur_desc) if cur_col == col else (col, False)
        self._render_entries()

    def _render_entries(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.tree.insert("", "end", iid="__REMOTE_PARENT__", values=("📁 ..", "", "", "", ""), tags=("dir",))
        query = self.filter_var.get().strip().lower()
        filtered = [e for e in self._remote_map.values() if not (query and query not in e.name.lower())]

        sort_col, desc = self._sort
        update_sort_headings(
            self.tree,
            {"name": "Name", "size": "Size", "modified": "Date modified", "rights": "Rights", "owner": "Owner"},
            sort_col,
            desc,
        )

        def _k(e: RemoteEntry):
            if sort_col == "size":
                return (e.size, e.name.lower())
            if sort_col == "modified":
                return (e.mtime, e.name.lower())
            if sort_col == "rights":
                return (e.rights_str, e.name.lower())
            if sort_col == "owner":
                return (e.uid, e.name.lower())
            return (e.name.lower(),)

        ordered = sorted([e for e in filtered if e.is_dir], key=_k, reverse=desc) + sorted(
            [e for e in filtered if not e.is_dir], key=_k, reverse=desc
        )

        self._total_bytes = 0
        for idx, e in enumerate(ordered):
            if not e.is_dir:
                self._total_bytes += e.size
            disp = f"📁 {e.name}" if e.is_dir else f"📄 {e.name}"
            sz = "" if e.is_dir else fmt_size(e.size)
            dt = time.strftime("%Y-%m-%d %H:%M", time.localtime(e.mtime)) if e.mtime else ""
            tags = ["dir" if e.is_dir else ("even" if idx % 2 == 0 else "odd")]
            if e.name in self._diff_names:
                tags.append("diff")
            self.tree.insert("", "end", iid=f"R::{e.name}", values=(disp, sz, dt, e.rights_str, str(e.uid)), tags=tuple(tags))

        self._total_count = len(ordered)
        self._update_footer()

    def _update_footer(self):
        if not self.session.is_connected:
            return
        sel = self.selected_entries()
        sel_bytes = sum(0 if e.is_dir else e.size for e in sel)
        self.footer.configure(text=f" {format_selection_stats(sel_bytes, self._total_bytes, len(sel), self._total_count)}")

    def _on_err(self, msg: str):
        self.footer.configure(text=f" {msg}")
        self.on_log(f"[ERROR] {msg}")
        messagebox.showerror("SFTP Error", msg, parent=self)

    def selected_entries(self) -> List[RemoteEntry]:
        out: List[RemoteEntry] = []
        for iid in self.tree.selection():
            if iid.startswith("R::"):
                ent = self._remote_map.get(iid[3:])
                if ent:
                    out.append(ent)
        return out

    def entry_by_name(self, name: str) -> Optional[RemoteEntry]:
        return self._remote_map.get(name)

    def _on_dbl(self, _evt=None):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid == "__REMOTE_PARENT__":
            self.go_up()
            return
        ent = self._remote_map.get(iid[3:])
        if ent:
            if ent.is_dir:
                self.navigate(ent.full_path)
            else:
                self.edit_selected()

    def select_all(self):
        self.tree.selection_set([i for i in self.tree.get_children() if i.startswith("R::")])
        return "break"

    def select_mask(self):
        mask = simpledialog.askstring("Select Remote Files", "Wildcard mask (e.g. *.834, *):", initialvalue="*", parent=self)
        if mask is not None:
            select_by_mask(self.tree, "R::", mask, select=True)

    def deselect_mask(self):
        mask = simpledialog.askstring("Deselect Remote Files", "Wildcard mask:", initialvalue="*", parent=self)
        if mask is not None:
            select_by_mask(self.tree, "R::", mask, select=False)

    def invert_selection(self):
        invert_tree_selection(self.tree, "R::")

    def _popup_new_menu(self):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="New Folder (F7)...", command=self.mkdir)
        m.add_command(label="New Empty File (Shift+F4)...", command=self.new_file)
        m.add_command(label="Duplicate Selected File...", command=self.duplicate_selected)
        try:
            m.tk_popup(self.winfo_rootx() + 210, self.winfo_rooty() + 86)
        finally:
            m.grab_release()

    def mkdir(self):
        if not self.session.is_connected:
            return
        raw = simpledialog.askstring("New Remote Folder", "Remote folder name:", parent=self)
        if not raw:
            return
        try:
            clean = sanitize_remote_entry_name(raw.strip())
        except ValueError as exc:
            messagebox.showwarning("Invalid Name", str(exc), parent=self)
            return
        target = sanitize_remote_path(posixpath.join(self.remote_dir, clean))

        def _w():
            try:
                self.session.mkdir(target)
                self.after(0, self.refresh)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def new_file(self):
        if not self.session.is_connected:
            return
        raw = simpledialog.askstring("New Remote File", "Remote file name:", parent=self)
        if not raw:
            return
        try:
            clean = sanitize_remote_entry_name(raw.strip())
        except ValueError as exc:
            messagebox.showwarning("Invalid Name", str(exc), parent=self)
            return
        target = sanitize_remote_path(posixpath.join(self.remote_dir, clean))

        def _w():
            try:
                self.session.create_empty_remote_file(target)
                self.after(0, self.refresh)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def duplicate_selected(self):
        entries = [e for e in self.selected_entries() if not e.is_dir and not e.is_link]
        if len(entries) != 1:
            messagebox.showinfo("Select One File", "Select a single remote file to duplicate.", parent=self)
            return
        src = entries[0]
        raw = simpledialog.askstring("Duplicate Remote File", f"Copy '{src.name}' as:", initialvalue=f"copy_{src.name}", parent=self)
        if not raw or raw.strip() == src.name:
            return
        try:
            clean = sanitize_remote_entry_name(raw.strip())
        except ValueError as exc:
            messagebox.showwarning("Invalid Name", str(exc), parent=self)
            return
        dst = sanitize_remote_path(posixpath.join(self.remote_dir, clean))

        def _w():
            try:
                self.session.duplicate_remote_file(src.full_path, dst)
                self.after(0, self.refresh)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def rename_selected(self):
        entries = self.selected_entries()
        if len(entries) != 1:
            messagebox.showinfo("Select One Item", "Select a single remote file or folder to rename.", parent=self)
            return
        ent = entries[0]
        raw = simpledialog.askstring("Rename Remote Item", f"Rename '{ent.name}' to:", initialvalue=ent.name, parent=self)
        if not raw or raw.strip() == ent.name:
            return
        try:
            clean = sanitize_remote_entry_name(raw.strip())
        except ValueError as exc:
            messagebox.showwarning("Invalid Name", str(exc), parent=self)
            return
        dst = sanitize_remote_path(posixpath.join(self.remote_dir, clean))

        def _w():
            try:
                self.session.rename(ent.full_path, dst)
                self.after(0, self.refresh)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def delete_selected(self):
        entries = self.selected_entries()
        if not entries:
            return
        has_dir = any(e.is_dir for e in entries)
        prompt = f"Permanently delete {len(entries)} remote item(s) from vault?"
        if has_dir:
            prompt += "\n(Selected non-empty folders will be deleted recursively!)"
        if not messagebox.askyesno("Confirm Remote Delete", prompt, parent=self):
            return

        def _w():
            try:
                for ent in entries:
                    self.session.delete_path(ent.full_path, is_dir=ent.is_dir, recursive=ent.is_dir)
                self.after(0, self.refresh)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def edit_selected(self):
        entries = [e for e in self.selected_entries() if not e.is_dir]
        if len(entries) != 1:
            messagebox.showinfo("Select File", "Select a single text file to inspect/edit.", parent=self)
            return
        ent = entries[0]

        def _w():
            try:
                txt, trunc = self.session.read_text_preview(ent.full_path)
                self.after(0, lambda: RemoteEditorDialog(self, ent.full_path, txt, trunc, lambda new_c: self._save_text(ent.full_path, new_c)))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def _save_text(self, rpath: str, content: str):
        def _w():
            try:
                self.session.write_text_file(rpath, content)
                self.after(0, self.refresh)
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_err(str(e)))

        threading.Thread(target=_w, daemon=True).start()

    def properties_selected(self):
        entries = self.selected_entries()
        if len(entries) != 1:
            messagebox.showinfo("Select Item", "Select one remote item to inspect properties.", parent=self)
            return
        ent = entries[0]

        def _apply_chmod(mode: int):
            def _w():
                try:
                    self.session.chmod(ent.full_path, mode)
                    self.after(0, self.refresh)
                except Exception as exc:
                    self.after(0, lambda e=exc: self._on_err(str(e)))

            threading.Thread(target=_w, daemon=True).start()

        PropertiesDialog(
            self,
            ent,
            on_chmod=_apply_chmod,
            on_checksum=None if ent.is_dir else (lambda p=ent.full_path: self.session.compute_remote_sha256(p)),
        )

    def _copy(self, text: str):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.on_status(f"Copied remote path: {text}")

    def _show_menu(self, event: tk.Event):
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        entries = self.selected_entries()
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="← Download Selected (F5)", command=lambda: self.on_download(False))
        m.add_command(label="← Download & Delete / Move (F6)", command=lambda: self.on_download(True))
        m.add_command(label="Inspect / Edit Text (F4)", command=self.edit_selected)
        m.add_command(label="Duplicate File...", command=self.duplicate_selected)
        m.add_separator()
        m.add_command(label="Find Files (Ctrl+F)...", command=self.on_find_files)
        m.add_command(label="New Folder (F7)...", command=self.mkdir)
        m.add_command(label="New Empty File (Shift+F4)...", command=self.new_file)
        m.add_command(label="Rename (F2)...", command=self.rename_selected)
        m.add_command(label="Properties / Chmod / SHA-256 (F9)...", command=self.properties_selected)
        m.add_command(label="Delete (Del)", command=self.delete_selected)
        m.add_separator()
        target = entries[0].full_path if len(entries) == 1 else self.remote_dir
        m.add_command(label="Copy Remote Path", command=lambda p=target: self._copy(p))
        m.add_command(label="Refresh", command=self.refresh)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
