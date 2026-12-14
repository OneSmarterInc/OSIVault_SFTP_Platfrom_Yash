"""
OneSmarter Secure SFTP Desktop Client — Main Enterprise Application Shell.
Zero-lag WinSCP-grade dual-pane SFTP client with:
  - Native Menu Bar (Session / Mark / Files / Commands / Tabs / Options / Remote / Help)
  - Instant (<2ms) Session Tab Strip with inline close (×) & Duplicate Tab
  - Draggable Vertical & Horizontal Splitters (PanedWindow)
  - Coalesced 10Hz Transfer Queue Refresh + Per-Task Session Affinity
  - Thread-safe Overwrite Prompt ('ask'), Strict TOFU Host-Key & MFA Auth
"""

import os
import sys
import time
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from typing import Dict, List, Optional, Tuple
import customtkinter as ctk

from .. import __version__
from ..core.audit_logger import ClientAuditLogger
from ..core.preferences import OVERWRITE_MODES, PreferencesStore, TransferSettings
from ..core.profile_store import ConnectionProfile, ProfileStore
from ..core.sftp_engine import AuthChallengeCancelled, SFTPClientSession
from ..core.transfer_queue import TransferQueue, TransferStatus, TransferTask
from ..security.host_keys import HostKeyManager, HostKeyMismatchError, HostVerificationResult
from .dialogs import (
    AuditDialog,
    AuthChallengeDialog,
    HostKeyTrustDialog,
    KnownHostsDialog,
    SiteManagerDialog,
)
from .dual_pane import DualPaneSession
from .file_pane_base import get_theme, make_flat_btn, safe_after
from .queue_panel import QueuePanel
from .winscp_dialogs import HelpShortcutsDialog, OverwritePromptDialog, TransferSettingsDialog


