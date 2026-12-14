"""
Modal Dialogs for OneSmarter SFTP Desktop Client:
  - HostKeyTrustDialog (TOFU SHA-256 verification)
  - AuthChallengeDialog (Password + RFC 6238 TOTP 2FA / Key Passphrase)
  - SiteManagerDialog (Saved Connections + OS Keyring)
  - RemoteEditorDialog (Safe UTF-8 Remote File Inspector & Editor)
  - PropertiesDialog (Permissions / Octal Chmod)
  - SyncPreviewDialog (Local <-> Remote Directory Compare)
  - AuditDialog (Hash-Chained Audit Ledger & CSV Export)
  - KnownHostsDialog (Trusted SSH Host Fingerprints Manager)
"""

import os
import uuid
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Callable, Dict, List, Optional, Tuple, Any
import customtkinter as ctk

from ..core.profile_store import ConnectionProfile, ProfileStore
from ..core.audit_logger import ClientAuditLogger
from ..security.host_keys import HostKeyManager, HostVerificationResult


def _center_modal(win: ctk.CTkToplevel, parent: tk.Misc, width: int, height: int):
    win.update_idletasks()
    px = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
    py = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
    win.geometry(f"{width}x{height}+{px}+{py}")
    win.transient(parent)
    win.grab_set()
    win.focus_force()


class HostKeyTrustDialog(ctk.CTkToplevel):
    """Prompts user before trusting an unknown SSH server host key (TOFU)."""

    def __init__(self, parent: tk.Misc, info: HostVerificationResult):
        super().__init__(parent)
        self.title("Verify SSH Server Host Key — OneSmarter Security")
        self.approved = False

        ctk.CTkLabel(
            self,
            text="Unknown SFTP Server Host Key",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text=(
                f"Verify the server fingerprint before trusting {info.host_id}.\n"
                "Accepting saves this key locally to defend against future MITM attacks."
            ),
            justify="left",
            wraplength=470,
            text_color=("gray30", "gray75"),
        ).pack(anchor="w", padx=20, pady=(0, 12))

        box = ctk.CTkFrame(self, corner_radius=10)
        box.pack(fill="x", padx=20, pady=6)
        ctk.CTkLabel(box, text=f"Host: {info.host_id}", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(box, text=f"Algorithm: {info.key_type}").pack(anchor="w", padx=12, pady=2)
        ctk.CTkLabel(
            box,
            text=f"SHA-256: {info.fingerprint_sha256}",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=("#0284c7", "#38bdf8"),
        ).pack(anchor="w", padx=12, pady=(2, 10))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=16)
        ctk.CTkButton(btns, text="Cancel (Disconnect)", fg_color="#dc2626", hover_color="#b91c1c", command=self._reject).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Trust & Connect", fg_color="#4f46e5", hover_color="#4338ca", command=self._accept).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._reject)
        _center_modal(self, parent, 520, 285)

    def _accept(self):
        self.approved = True
        self.destroy()

    def _reject(self):
        self.approved = False
        self.destroy()


class AuthChallengeDialog(ctk.CTkToplevel):
    """Dynamic Keyboard-Interactive MFA prompt dialog (Password, TOTP 2FA, Key Passphrase)."""

    def __init__(self, parent: tk.Misc, title_text: str, instructions: str, prompts: List[Tuple[str, bool]]):
        super().__init__(parent)
        self.title(title_text or "Authentication Required")
        self.responses: Optional[List[str]] = None
        self._entries: List[ctk.CTkEntry] = []

        ctk.CTkLabel(self, text=title_text or "Multi-Factor Authentication", font=ctk.CTkFont(size=16, weight="bold")).pack(
            anchor="w", padx=20, pady=(18, 4)
        )
        if instructions:
            ctk.CTkLabel(self, text=instructions, justify="left", wraplength=420, text_color=("gray30", "gray75")).pack(
                anchor="w", padx=20, pady=(0, 10)
            )

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(fill="x", padx=20, pady=4)
        for idx, (prompt_label, echo) in enumerate(prompts):
            ctk.CTkLabel(form, text=prompt_label, font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w", pady=(6, 2))
            entry = ctk.CTkEntry(form, show="" if echo else "•", height=36)
            entry.pack(fill="x")
            if idx == 0:
                entry.focus_set()
            self._entries.append(entry)

        if self._entries:
            self._entries[-1].bind("<Return>", lambda _e: self._submit())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=16)
        ctk.CTkButton(btns, text="Cancel", fg_color="gray45", command=self._cancel).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Authenticate", fg_color="#4f46e5", command=self._submit).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        _center_modal(self, parent, 460, 185 + len(prompts) * 65)

    def _submit(self):
        self.responses = [e.get() for e in self._entries]
        self.destroy()

    def _cancel(self):
        self.responses = None
        self.destroy()


