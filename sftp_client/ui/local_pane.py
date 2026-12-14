"""
WinSCP-Grade Local Machine File Explorer Pane (Zero-Lag Native Flat Toolbar + Async Scan).
Provides Drives selector, Back/Forward/Home history, Bookmarks, Open in OS Default App,
Local Editor (F4), Upload (F5) / Move (F6), Wildcard Selection (+/-/Invert), Sortable Columns,
SHA-256 Properties (F9), Live Selection Byte Counter, Zebra/Folder Tags & Diff Highlight.
"""

import os
import sys
import time
import types
import shutil
import string
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from typing import Callable, Dict, List, Optional, Set, Tuple
import customtkinter as ctk

from ..security.path_guard import compute_file_sha256, sanitize_remote_entry_name
from .dialogs import PropertiesDialog, RemoteEditorDialog
from .file_pane_base import (
    NavHistory,
    fmt_size,
    format_selection_stats,
    friendly_type_label,
    get_theme,
    invert_tree_selection,
    make_flat_btn,
    safe_after,
    select_by_mask,
    style_treeview_tags,
    update_sort_headings,
)


def _list_local_roots() -> List[str]:
    if sys.platform.startswith("win"):
        roots = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
        return roots or ["C:\\"]
    return ["/", os.path.expanduser("~")]


