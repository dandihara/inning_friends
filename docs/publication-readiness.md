# Publication readiness report

Prepared: 2026-11-26 Asia/Seoul.
Owner: Claude (final source prep). Codex will perform the final commit/push.

이 문서는 공개 저장소 https://github.com/dandihara/inning_friends 로의 발행
직전 Claude 가 수행한 검증/정리 결과를 요약한다. **Claude 는 commit/push/
OAuth/identity 변경을 수행하지 않는다.**

## 1. Validation results (recorded here, not rerun by Codex)

### 1.1 Fresh-clone reproducibility
스테이지된 index tree 를 `git checkout-index --all --prefix=tmp/fresh-clone-review/`
로 추출하여 로컬 캡처 파일 없이 재현 가능한지 확인했다. 실행은
`D:\moon_claude\.venv\Scripts\python` 을 절대 경로로 호출해 프로젝트 venv 를
공유했고, 추출 트리 안의 `data-import/kbo/raw|normalized`,
`data/inningmate.sqlite3`, `tmp/` 등 ignored 산출물은 존재하지 않는 상태였다.

- `python -m pytest tests`:
  **44 passed, 30 skipped, 6 warnings in ~13s**
  - 30 skip 은 전부 `test_kbo_importer.py`(월간 16) + `test_kbo_annual_import.py`(연간 14)
    의 `pytest.skipif` (로컬 KBO 스냅샷 부재). 설명 로그 포함.
  - 재작성된 `test_kbo_dry_run_legacy.py` 2 건은 합성 fixture 로 통과.
- `cd services/ai && python -m pytest`:
  **3 passed, 1 warning in ~0.5s** (health + 입력 검증 + 503 model_not_configured).

### 1.2 Local-with-data run (reference)
동일 venv 로 작업 디렉토리에서 실행:
- `python -m pytest tests`: **74 passed** (기본 60 + 연간 14).
- Local DB 집계는 기존 보고와 동일: `total 825 = sample 18 + official 807`,
  `final 734 (regular 720 + postseason 14)`, `canceled 73`, `attendances 12` 보존.

### 1.3 Count summary
| 환경 | pytest tests | AI tests | 설명 |
| --- | --- | --- | --- |
| Fresh clone (공개 저장소 그대로) | 44 passed, 30 skipped | 3 passed | 캡처 파일 없음, skip 은 설계대로 |
| Local (D:\moon_claude, 캡처 보존) | 74 passed | 3 passed | 연간 적재 14 자동 포함 |

UI/브라우저 QA 는 이번 패스에서 UI 코드 변경이 없어 재실행하지 않았다
(이전 결과: `qa-browser.mjs` 18/18, `qa-ui-flows.mjs` 22/22).

## 2. Changed files in this pass

실제로 손 댄 파일만 기재. 전부 Claude 가 재스테이지했다.

- `.gitignore` — `docs/github-auth-current.md`, `docs/ui-polish-complete.flag` 추가.
- `tests/test_kbo_dry_run_legacy.py` — ignored 된 월간 KBO 파일 대신 테스트 내부
  합성 fixture (`synthetic:game-001/002`) 를 쓰도록 재작성. 두 테스트 모두 통과.
- `docs/reports/kbo-*-annual-{dryrun,import,reimport}.json` (6 개) — 절대 경로
  `D:\moon_claude\data\inningmate.sqlite3` → `sqlite:///<INNINGMATE_DB>` 로 치환,
  `file` 필드는 `data-import/` 기준 상대 경로로 정규화, `backup_path` 는 파일명만
  `data/backups/…sqlite3` 으로 유지. 집계/SHA256/카운트는 그대로.
- `docs/implementation-status.md` — §1.5 테스트 카운트 42 → 74 로 정정 (공개 저장소에서
  skip 될 경우도 명시), §5 재현 명령을 PowerShell + 기본 포트 8765 + source=official
  안내로 교체.
- `docs/WORKLOG.md` — `--annual regular`/`--annual postseason` (파서에 없는 인자) 를
  `--annual` 단일 boolean 으로 수정. Node 20+, `npm ci`, PowerShell venv 흐름을 명시.
