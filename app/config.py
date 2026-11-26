"""Environment-backed configuration for the auth layer.

- Loads project-root ``.env`` **once** on import (override=False, so existing
  process env always wins; test monkeypatch of ``os.environ`` is respected).
- Values are read on demand (not cached). Nothing here is ever logged.
- Fail-closed: placeholders / unknown-shaped values for GOOGLE_WEB_CLIENT_ID
  disable the provider rather than silently accepting them.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import urlsplit


# ---- dotenv load (once, idempotent) --------------------------------------

_DOTENV_LOADED = False


def _load_dotenv_once() -> None:
    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    _DOTENV_LOADED = True
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv  # type: ignore
        # override=False: existing env (and pytest monkeypatch) wins.
        load_dotenv(env_path, override=False)
    except Exception:
        # Fallback minimal parser so the app works even if python-dotenv is
        # missing. Matches ``KEY=VALUE`` lines, ignores comments/blank lines.
        try:
            with env_path.open("r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v
        except OSError:
            pass


_load_dotenv_once()


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


# ---- DEMO mode ------------------------------------------------------------

def demo_mode_enabled() -> bool:
    """Default is OFF. .env.example turns it on for localhost opt-in only."""
    return _truthy(os.environ.get("DEMO_MODE", "false"))


# ---- Origin ---------------------------------------------------------------

_LOCALHOST_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigError(RuntimeError):
    pass


def _parse_origin(raw: str) -> tuple[str, str, int | None]:
    try:
        p = urlsplit(raw.rstrip("/"))
        port = p.port
    except ValueError as exc:
        raise ConfigError("origin URL is invalid") from exc
    if p.scheme not in {"http", "https"}:
        raise ConfigError("origin scheme must be http or https")
    if p.username or p.password or p.query or p.fragment:
        raise ConfigError("origin must not carry credentials/query/fragment")
    if p.path not in ("", "/"):
        raise ConfigError("origin must not carry a path")
    host = (p.hostname or "").lower()
    if not host:
        raise ConfigError("origin must have a host")
    return p.scheme, host, port


def app_origin() -> str:
    """Canonical browser-facing origin. Validated strictly."""
    raw = (os.environ.get("APP_ORIGIN") or "http://localhost:8765").rstrip("/")
    scheme, host, port = _parse_origin(raw)
    if scheme == "http" and host not in _LOCALHOST_HOSTS:
        raise ConfigError("non-local origin requires HTTPS")
    return raw


def _origin_is_https() -> bool:
    return app_origin().startswith("https://")


def _origin_is_localhost_http() -> bool:
    try:
        scheme, host, _ = _parse_origin(app_origin())
    except ConfigError:
        return False
    return scheme == "http" and host in _LOCALHOST_HOSTS


# ---- Session cookie security ---------------------------------------------

def session_cookie_secure() -> bool:
    """Auto-true behind HTTPS origin. Localhost HTTP dev may opt out.

    An explicit ``SESSION_COOKIE_SECURE=false`` for a non-localhost origin is
    treated as unsafe misconfig and ignored (we still return True).
    """
    raw = os.environ.get("SESSION_COOKIE_SECURE")
    if _origin_is_https():
        return True
    if raw is None:
        # localhost dev default: off.
        return False
    if _truthy(raw):
        return True
    # Explicit false: only honour for localhost http.
    if _origin_is_localhost_http():
        return False
    # Non-local http with explicit false → unsafe, force secure true.
    return True


# ---- Google Web Client ID -------------------------------------------------

_CLIENT_ID_RE = re.compile(r"^[0-9A-Za-z._-]+\.apps\.googleusercontent\.com$")
_PLACEHOLDER_PREFIXES = ("REPLACE_", "YOUR_", "CHANGE_", "<", "XXXX")


def google_web_client_id() -> str | None:
    cid = (os.environ.get("GOOGLE_WEB_CLIENT_ID") or "").strip()
    if not cid:
        return None
    upper = cid.upper()
    if any(upper.startswith(p.upper()) for p in _PLACEHOLDER_PREFIXES):
        return None
    if not _CLIENT_ID_RE.match(cid):
        return None
    return cid


def google_enabled() -> bool:
    try:
        app_origin()
    except ConfigError:
        return False
    return google_web_client_id() is not None


def enabled_providers() -> list[str]:
    out: list[str] = []
    if google_enabled():
        out.append("google")
    return out


def public_config() -> dict:
    """Shape returned by GET /v1/auth/providers. Public fields only."""
    providers: list[dict] = []
    if google_enabled():
        providers.append({
            "id": "google",
            "label": "Google",
            "client_id": google_web_client_id(),
            "mode": "gis-id-token",
        })
    try:
        origin = app_origin()
    except ConfigError:
        origin = None
    return {
        "origin": origin,
        "providers": providers,
        "demo_mode": demo_mode_enabled(),
    }