class SiteManagerDialog(ctk.CTkToplevel):
    """WinSCP-style Site Manager to save, edit, delete, and connect stored profiles."""

    def __init__(
        self,
        parent: tk.Misc,
        store: ProfileStore,
        on_connect: Callable[[ConnectionProfile, Optional[str]], None],
    ):
        super().__init__(parent)
        self.title("Site Manager — OneSmarter SFTP Profiles")
        self.store = store
        self.on_connect = on_connect
        self.profiles = self.store.list_profiles()
        self.selected_id: Optional[str] = self.profiles[0].id if self.profiles else None

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self, corner_radius=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(14, 7), pady=14)
        ctk.CTkLabel(left, text="Saved Sites", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=12, pady=(12, 6))

        self.listbox = tk.Listbox(left, bg="#111827", fg="#e5e7eb", selectbackground="#4f46e5", borderwidth=0, highlightthickness=0, font=("Segoe UI", 10))
        self.listbox.pack(fill="both", expand=True, padx=10, pady=6)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)

        lbtns = ctk.CTkFrame(left, fg_color="transparent")
        lbtns.pack(fill="x", padx=10, pady=(4, 10))
        ctk.CTkButton(lbtns, text="+ New Site", width=95, command=self._new_site).pack(side="left")
        ctk.CTkButton(lbtns, text="Delete", width=80, fg_color="#dc2626", hover_color="#b91c1c", command=self._delete_site).pack(side="right")

        right = ctk.CTkFrame(self, corner_radius=10)
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 14), pady=14)
        ctk.CTkLabel(right, text="Connection Details", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=14, pady=(12, 8))

        form = ctk.CTkScrollableFrame(right, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=10)

        self.v_name = self._add_field(form, "Profile Name", "Production Vault")
        row_hp = ctk.CTkFrame(form, fg_color="transparent")
        row_hp.pack(fill="x", pady=4)
        row_hp.grid_columnconfigure(0, weight=3)
        row_hp.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(row_hp, text="Host / IP", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(row_hp, text="Port", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.v_host = ctk.CTkEntry(row_hp, placeholder_text="127.0.0.1")
        self.v_host.grid(row=1, column=0, sticky="ew")
        self.v_port = ctk.CTkEntry(row_hp, placeholder_text="2222")
        self.v_port.grid(row=1, column=1, sticky="ew", padx=(8, 0))

        self.v_user = self._add_field(form, "Username", "sftp_user")
        ctk.CTkLabel(form, text="Auth Mode", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", pady=(6, 2))
        self.v_auth = ctk.CTkComboBox(form, values=["interactive", "password", "key"])
        self.v_auth.pack(fill="x")

        self.v_pw = self._add_field(form, "Password (saved only in OS Keyring if checked)", "", show="•")
        self.v_save_pw = ctk.CTkCheckBox(form, text="Save password securely in OS Credential Manager")
        self.v_save_pw.pack(anchor="w", pady=(6, 4))

        ctk.CTkLabel(form, text="SSH Private Key Path (.pem / id_ed25519)", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", pady=(6, 2))
        krow = ctk.CTkFrame(form, fg_color="transparent")
        krow.pack(fill="x")
        self.v_key = ctk.CTkEntry(krow)
        self.v_key.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(krow, text="Browse", width=75, command=self._browse_key).pack(side="left", padx=(6, 0))

        self.v_rdir = self._add_field(form, "Default Remote Directory", "/")
        self.v_ldir = self._add_field(form, "Default Local Directory", os.path.expanduser("~"))

        rbtns = ctk.CTkFrame(right, fg_color="transparent")
        rbtns.pack(fill="x", padx=14, pady=12)
        ctk.CTkButton(rbtns, text="Save", width=90, command=self._save_current).pack(side="left")
        ctk.CTkButton(rbtns, text="Save & Connect", fg_color="#4f46e5", command=self._save_and_connect).pack(side="right")

        self._refresh_list()
        if self.selected_id:
            self._load_to_form(self.profiles[0])
        _center_modal(self, parent, 780, 560)

    def _add_field(self, parent: tk.Misc, label: str, placeholder: str, show: str = "") -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", pady=(6, 2))
        e = ctk.CTkEntry(parent, placeholder_text=placeholder, show=show)
        e.pack(fill="x")
        return e

    def _browse_key(self):
        p = filedialog.askopenfilename(title="Select SSH Private Key")
        if p:
            self.v_key.delete(0, "end")
            self.v_key.insert(0, p)

    def _refresh_list(self):
        self.listbox.delete(0, "end")
        for p in self.profiles:
            self.listbox.insert("end", f"{p.name} ({p.username}@{p.host}:{p.port})")

    def _on_select(self, _evt=None):
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.profiles):
            self.selected_id = self.profiles[idx].id
            self._load_to_form(self.profiles[idx])

    def _set_entry(self, entry: ctk.CTkEntry, val: str):
        entry.delete(0, "end")
        if val:
            entry.insert(0, val)

    def _load_to_form(self, p: ConnectionProfile):
        self._set_entry(self.v_name, p.name)
        self._set_entry(self.v_host, p.host)
        self._set_entry(self.v_port, str(p.port))
        self._set_entry(self.v_user, p.username)
        self.v_auth.set(p.auth_mode)
        self._set_entry(self.v_key, p.key_path)
        self._set_entry(self.v_rdir, p.remote_dir)
        self._set_entry(self.v_ldir, p.local_dir)
        if p.save_password:
            self.v_save_pw.select()
            self._set_entry(self.v_pw, self.store.get_saved_secret(p.id) or "")
        else:
            self.v_save_pw.deselect()
            self._set_entry(self.v_pw, "")

    def _new_site(self):
        self.selected_id = uuid.uuid4().hex[:12]
        self._load_to_form(
            ConnectionProfile(
                id=self.selected_id,
                name="New SFTP Server",
                host="127.0.0.1",
                port=2222,
                username="",
                local_dir=os.path.expanduser("~"),
            )
        )

    def _delete_site(self):
        if not self.selected_id:
            return
        self.store.delete_profile(self.selected_id)
        self.profiles = self.store.list_profiles()
        self.selected_id = self.profiles[0].id if self.profiles else None
        self._refresh_list()
        if self.profiles:
            self._load_to_form(self.profiles[0])

    def _collect(self) -> Optional[Tuple[ConnectionProfile, str]]:
        host = self.v_host.get().strip()
        user = self.v_user.get().strip()
        if not host or not user:
            messagebox.showwarning("Missing Fields", "Host and Username are required.", parent=self)
            return None
        try:
            port = int(self.v_port.get().strip() or "2222")
        except ValueError:
            messagebox.showwarning("Invalid Port", "Port must be a number.", parent=self)
            return None

        pid = self.selected_id or uuid.uuid4().hex[:12]
        prof = ConnectionProfile(
            id=pid,
            name=self.v_name.get().strip() or f"{user}@{host}",
            host=host,
            port=port,
            username=user,
            auth_mode=self.v_auth.get(),
            key_path=self.v_key.get().strip(),
            remote_dir=self.v_rdir.get().strip() or "/",
            local_dir=self.v_ldir.get().strip() or os.path.expanduser("~"),
            save_password=bool(self.v_save_pw.get()),
        )
        return prof, self.v_pw.get()

    def _save_current(self) -> Optional[Tuple[ConnectionProfile, str]]:
        res = self._collect()
        if not res:
            return None
        prof, pw = res
        self.store.save_profile(prof, password=pw or None)
        self.profiles = self.store.list_profiles()
        self.selected_id = prof.id
        self._refresh_list()
        return prof, pw

    def _save_and_connect(self):
        res = self._save_current()
        if not res:
            return
        prof, pw = res
        self.destroy()
        self.on_connect(prof, pw or None)


class RemoteEditorDialog(ctk.CTkToplevel):
    """Built-in safe UTF-8 text file viewer & editor (supports both Remote & Local files)."""

    def __init__(
        self,
        parent: tk.Misc,
        remote_path: str,
        content: str,
        truncated: bool,
        on_save: Callable[[str], None],
        title_prefix: str = "Remote Editor",
        save_label: str = "Save & Encrypt to Server",
    ):
        super().__init__(parent)
        self.title(f"{title_prefix} — {remote_path}")
        self.on_save = on_save

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(hdr, text=remote_path, font=ctk.CTkFont(family="Consolas", size=13, weight="bold")).pack(side="left")
        if truncated:
            ctk.CTkLabel(hdr, text="Preview truncated (read-only)", text_color="#f59e0b").pack(side="right")

        self.txt = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.txt.pack(fill="both", expand=True, padx=16, pady=6)
        self.txt.insert("1.0", content)
        if truncated:
            self.txt.configure(state="disabled")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(btns, text="Close", fg_color="gray45", command=self.destroy).pack(side="right", padx=(8, 0))
        if not truncated:
            ctk.CTkButton(btns, text=save_label, fg_color="#059669", hover_color="#047857", command=self._save).pack(side="right")

        _center_modal(self, parent, 720, 520)

    def _save(self):
        self.on_save(self.txt.get("1.0", "end-1c"))
        self.destroy()


class PropertiesDialog(ctk.CTkToplevel):
    """Inspect file/folder attributes, compute SHA-256 checksum, and update POSIX permissions (chmod)."""

    def __init__(
        self,
        parent: tk.Misc,
        entry: Any,
        on_chmod: Optional[Callable[[int], None]] = None,
        on_checksum: Optional[Callable[[], str]] = None,
    ):
        super().__init__(parent)
        self.title(f"Properties — {entry.name}")
        self.on_chmod = on_chmod
        self.on_checksum = on_checksum

        box = ctk.CTkFrame(self, corner_radius=10)
        box.pack(fill="x", padx=18, pady=(16, 10))
        oct_mode = oct(entry.permissions & 0o777).replace("0o", "")
        details = [
            f"Path: {entry.full_path}",
            f"Type: {'Directory' if entry.is_dir else 'File'}",
            f"Size: {entry.size:,} bytes",
            f"Rights: {entry.rights_str} (octal {oct_mode})",
        ]
        if hasattr(entry, "uid"):
            details.append(f"Owner UID: {entry.uid}  |  Group GID: {getattr(entry, 'gid', 0)}")
        for lbl in details:
            ctk.CTkLabel(box, text=lbl, anchor="w").pack(fill="x", padx=12, pady=3)

        height = 250
        self.sha_var = tk.StringVar(value="")
        if not entry.is_dir and on_checksum:
            height += 70
            chk_row = ctk.CTkFrame(self, fg_color="transparent")
            chk_row.pack(fill="x", padx=18, pady=(4, 6))
            self.sha_btn = ctk.CTkButton(chk_row, text="Calculate SHA-256", width=135, command=self._calc_sha)
            self.sha_btn.pack(side="left")
            self.sha_entry = ctk.CTkEntry(chk_row, textvariable=self.sha_var, placeholder_text="Click to verify integrity digest")
            self.sha_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))

        self.mode_entry = None
        if on_chmod:
            height += 75
            ctk.CTkLabel(self, text="Update Octal Permissions (e.g. 644 or 755):", font=ctk.CTkFont(size=12, weight="bold")).pack(
                anchor="w", padx=18, pady=(6, 2)
            )
            self.mode_entry = ctk.CTkEntry(self)
            self.mode_entry.insert(0, oct_mode)
            self.mode_entry.pack(fill="x", padx=18)

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=14)
        ctk.CTkButton(btns, text="Close", fg_color="gray45", command=self.destroy).pack(side="right", padx=(8, 0))
        if on_chmod:
            ctk.CTkButton(btns, text="Apply Chmod", fg_color="#4f46e5", command=self._apply).pack(side="right")
        _center_modal(self, parent, 490, height)

    def _calc_sha(self):
        if not self.on_checksum:
            return
        self.sha_btn.configure(state="disabled")
        self.sha_var.set("Computing SHA-256...")

        def _w():
            try:
                digest = self.on_checksum()
                self.after(0, lambda d=digest: self._set_sha(d))
            except Exception as exc:
                self.after(0, lambda e=exc: self._set_sha(f"Error: {e}"))

        threading.Thread(target=_w, daemon=True).start()

    def _set_sha(self, val: str):
        self.sha_var.set(val)
        self.sha_btn.configure(state="normal")

    def _apply(self):
        if not self.mode_entry or not self.on_chmod:
            return
        raw = self.mode_entry.get().strip()
        try:
            mode = int(raw, 8)
        except ValueError:
            messagebox.showwarning("Invalid Mode", "Enter valid octal permissions like 644 or 755.", parent=self)
            return
        self.on_chmod(mode)
        self.destroy()


