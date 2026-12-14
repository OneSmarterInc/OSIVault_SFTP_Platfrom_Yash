"""
WinSCP-Style Dual-Pane File Explorer Coordinator (Zero-Lag PanedWindow + Per-Task Session Affinity).
Composes modular LocalPane + RemotePane with:
  - Draggable horizontal PanedWindow splitter
  - Recursive Folder Upload & Download (symlink-safe + safe_local_join + session-bound tasks)
  - Move Transfers (Upload & Delete / Download & Delete after SHA-256 verification)
  - Synchronized Browsing + Live Pane Diff Highlighting (Shift+F2) + Synchronize Preview
"""

import os
import posixpath
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Callable, List, Optional

from ..core.preferences import DirectoryBookmark, PreferencesStore
from ..core.sftp_engine import RemoteEntry, SFTPClientSession
from ..core.transfer_queue import TransferQueue
from ..security.path_guard import safe_local_join, sanitize_remote_path
from .dialogs import SyncPreviewDialog
from .file_pane_base import get_theme, safe_after
from .local_pane import LocalPane
from .remote_pane import RemotePane
from .winscp_dialogs import BookmarksDialog, FindFilesDialog


class DualPaneSession(tk.Frame):
    """Represents one SFTP session tab hosting LocalPane + RemotePane with draggable sash."""

    def __init__(
        self,
        parent: tk.Misc,
        session: SFTPClientSession,
        transfer_queue: TransferQueue,
        prefs_store: PreferencesStore,
        local_dir: Optional[str] = None,
        remote_dir: str = "/",
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        is_dark: bool = True,
    ):
        pal = get_theme(is_dark)
        super().__init__(parent, bg=pal["bg"])
        self.session = session
        self.queue = transfer_queue
        self.prefs = prefs_store
        self.on_log = on_log or (lambda _m: None)
        self.on_status = on_status or (lambda _m: None)
        self.sync_browsing = False
        self._sync_guard = False

        self.paned = tk.PanedWindow(self, orient=tk.HORIZONTAL, bg=pal["bg"], sashwidth=5, sashrelief="flat", bd=0)
        self.paned.pack(fill="both", expand=True)

        self.local_pane = LocalPane(
            self.paned,
            initial_dir=local_dir or os.path.expanduser("~"),
            on_upload=lambda mv: self.upload_selected(move_source=mv),
            on_bookmarks=self.open_bookmarks,
            on_dir_changed=self._on_local_nav_sync,
            on_status=self.on_status,
            on_log=self.on_log,
            is_dark=is_dark,
        )
        self.remote_pane = RemotePane(
            self.paned,
            session=session,
            initial_dir=remote_dir,
            on_download=lambda mv: self.download_selected(move_source=mv),
            on_find_files=self.open_find_files,
            on_bookmarks=self.open_bookmarks,
            on_dir_changed=self._on_remote_nav_sync,
            on_status=self.on_status,
            on_log=self.on_log,
            is_dark=is_dark,
        )
        self.paned.add(self.local_pane, stretch="always", minsize=360)
        self.paned.add(self.remote_pane, stretch="always", minsize=360)

    def apply_theme(self, dark: bool):
        pal = get_theme(dark)
        self.configure(bg=pal["bg"])
        self.paned.configure(bg=pal["bg"])
        self.local_pane.apply_theme(dark)
        self.remote_pane.apply_theme(dark)

    @property
    def local_dir(self) -> str:
        return self.local_pane.local_dir

    @property
    def remote_dir(self) -> str:
        return self.remote_pane.remote_dir

    def refresh_local(self):
        self.local_pane.refresh()

    def refresh_remote(self):
        self.remote_pane.refresh()

    # ------------------------------------------------------------------
    # SYNCHRONIZED BROWSING, COMPARE HIGHLIGHT & BOOKMARKS
    # ------------------------------------------------------------------
    def _on_local_nav_sync(self, folder_name: str, went_up: bool):
        if not self.sync_browsing or self._sync_guard or not self.session.is_connected:
            return
        self._sync_guard = True
        try:
            if went_up:
                self.remote_pane.go_up()
            elif folder_name and self.remote_pane.has_child_dir(folder_name):
                self.remote_pane.navigate(posixpath.join(self.remote_dir, folder_name), sync_notify=False)
        finally:
            self._sync_guard = False

    def _on_remote_nav_sync(self, folder_name: str, went_up: bool):
        if not self.sync_browsing or self._sync_guard:
            return
        self._sync_guard = True
        try:
            if went_up:
                self.local_pane.go_up()
            elif folder_name:
                cand = os.path.join(self.local_dir, folder_name)
                if os.path.isdir(cand):
                    self.local_pane.navigate(cand, sync_notify=False)
        finally:
            self._sync_guard = False

    def open_bookmarks(self):
        def _apply(bm: DirectoryBookmark):
            if os.path.isdir(bm.local_dir):
                self.local_pane.navigate(bm.local_dir, sync_notify=False)
            if self.session.is_connected:
                self.remote_pane.navigate(bm.remote_dir, sync_notify=False)
            self.on_status(f"Opened bookmark '{bm.name}'")

        BookmarksDialog(self, self.prefs, self.local_dir, self.remote_dir, _apply)

    def open_find_files(self):
        if not self.session.is_connected:
            messagebox.showinfo("Not Connected", "Connect to an SFTP server first.", parent=self)
            return
        FindFilesDialog(
            self,
            self.session,
            self.remote_dir,
            on_navigate=lambda p: self.remote_pane.navigate(p, sync_notify=False),
            on_download_entries=self._enqueue_found_downloads,
        )

    def _enqueue_found_downloads(self, entries: List[RemoteEntry]):
        for ent in entries:
            if not ent.is_dir and not ent.is_link:
                self.queue.enqueue_download(ent.full_path, self.local_dir, ent.name, ent.size, session=self.session)
        self.on_status(f"Queued {len(entries)} found file(s) for verified download.")

    def compare_highlight_panes(self):
        """WinSCP Shift+F2: highlights newer/missing files directly inside both panes."""
        if not self.session.is_connected:
            messagebox.showinfo("Not Connected", "Connect to an SFTP server first.", parent=self)
            return
        ldir, rdir = self.local_dir, self.remote_dir

        def _w():
            try:
                diff = self.session.compare_directories(ldir, rdir)
                up_names = {x["name"] for x in diff["to_upload"]}
                dl_names = {x["name"] for x in diff["to_download"]}

                def _apply():
                    self.local_pane.highlight_diffs(up_names)
                    self.remote_pane.highlight_diffs(dl_names)
                    self.on_status(
                        f"Compare complete: {len(up_names)} newer/missing locally, {len(dl_names)} missing from server."
                    )

                safe_after(self, _apply)
            except Exception as exc:
                safe_after(self, lambda e=exc: messagebox.showerror("Compare Error", str(e), parent=self))

        threading.Thread(target=_w, daemon=True).start()

    # ------------------------------------------------------------------
    # RECURSIVE UPLOAD / DOWNLOAD / MOVE / COMPARE & SYNC
    # ------------------------------------------------------------------
    def upload_selected(self, move_source: bool = False):
        if not self.session.is_connected:
            messagebox.showinfo("Not Connected", "Connect to an SFTP server first.", parent=self)
            return
        names = self.local_pane.selected_names()
        if not names:
            messagebox.showinfo("Select Items", "Select one or more local files or folders to upload.", parent=self)
            return
        if move_source and not messagebox.askyesno(
            "Upload & Delete Source",
            f"Upload and permanently delete {len(names)} selected local item(s) after SHA-256 verification?",
            parent=self,
        ):
            return

        base_local, base_remote = self.local_dir, self.remote_dir
        direct_files, selected_dirs = [], []
        for name in names:
            full = os.path.join(base_local, name)
            if os.path.islink(full):
                self.on_log(f"[SEC] Skipped symlink during upload: {name}")
                continue
            if os.path.isfile(full):
                direct_files.append((full, base_remote, name, os.path.getsize(full)))
            elif os.path.isdir(full):
                selected_dirs.append((name, full))

        if not direct_files and not selected_dirs:
            messagebox.showinfo("No Regular Items", "Select regular files or folders to upload.", parent=self)
            return
        if not selected_dirs:
            for lf, rdir, fname, sz in direct_files:
                self.queue.enqueue_upload(lf, rdir, fname, sz, move_source=move_source, session=self.session)
            self.on_status(f"Queued {len(direct_files)} file(s) for {'Move' if move_source else 'Upload'}...")
            return

        self.on_status("Creating remote directory tree for folder upload...")

        def _worker():
            tasks = list(direct_files)
            try:
                for dir_name, dir_full in selected_dirs:
                    self.session.ensure_remote_dirs(sanitize_remote_path(posixpath.join(base_remote, dir_name)))
                    for root, dirs, files in os.walk(dir_full, topdown=True, followlinks=False):
                        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
                        rel = os.path.relpath(root, dir_full)
                        parts = [dir_name] if rel == "." else [dir_name] + rel.split(os.sep)
                        rdir = sanitize_remote_path(posixpath.join(base_remote, *parts))
                        self.session.ensure_remote_dirs(rdir)
                        for fn in files:
                            lf = os.path.join(root, fn)
                            if not os.path.islink(lf) and os.path.isfile(lf):
                                tasks.append((lf, rdir, fn, os.path.getsize(lf)))

                def _done():
                    for lf, rdir, fname, sz in tasks:
                        self.queue.enqueue_upload(lf, rdir, fname, sz, move_source=move_source, session=self.session)
                    self.on_status(f"Queued {len(tasks)} file(s) across {len(selected_dirs)} folder(s).")
                    self.refresh_remote()

                safe_after(self, _done)
            except Exception as exc:
                safe_after(self, lambda e=exc: messagebox.showerror("Upload Prep Error", str(e), parent=self))

        threading.Thread(target=_worker, daemon=True).start()

    def download_selected(self, move_source: bool = False):
        if not self.session.is_connected:
            return
        entries = self.remote_pane.selected_entries()
        if not entries:
            messagebox.showinfo("Select Remote Items", "Select one or more remote files or folders to download.", parent=self)
            return
        if move_source and not messagebox.askyesno(
            "Download & Delete Remote",
            f"Download and delete {len(entries)} remote item(s) from vault after SHA-256 verification?",
            parent=self,
        ):
            return

        base_local = self.local_dir
        direct_files, selected_dirs = [], []
        for e in entries:
            if e.is_link:
                self.on_log(f"[SEC] Skipped remote symlink: {e.name}")
                continue
            if e.is_dir:
                selected_dirs.append(e)
            else:
                direct_files.append((e.full_path, base_local, e.name, e.size))

        if not direct_files and not selected_dirs:
            messagebox.showinfo("No Downloadable Items", "Select regular files or folders to download.", parent=self)
            return
        if not selected_dirs:
            for rpath, ldir, fname, sz in direct_files:
                self.queue.enqueue_download(rpath, ldir, fname, sz, move_source=move_source, session=self.session)
            self.on_status(f"Queued {len(direct_files)} file(s) for {'Move' if move_source else 'Download'}...")
            return

        self.on_status("Scanning remote directory hierarchy for verified download...")

        def _worker():
            tasks = list(direct_files)
            try:
                for d_ent in selected_dirs:
                    os.makedirs(safe_local_join(base_local, d_ent.name), exist_ok=True)
                    rel_dirs, rel_files = self.session.walk_remote_tree(d_ent.full_path)
                    for rparts in rel_dirs:
                        os.makedirs(safe_local_join(base_local, d_ent.name, *rparts), exist_ok=True)
                    for rfile, rparts, sz in rel_files:
                        ldir = safe_local_join(base_local, d_ent.name, *rparts[:-1])
                        os.makedirs(ldir, exist_ok=True)
                        tasks.append((rfile, ldir, rparts[-1], sz))

                def _done():
                    for rpath, ldir, fname, sz in tasks:
                        self.queue.enqueue_download(rpath, ldir, fname, sz, move_source=move_source, session=self.session)
                    self.on_status(f"Queued {len(tasks)} file(s) across {len(selected_dirs)} folder(s).")
                    self.refresh_local()

                safe_after(self, _done)
            except Exception as exc:
                safe_after(self, lambda e=exc: messagebox.showerror("Download Scan Error", str(e), parent=self))

        threading.Thread(target=_worker, daemon=True).start()

    def compare_and_sync(self):
        if not self.session.is_connected:
            messagebox.showinfo("Not Connected", "Connect to an SFTP server first.", parent=self)
            return
        ldir, rdir = self.local_dir, self.remote_dir

        def _w():
            try:
                diff = self.session.compare_directories(ldir, rdir)
                safe_after(
                    self,
                    lambda: SyncPreviewDialog(
                        self,
                        ldir,
                        rdir,
                        diff,
                        on_sync_upload=lambda names: self._sync_upload(ldir, rdir, names),
                        on_sync_download=lambda names: self._sync_download(ldir, names),
                    ),
                )
            except Exception as exc:
                safe_after(self, lambda e=exc: messagebox.showerror("Sync Compare Error", str(e), parent=self))

        threading.Thread(target=_w, daemon=True).start()

    def _sync_upload(self, ldir: str, rdir: str, names: List[str]):
        for n in names:
            p = os.path.join(ldir, n)
            if os.path.isfile(p):
                self.queue.enqueue_upload(p, rdir, n, os.path.getsize(p), session=self.session)

    def _sync_download(self, ldir: str, names: List[str]):
        for n in names:
            ent = self.remote_pane.entry_by_name(n)
            if ent and not ent.is_dir:
                self.queue.enqueue_download(ent.full_path, ldir, n, ent.size, session=self.session)
