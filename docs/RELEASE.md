# Release / distribution plan

Current status: global workspace candidate (`v0.22.1-rc3`). Do not push to public stores until the requested platform is tested and accepted. Source is staged privately. No public release, store submission, paid certificate or sponsor registration has been performed.

## Build
- **Linux DEB:** `python3 packaging/build_deb.py` (`dpkg-deb` required). Local source packages do not require `sudo` to build. Install only on target with `apt`. Existing user data stays outside the package.
- **Local release gate:** install the exact `requirements.txt` pins and `requirements-audit.txt` in the active virtual environment before running `bash FINAL_CHECK.sh`. The script rejects dependency-version drift and requires the pinned `pip-audit==2.10.1`; it emits runtime and native-build CycloneDX SBOMs. It does not perform Windows/macOS builds.
- **Portable Linux:** `python3 packaging/build_portable.py` after Debian build. Host Python 3.10+, Pillow, openpyxl and defusedxml required (not AppImage).
- **Policy documents:** `PRIVACY.md`, `TERMS.md` and `SECURITY.md` are included in the Debian runtime/documentation payload, Windows portable ZIP, macOS app resources and all three extension ZIPs. The browser extension still has a narrower data scope than the desktop application.
- **Extensions:** `python3 packaging/build_extensions.py` (Pillow). Builds three unsigned MV3 ZIPs (`chromium`, `firefox`, `opera`) with one shared panel implementation (`0.22.1`). See [EXTENSION-STORE.md](EXTENSION-STORE.md) for store metadata, privacy disclosures, install guide, and Safari feasibility note.
- **Windows (native runner required):** On Windows Python 3.14.10 with `requirements.txt`, `requirements-native-build.txt` and `requirements-audit.txt` installed, run `python packaging/build_windows.py`, `python packaging/smoke_desktop.py dist/Esnafci.exe`, and `python packaging/smoke_windows.py dist/Esnafci.exe --portable-only`. Distribute only the portable ZIP (includes LICENSE, NOTICE, third-party notices and collected license texts), not a bare EXE. The optional Inno Setup installer is disabled pending confirmation of its exact redistribution license. Unsigned EXE/installer may trigger OS warnings; no bypass instructions. Sign releases only after publisher signing decision.
- **macOS (native runner required):** On macOS Python 3.14.10 with `requirements.txt`, `requirements-native-build.txt` and `requirements-audit.txt` installed, run `python packaging/build_macos.py` to produce `dist/Esnafci.app`, `esnafci-macos-<arch>-0.22.1-rc3.zip`, and `.dmg` (if `hdiutil` is available). Verify `plutil -lint dist/Esnafci.app/Contents/Info.plist`, then smoke with `python packaging/smoke_desktop.py dist/Esnafci.app/Contents/MacOS/Esnafci` and `python packaging/smoke_migration.py dist/Esnafci.app/Contents/MacOS/Esnafci`. Ad-hoc/unsigned candidate only; Developer ID signing and notarization are separate. Separate `macos-15` (arm64) and `macos-15-intel` (x86_64) CI matrix jobs — no universal binary claim.
- **CI (`.github/workflows/ci.yml`):** Minimal `contents: read` permissions, actions pinned to resolved commit SHAs, no secrets or automatic release. Linux, Windows, and macOS native jobs are configured to run `test_all.py`, build platform artifacts, run smoke checks, and upload unsigned artifacts. The workflow now targets CPython 3.14.10 on all runners and runs pinned pip-audit checks that emit CycloneDX JSON SBOMs for runtime and native-build requirements; these changes have not yet been validated on the current branch.

Private staging uses manual-only CI (no push/PR triggers). Do not dispatch until the maintainer confirms a no-charge runner allowance.

## Trademark clearance — BLOCKED

The former working title Commerce Hub was retired at the maintainer's direction on 2026-11-30. The new private candidate name is Esnafci (ASCII brand spelling). Preliminary internet and app-store search did not identify a matching e-commerce software name; formal TÜRKPATENT, EUIPO/TMview, WIPO/Madrid and target-market similarity searches are still outstanding. Do not publicly distribute or advertise the candidate before clearance. The following evidence concerns the **former** working title only. Preliminary U.S. research identified:
- COMMERCEHUB, Serial 75721262 / Registration 2464992, for online software enabling suppliers and buyers to process commercial documents; public trademark records report renewal in 2020 and current ownership associated with Commerce Technologies / Rithum.
- COMMERCEHUB (stylized), Serial 86009935 / Registration 4488114, for software used in supply-chain integration, fulfillment and catalog content management; a 2023 USPTO renewal notice is publicly indexed.