class KnownHostsDialog(ctk.CTkToplevel):
    """Inspect and manage TOFU-pinned SSH server host fingerprints (Strict known_hosts)."""

    def __init__(self, parent: tk.Misc, host_keys: HostKeyManager):
        super().__init__(parent)
        self.title("Trusted SSH Hosts — Strict Host Key Verification")
        self.host_keys = host_keys
        self._entries: List[Dict[str, str]] = []

        ctk.CTkLabel(
            self,
            text="Pinned Server SSH Fingerprints (Strict TOFU / MITM Protection)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(
            self,
            text="Only remove a host key if the server administrator intentionally rotated SSH host keys (e.g. cloud instance rebuild).",
            font=ctk.CTkFont(size=11),
            text_color="#f59e0b",
            wraplength=700,
            justify="left",
        ).pack(anchor="w", padx=16, pady=(0, 8))

        wrap = ctk.CTkFrame(self)
        wrap.pack(fill="both", expand=True, padx=16, pady=4)
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        cols = ("host", "key_type", "fingerprint")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="browse")
        for cid, lbl, w in [("host", "Host / Endpoint", 220), ("key_type", "Key Type", 130), ("fingerprint", "SHA-256 Fingerprint", 360)]:
            self.tree.heading(cid, text=lbl)
            self.tree.column(cid, width=w, anchor="w")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(btns, text="Remove Selected Key", fg_color="#dc2626", hover_color="#b91c1c", command=self._remove_selected).pack(side="left")
        ctk.CTkButton(btns, text="Refresh", width=90, command=self._reload).pack(side="left", padx=8)
        ctk.CTkButton(btns, text="Close", fg_color="gray45", command=self.destroy).pack(side="right")

        self._reload()
        _center_modal(self, parent, 760, 420)

    def _reload(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._entries = self.host_keys.list_trusted_hosts()
        for idx, rec in enumerate(self._entries):
            self.tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(rec.get("host_id", ""), rec.get("key_type", ""), rec.get("fingerprint", "")),
            )

    def _remove_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select Host", "Select a trusted host key entry to remove.", parent=self)
            return
        idx = int(sel[0])
        rec = self._entries[idx]
        host = rec.get("host_id", "")
        ktype = rec.get("key_type", "")
        if not messagebox.askyesno(
            "Confirm Host Key Removal",
            f"Remove pinned {ktype} fingerprint for '{host}'?\n\nYou will be asked to trust the server fingerprint again on the next connection.",
            parent=self,
        ):
            return
        if self.host_keys.remove_host_key(host, ktype):
            self._reload()