class LocalPane(tk.Frame):
    """Left Explorer Pane representing the User's Local Filesystem."""

    def __init__(
        self,
        parent: tk.Misc,
        initial_dir: str,
        on_upload: Callable[[bool], None],
        on_bookmarks: Callable[[], None],
        on_dir_changed: Callable[[str, bool], None],
        on_status: Callable[[str], None],
        on_log: Callable[[str], None],
        is_dark: bool = True,
    ):
        pal = get_theme(is_dark)
        super().__init__(parent, bg=pal["surface"], highlightbackground=pal["border"], highlightthickness=1)
        self.on_upload = on_upload
        self.on_bookmarks = on_bookmarks
        self.on_dir_changed = on_dir_changed
        self.on_status = on_status
        self.on_log = on_log
        self._is_dark = is_dark

        self.local_dir = os.path.abspath(initial_dir or os.path.expanduser("~"))
        if not os.path.isdir(self.local_dir):
            self.local_dir = os.path.expanduser("~")
        self._history = NavHistory(self.local_dir)
        self._sort = ("name", False)
        self._rows_cache: List[Tuple[str, int, bool, float]] = []
        self._sizes: Dict[str, int] = {}
        self._diff_names: Set[str] = set()
        self._total_bytes = 0
        self._total_count = 0
        self._scan_gen = 0
        self._filter_after_id: Optional[str] = None
        self._themed_btns: List[tk.Button] = []

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build_ui(pal)
        self.refresh()

    def _build_ui(self, pal: Dict[str, str]):
        self.hdr = tk.Frame(self, bg=pal["toolbar"], height=30)
        self.hdr.grid(row=0, column=0, sticky="ew")
        self.hdr_lbl = tk.Label(self.hdr, text=" LOCAL COMPUTER", bg=pal["toolbar"], fg=pal["fg"], font=("Segoe UI", 9, "bold"))
        self.hdr_lbl.pack(side="left", padx=(6, 8), pady=4)

        b_bm = make_flat_btn(self.hdr, "★ Bookmarks", self.on_bookmarks, bg=pal["toolbar"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        b_bm.pack(side="right", padx=(2, 6), pady=2)
        self._themed_btns.append(b_bm)
        self.drive_combo = ctk.CTkComboBox(self.hdr, values=_list_local_roots(), width=84, height=24, command=self._on_drive_select)
        self.drive_combo.set(os.path.splitdrive(self.local_dir)[0] + "\\" if sys.platform.startswith("win") else "/")
        self.drive_combo.pack(side="right", padx=4, pady=3)

        self.bar = tk.Frame(self, bg=pal["surface"])
        self.bar.grid(row=1, column=0, sticky="ew", padx=6, pady=(5, 2))
        self.bar.grid_columnconfigure(4, weight=1)
        for col_i, (lbl, cmd) in enumerate([("←", self.go_back), ("→", self.go_forward), ("Up", self.go_up), ("~", lambda: self.navigate(os.path.expanduser("~")))]):
            b = make_flat_btn(self.bar, lbl, cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=6)
            b.grid(row=0, column=col_i, padx=(0, 2))
            self._themed_btns.append(b)
        self.path_var = tk.StringVar(value=self.local_dir)
        self.path_entry = tk.Entry(self.bar, textvariable=self.path_var, bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"], relief="solid", bd=1, font=("Segoe UI", 9))
        self.path_entry.grid(row=0, column=4, sticky="ew", padx=3, ipady=3)
        self.path_entry.bind("<Return>", lambda _e: self.navigate(self.path_var.get()))
        b_ref = make_flat_btn(self.bar, "↻ Refresh", self.refresh, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        b_ref.grid(row=0, column=5, padx=(2, 0))
        self._themed_btns.append(b_ref)

        self.act = tk.Frame(self, bg=pal["surface"])
        self.act.grid(row=2, column=0, sticky="ew", padx=6, pady=(3, 5))
        make_flat_btn(self.act, "Upload →", lambda: self.on_upload(False), bg=pal["accent"], fg="#ffffff", hover=pal["accent_hover"], padx=9, bold=True).pack(side="left", padx=(0, 3))
        make_flat_btn(self.act, "Move →", lambda: self.on_upload(True), bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=7).pack(side="left", padx=(0, 4))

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

        cols = ("name", "size", "type", "modified")
        self.tree = ttk.Treeview(self.tree_wrap, columns=cols, show="headings", selectmode="extended")
        for cid, lbl, w in [("name", "Name", 220), ("size", "Size", 80), ("type", "Type", 96), ("modified", "Date modified", 128)]:
            self.tree.heading(cid, text=lbl, command=lambda c=cid: self._toggle_sort(c))
            self.tree.column(cid, width=w, anchor="e" if cid == "size" else "w")
        sb = ttk.Scrollbar(self.tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        style_treeview_tags(self.tree, self._is_dark)

        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_footer())
        self.tree.bind("<Double-1>", self._on_dbl)
        self.tree.bind("<F4>", lambda _e: self.edit_selected())
        self.tree.bind("<Shift-F4>", lambda _e: self.new_file())
        self.tree.bind("<F5>", lambda _e: self.on_upload(False))
        self.tree.bind("<F6>", lambda _e: self.on_upload(True))
        self.tree.bind("<F2>", lambda _e: self.rename_selected())
        self.tree.bind("<F7>", lambda _e: self.mkdir())
        self.tree.bind("<F9>", lambda _e: self.properties_selected())
        self.tree.bind("<Alt-Return>", lambda _e: self.properties_selected())
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())
        self.tree.bind("<BackSpace>", lambda _e: self.go_up())
        self.tree.bind("<Control-a>", lambda _e: self.select_all())
        self.tree.bind("<Button-3>", self._show_menu)
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._show_menu)

        self.footer = tk.Label(self, text="0 B of 0 B in 0 of 0", anchor="w", bg=pal["toolbar"], fg=pal["muted"], font=("Segoe UI", 8))
        self.footer.grid(row=4, column=0, sticky="ew")

    def apply_theme(self, dark: bool):
        self._is_dark = dark
        pal = get_theme(dark)
        self.configure(bg=pal["surface"], highlightbackground=pal["border"])
        self.hdr.configure(bg=pal["toolbar"])
        self.hdr_lbl.configure(bg=pal["toolbar"], fg=pal["fg"])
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
        self._render_rows()

    def _on_drive_select(self, choice: str):
        if os.path.isdir(choice):
            self.navigate(choice)

    def go_back(self):
        prev = self._history.back()
        if prev and os.path.isdir(prev):
            self._apply_dir(prev, record_history=False, sync_notify=False)

    def go_forward(self):
        nxt = self._history.forward()
        if nxt and os.path.isdir(nxt):
            self._apply_dir(nxt, record_history=False, sync_notify=False)

    def go_up(self):
        parent = os.path.dirname(self.local_dir)
        if parent and parent != self.local_dir:
            self._apply_dir(parent, record_history=True, sync_notify=True, went_up=True)

    def navigate(self, target: str, sync_notify: bool = True):
        clean = os.path.abspath(os.path.expanduser(target.strip()))
        if not os.path.isdir(clean):
            messagebox.showwarning("Invalid Local Path", f"Directory not found:\n{clean}", parent=self)
            self.path_var.set(self.local_dir)
            return
        self._apply_dir(clean, record_history=True, sync_notify=sync_notify, went_up=False)

    def _apply_dir(self, clean: str, record_history: bool, sync_notify: bool, went_up: bool = False):
        folder_name = os.path.basename(clean.rstrip("/\\"))
        self.local_dir = clean
        self._diff_names.clear()
        if record_history:
            self._history.push(clean)
        self.path_var.set(clean)
        self.refresh()
        if sync_notify:
            self.on_dir_changed(folder_name, went_up)

    def _schedule_filter(self):
        if self._filter_after_id:
            self.after_cancel(self._filter_after_id)
        self._filter_after_id = self.after(90, self._render_rows)

    def _toggle_sort(self, col: str):
        cur_col, cur_desc = self._sort
        self._sort = (col, not cur_desc) if cur_col == col else (col, False)
        self._render_rows()

    def highlight_diffs(self, names: Set[str]):
        self._diff_names = set(names)
        self._render_rows()

    def refresh(self):
        """Non-blocking background local filesystem scan so slow/large drives never hang the UI."""
        self.path_var.set(self.local_dir)
        self._scan_gen += 1
        gen = self._scan_gen
        target_dir = self.local_dir

        def _worker():
            rows: List[Tuple[str, int, bool, float]] = []
            try:
                with os.scandir(target_dir) as it:
                    for entry in it:
                        try:
                            st = entry.stat(follow_symlinks=False)
                            is_dir = entry.is_dir(follow_symlinks=False)
                            rows.append((entry.name, st.st_size, is_dir, st.st_mtime))
                        except OSError:
                            continue
                err_msg = ""
            except OSError as exc:
                err_msg = str(exc)

            def _apply():
                if gen != self._scan_gen or not self.winfo_exists():
                    return
                if err_msg:
                    self.footer.configure(text=f"Error: {err_msg}")
                    return
                self._rows_cache = rows
                self._render_rows()

            safe_after(self, _apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _render_rows(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._sizes.clear()
        query = self.filter_var.get().strip().lower()
        self.tree.insert("", "end", iid="__LOCAL_PARENT__", values=("📁 ..", "", "Parent directory", ""), tags=("dir",))

        filtered = [r for r in self._rows_cache if not (query and query not in r[0].lower())]
        sort_col, desc = self._sort
        update_sort_headings(self.tree, {"name": "Name", "size": "Size", "type": "Type", "modified": "Date modified"}, sort_col, desc)

        def _k(r):
            name, size, is_dir, mtime = r
            if sort_col == "size":
                return (size, name.lower())
            if sort_col == "type":
                return (friendly_type_label(name, is_dir), name.lower())
            if sort_col == "modified":
                return (mtime, name.lower())
            return (name.lower(),)

        ordered = sorted([r for r in filtered if r[2]], key=_k, reverse=desc) + sorted([r for r in filtered if not r[2]], key=_k, reverse=desc)
        self._total_bytes = 0
        for idx, (name, size, is_dir, mtime) in enumerate(ordered):
            dt_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))
            disp = f"📁 {name}" if is_dir else f"📄 {name}"
            sz_str = "" if is_dir else fmt_size(size)
            if not is_dir:
                self._total_bytes += size
                self._sizes[f"L::{name}"] = size
            tags = ["dir" if is_dir else ("even" if idx % 2 == 0 else "odd")]
            if name in self._diff_names:
                tags.append("diff")
            self.tree.insert("", "end", iid=f"L::{name}", values=(disp, sz_str, friendly_type_label(name, is_dir), dt_str), tags=tuple(tags))

        self._total_count = len(ordered)
        self._update_footer()

    def _update_footer(self):
        sel_iids = [i for i in self.tree.selection() if i.startswith("L::")]
        sel_bytes = sum(self._sizes.get(i, 0) for i in sel_iids)
        self.footer.configure(text=f" {format_selection_stats(sel_bytes, self._total_bytes, len(sel_iids), self._total_count)}")

    def selected_names(self) -> List[str]:
        return [i[3:] for i in self.tree.selection() if i.startswith("L::")]

    def _on_dbl(self, _evt=None):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid == "__LOCAL_PARENT__":
            self.go_up()
            return
        target = os.path.join(self.local_dir, iid[3:])
        if os.path.isdir(target):
            self.navigate(target)
        elif os.path.isfile(target):
            self.edit_selected()

    def select_all(self):
        self.tree.selection_set([i for i in self.tree.get_children() if i.startswith("L::")])
        return "break"

    def select_mask(self):
        mask = simpledialog.askstring("Select Files", "Select matching wildcard mask (e.g. *.csv, *report*):", initialvalue="*", parent=self)
        if mask is not None:
            select_by_mask(self.tree, "L::", mask, select=True)

    def deselect_mask(self):
        mask = simpledialog.askstring("Deselect Files", "Deselect matching wildcard mask:", initialvalue="*", parent=self)
        if mask is not None:
            select_by_mask(self.tree, "L::", mask, select=False)

    def invert_selection(self):
        invert_tree_selection(self.tree, "L::")

    def _popup_new_menu(self):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="New Folder (F7)...", command=self.mkdir)
        m.add_command(label="New Empty File (Shift+F4)...", command=self.new_file)
        try:
            m.tk_popup(self.winfo_rootx() + 190, self.winfo_rooty() + 86)
        finally:
            m.grab_release()

    def open_in_default_app(self):
        sel = self.selected_names()
        if len(sel) != 1:
            return
        fp = os.path.join(self.local_dir, sel[0])
        if not os.path.exists(fp):
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(fp)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", fp])
            else:
                subprocess.Popen(["xdg-open", fp])
        except OSError as exc:
            messagebox.showerror("Open Failed", str(exc), parent=self)

    def mkdir(self):
        raw = simpledialog.askstring("New Local Folder", "Folder name:", parent=self)
        if not raw:
            return
        try:
            clean = sanitize_remote_entry_name(raw.strip())
            os.makedirs(os.path.join(self.local_dir, clean), exist_ok=True)
            self.refresh()
        except Exception as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def new_file(self):
        raw = simpledialog.askstring("New Local File", "File name:", parent=self)
        if not raw:
            return
        try:
            clean = sanitize_remote_entry_name(raw.strip())
            fp = os.path.join(self.local_dir, clean)
            if os.path.exists(fp):
                messagebox.showwarning("Exists", f"'{clean}' already exists.", parent=self)
                return
            with open(fp, "w", encoding="utf-8"):
                pass
            self.refresh()
        except Exception as exc:
            messagebox.showerror("Error", str(exc), parent=self)

    def edit_selected(self):
        sel = self.selected_names()
        if len(sel) != 1:
            messagebox.showinfo("Select One File", "Select a single local text file to inspect/edit.", parent=self)
            return
        fp = os.path.join(self.local_dir, sel[0])
        if not os.path.isfile(fp):
            messagebox.showinfo("Files Only", "Select a regular file to edit.", parent=self)
            return
        try:
            max_b = 512 * 1024
            with open(fp, "rb") as fh:
                raw = fh.read(max_b + 1)
            trunc = len(raw) > max_b
            if b"\x00" in raw[:max_b]:
                messagebox.showwarning("Binary File", "Binary file cannot be opened in built-in text editor.", parent=self)
                return
            txt = raw[:max_b].decode("utf-8", errors="replace")

            def _save(new_c: str):
                with open(fp, "w", encoding="utf-8", newline="") as out:
                    out.write(new_c)
                self.on_log(f"[LOCAL] Saved file {fp}")
                self.refresh()

            RemoteEditorDialog(self, fp, txt, trunc, _save, title_prefix="Local Editor", save_label="Save Local File")
        except OSError as exc:
            messagebox.showerror("Edit Failed", str(exc), parent=self)

    def rename_selected(self):
        sel = self.selected_names()
        if len(sel) != 1:
            messagebox.showinfo("Select One Item", "Select a single local file or folder to rename.", parent=self)
            return
        old_name = sel[0]
        raw = simpledialog.askstring("Rename Local Item", f"Rename '{old_name}' to:", initialvalue=old_name, parent=self)
        if not raw or raw.strip() == old_name:
            return
        try:
            new_name = sanitize_remote_entry_name(raw.strip())
            os.replace(os.path.join(self.local_dir, old_name), os.path.join(self.local_dir, new_name))
            self.refresh()
        except Exception as exc:
            messagebox.showerror("Rename Failed", str(exc), parent=self)

    def properties_selected(self):
        sel = self.selected_names()
        if len(sel) != 1:
            messagebox.showinfo("Select One Item", "Select a single local item to inspect properties.", parent=self)
            return
        fp = os.path.join(self.local_dir, sel[0])
        try:
            st = os.stat(fp)
            is_dir = os.path.isdir(fp)
            info = types.SimpleNamespace(
                name=sel[0],
                full_path=fp,
                is_dir=is_dir,
                size=0 if is_dir else st.st_size,
                permissions=st.st_mode,
                rights_str="Directory" if is_dir else "Local File",
            )
            PropertiesDialog(self, info, on_chmod=None, on_checksum=None if is_dir else (lambda p=fp: compute_file_sha256(p)))
        except OSError as exc:
            messagebox.showerror("Properties Error", str(exc), parent=self)

    def delete_selected(self):
        sel = self.selected_names()
        if not sel:
            return
        if not messagebox.askyesno("Confirm Local Delete", f"Permanently delete {len(sel)} local item(s)?", parent=self):
            return
        for name in sel:
            p = os.path.join(self.local_dir, name)
            try:
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
            except OSError as exc:
                messagebox.showerror("Delete Error", f"{name}: {exc}", parent=self)
        self.refresh()

    def _copy(self, text: str):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.on_status(f"Copied path: {text}")

    def _show_menu(self, event: tk.Event):
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        sel = self.selected_names()
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Upload Selected → (F5)", command=lambda: self.on_upload(False))
        m.add_command(label="Upload & Delete / Move → (F6)", command=lambda: self.on_upload(True))
        m.add_command(label="Edit Text (F4)", command=self.edit_selected)
        m.add_command(label="Open with Default App", command=self.open_in_default_app)
        m.add_separator()
        m.add_command(label="New Folder (F7)...", command=self.mkdir)
        m.add_command(label="New Empty File (Shift+F4)...", command=self.new_file)
        m.add_command(label="Rename (F2)...", command=self.rename_selected)
        m.add_command(label="Properties / SHA-256 (F9)...", command=self.properties_selected)
        m.add_command(label="Delete (Del)", command=self.delete_selected)
        m.add_separator()
        target = os.path.join(self.local_dir, sel[0]) if len(sel) == 1 else self.local_dir
        m.add_command(label="Copy Local Path", command=lambda p=target: self._copy(p))
        m.add_command(label="Refresh", command=self.refresh)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
