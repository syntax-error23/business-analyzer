"""Tenant-scoped private file storage abstraction (local volume for Docker, S3-ready interface)."""

from __future__ import annotations

import shutil
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings


class TenantStorage:
    """Stores raw uploads and rendered PDFs under strict tenant-isolated directory prefixes."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or get_settings().storage_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, tenant_id: UUID | str, relative_key: str) -> Path:
        tid = str(UUID(str(tenant_id)))
        clean_key = relative_key.lstrip("/").replace("..", "")
        target = (self.root / tid / clean_key).resolve()
        tenant_root = (self.root / tid).resolve()
        if not str(target).startswith(str(tenant_root)):
            raise ValueError("Invalid tenant storage path")
        return target

    def save_bytes(self, tenant_id: UUID | str, relative_key: str, data: bytes) -> str:
        target = self._safe_path(tenant_id, relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return relative_key

    def read_bytes(self, tenant_id: UUID | str, relative_key: str) -> bytes:
        target = self._safe_path(tenant_id, relative_key)
        if not target.exists():
            raise FileNotFoundError(f"Stored file not found: {relative_key}")
        return target.read_bytes()

    def delete_object(self, tenant_id: UUID | str, relative_key: str | None) -> bool:
        if not relative_key:
            return False
        target = self._safe_path(tenant_id, relative_key)
        if target.exists() and target.is_file():
            target.unlink()
            return True
        return False

    def purge_tenant(self, tenant_id: UUID | str) -> None:
        tid = str(UUID(str(tenant_id)))
        tenant_root = (self.root / tid).resolve()
        if tenant_root.exists() and tenant_root.is_dir():
            shutil.rmtree(tenant_root)


storage = TenantStorage()