- `README.md` — PowerShell 설치/실행, `npm ci`, 실제 DB + 8765 기본값, 807 공식
  `source=official` 노출 안내, 2026 1 회성 스냅샷 + raw/normalized 미공개 문구,
  포항야구장 추가, AI 서비스 `unconfigured` 명시.
- `design/README.md` — 익스포트 재생성 안내 포트 8766 → 8765, 브랜드 일러스트
  설명을 "Codex 내장 image_gen + Claude 가 작성한 화면 코드" 로 통일 (편집 가능
  Figma 파일 주장 없음).

## 3. Removed from public index (local files preserved)

- `docs/ui-polish-complete.flag` — `git rm --cached` 로 index 에서만 제거.
  로컬 파일은 유지 (`ls docs/ui-polish-complete.flag` OK). `.gitignore` 로 재추가 방지.
- `docs/github-auth-current.md` — 애초에 staged 가 아니었고 (`??` 상태), 이번에
  `.gitignore` 로 명시 제외. 로컬 파일 유지.

## 4. Privacy / secret scan

Staged 트리 대상 regex 스캔 (`bongmoon|maihub|hambongmoon|C:\\Users|D:\\moon|
/home/|/Users/|@maihub.ai|@gmail|@naver|password|token=`):
- 치환 후 **개인 이메일·기계 사용자명·절대 비공개 경로 매치 없음**.
- `app/auth.py`, `scripts/check_github_account.py` 의 `secrets`/`token` 은 각각
  `secrets.token_hex`, 자격증명 조회용 변수명 (의도된 코드 기호).
- `app/main.py` 의 `nickname="문득야구"` 는 샘플 데모 사용자명 (공개 의도).
- Ports (8765/8766/8780) 는 로컬 바인딩 안내용으로 유지.
- 저자/커미터는 Codex 가 설정한 저장소-로컬 `Moon <23503161+dandihara@users.noreply.github.com>`
  만 사용될 예정 (공개 noreply). Claude 는 identity 를 바꾸지 않았다.

## 5. Dataset / runtime boundaries (reiterated)

공개 저장소 포함:
- 수집기(`scripts/normalize_kbo_snapshot.py`), 적재기(`app/importers/kbo_games.py`),
  리포트(`docs/kbo-import-report.md`, `docs/kbo-annual-import-report.md`,
  `docs/reports/kbo-*-annual-*.json`), WORKLOG, 디자인 자산.
- 로컬 fixture 대신 합성 테스트를 사용하므로 fresh clone 에서 단위 테스트가 모두 통과.

제외 (로컬 전용, 삭제하지 않음):
- `data/` 실 DB/백업/legacy, `data-import/kbo/raw|normalized/*`, `tmp/`,
  `services/ai/.venv|modelcache|artifacts`, `.env*`, runtime handoff
  (`CLAUDE_HANDOFF.md`, `docs/claude-*.{log,txt}`, `docs/claude-return.md`,
  `docs/claude-task-state.json`, `docs/continuation-state.json`,
  `docs/proposal-extracted.txt`), `docs/github-auth-current.md`,
  `docs/ui-polish-complete.flag`.

## 6. Remaining limits / what Claude did NOT do

- 공개 저장소에 commit/push 를 수행하지 않았다. 최종 push 는 Codex 담당.
- OAuth/credential helper/git identity 를 변경하지 않았다.
- UI/디자인/AI feature 코드는 수정하지 않았다 (문서/테스트/보고서 메타데이터만).
- 로컬 DB (`data/inningmate.sqlite3`), 백업, raw KBO 응답을 삭제하지 않았다.
- 포트 8765 로 실제 돌고 있을 수 있는 메인 서버 프로세스는 건드리지 않았다
  (코드 변경 없음, 재시작 불필요).

## 7. Suggested final Codex steps (reference, not executed)

1. `python scripts/check_github_account.py` 로 `dandihara` + `push=true` 재확인.
2. `git log -1 --format='%an <%ae>'` 로 저장소-로컬 identity 가 noreply 인지 재확인.
3. `git status --short` 로 staged 112 파일 (A/M) 확인, 신규 untracked 중 ignored
   아닌 것이 없는지 확인.
4. `git ls-remote https://github.com/dandihara/inning_friends.git` 로 원격 상태
   확인 후 (현재 비어 있음) `git commit` → `git push -u origin main`.
