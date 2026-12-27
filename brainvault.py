"""Portable encrypted BrainVault helpers for HippocampAI."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

DEFAULT_API_BASE = "http://localhost:8000"
DEFAULT_PBKDF2_ITERATIONS = 480_000
ENVELOPE_PREFIX = "BV1:"
ENV_VAULT_DIR = "BRAINVAULT_DIR"
ENV_VAULT_PASSWORD = "BRAINVAULT_PASSWORD"
ENV_API_BASE = "HIPPOCAMP_API_URL"

IMPORTANT_KEYWORDS = (
    "project",
    "memory",
    "usb",
    "sandisk",
    "idea",
    "ai",
    "model",
    "lm studio",
    "qwen",
    "ollama",
    "qdrant",
    "redis",
    "backend",
    "local model",
    "hippocampai",
    "encrypt",
    "prefer",
    "deploy",
)


def derive_legacy_fernet_key(password: str) -> bytes:
    """Legacy unsalted SHA-256 -> Fernet key derivation for reading earlier .enc files."""
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def derive_pbkdf2_fernet_key(
    password: str,
    salt: bytes,
    iterations: int = DEFAULT_PBKDF2_ITERATIONS,
) -> bytes:
    """Derive a Fernet key from password + 16-byte random salt using PBKDF2-HMAC-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def encrypt_memories(memories: list[dict[str, Any]], password: str) -> bytes:
    """Encrypt serialized memory records into a salted BV1 Fernet envelope."""
    if not password:
        raise ValueError("Encryption password must not be empty.")
    payload = json.dumps(memories, indent=2, ensure_ascii=False).encode("utf-8")
    salt = os.urandom(16)
    key = derive_pbkdf2_fernet_key(password, salt)
    token = Fernet(key).encrypt(payload)
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    return f"{ENVELOPE_PREFIX}{salt_b64}:{token.decode('ascii')}".encode("utf-8")


def decrypt_memories(raw_bytes: bytes, password: str) -> list[dict[str, Any]]:
    """Decrypt either a BV1 salted PBKDF2 envelope or a legacy raw Fernet export."""
    if not password:
        raise ValueError("Decryption password must not be empty.")
    text = raw_bytes.decode("utf-8").strip()
    if text.startswith(ENVELOPE_PREFIX):
        body = text[len(ENVELOPE_PREFIX) :]
        salt_b64, token_str = body.split(":", 1)
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        key = derive_pbkdf2_fernet_key(password, salt)
        decrypted = Fernet(key).decrypt(token_str.encode("ascii"))
    else:
        key = derive_legacy_fernet_key(password)
        decrypted = Fernet(key).decrypt(raw_bytes)
    data = json.loads(decrypted.decode("utf-8"))
    if not isinstance(data, list):
        raise ValueError("Decrypted export is not a JSON list of memories.")
    return data


def resolve_exports_dir(vault_dir: str | Path | None = None) -> Path:
    """Resolve the BrainVault exports directory across CLI arg, env var, or local default."""
    raw = vault_dir or os.getenv(ENV_VAULT_DIR) or (Path.cwd() / "BrainVault")
    base = Path(raw).expanduser()
    return base if base.name == "exports" else base / "exports"


def write_encrypted_export(
    memories: list[dict[str, Any]],
    password: str,
    vault_dir: str | Path | None = None,
) -> Path:
    """Atomically write an encrypted BrainVault export into <vault_dir>/exports."""
    exports_dir = resolve_exports_dir(vault_dir)
    exports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    encrypted = encrypt_memories(memories, password)
    tmp = tempfile.NamedTemporaryFile(dir=exports_dir, suffix=".tmp", delete=False)
    tmp_path = Path(tmp.name)
    target = exports_dir / f"memory_export_{stamp}_{tmp_path.stem}.enc"
    try:
        with tmp:
            tmp.write(encrypted)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
    finally:
        tmp_path.unlink(missing_ok=True)
    return target


def get_latest_export(vault_dir: str | Path | None = None) -> Path:
    """Return the most recently modified .enc file inside the exports folder."""
    exports_dir = resolve_exports_dir(vault_dir)
    if not exports_dir.exists():
        raise FileNotFoundError(f"BrainVault exports directory does not exist: {exports_dir}")
    enc_files = [p for p in exports_dir.iterdir() if p.is_file() and p.suffix == ".enc"]
    if not enc_files:
        raise FileNotFoundError(f"No .enc export files found in: {exports_dir}")
    enc_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return enc_files[0]


def should_store_memory(text: str) -> bool:
    """Mirror brain_flow's smart remember gate without requiring LLM/Redis runtime."""
    normalized = text.lower().strip()
    if not normalized or normalized.endswith("?"):
        return False
    return any(keyword in normalized for keyword in IMPORTANT_KEYWORDS)


def classify_turn(text: str) -> str:
    """Experimental triage. Review candidates require explicit human consent."""
    line = text.strip().casefold()
    if re.search(r"\b(password|secret|api key|token|pin|passphrase)\b", line):
        return "review"
    if not line or line.endswith("?") or re.match(r"^(what|why|how|when|where|who)\b", line):
        return "skip"
    if re.search(r"\b(prefer|remember|use|uses|run|runs|switched|deploy|keep)\b", line):
        return "store"
    return (
        "review"
        if any(re.search(r"\b" + re.escape(word) + r"\b", line) for word in IMPORTANT_KEYWORDS)
        else "skip"
    )


def vault_headers(url: str) -> dict[str, str]:
    """Only send credentials to an explicitly pinned gateway."""
    token = os.getenv("BRAINVAULT_TOKEN", "")
    if not token:
        return {}
    if url.rstrip("/") != os.environ.get("BRAINVAULT_GATEWAY", "").rstrip("/"):
        raise ValueError("Gateway URL does not match BRAINVAULT_GATEWAY")
    return {"Authorization": "Bearer " + token}