class OneSmarterSFTPApp(ctk.CTk):
    """Main Enterprise Desktop Window for OneSmarter Secure SFTP Client."""

    def __init__(self):
        super().__init__()
        self._ui_dark = True
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(f"OneSmarter Secure SFTP Client v{__version__} — Zero-Trust File Transfer")
        self.geometry("1340x840")
        self.minsize(1020, 640)
        self._apply_app_icon()

        self.audit = ClientAuditLogger()
        self.host_keys = HostKeyManager()
        self.profile_store = ProfileStore()
        self.prefs = PreferencesStore()
        self.transfer_settings: TransferSettings = self.prefs.get_settings()

        self._sessions: Dict[str, DualPaneSession] = {}
        self._tab_order: List[str] = []
        self._tab_profiles: Dict[str, ConnectionProfile] = {}
        self._tab_connected_at: Dict[str, float] = {}
        self._tab_last_pw: Dict[str, Optional[str]] = {}
        self._active_tab_name: str = ""
        self._queue_visible = True
        self._queue_refresh_pending = False
        self._themed_btns: List[tk.Button] = []

        self._configure_ttk_styles()
        self._build_menubar()
        self._build_topbar()
        self._build_workspace()
        self._build_statusbar()
        self._bind_shortcuts()

        self.transfer_queue = TransferQueue(
            session_getter=self._current_sftp_session,
            max_workers=self.transfer_settings.max_workers,
            on_update=self._on_queue_update,
            settings_getter=lambda: self.transfer_settings,
            overwrite_prompt=self._prompt_overwrite_sync,
        )

        self._create_tab("Local Workspace", ConnectionProfile(id="quick", name="Quick Session", host="127.0.0.1", port=2222))
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(1000, self._tick_session_clock)

    def _configure_ttk_styles(self):
        pal = get_theme(self._ui_dark)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=pal["tree_bg"],
            foreground=pal["fg"],
            fieldbackground=pal["tree_bg"],
            rowheight=23,
            borderwidth=0,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=pal["toolbar"],
            foreground=pal["fg"],
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Treeview", background=[("selected", pal["accent"])], foreground=[("selected", "#ffffff")])
        style.map("Treeview.Heading", background=[("active", pal["btn_hover"])])

    # ------------------------------------------------------------------
    # WINSCP-STYLE NATIVE MENU BAR
    # ------------------------------------------------------------------
    def _build_menubar(self):
        bar = tk.Menu(self)

        m_sess = tk.Menu(bar, tearoff=0)
        m_sess.add_command(label="Site Manager...", command=self._open_site_manager)
        m_sess.add_command(label="New Tab (Ctrl+T)", command=self._add_blank_tab)
        m_sess.add_command(label="Duplicate Current Tab", command=self._duplicate_active_tab)
        m_sess.add_command(label="Reconnect Active Tab", command=self._reconnect_active)
        m_sess.add_command(label="Disconnect Active Session", command=self._disconnect_active)
        m_sess.add_command(label="Close Tab (Ctrl+W)", command=self._close_active_tab)
        m_sess.add_separator()
        m_sess.add_command(label="Exit", command=self._on_close)
        bar.add_cascade(label="Session", menu=m_sess)

        m_mark = tk.Menu(bar, tearoff=0)
        m_mark.add_command(label="Select All (Local)", command=lambda: self._with_pane(lambda p: p.local_pane.select_all()))
        m_mark.add_command(label="Select Mask (Local +)", command=lambda: self._with_pane(lambda p: p.local_pane.select_mask()))
        m_mark.add_command(label="Invert Selection (Local)", command=lambda: self._with_pane(lambda p: p.local_pane.invert_selection()))
        m_mark.add_separator()
        m_mark.add_command(label="Select All (Remote)", command=lambda: self._with_pane(lambda p: p.remote_pane.select_all()))
        m_mark.add_command(label="Select Mask (Remote +)", command=lambda: self._with_pane(lambda p: p.remote_pane.select_mask()))
        m_mark.add_command(label="Invert Selection (Remote)", command=lambda: self._with_pane(lambda p: p.remote_pane.invert_selection()))
        bar.add_cascade(label="Mark", menu=m_mark)

        m_files = tk.Menu(bar, tearoff=0)
        m_files.add_command(label="Upload Selected → (F5)", command=lambda: self._with_pane(lambda p: p.upload_selected(False)))
        m_files.add_command(label="Upload & Delete / Move → (F6)", command=lambda: self._with_pane(lambda p: p.upload_selected(True)))
        m_files.add_command(label="← Download Selected (F5)", command=lambda: self._with_pane(lambda p: p.download_selected(False)))
        m_files.add_command(label="← Download & Delete / Move (F6)", command=lambda: self._with_pane(lambda p: p.download_selected(True)))
        m_files.add_separator()
        m_files.add_command(label="Duplicate Remote File...", command=lambda: self._with_pane(lambda p: p.remote_pane.duplicate_selected()))
        m_files.add_command(label="Remote Properties / SHA-256 (F9)...", command=lambda: self._with_pane(lambda p: p.remote_pane.properties_selected()))
        bar.add_cascade(label="Files", menu=m_files)

        m_cmd = tk.Menu(bar, tearoff=0)
        m_cmd.add_command(label="Compare Directories (Shift+F2)", command=self._compare_highlight)
        m_cmd.add_command(label="Synchronize Preview...", command=self._run_synchronize)
        m_cmd.add_command(label="Toggle Synchronized Browsing", command=self._toggle_sync_browsing)
        m_cmd.add_command(label="Find Remote Files (Ctrl+F)...", command=self._open_find_files)
        m_cmd.add_command(label="Directory Bookmarks (★)...", command=lambda: self._with_pane(lambda p: p.open_bookmarks()))
        bar.add_cascade(label="Commands", menu=m_cmd)

        m_tabs = tk.Menu(bar, tearoff=0)
        m_tabs.add_command(label="+ New Tab (Ctrl+T)", command=self._add_blank_tab)
        m_tabs.add_command(label="Duplicate Tab", command=self._duplicate_active_tab)
        m_tabs.add_command(label="Close Tab (Ctrl+W)", command=self._close_active_tab)
        bar.add_cascade(label="Tabs", menu=m_tabs)

        m_opt = tk.Menu(bar, tearoff=0)
        m_opt.add_command(label="Transfer Settings & Speed Limit...", command=self._open_transfer_settings)
        m_opt.add_command(label="Trusted SSH Hosts (known_hosts)...", command=lambda: KnownHostsDialog(self, self.host_keys))
        m_opt.add_command(label="Audit Ledger (SHA-256)...", command=lambda: AuditDialog(self, self.audit))
        m_opt.add_separator()
        m_opt.add_command(label="Toggle Dark / Light Theme", command=self._toggle_theme)
        m_opt.add_command(label="Show / Hide Transfer Queue", command=self._toggle_queue_panel)
        bar.add_cascade(label="Options", menu=m_opt)

        m_rem = tk.Menu(bar, tearoff=0)
        m_rem.add_command(label="Go to Remote Root /", command=lambda: self._with_pane(lambda p: p.remote_pane.navigate("/")))
        m_rem.add_command(label="Go to Remote Path...", command=self._prompt_remote_goto)
        m_rem.add_command(label="Refresh Active Panes (Ctrl+R)", command=self._refresh_active_panes)
        bar.add_cascade(label="Remote", menu=m_rem)

        m_help = tk.Menu(bar, tearoff=0)
        m_help.add_command(label="Keyboard Shortcuts & Security (F1)", command=lambda: HelpShortcutsDialog(self))
        m_help.add_command(
            label="About OneSmarter SFTP Client",
            command=lambda: messagebox.showinfo(
                "About OneSmarter Secure SFTP Client",
                f"OneSmarter Secure SFTP Client v{__version__}\nhttps://www.onesmarter.com/\n\nEnterprise WinSCP-Class Dual-Pane SFTP Client.",
                parent=self,
            ),
        )
        bar.add_cascade(label="Help", menu=m_help)
        self.configure(menu=bar)

    # ------------------------------------------------------------------
    # ENTERPRISE HEADER, QUICK CONNECT & COMMAND BAR
    # ------------------------------------------------------------------
    def _build_topbar(self):
        pal = get_theme(self._ui_dark)
        self.hdr = tk.Frame(self, bg=pal["tab_bar"], height=44)
        self.hdr.pack(fill="x")

        brand = tk.Frame(self.hdr, bg=pal["tab_bar"])
        brand.pack(side="left", padx=12, pady=6)
        self.brand_title = tk.Label(brand, text="🛡 OneSmarter SFTP", bg=pal["tab_bar"], fg="#818cf8" if self._ui_dark else "#4338ca", font=("Segoe UI", 13, "bold"))
        self.brand_title.pack(side="left")
        self.brand_sub = tk.Label(brand, text="ZERO-TRUST ENTERPRISE GATEWAY", bg=pal["tab_bar"], fg=pal["muted"], font=("Segoe UI", 8, "bold"))
        self.brand_sub.pack(side="left", padx=(10, 0), pady=(2, 0))

        actions = tk.Frame(self.hdr, bg=pal["tab_bar"])
        actions.pack(side="right", padx=10, pady=6)
        make_flat_btn(actions, "Site Manager", self._open_site_manager, bg=pal["accent"], fg="#ffffff", hover=pal["accent_hover"], padx=10, bold=True).pack(side="left", padx=3)
        for txt, cmd in [
            ("Trusted Hosts", lambda: KnownHostsDialog(self, self.host_keys)),
            ("Audit Ledger", lambda: AuditDialog(self, self.audit)),
        ]:
            b = make_flat_btn(actions, txt, cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=9)
            b.pack(side="left", padx=2)
            self._themed_btns.append(b)
        self.theme_btn = make_flat_btn(actions, "☀ Light", self._toggle_theme, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=9)
        self.theme_btn.pack(side="left", padx=2)
        self._themed_btns.append(self.theme_btn)

        # Quick Connect Bar
        self.qc = tk.Frame(self, bg=pal["toolbar"], highlightbackground=pal["border"], highlightthickness=1)
        self.qc.pack(fill="x", padx=8, pady=(6, 2))
        self._qc_labels: List[tk.Label] = []
        self._qc_entries: List[tk.Entry] = []

        def _qfield(lbl_txt: str, default_val: str = "", width: int = 16, show: str = "") -> tk.Entry:
            lb = tk.Label(self.qc, text=lbl_txt, bg=pal["toolbar"], fg=pal["muted"], font=("Segoe UI", 8, "bold"))
            lb.pack(side="left", padx=(8, 3), pady=5)
            self._qc_labels.append(lb)
            ent = tk.Entry(self.qc, width=width, show=show, bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"], relief="solid", bd=1, font=("Segoe UI", 9))
            if default_val:
                ent.insert(0, default_val)
            ent.pack(side="left", padx=2, ipady=3)
            ent.bind("<Return>", lambda _e: self._quick_connect())
            self._qc_entries.append(ent)
            return ent

        self.qc_host = _qfield("Host:", "127.0.0.1", 16)
        self.qc_port = _qfield("Port:", "2222", 6)
        self.qc_user = _qfield("User:", "", 15)
        self.qc_pass = _qfield("Password:", "", 15, show="•")
        self.qc_otp = _qfield("2FA OTP:", "", 9)
        self.qc_key_path = ""

        b_key = make_flat_btn(self.qc, "🔑 SSH Key", self._pick_qc_key, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        b_key.pack(side="left", padx=(8, 3), pady=4)
        self._themed_btns.append(b_key)
        make_flat_btn(self.qc, "Connect", self._quick_connect, bg=pal["green"], fg="#ffffff", hover=pal["green_hover"], padx=11, bold=True).pack(side="left", padx=3, pady=4)
        make_flat_btn(self.qc, "Reconnect", self._reconnect_active, bg="#0284c7", fg="#ffffff", hover="#0369a1", padx=9).pack(side="left", padx=2, pady=4)
        make_flat_btn(self.qc, "Disconnect", self._disconnect_active, bg=pal["danger"], fg="#ffffff", hover=pal["danger_hover"], padx=9).pack(side="left", padx=(2, 8), pady=4)

        # WinSCP Command Strip
        self.cmd_bar = tk.Frame(self, bg=pal["surface"], highlightbackground=pal["border"], highlightthickness=1)
        self.cmd_bar.pack(fill="x", padx=8, pady=(0, 3))
        make_flat_btn(self.cmd_bar, "⇄ Synchronize", self._run_synchronize, bg=pal["accent"], fg="#ffffff", hover=pal["accent_hover"], padx=9, bold=True).pack(side="left", padx=(6, 3), pady=4)
        for txt, cmd in [
            ("⇔ Compare Diffs", self._compare_highlight),
            ("🔍 Find Files", self._open_find_files),
            ("★ Bookmarks", lambda: self._with_pane(lambda p: p.open_bookmarks())),
            ("↻ Refresh All", self._refresh_active_panes),
        ]:
            b = make_flat_btn(self.cmd_bar, txt, cmd, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
            b.pack(side="left", padx=2, pady=4)
            self._themed_btns.append(b)

        self.sync_browsing_btn = make_flat_btn(self.cmd_bar, "Sync Browsing: OFF", self._toggle_sync_browsing, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        self.sync_browsing_btn.pack(side="left", padx=4, pady=4)

        self.queue_toggle_btn = make_flat_btn(self.cmd_bar, "Queue ▼", self._toggle_queue_panel, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        self.queue_toggle_btn.pack(side="right", padx=(3, 6), pady=4)
        self._themed_btns.append(self.queue_toggle_btn)

        b_set = make_flat_btn(self.cmd_bar, "⚙ Settings...", self._open_transfer_settings, bg=pal["btn_bg"], fg=pal["btn_fg"], hover=pal["btn_hover"], padx=8)
        b_set.pack(side="right", padx=2, pady=4)
        self._themed_btns.append(b_set)

        self.ov_var = tk.StringVar(value=self.transfer_settings.overwrite_mode)
        self.ov_menu = ctk.CTkOptionMenu(self.cmd_bar, variable=self.ov_var, width=118, height=24, values=list(OVERWRITE_MODES), command=self._on_quick_overwrite)
        self.ov_menu.pack(side="right", padx=4, pady=4)
        self.ov_lbl = tk.Label(self.cmd_bar, text="Overwrite Policy:", bg=pal["surface"], fg=pal["muted"], font=("Segoe UI", 8, "bold"))
        self.ov_lbl.pack(side="right", padx=(6, 2), pady=4)

    # ------------------------------------------------------------------
    # INSTANT SESSION TAB STRIP + PANED WORKSPACE
    # ------------------------------------------------------------------
    def _build_workspace(self):
        pal = get_theme(self._ui_dark)
        self.v_paned = tk.PanedWindow(self, orient=tk.VERTICAL, bg=pal["bg"], sashwidth=5, sashrelief="flat", bd=0)
        self.v_paned.pack(fill="both", expand=True, padx=8, pady=2)

        self.top_area = tk.Frame(self.v_paned, bg=pal["bg"])
        self.tab_strip = tk.Frame(self.top_area, bg=pal["tab_bar"], height=30)
        self.tab_strip.pack(fill="x")
        self.tab_chips_wrap = tk.Frame(self.tab_strip, bg=pal["tab_bar"])
        self.tab_chips_wrap.pack(side="left", fill="y")

        b_new = make_flat_btn(self.tab_strip, "+ New Tab", self._add_blank_tab, bg=pal["tab_bar"], fg=pal["muted"], hover=pal["btn_hover"], padx=9, pady=4, bold=True)
        b_new.pack(side="left", padx=2)
        self._themed_btns.append(b_new)
        b_dup = make_flat_btn(self.tab_strip, "⧉ Duplicate", self._duplicate_active_tab, bg=pal["tab_bar"], fg=pal["muted"], hover=pal["btn_hover"], padx=8, pady=4)
        b_dup.pack(side="left", padx=2)
        self._themed_btns.append(b_dup)

        self.pane_host = tk.Frame(self.top_area, bg=pal["bg"])
        self.pane_host.pack(fill="both", expand=True)

        self.queue_panel = QueuePanel(self.v_paned, queue_getter=lambda: getattr(self, "transfer_queue", None), is_dark=self._ui_dark)
        self.v_paned.add(self.top_area, stretch="always", minsize=340)
        self.v_paned.add(self.queue_panel, stretch="never", minsize=145, height=190)

    def _build_statusbar(self):
        pal = get_theme(self._ui_dark)
        self.sb = tk.Frame(self, bg=pal["tab_bar"], height=26)
        self.sb.pack(fill="x", side="bottom")
        self.status_label = tk.Label(self.sb, text=" Ready • Strict TOFU Host-Key & Path Traversal Protection Active", bg=pal["tab_bar"], fg=pal["fg"], font=("Segoe UI", 8))
        self.status_label.pack(side="left", padx=10, pady=4)
        self.timer_label = tk.Label(self.sb, text="00:00:00", bg=pal["tab_bar"], fg=pal["muted"], font=("Consolas", 9))
        self.timer_label.pack(side="right", padx=(6, 12), pady=4)
        self.crypto_label = tk.Label(self.sb, text="SFTP-v3 • 🔒 Disconnected", bg=pal["tab_bar"], fg="#10b981", font=("Consolas", 9, "bold"))
        self.crypto_label.pack(side="right", padx=8, pady=4)

    def _bind_shortcuts(self):
        self.bind("<Control-t>", lambda _e: self._add_blank_tab())
        self.bind("<Control-w>", lambda _e: self._close_active_tab())
        self.bind("<Control-f>", lambda _e: self._open_find_files())
        self.bind("<Control-r>", lambda _e: self._refresh_active_panes())
        self.bind("<Shift-F2>", lambda _e: self._compare_highlight())
        self.bind("<F1>", lambda _e: HelpShortcutsDialog(self))

    # ------------------------------------------------------------------
    # INSTANT (<2ms) TAB SWITCHING & LIFECYCLE
    # ------------------------------------------------------------------
    def _render_tab_strip(self):
        pal = get_theme(self._ui_dark)
        for child in self.tab_chips_wrap.winfo_children():
            child.destroy()

        for name in self._tab_order:
            is_active = name == self._active_tab_name
            bg = pal["tab_active"] if is_active else pal["tab_idle"]
            fg = "#ffffff" if (is_active and self._ui_dark) else (pal["fg"] if is_active else pal["muted"])
            pane = self._sessions.get(name)
            dot = "● " if (pane and pane.session.is_connected) else ""

            chip = tk.Frame(self.tab_chips_wrap, bg=bg, highlightbackground=pal["accent"] if is_active else pal["border"], highlightthickness=1)
            chip.pack(side="left", padx=(2, 0), pady=(3, 0), fill="y")

            lbl = tk.Label(chip, text=f"{dot}{name}", bg=bg, fg=fg, padx=9, pady=4, cursor="hand2", font=("Segoe UI", 9, "bold" if is_active else "normal"))
            lbl.pack(side="left")
            lbl.bind("<Button-1>", lambda _e, n=name: self._select_tab(n))

            cls_btn = tk.Label(chip, text="×", bg=bg, fg=pal["muted"], padx=6, pady=4, cursor="hand2", font=("Segoe UI", 9, "bold"))
            cls_btn.pack(side="left")
            cls_btn.bind("<Button-1>", lambda _e, n=name: self._close_tab_by_name(n))
            cls_btn.bind("<Enter>", lambda _e, b=cls_btn: b.configure(fg="#ef4444"))
            cls_btn.bind("<Leave>", lambda _e, b=cls_btn, c=pal["muted"]: b.configure(fg=c))

    def _select_tab(self, name: str):
        if name not in self._sessions or name == self._active_tab_name:
            return
        old = self._sessions.get(self._active_tab_name)
        if old:
            old.pack_forget()
        new_pane = self._sessions[name]
        new_pane.pack(fill="both", expand=True)
        self._active_tab_name = name
        self._render_tab_strip()
        self._refresh_tab_chrome()

    def _apply_app_icon(self):
        base_dir = getattr(sys, "_MEIPASS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "packaging")))
        ico_path = os.path.join(base_dir, "onesmarter.ico")
        png_path = os.path.join(base_dir, "onesmarter.png")
        if not os.path.exists(ico_path):
            pkg_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "packaging"))
            ico_path = os.path.join(pkg_dir, "onesmarter.ico")
            png_path = os.path.join(pkg_dir, "onesmarter.png")
        try:
            if sys.platform.startswith("win") and os.path.exists(ico_path):
                self.iconbitmap(ico_path)
            elif os.path.exists(png_path):
                self._app_icon_img = tk.PhotoImage(file=png_path)
                self.iconphoto(True, self._app_icon_img)
        except Exception:
            pass

    def _create_tab(self, title: str, profile: ConnectionProfile) -> DualPaneSession:
        unique_title = title
        idx = 2
        while unique_title in self._sessions:
            unique_title = f"{title} ({idx})"
            idx += 1

        old = self._sessions.get(self._active_tab_name)
        if old:
            old.pack_forget()

        session = SFTPClientSession(host=profile.host, port=profile.port, username=profile.username, host_key_mgr=self.host_keys, audit_logger=self.audit)
        pane = DualPaneSession(
            self.pane_host,
            session=session,
            transfer_queue=self.transfer_queue,
            prefs_store=self.prefs,
            local_dir=profile.local_dir,
            remote_dir=profile.remote_dir,
            on_log=self._append_console_log,
            on_status=lambda m: self.status_label.configure(text=f" {m}"),
            is_dark=self._ui_dark,
        )
        pane.pack(fill="both", expand=True)
        self._sessions[unique_title] = pane
        self._tab_order.append(unique_title)
        self._tab_profiles[unique_title] = profile
        self._active_tab_name = unique_title
        self._render_tab_strip()
        self._refresh_tab_chrome()
        return pane

    def _current_pane(self) -> Optional[DualPaneSession]:
        return self._sessions.get(self._active_tab_name)

    def _current_sftp_session(self) -> Optional[SFTPClientSession]:
        pane = self._current_pane()
        return pane.session if pane else None

    def _with_pane(self, fn):
        pane = self._current_pane()
        if pane:
            fn(pane)

    def _add_blank_tab(self):
        self._create_tab("New Tab", ConnectionProfile(id="tab", name="Quick Session", host="127.0.0.1", port=2222))

    def _duplicate_active_tab(self):
        name = self._active_tab_name
        pane = self._current_pane()
        prof = self._tab_profiles.get(name)
        if not pane or not prof:
            return
        clone = ConnectionProfile(
            id=f"dup_{prof.id}",
            name=f"{prof.name} Copy",
            host=prof.host,
            port=prof.port,
            username=prof.username,
            auth_mode=prof.auth_mode,
            key_path=prof.key_path,
            remote_dir=pane.remote_dir,
            local_dir=pane.local_dir,
            save_password=prof.save_password,
        )
        new_pane = self._create_tab(clone.name, clone)
        pw = self._tab_last_pw.get(name) or (self.profile_store.get_saved_secret(prof.id) if prof.save_password else None)
        if prof.username:
            self._start_connect_worker(new_pane, clone, password=pw, totp_code=None)

    def _close_active_tab(self):
        if self._active_tab_name:
            self._close_tab_by_name(self._active_tab_name)

    def _close_tab_by_name(self, name: str):
        pane = self._sessions.pop(name, None)
        if not pane:
            return
        self._tab_order = [t for t in self._tab_order if t != name]
        self._tab_profiles.pop(name, None)
        self._tab_connected_at.pop(name, None)
        self._tab_last_pw.pop(name, None)
        if pane.session.is_connected:
            pane.session.disconnect()
        pane.destroy()
        if not self._tab_order:
            self._active_tab_name = ""
            self._add_blank_tab()
        else:
            next_tab = self._tab_order[-1]
            self._active_tab_name = next_tab
            self._sessions[next_tab].pack(fill="both", expand=True)
            self._render_tab_strip()
            self._refresh_tab_chrome()
        self.status_label.configure(text=f" Closed session tab '{name}'.")

    def _refresh_tab_chrome(self):
        pal = get_theme(self._ui_dark)
        pane = self._current_pane()
        if not pane:
            return
        if pane.sync_browsing:
            self.sync_browsing_btn._normal_bg = pal["green"]  # type: ignore[attr-defined]
            self.sync_browsing_btn._hover_bg = pal["green_hover"]  # type: ignore[attr-defined]
            self.sync_browsing_btn.configure(text="Sync Browsing: ON", bg=pal["green"], fg="#ffffff")
        else:
            self.sync_browsing_btn._normal_bg = pal["btn_bg"]  # type: ignore[attr-defined]
            self.sync_browsing_btn._hover_bg = pal["btn_hover"]  # type: ignore[attr-defined]
            self.sync_browsing_btn.configure(text="Sync Browsing: OFF", bg=pal["btn_bg"], fg=pal["btn_fg"])

        if pane.session.is_connected:
            cipher = pane.session.get_transport_cipher()
            fp = pane.session.host_fingerprint[:20]
            self.crypto_label.configure(text=f"SFTP-v3 • 🔒 {cipher} • {fp}...", fg="#10b981")
        else:
            self.crypto_label.configure(text="SFTP-v3 • 🔒 Disconnected", fg=pal["muted"])

    def _tick_session_clock(self):
        name = self._active_tab_name
        pane = self._sessions.get(name)
        started = self._tab_connected_at.get(name)
        if pane and pane.session.is_connected and started:
            elapsed = max(0, int(time.time() - started))
            h, rem = divmod(elapsed, 3600)
            m, s = divmod(rem, 60)
            self.timer_label.configure(text=f"{h:02d}:{m:02d}:{s:02d}")
        else:
            self.timer_label.configure(text="00:00:00")
        self.after(1000, self._tick_session_clock)

    def _toggle_sync_browsing(self):
        pane = self._current_pane()
        if not pane:
            return
        pane.sync_browsing = not pane.sync_browsing
        self._refresh_tab_chrome()
        self.status_label.configure(text=f" Synchronized Browsing {'ENABLED' if pane.sync_browsing else 'DISABLED'}.")

    def _run_synchronize(self):
        self._with_pane(lambda p: p.compare_and_sync())

    def _compare_highlight(self):
        self._with_pane(lambda p: p.compare_highlight_panes())

    def _open_find_files(self):
        self._with_pane(lambda p: p.open_find_files())

    def _refresh_active_panes(self):
        pane = self._current_pane()
        if pane:
            pane.refresh_local()
            if pane.session.is_connected:
                pane.refresh_remote()

    def _prompt_remote_goto(self):
        pane = self._current_pane()
        if not pane:
            return
        target = simpledialog.askstring("Open Remote Directory", "Remote path:", initialvalue=pane.remote_dir, parent=self)
        if target:
            pane.remote_pane.navigate(target)

    def _toggle_queue_panel(self):
        self._queue_visible = not self._queue_visible
        if self._queue_visible:
            self.v_paned.add(self.queue_panel, stretch="never", minsize=145, height=190)
            self.queue_toggle_btn.configure(text="Queue ▼")
        else:
            self.v_paned.forget(self.queue_panel)
            self.queue_toggle_btn.configure(text="Queue ▲")

    def _on_quick_overwrite(self, mode: str):
        self.transfer_settings.overwrite_mode = mode
        self.transfer_settings = self.prefs.save_settings(self.transfer_settings)
        self.status_label.configure(text=f" Overwrite policy set to '{mode}'.")

    def _open_transfer_settings(self):
        def _apply(cfg: TransferSettings):
            self.transfer_settings = self.prefs.save_settings(cfg)
            self.ov_var.set(self.transfer_settings.overwrite_mode)
            self.status_label.configure(
                text=f" Saved Transfer Settings: overwrite={cfg.overwrite_mode}, limit={cfg.speed_limit_kbps or 'unlimited'} KB/s"
            )

        TransferSettingsDialog(self, self.transfer_settings, _apply)

    # ------------------------------------------------------------------
    # CONNECTION LIFECYCLE & AUTH / OVERWRITE MARSHALING
    # ------------------------------------------------------------------
    def _pick_qc_key(self):
        p = filedialog.askopenfilename(title="Select SSH Private Key (.pem / id_ed25519)")
        if p:
            self.qc_key_path = p
            self.status_label.configure(text=f" Selected SSH Key: {os.path.basename(p)}")

    def _open_site_manager(self):
        SiteManagerDialog(self, self.profile_store, on_connect=self._connect_from_profile)

    def _connect_from_profile(self, prof: ConnectionProfile, saved_pw: Optional[str]):
        pane = self._create_tab(prof.name or f"{prof.username}@{prof.host}", prof)
        self._tab_last_pw[self._active_tab_name] = saved_pw
        self._start_connect_worker(pane, prof, password=saved_pw, totp_code=None)

    def _quick_connect(self):
        host = self.qc_host.get().strip()
        user = self.qc_user.get().strip()
        if not host or not user:
            messagebox.showwarning("Missing Fields", "Enter Host and Username to connect.", parent=self)
            return
        try:
            port = max(1, min(65535, int(self.qc_port.get().strip() or "2222")))
        except ValueError:
            messagebox.showwarning("Invalid Port", "Port must be numeric (1-65535).", parent=self)
            return

        pw = self.qc_pass.get() or None
        otp = self.qc_otp.get().strip() or None
        pane = self._current_pane()
        prof = ConnectionProfile(id="qc", name=f"{user}@{host}", host=host, port=port, username=user, key_path=self.qc_key_path)
        if not pane or pane.session.is_connected:
            pane = self._create_tab(f"{user}@{host}", prof)
        else:
            pane.session.host = host
            pane.session.port = port
            pane.session.username = user
            self._tab_profiles[self._active_tab_name] = prof
        self._tab_last_pw[self._active_tab_name] = pw
        self._start_connect_worker(pane, prof, password=pw, totp_code=otp)

    def _reconnect_active(self):
        name = self._active_tab_name
        pane = self._current_pane()
        prof = self._tab_profiles.get(name)
        if not pane or not prof or not prof.username:
            messagebox.showinfo("Reconnect", "Connect a session first before reconnecting.", parent=self)
            return
        pw = self._tab_last_pw.get(name) or (self.profile_store.get_saved_secret(prof.id) if prof.save_password else None)
        self._start_connect_worker(pane, prof, password=pw, totp_code=None)

    def _disconnect_active(self):
        name = self._active_tab_name
        pane = self._current_pane()
        if pane and pane.session.is_connected:
            pane.session.disconnect()
            self._tab_connected_at.pop(name, None)
            pane.refresh_remote()
            self._render_tab_strip()
            self._refresh_tab_chrome()
            self.status_label.configure(text=" Disconnected cleanly.")
            self._append_console_log("[INFO] Disconnected from SFTP server.")

    def _run_on_ui_sync(self, prompt_fn):
        """Executes a blocking modal dialog on the Tk main thread and returns its result."""
        ev = threading.Event()
        result_box = {"value": None}

        def _ask():
            result_box["value"] = prompt_fn()
            ev.set()

        self.after(0, _ask)
        ev.wait()
        return result_box["value"]

    def _prompt_host_key_sync(self, info: HostVerificationResult) -> bool:
        def _ask():
            dlg = HostKeyTrustDialog(self, info)
            dlg.wait_window()
            return dlg.approved

        return bool(self._run_on_ui_sync(_ask))

    def _prompt_kbdint_sync(self, title: str, instructions: str, prompts: List[Tuple[str, bool]]) -> Optional[List[str]]:
        def _ask():
            dlg = AuthChallengeDialog(self, title, instructions, prompts)
            dlg.wait_window()
            return dlg.responses

        return self._run_on_ui_sync(_ask)

    def _prompt_passphrase_sync(self, key_path: str) -> Optional[str]:
        return self._run_on_ui_sync(
            lambda: simpledialog.askstring(
                "Key Passphrase",
                f"Enter passphrase for SSH key:\n{os.path.basename(key_path)}",
                show="•",
                parent=self,
            )
        )

    def _prompt_overwrite_sync(self, direction: str, filename: str, src_size: int, dst_size: int) -> str:
        def _ask():
            dlg = OverwritePromptDialog(self, direction, filename, src_size, dst_size)
            dlg.wait_window()
            return dlg.choice

        return str(self._run_on_ui_sync(_ask) or "cancel")

    def _start_connect_worker(self, pane: DualPaneSession, prof: ConnectionProfile, password: Optional[str], totp_code: Optional[str]):
        tab_name = next((k for k, v in self._sessions.items() if v is pane), self._active_tab_name)
        self.status_label.configure(text=f" Connecting to {prof.username}@{prof.host}:{prof.port}...")
        self._append_console_log(f"[SSH] Connecting to {prof.host}:{prof.port} as '{prof.username}'...")

        def _worker():
            try:
                pane.session.connect(
                    password=password,
                    totp_code=totp_code,
                    key_path=prof.key_path or None,
                    host_key_prompt=self._prompt_host_key_sync,
                    kbdint_prompt=self._prompt_kbdint_sync,
                    key_passphrase_prompt=self._prompt_passphrase_sync,
                    keepalive_sec=self.transfer_settings.keepalive_sec,
                )
                safe_after(self, lambda: self._on_connected(tab_name, pane, prof))
            except HostKeyMismatchError as exc:
                safe_after(self, lambda e=exc: self._on_connect_fail(f"SECURITY ALERT (MITM BLOCKED): {e}"))
            except AuthChallengeCancelled:
                safe_after(self, lambda: self.status_label.configure(text=" Connection cancelled by user."))
            except Exception as exc:
                safe_after(self, lambda e=exc: self._on_connect_fail(str(e)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_connected(self, tab_name: str, pane: DualPaneSession, prof: ConnectionProfile):
        self._tab_connected_at[tab_name] = time.time()
        self.status_label.configure(text=f" Connected: {prof.username}@{prof.host}:{prof.port} ({pane.session.auth_method_used})")
        self._render_tab_strip()
        self._refresh_tab_chrome()
        self._append_console_log(f"[OK] Connected ({pane.session.auth_method_used}) • Host FP: {pane.session.host_fingerprint}")
        pane.refresh_remote()

    def _on_connect_fail(self, reason: str):
        self.status_label.configure(text=" Connection failed.")
        self._append_console_log(f"[FAIL] {reason}")
        messagebox.showerror("SFTP Connection Error", reason, parent=self)

    def _flush_queue_ui(self):
        self._queue_refresh_pending = False
        self.queue_panel.refresh_tasks()

    def _on_queue_update(self, task: TransferTask):
        def _ui():
            if task.status in (TransferStatus.COMPLETED, TransferStatus.FAILED, TransferStatus.CANCELLED, TransferStatus.PAUSED, TransferStatus.QUEUED):
                self.queue_panel.refresh_tasks()
            elif not self._queue_refresh_pending:
                self._queue_refresh_pending = True
                self.after(110, self._flush_queue_ui)

            if task.status == TransferStatus.COMPLETED:
                self.status_label.configure(text=f" {task.direction} verified: {task.filename} (SHA-256: {task.sha256[:12]}...)")
                self._append_console_log(f"[OK] {task.direction} '{task.filename}' completed (SHA-256: {task.sha256[:16]}...)")
                pane = self._current_pane()
                if pane:
                    pane.refresh_local()
                    if pane.session.is_connected:
                        pane.refresh_remote()
            elif task.status == TransferStatus.FAILED:
                self._append_console_log(f"[ERR] {task.direction} '{task.filename}' failed: {task.error}")

        safe_after(self, _ui)

    def _append_console_log(self, text: str):
        self.queue_panel.append_log(text)

    def _toggle_theme(self):
        self._ui_dark = not self._ui_dark
        pal = get_theme(self._ui_dark)
        ctk.set_appearance_mode("dark" if self._ui_dark else "light")
        self.theme_btn.configure(text="☀ Light" if self._ui_dark else "🌙 Dark")
        self._configure_ttk_styles()

        for f in (self.hdr, self.sb, self.tab_strip, self.tab_chips_wrap):
            f.configure(bg=pal["tab_bar"])
        for child in self.hdr.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=pal["tab_bar"])
        self.brand_title.configure(bg=pal["tab_bar"], fg="#818cf8" if self._ui_dark else "#4338ca")
        self.brand_sub.configure(bg=pal["tab_bar"], fg=pal["muted"])
        self.qc.configure(bg=pal["toolbar"], highlightbackground=pal["border"])
        for lb in self._qc_labels:
            lb.configure(bg=pal["toolbar"], fg=pal["muted"])
        for ent in self._qc_entries:
            ent.configure(bg=pal["entry_bg"], fg=pal["fg"], insertbackground=pal["fg"])
        self.cmd_bar.configure(bg=pal["surface"], highlightbackground=pal["border"])
        self.ov_lbl.configure(bg=pal["surface"], fg=pal["muted"])
        self.v_paned.configure(bg=pal["bg"])
        self.top_area.configure(bg=pal["bg"])
        self.pane_host.configure(bg=pal["bg"])
        self.status_label.configure(bg=pal["tab_bar"], fg=pal["fg"])
        self.timer_label.configure(bg=pal["tab_bar"], fg=pal["muted"])

        for b in self._themed_btns:
            bg = pal["tab_bar"] if b.master is self.tab_strip else pal["btn_bg"]
            b._normal_bg = bg  # type: ignore[attr-defined]
            b._hover_bg = pal["btn_hover"]  # type: ignore[attr-defined]
            fg = pal["muted"] if b.master is self.tab_strip else pal["btn_fg"]
            b.configure(bg=bg, fg=fg, activebackground=pal["btn_hover"], activeforeground=pal["fg"])

        for pane in self._sessions.values():
            pane.apply_theme(self._ui_dark)
        self.queue_panel.apply_theme(self._ui_dark)
        self._render_tab_strip()
        self._refresh_tab_chrome()

    def _on_close(self):
        self.transfer_queue.shutdown()
        for pane in self._sessions.values():
            pane.session.disconnect()
        self.destroy()


def launch_app():
    app = OneSmarterSFTPApp()
    app.mainloop()