class SyncPreviewDialog(ctk.CTkToplevel):
    """Compares Local and Remote folder contents and executes selected direction sync."""

    def __init__(self, parent: tk.Misc, local_dir: str, remote_dir: str, diff: Dict[str, List[Dict[str, Any]]], on_sync_upload: Callable[[List[str]], None], on_sync_download: Callable[[List[str]], None]):
        super().__init__(parent)
        self.title("Directory Compare & Sync Preview")
        self.diff = diff
        self.on_sync_upload = on_sync_upload
        self.on_sync_download = on_sync_download

        ctk.CTkLabel(self, text=f"Local: {local_dir}  <->  Remote: {remote_dir}", font=ctk.CTkFont(size=12, weight="bold")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )

        txt = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=11))
        txt.pack(fill="both", expand=True, padx=16, pady=6)
        lines = [
            f"=== READY TO UPLOAD ({len(diff['to_upload'])}) ===",
            *[f"  [+] {x['name']} ({x['size']} B) - {x['reason']}" for x in diff["to_upload"]],
            "",
            f"=== READY TO DOWNLOAD ({len(diff['to_download'])}) ===",
            *[f"  [↓] {x['name']} ({x['size']} B) - {x['reason']}" for x in diff["to_download"]],
            "",
            f"=== IDENTICAL ({len(diff['identical'])}) ===",
            *[f"  [=] {n}" for n in diff["identical"]],
        ]
        txt.insert("1.0", "\n".join(lines))
        txt.configure(state="disabled")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(btns, text="Close", fg_color="gray45", command=self.destroy).pack(side="right", padx=(8, 0))
        if diff["to_download"]:
            ctk.CTkButton(btns, text=f"Download {len(diff['to_download'])} Missing", fg_color="#0284c7", command=self._dl).pack(side="right", padx=(8, 0))
        if diff["to_upload"]:
            ctk.CTkButton(btns, text=f"Upload {len(diff['to_upload'])} Newer/Missing", fg_color="#059669", command=self._ul).pack(side="right")
        _center_modal(self, parent, 660, 440)

    def _ul(self):
        self.on_sync_upload([x["name"] for x in self.diff["to_upload"]])
        self.destroy()

    def _dl(self):
        self.on_sync_download([x["name"] for x in self.diff["to_download"]])
        self.destroy()


