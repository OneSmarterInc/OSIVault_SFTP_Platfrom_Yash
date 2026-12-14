"""
Site Manager & Encrypted OS Credential Vault Store.
Stores connection metadata in ~/.onesmarter_sftp/profiles.json while keeping passwords
out of plaintext files using the operating system's native Credential Vault (keyring).
"""

import os
import json
import uuid
import logging
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict, Any
import keyring
from ..security.host_keys import default_client_data_dir
from ..security.path_guard import sanitize_remote_path
from .storage_utils import atomic_write_json

logger = logging.getLogger("sftp_client.profile_store")
_KEYRING_SERVICE = "OneSmarter_SFTP_Client_Vault"


@dataclass
class ConnectionProfile:
    id: str
    name: str
    host: str
    port: int = 2222
    username: str = ""
    auth_mode: str = "interactive"  # interactive | password | key
    key_path: str = ""
    remote_dir: str = "/"
    local_dir: str = ""
    save_password: bool = False
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "ConnectionProfile":
        try:
            port_val = int(raw.get("port") or 2222)
        except (TypeError, ValueError):
            port_val = 2222
        port_val = max(1, min(65535, port_val))
        return cls(
            id=str(raw.get("id") or uuid.uuid4().hex[:12]),
            name=str(raw.get("name") or raw.get("host") or "Unnamed Site"),
            host=str(raw.get("host") or "").strip(),
            port=port_val,
            username=str(raw.get("username") or "").strip(),
            auth_mode=str(raw.get("auth_mode") or "interactive"),
            key_path=str(raw.get("key_path") or "").strip(),
            remote_dir=sanitize_remote_path(str(raw.get("remote_dir") or "/")),
            local_dir=str(raw.get("local_dir") or os.path.expanduser("~")),
            save_password=bool(raw.get("save_password", False)),
            notes=str(raw.get("notes") or ""),
        )


class ProfileStore:
    """Manages saved SFTP connection profiles without storing plaintext passwords on disk."""

    def __init__(self, profiles_path: Optional[str] = None):
        if not profiles_path:
            profiles_path = os.path.join(default_client_data_dir(), "profiles.json")
        self.profiles_path = os.path.abspath(profiles_path)
        os.makedirs(os.path.dirname(self.profiles_path), exist_ok=True)

    def list_profiles(self) -> List[ConnectionProfile]:
        if not os.path.exists(self.profiles_path):
            return []
        try:
            with open(self.profiles_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, list):
                return []
            return [ConnectionProfile.from_dict(item) for item in data if isinstance(item, dict)]
        except Exception as exc:
            logger.warning("Failed to parse profiles.json: %s", exc)
            return []

    def _write_all(self, profiles: List[ConnectionProfile]):
        atomic_write_json(self.profiles_path, [p.to_dict() for p in profiles])

    def save_profile(self, profile: ConnectionProfile, password: Optional[str] = None) -> ConnectionProfile:
        profiles = self.list_profiles()
        replaced = False
        for idx, existing in enumerate(profiles):
            if existing.id == profile.id:
                profiles[idx] = profile
                replaced = True
                break
        if not replaced:
            profiles.append(profile)
        self._write_all(profiles)

        if profile.save_password and password:
            self.set_saved_secret(profile.id, password)
        elif not profile.save_password:
            self.delete_saved_secret(profile.id)
        return profile

    def delete_profile(self, profile_id: str) -> bool:
        profiles = self.list_profiles()
        filtered = [p for p in profiles if p.id != profile_id]
        if len(filtered) == len(profiles):
            return False
        self._write_all(filtered)
        self.delete_saved_secret(profile_id)
        return True

    @staticmethod
    def _secret_key(profile_id: str) -> str:
        return f"profile:{profile_id}"

    @staticmethod
    def set_saved_secret(profile_id: str, secret_value: str) -> bool:
        try:
            keyring.set_password(_KEYRING_SERVICE, ProfileStore._secret_key(profile_id), secret_value)
            return True
        except Exception as exc:
            logger.warning("OS keyring unavailable for secret save: %s", exc)
            return False

    @staticmethod
    def get_saved_secret(profile_id: str) -> Optional[str]:
        try:
            return keyring.get_password(_KEYRING_SERVICE, ProfileStore._secret_key(profile_id))
        except Exception:
            return None

    @staticmethod
    def delete_saved_secret(profile_id: str):
        try:
            keyring.delete_password(_KEYRING_SERVICE, ProfileStore._secret_key(profile_id))
        except Exception:
            pass
