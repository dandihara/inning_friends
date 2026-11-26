"""로컬 git credential helper 가 알려주는 GitHub 식별자/권한만 조회한다.

- 토큰/비밀번호는 절대 출력하지 않는다.
- 공개 저장소 publish 전, 현재 로그인 계정이 의도한 사용자(dandihara 등)와
  일치하는지 수동 점검용. API 응답은 `authenticated_login`,
  `permissions`(pull/push/admin)만 남긴다.
- 기본 호스트는 github.com. 대상 저장소는 `GH_CHECK_REPO` 환경변수(없으면
  로컬 `git config remote.origin.url` → `owner/repo` 로 추론).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.error
import urllib.request


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _resolve_repo() -> str | None:
    envval = os.environ.get("GH_CHECK_REPO")
    if envval:
        return envval
    url = _git("config", "--get", "remote.origin.url")
    match = re.search(r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/.]+)", url)
    if match:
        return f"{match['owner']}/{match['repo']}"
    return None


def main() -> int:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        timeout=20,
    )
    if result.returncode:
        print(json.dumps({"credential_available": False, "exit_code": result.returncode}))
        return 1
    credential = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    token = credential.get("password")
    local_username = credential.get("username")
    if not token:
        print(json.dumps({"credential_available": False}))
        return 1

    def get(path: str) -> dict:
        req = urllib.request.Request(
            "https://api.github.com" + path,
            headers={
                "Authorization": "Bearer " + token,
                "Accept": "application/vnd.github+json",
                "User-Agent": "Inningmate-local-account-check",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return {"http_status": error.code}

    user = get("/user")
    repo_slug = _resolve_repo()
    repo_payload: dict = {}
    if repo_slug:
        repo_payload = get(f"/repos/{repo_slug}")

    print(
        json.dumps(
            {
                "credential_username": local_username,
                "authenticated_login": user.get("login"),
                "user_http_status": user.get("http_status"),
                "repository": repo_payload.get("full_name") or repo_slug,
                "permissions": repo_payload.get("permissions"),
                "repository_http_status": repo_payload.get("http_status"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
