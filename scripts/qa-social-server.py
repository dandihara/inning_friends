"""Isolated backend fixture for scripts/qa-social.mjs.

Runs the real app on an ephemeral port (``QA_PORT``) against an isolated sqlite
database (``INNINGMATE_DB`` set by the Node runner), with ``DEMO_MODE=true`` so
the browser can bootstrap three actor identities through ``/v1/auth/signup``.

There is NO production bypass: this fixture only sets environment variables and
forwards to ``uvicorn app.main:app``. The social operations exercised by
``qa-social.mjs`` go through the documented ``/v1/social/*`` contract in
``docs/social-mvp-contract.md`` — no test-only shortcut endpoints are added.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: F401 (import side-effects: route registration)


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ["QA_PORT"])
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
