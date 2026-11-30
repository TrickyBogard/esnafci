# Esnafci

<img src="assets/esnafci.svg" alt="Esnafci logo" width="88" height="88">

**Free, open-source, local-first e-commerce tools from Türkiye.**
**Ücretsiz, açık kaynak, yerel öncelikli e-ticaret araçları.**

> v0.22.1-rc3 — Global channel & file workspace candidate, not a production-ready marketplace integrator.
> **Limited public preview (prerelease), not a stable release.** Formal trademark review remains incomplete; no registration or legal clearance is claimed. Existing local data directories and file-format identifiers retain the historical namespace for compatibility.
> No Esnafci accounts, subscriptions, paywalls, tracking or marketplace write calls.
>
> **Live marketplace status: NOT TESTED / UNVERIFIED.** We have not had access to real seller accounts and the necessary credentials for live integration tests. No real marketplace API or seller-account test has been completed. Offline tests cover six marketplace targets using synthetic data only. This is not a production integration or a marketplace endorsement.

Manage your local product catalog, costs, indicative contribution, images, imported finance records, and safe offline simulations.

**[Download the preview from GitHub Releases](https://github.com/TrickyBogard/esnafci/releases)** — use the asset for your platform, not the automatic source-code ZIP. Initial distribution scope: Linux DEB, experimental binary/source RPM, portable Linux, and unsigned Chromium/Firefox/Opera extension ZIPs. The [Windows x64 portable preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview) includes the restart/re-login correction and passed Windows CI; personal-device retesting is still pending. Intel and Apple Silicon builds are available in the [separate macOS ZIP preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview); DMG, Flatpak and AppImage remain withheld. No Windows MSI/Setup installer or browser-store approval is claimed.

**New to Esnafci?** [Step-by-step user guide (English)](docs/USER-GUIDE.md) · [Adım adım kullanım kılavuzu (Türkçe)](docs/USER-GUIDE-tr.md). Learn which package to download, prepare a sample product, use file templates, calculate contribution, understand the simulations, and back up your data.

## Project status

Esnafci is an independent community software project. It is not an official integration, marketplace partner, accounting product or promise of production readiness. Marketplace names are used only to identify compatibility targets; no affiliation or endorsement is claimed. Feedback and real seller workflows are welcome.

**What has actually been tested:** automated offline product/order reads using synthetic API responses for Trendyol, Hepsiburada, Amazon Türkiye and ÇiçekSepeti; synthetic local-file bridges for Pazarama and GetirÇarşı. The checks cover 12 resource/target combinations, not real stores or API endpoints. Production access, authentication with real credentials and live end-to-end workflows are unverified. The application is not intended to replace a proven production integration or accounting system.

**Origin / Köken:** I am not an active e-commerce seller and have no hands-on experience managing real marketplace operations. I developed Esnafci with AI assistance to help someone close to me who sells online. It is intended as a free, practical open-source tool, not professional seller support or an official marketplace integration.

**Help us make Esnafci better:** Because I have not used it to run a real shop, there may be missing features, confusing workflows or assumptions that need correcting. Please share your experience, usability or accessibility feedback, translation corrections and feature suggestions through [GitHub Issues](https://github.com/TrickyBogard/esnafci/issues). Anonymized or synthetic examples are welcome; never include passwords, API credentials, real customer records or other private data. The goal is to improve Esnafci together with its users and keep it free, accessible and easy to use. We will do our best to address practical improvements within the project's scope and safety limits.

[🇹🇷 Türkçe rehber](docs/README-tr.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Privacy](PRIVACY.md) · [Version history (TR)](docs/HISTORY-tr.md) · [Terms](TERMS.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Release candidate evidence (2026-11-30): Linux Mint packages and real Chromium/Firefox runtime checks passed within the tested scope. The [latest macOS CI run](https://github.com/TrickyBogard/esnafci/actions/runs/46435490559) passed on Intel and ARM64 with Python 3.14.10; ZIP/DMG candidates are unsigned/ad-hoc. The [Windows x64 preview CI run](https://github.com/TrickyBogard/esnafci/actions/runs/46504738326) passed 489 Python tests (482 passed, seven allowed OS skips), 28 JavaScript checks, 12 synthetic marketplace checks, and native EXE demo, authentication, same-port restart/re-login, duplicate-listener refusal, stale form rejection, exit and migration checks. The 27 native library bytes match the previously inspected R2 inventory; Microsoft VC/UCRT/API-set DLLs are excluded. The manual personal-Windows re-login report prompted the correction; personal-device retesting remains pending. These are scoped candidate checks, not a comprehensive security or legal clearance. Live marketplace access, manual desktop checks on all targets, AppImage runtime license/source obligations and stable-release gates remain open. See [release evidence](https://github.com/TrickyBogard/esnafci/issues/1) and [release gates](docs/RELEASE.md).

## What's available

| Feature | Desktop | Browser extension |
|---|---|---|
| Catalog, inventory and Excel/CSV import | Local | — |
| Product image editing and batch drafts | Local | — |
| Unit contribution and pricing | Local | Independent calculator |
| Bulk pricing / conditions | Local | Spreadsheet TSV calculation |
| Minimum price for target contribution | Offline automation model | Local calculator |
| Finance and settlement comparison | File import | — |
| Order, inventory, pricing, publishing | Offline simulations | — |
| Six marketplace fixture readers & 4-method connection registry | API credentials, official OAuth, user-controlled browser assistant (synthetic-verified), file transfer | — |
| Real API, automatic writes, 24/7 sync | Not verified / automation disabled | Not available |
| Light/dark | Yes | Yes |
| UI languages | 30 UI locales (Turkish canonical, English base, 28 assisted overlays pending native review) | 30 complete UI locales (assisted translations) |

The application has no paid tiers or subscription fees. Desktop and extension have different scopes. Technical input and image size limits protect the local process, not a paid quota. No API key is needed for the synthetic demo. External marketplace providers may impose their own access, approval, rate-limit or service fees; these are outside the project. Contribution is an indicative model, not accounting profit or official commission advice.

## Quick start

Linux Mint / Ubuntu (run in the directory containing the downloaded DEB; when building from source, the file is inside `dist/`):

```sh
sudo apt install ./esnafci_0.22.1-rc3_all.deb
esnafci --demo
```

For persistent mode, start Esnafci from the application menu or run `esnafci`. The graphical launcher opens a private local welcome page in your default browser, without opening a terminal. Copy its access code, select **Open Esnafci**, and sign in. Use **Quit Esnafci** inside the workspace to stop the local server; merely closing the browser tab does not stop it. The private welcome file is removed on normal exit. Command-line users can still use `esnafci --no-browser` to obtain the URL and code in their existing terminal. Graphical launch must be verified on each target package. Demo data is separate and temporary. No internet access is needed by the application in either ordinary UI mode.

From source (Linux Python 3.12 tested locally; Python 3.14.10 verified on macOS native CI):

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python desktop.py --demo
python test_all.py
```

Existing `python3 app.py --demo --port 8766` and `upgrade.py` flows remain available. Installed persistent data moves to the per-user data directory **only when you explicitly migrate**. See the [migration guide](docs/README-tr.md).

**Windows x64 (experimental portable preview):** Download `Esnafci-Windows-portable.zip` from the [Windows x64 portable preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview). Target: Windows 10/11 x64; indirect compatibility outside the tested Windows CI runner is unverified. The native automated restart/re-login tests passed; personal-device double-click/re-login retesting remains pending. Extract the entire ZIP and double-click `Esnafci.exe`. Ordinary use needs no terminal, Python or Node.js. If a Microsoft VC runtime DLL is missing, install Microsoft's [official free x64 redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) separately. No Inno Setup installer is distributed. **macOS (experimental ZIP preview):** Download the correct architecture from the [separate macOS ZIP preview](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-macos-preview): arm64 for Apple Silicon or x86_64 for Intel. Extract the ZIP and open Esnafci.app in Finder. Both native CI builds and extracted-app smoke tests passed; the preview ZIP adds native license notices without changing application binaries. Requires macOS 13 or newer (CI tested macOS 15). Developer ID signing, notarization, personal-device Finder launch and restart/re-login remain unverified; Gatekeeper may block the unsigned app. DMG is withheld. See [packaging](docs/RELEASE.md). Never disable OS security protections to install untrusted files.

## Browser extension release candidates

Unzip the bundle corresponding to your browser. Chromium candidate: Chrome, Brave, Edge. Separate Opera and Firefox candidates use their own sidebar manifest. Use Load unpacked in the extensions manager, or Firefox's temporary add-on loader. The bundles are unsigned development candidates, not store-approved extensions. See [extension store & install guide](docs/EXTENSION-STORE.md) for privacy disclosures, permission justifications, and Safari feasibility notes. Browser runtime behavior must be verified separately per browser. The extension does not read shopping sites, inject content, or transfer data to the desktop. It can open the desktop panel on the default port on user request. See [Privacy](PRIVACY.md) for the exact storage and data-flow disclosures.

## Languages / Dil seçenekleri

30 locale options: Turkish, English, Spanish, Simplified Chinese, Traditional Chinese, Hindi, Arabic, French, Bengali, Portuguese, Russian, Urdu, Indonesian, German, Japanese, Vietnamese, Korean, Tamil, Telugu, Marathi, Punjabi (Gurmukhi), Persian, Swahili, Italian, Thai, Malay, Dutch, Polish, Ukrainian and Filipino. More can be added by contributing to `locales/catalog.tsv`. No numerical claim about global speaker coverage is made.

The browser extension localizes the complete calculator, bulk tool, help, errors, and preference controls. Arabic, Persian and Urdu use right-to-left direction. Local decimal digits are accepted and decimal arithmetic remains exact. The desktop localizes navigation, login, safety notices, static detailed screens, and progressive JS feedback across all 30 locales (Turkish canonical, English base, and 28 assisted overlays covering `locales/desktop-en.json`). Some dynamic backend exception strings, imported statuses and demo records remain in Turkish/English. Browser language is detected on first use; manual choices are retained. Assisted translations require native-speaker review and interactive RTL accessibility checks.

## Portable Linux

From the directory containing the downloaded archive (source builds put it in `dist/`):

```sh
tar -xzf esnafci-linux-portable-0.22.1-rc3.tar.gz
cd Esnafci-Linux
./esnafci --demo
```

Requires Python, Pillow, openpyxl and defusedxml already available on the host. This is not AppImage and is not a self-contained runtime; installation-free for Esnafci itself. Tested by extraction and local HTTP smoke. Installed and portable persistent modes share the same user's database, so do not run them simultaneously. Optional account-only application-menu install: from the extracted folder run `python3 install-user.py` (no sudo); start `~/.local/bin/esnafci-portable --demo`. Separate versioned application files never overwrite the Debian package.

## Additional Linux distribution formats

- RPM: local unsigned build recipe available for testing, targeting RPM distributions
  that provide the declared Python dependencies (Fedora first). Both binary and
  source RPM built on Linux Mint; target installation and uninstall tests remain pending. See [release build instructions](docs/RELEASE.md).
- AppImage: native x86_64 build recipe with frozen Python runtime, checked upstream
  tool/runtime assets, extracted-image demo and migration checks. Withheld candidate;
  native x86_64 Mint build, extraction, demo and migration checks passed; direct FUSE
  help launch passed. Other target distributions, direct FUSE HTTP smoke and
  bundled-license review remain pending.
- Flatpak: withheld x86_64 build recipe for Freedesktop 25.08, offline hash-locked
  dependency installation and a separate sandboxed data directory. Local bundle build,
  host-loopback, import/commit, temporary cache cleanup, installed demo and
  uninstall test-marker preservation passed on Mint. Normal installed-mode migration,
  broader target compatibility and bundled-license review remain pending; see
  [release build instructions](docs/RELEASE.md).
- Source and portable tar.gz are part of the limited preview. The remaining platform and stable-release gates are not waived. Consult the online security policy and release notes; bundled documents may reflect the earlier private-candidate build date.

## Development and trust

Excel import requires openpyxl with active defusedxml protection. If that protection is missing or disabled, XLSX import is refused; CSV remains available. Existing import size and atomicity limits remain.

Run `python test_all.py` with Python, Pillow, openpyxl, defusedxml and Node installed. It executes historical unit/HTTP tests, synthetic marketplace fixtures and plain JavaScript tests. It is not a security audit or proof of live integrations.

The source is available under [Apache-2.0](LICENSE); third-party dependencies retain their own licenses and notices. Review [third-party notices](THIRD_PARTY_NOTICES.md) before redistributing native bundles. No API secrets or real customer data belong in this repository.

**Project visibility:** if this genuinely helps you, a GitHub star or constructive issue is welcome. [Explore AI-MAM Core](https://ai-mam-core.pages.dev). No sponsorship or advertising account is active in this release.

For Linux, run `python3 verify_linux.py` to execute all regressions and validate the five distribution archives, extracted Debian/portable startup, login and non-overwriting migration. Use `--packages-only` to skip source regressions. Requires Python, Node, Pillow, openpyxl, defusedxml, dpkg-deb and tar. No installation or real database changes are made.

### Real browser smoke (optional)
With Playwright and a compatible installed Chromium browser, run `python3 verify_linux.py --browser`. An explicit existing browser path can be supplied using `--browser-executable /path/to/chromium`. For Mozilla Firefox (via Marionette temporary add-on), run `python3 verify_linux.py --firefox` (or `python3 packaging/smoke_firefox.py`). No browser or package is downloaded automatically. Both smokes use a fresh temporary profile and synthetic demo data. Missing prerequisites or unsupported unpacked extension loading return BLOCKED (exit 2), not PASS. Brave, Edge, and Opera require separate runtime checks on environments where they are installed.

Read [localization contribution notes](docs/LOCALIZATION.md) for translation coverage and data-safety rules.
