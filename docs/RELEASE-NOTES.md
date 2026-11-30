# v0.21.0-rc.2 — Release blocker fixes & modular 4-method connection architecture
- **Release blockers resolved:**
  - `test_all.py`: permits only explicitly registered OS-dependent skips when running on a non-matching OS; dependency or unexpected skips still fail the run.
  - `tests/test_v019.py`: scoped XDG data-dir tests to Linux and added corresponding Windows (`%LOCALAPPDATA%`) and macOS (`~/Library/Application Support`) data-dir tests (plus cross-platform mocked coverage).
  - `packaging/smoke_migration.py`: fixed `core` module resolution when `launcher.parent` does not contain `core.py` (such as inside macOS `CommerceHub.app/Contents/MacOS`), and explicitly closed SQLite connections.
  - `packaging/build_macos.py`: passed binary path to `osascript` safely via `on run argv` + `quoted form of (item 1 of argv)` without shell/AppleScript string interpolation; normalized `Info.plist` `CFBundleShortVersionString` and `CFBundleVersion` to numeric `0.21.0`.
  - `packaging/smoke_windows.py` & `desktop.py`/`app.py`: refused PASS when Windows setup EXE or uninstaller (`unins*.exe`) is missing, enforced strict UTF-8 console/pipe output, closed SQLite connections via `contextlib.closing`, and terminated PyInstaller onefile child process trees cleanly.
  - Dependency verification: tested in an isolated venv with exact `requirements.txt` pins (`openpyxl==3.1.5`, `defusedxml==0.7.1`, `Pillow==13.0.0`) and scanned with `pip-audit` (`No known vulnerabilities found`); Ubuntu distro apt packages and unbuilt Windows/macOS binaries remain unverified by `pip-audit`.
- **Modular 4-method connection architecture (`marketplace/connections.py`, `marketplace/browser_assistant.py`):**
  - Supports `api_credentials`, `official_oauth`, `browser_assistant`, and `file_transfer` across the 6 built-in marketplaces and dynamically registered/custom future channels.
  - Added allowlisted official HTTPS seller-panel safe redirection (`/panel_redirect`) and user-controlled synthetic browser assistant verification (`/assistant_synthetic`, `tests/fixtures/synthetic-seller-panel.html`).
  - Rejects and never collects or stores account passwords, session cookies, or MFA/OTP codes; preserves the browser extension's low-permission profile (`sidePanel` only on Chromium, no permissions on Firefox/Opera, `connect-src 'none'`); keeps real marketplace automation disabled until platform permissions and real test access are verified.
- Unified desktop package version at `0.21.0-rc.2` (`0.21.0-rc2` / `0.21.0~rc2`); browser extension manifest versions remain `0.21.0`.

# v0.21.0-rc.1 — Release candidate finalization
- Retain all v0.20 and beta2/beta3 features and security protections (loopback HTTP, Host/Origin/CSRF, CSP, ephemeral session lock, POSIX 0700/0600 permissions, defusedxml fail-closed XLSX checks, zero marketplace writes).
- Expanded all 28 desktop locale overlays from the beta3 seed to cover the full static desktop dictionary (`locales/desktop-en.json`, 1,022 entries including previously unwrapped `read_ui.py` notice, ARIA labels, HTTP feedback, and progressive `workspace.js` strings). Updated `lang`/`dir` body metadata, RTL logical CSS properties (`ar`, `ur`, `fa`), and truthful assisted-translation notices (`desktop-notices.json`) pending native-speaker review.
- Added Mozilla Firefox real runtime smoke (`packaging/smoke_firefox.py`, Marionette temporary add-on), store listing/privacy/Safari feasibility guide (`docs/EXTENSION-STORE.md`), native macOS build recipe (`packaging/build_macos.py` for `.app`/ZIP/DMG, preserving terminal access-code visibility), Windows auth/migration/installer smoke (`packaging/smoke_windows.py`), and SHA-pinned GitHub Actions CI across `ubuntu-latest`, `windows-latest`, `macos-15` (arm64), and `macos-15-intel` (x86_64).
- Unified desktop package version at `0.21.0-rc.1` (`0.21.0-rc1` / `0.21.0~rc1`); browser extension manifest versions remain `0.21.0`. Windows/macOS native builds, independent security audit, browser store approvals, and live API checks remain pending.

# v0.21.0-beta.3 — Partial multilingual desktop details
- Retain the beta2 Excel security fix (owner verified six real security tests and Linux/Chromium smoke). Propagate the owner-tested XLSX exception normalization.
- 28 additional assisted desktop overlays, 58 core terms plus existing shared terms. 99–108 changed entries per locale out of 955, including partially translated HTML; English fallback and truthful notice remain. Not full 30-language detail translation.
- Browser extension archives unchanged. Native language and RTL/mixed-language accessibility review outstanding.
- Export outstanding static localization work offline. No service, new runtime dependency or customer-data translation.

# v0.21.0-beta.2 — Excel security hardening candidate
- Require active defusedxml protection before XLSX import, including checks for a disabled or substituted streaming parser.
- Keep CSV, all other product features, and existing database paths unchanged.
- Update desktop packaging dependencies; rebuild Debian and portable artifacts. Browser bundles remain identical at 0.21.0.
- Final positive XLSX and real browser regression requires the operator environment with defusedxml installed.

# v0.21.0-beta.1 — Expanded desktop localization and Linux distribution
- v0.20 preserved. Owner's Linux log: 412 Python + 28 JS + 12 synthetic fixture checks passed; package tests passed.
- English detailed-screen translation dictionary covering catalog, orders, finance, automation, publishing, read snapshots, studio and help. Turkish stays canonical; locale-aware read-only display. All 30 shell and extension locales retained. Some dynamic feedback/source records remain Turkish. Other desktop details fall back to English, not 30 complete translations.
- Portable user-local installation with unique launcher, versioned app files and existing-version refusal.
- Optional real Chromium verification uses temporary browser profile and demo database; no browser downloaded. Missing prerequisites result in BLOCKED. Firefox/Opera real browser tests pending.
- Debian, portable and three extension bundles; RPM/AppImage/Flatpak and Windows binaries not built here.
- No live API verification, live writes, external publication, sponsorship or paid service. Not an independent security audit.