class AuditDialog(ctk.CTkToplevel):
    """Displays client tamper-evident SHA-256 hash-chained audit logs with CSV export."""

    def __init__(self, parent: tk.Misc, audit_logger: ClientAuditLogger):
        super().__init__(parent)
        self.title("Security Audit Ledger — OneSmarter SFTP Client")
        self.audit = audit_logger

        check = self.audit.verify_chain()
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 6))
        status_col = "#10b981" if check["valid"] else "#ef4444"
        ctk.CTkLabel(
            top,
            text=f"Chain Integrity: {'VALID' if check['valid'] else 'BROKEN'} ({check['entries']} entries)",
            text_color=status_col,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")
        ctk.CTkButton(top, text="Export CSV", width=110, command=self._export).pack(side="right")

        txt = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=11))
        txt.pack(fill="both", expand=True, padx=16, pady=(4, 14))
        for rec in self.audit.read_recent(limit=200):
            sha_disp = (rec.get("sha256") or "")[:12]
            txt.insert(
                "end",
                f"[{rec.get('timestamp','')[:19]}] {rec.get('status','OK'):4s} | {rec.get('action',''):22s} | "
                f"{rec.get('username','')}@{rec.get('host','')} | {sha_disp} | {rec.get('details','')}\n",
            )
        txt.configure(state="disabled")
        _center_modal(self, parent, 820, 460)

    def _export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")], initialfile="onesmarter_client_audit.csv")
        if path:
            self.audit.export_csv(path)
            messagebox.showinfo("Exported", f"Audit log exported to:\n{path}", parent=self)
