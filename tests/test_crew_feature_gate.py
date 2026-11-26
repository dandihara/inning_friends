"""Check import-time deployment scope in an independent process."""
import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("enabled", [False, True])
def test_crew_endpoints_are_explicit_opt_in(enabled):
    env = dict(os.environ, FEATURE_CREWS="true" if enabled else "false")
    code = (
        "from app.main import app; "
        "paths=app.openapi()['paths']; "
        f"assert ('/v1/crews' in paths) is {enabled!r}"
    )
    subprocess.run([sys.executable, "-c", code], env=env, check=True,
                   capture_output=True, text=True, timeout=30)