These goods/services overlap materially with this project's e-commerce/catalog/fulfillment purpose. This is not a legal opinion on infringement or geographic scope, but it is enough to rule out release under the former working title; the new name requires its own review. A disclaimer does not cure a confusingly similar mark. For Esnafci, complete official searches in Türkiye, EUIPO, WIPO/Madrid and intended markets. See [TÜRKPATENT search](https://www.turkpatent.gov.tr/research). No claim of trademark registration or clearance.

Sources for preliminary screening: [USPTO Official Gazette 2001](https://www.uspto.gov/web/trademarks/tmog/20010403_OG.pdf), [USPTO TTAB proceeding 91263984](https://ttabvue.uspto.gov/ttabvue/ttabvue-91263984-OPP-81.pdf), [USPTO Official Gazette 2013](https://www.uspto.gov/web/trademarks/tmog/20131210_OG.pdf), and the indexed [2023 renewal notice](https://uspto.report/TM/86009935/ACR20230911235518/). Confirm live status and chain of title directly in USPTO TSDR before relying on these records.

## Gate before public stable release
- [ ] Clean Linux Mint install, upgrade, persistent DB migration, uninstall preserves user data.
- [ ] Clean Windows native portable EXE/ZIP build, permissions, migration and clean launch. Inno Setup installer remains disabled until its redistribution terms are cleared.
- [ ] Clean macOS native CI/local builds (arm64 and x86_64), permissions, migration, and signing/notarization decision.
- [ ] Chrome (interactive developer mode), Brave, Edge, Opera real extension runtime verification (Playwright Chromium + Mozilla Firefox Marionette runtime verified locally).
- [ ] Native-speaker linguistic review and RTL visual/accessibility check across the 28 assisted desktop overlays.
- [ ] Independent security review of local server and data handling.
- [ ] Review the final native bundles and record all bundled dependency licenses, notices, and redistributable runtime/library terms. Linux uses system-installed dependencies; preserve upstream package notices.
- [ ] Independent CVE/vulnerability audit of pinned Python dependencies (`openpyxl==3.1.5`, `et-xmlfile==2.0.0`, `defusedxml==0.7.1`, `Pillow==13.0.0`, `PyInstaller==6.22.3`) and the CPython 3.14.10 native runtime. Current-branch audit and SBOM outputs remain pending.
- [ ] Real credential read-only tests and marketplace terms, only when API access exists.
- [ ] Browser store privacy declarations and approvals.
- [ ] Complete Esnafci trademark clearance before any public branding, repository visibility change, store listing or release.
- [ ] Rewrite the Git commit history to remove maintainer private email addresses before making the repository public. Back up every ref, coordinate with any collaborators, and force-push only after the maintainer explicitly approves the destructive history rewrite. GitHub's "Keep my email addresses private" and "Block command line pushes that expose my email" settings must be enabled; new commits must use the account's noreply address. A .mailmap alone does not remove email from commit objects.
- [ ] Confirm copyright ownership/provenance for all source code, generated assets, fonts, icons, screenshots and sample data; replace any item whose redistribution rights cannot be demonstrated. AI assistance is not itself proof of copyright ownership.
- [ ] Enable and test GitHub private vulnerability reporting after approved public visibility and before distributing releases.
- [ ] Verify that no public-facing support/contact field exposes a personal email or private contact detail.
- [ ] GitHub release with SHA256, signed builds where feasible.
- [ ] Optional GitHub Sponsors after tax/SGK clarification; no funding account assumed.

## RC3 release boundaries

- Product-first attribution: maintainer handle in the project copyright notice and package metadata; no personal names in public-facing source. Legacy Firefox and macOS identifiers, database paths, file-format markers, account fingerprint salt and HTTP preference cookies remain unchanged for compatibility. New executable/package names apply to the new candidate; prior preview installs can remain until explicitly removed. The new Debian package declares Conflicts/Replaces for the earlier package, whose files are separate from user data.
- XLSX templates reject formula/error cells throughout the workbook, not just the first 2,000 rows and 100 columns. Merged-cell expansion above 100,000 cells is rejected before workbook loading. Existing unsupported formats remain unsupported.
- Windows/macOS builds, third-party bundled license review, dependency vulnerability audit and real marketplace access remain separate acceptance gates.
