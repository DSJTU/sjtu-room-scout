# Windows Support Plan

Status: implementation complete; Windows runner verification pending. Scope is native Windows 10/11 for the Python service, CLI,
checks, and documentation. The API/contract and web behavior stay unchanged.

## Goals

- Make a fresh Windows checkout runnable with `uv`, Node 22, and pnpm.
- Provide Windows check entry points equivalent to `./check`.
- Use a native Windows cache location while preserving XDG and `--state`
  overrides.
- Make generated files and Git checkouts deterministic across platforms.
- Add a real Windows CI job so this does not regress silently.

## Non-goals

- MSI/installer, Windows service, tray app, or startup integration.
- WSL-specific behavior; WSL can keep using the Bash workflow.
- API, SQLite schema, cache content, or frontend feature changes.
- New runtime dependencies.

## Decisions

- Cache root order: `XDG_CACHE_HOME` (explicit override), then Windows
  `LOCALAPPDATA`, then `%USERPROFILE%\AppData\Local`; POSIX stays `~/.cache`.
- Add `check.ps1` plus a thin `check.cmd` wrapper. Do not rewrite the Bash
  `check` script.
- Keep source files LF and PowerShell/cmd files CRLF through `.gitattributes`.
- Generate `web/src/contract.ts` as explicit UTF-8 with LF.
- Validate native Windows in GitHub Actions and leave WSL to the Unix path.
- Fix redirected CLI output encoding only if the Windows smoke test exposes a
  problem; otherwise leave console behavior to PEP 528.

## Acceptance Criteria

- [ ] Fresh Windows checkout runs `uv sync`, `pnpm --dir web install`,
      `pnpm --dir web build`, and `uv run room-scout serve`.
- [ ] `.\check.ps1` and `check.cmd` run the same checks as `./check` and return
      nonzero on failure.
- [ ] Default cache is `%LOCALAPPDATA%\sjtu-room-scout\state.db`; XDG and
      `--state` still override.
- [ ] `contract_gen --check` passes on Windows; generated contract is UTF-8/LF.
- [ ] Windows CI (`windows-latest`) passes (workflow added; not run here).
- [x] CLI Chinese output is configured for redirected UTF-8 output on Windows.
- [x] Existing Linux `./check` remains green.

## Phases

### Phase 1: Platform paths, encoding, and line endings

- [x] Add Windows cache-root selection and tests.
- [x] Make contract generation deterministic UTF-8/LF and test it.
- [x] Add `.gitattributes` for LF sources and CRLF Windows scripts.
- [x] Update the README cache-path and Windows path notes.

Notes: `_cache_root` now checks `XDG_CACHE_HOME`, then `LOCALAPPDATA` on
`sys.platform == "win32"`, then `%USERPROFILE%\AppData\Local`, with the POSIX
fallback unchanged. Tests simulate Windows without constructing a WindowsPath
on Linux. Contract generation reads/writes explicit UTF-8 and LF. `.gitattributes`
forces LF for text and CRLF for PowerShell/cmd scripts. Verified with targeted
pytest, mypy, Ruff, and `contract_gen --check`.

### Phase 2: Windows check entry points

- [x] Add `check.ps1` mirroring `check`.
- [x] Add `check.cmd` wrapper for cmd.exe.
- [x] Document Windows run and check commands.

Notes: `check.ps1` mirrors every `check` step, sets the working directory to the
repository root, enables `PYTHONUTF8` for child tools, and exits on the first
non-zero native command. `check.cmd` invokes Windows PowerShell with
`-ExecutionPolicy Bypass`. The scripts are checked in with CRLF through
`.gitattributes`; Linux was not able to execute PowerShell locally.

### Phase 3: Windows CI

- [x] Add Ubuntu/Windows GitHub Actions matrix.
- [ ] Run frozen dependency installation, `check.ps1`, and Windows smoke checks.
- [ ] Document CI results and any follow-up.

Notes: `.github/workflows/check.yml` runs Ubuntu and Windows, installs frozen
Python and pnpm dependencies, runs `./check` or `./check.ps1`, and adds a Windows
smoke for `tzdata`, the default cache path, redirected UTF-8 output, and the
`sections` command. The first CI run exposed a host-timezone assumption in
`web/src/lib/draft.test.ts`; those calls now pass `Asia/Shanghai` explicitly.
It also emitted Node.js 20 action deprecation warnings, so the workflow uses the
Node 24 action majors (`checkout@v5`, `setup-uv@v7`, `setup-node@v5`,
`pnpm/action-setup@v5`). The updated workflow still needs a push or pull request
to run.

### Phase 4: Windows smoke and finish

- [ ] Verify native service, API, browser, cache path, CLI, and path-with-spaces.
- [x] Decide and implement stdout encoding handling if needed.
- [x] Run the full Linux `./check` and finish documentation.

Notes: redirected CLI output now reconfigures non-TTY Windows stdout/stderr to
UTF-8; console output remains on PEP 528. The helper has focused unit tests, and
the Windows CI smoke prints Chinese after calling it. Native Windows service,
browser, path-with-spaces, and firewall checks remain pending because no
Windows runner is available in this environment; the workflow is the required
gate.

## Verification

Targeted checks: `uv run pytest tests/test_store.py tests/test_contract.py`,
`uv run mypy`, `uv run ruff check .`, and
`uv run python -m room_scout.contract_gen --check`. Phase 2 requires a Windows
runner or GitHub Actions. Phase 3/4 require the workflow to pass on both OSes.
