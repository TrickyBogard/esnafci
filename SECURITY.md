# Security policy / Güvenlik politikası

## Release status

v0.22.1-rc3 is a limited public release candidate, not a production-ready marketplace integration. No independent comprehensive security audit or live marketplace API verification is claimed. See [release scope](docs/RELEASE.md) for withheld distributions.

## Report privately

Use the repository's [Security tab](https://github.com/TrickyBogard/esnafci/security) and **Report a vulnerability** when private vulnerability reporting is enabled. The maintainer must enable and verify this facility before publishing the initial download release. If the private option is unavailable, do not post exploit details in public issues. Never post credentials, API keys, sessions, MFA codes, real sales/order data, customer identities or private logs. Use redacted, synthetic evidence. Do not test against someone else's account or production marketplace.

## Contribution and release safety

- Keep local-first operation, localhost access protections, safe file parsing and data isolation intact.
- Treat files, profile JSON, links and external contributions as untrusted. Profiles are data, not executable plug-ins.
- No production marketplace writes, automation or authenticated account handling without explicit authorization and verified platform support.
- No untrusted pull request may access repository secrets or run with elevated release credentials; no self-hosted CI on the maintainer's personal machine.
- Only maintainer-approved release artifacts are official. Checksums verify integrity, not publisher identity.
- No silent update, forced telemetry or third-party tracking.

Türkçe: Güvenlik açıklarının ayrıntılarını herkese açık issue'larda paylaşmayın. Gerçek müşteri bilgisi, şifre, token veya canlı mağaza verisi göndermeyin.

## Reviewed runtime safeguards
- Local import staging is deleted after a successful commit; abandoned sessions expire after 7 days when the application starts or the wizard is used. Normalized API read snapshots are capped at 20 per channel/resource. SQLite secure_delete is enabled for connections that perform these deletes. These controls are not full-disk encryption or guaranteed forensic erasure.
- Desktop HTTP listens on 127.0.0.1 only; persistent mode requires ephemeral access code/session. Graphical launches hand the browser a private local file URI, not a code in the URL or subprocess arguments. Authenticated quit is POST-only with same-origin and CSRF checks; it closes the server and removes the welcome file on normal exit. Host, Origin and CSRF checks and CSP (`script-src 'self'; connect-src 'none'; frame-ancestors 'none'`) remain active.
- Linux/POSIX default private directory/file checks enforce 0700 directory and 0600 SQLite permissions. Windows candidate relies on the per-user `%LOCALAPPDATA%` profile ACL; macOS candidate uses `~/Library/Application Support/CommerceHub` with POSIX 0700/0600 permissions. Native Windows/macOS CI runs are required to verify built artifacts on those OSes.
- Extension uses packaged JS only, no host permissions, no content scripts, no automatic network calls (`connect-src 'none'`). Chromium requests only `sidePanel` permission. No automatic desktop bridge.
- Marketplace reads in CLI adapters and the four-method connection registry (`api_credentials`, `official_oauth`, `browser_assistant`, `file_transfer`) are explicit and not live-verified. No account passwords, session cookies, or MFA codes are collected or stored. Official seller-panel links use an HTTPS allowlist; real browser/marketplace automation stays disabled until platform permissions and real test access are verified. Never use synthetic results for real listings.
- XLSX import requires `openpyxl` with the `defusedxml` streaming parser active; otherwise XLSX fails closed, while CSV stays available. This is not a general-purpose malicious-document scanner.
- Never commit credentials or real data. Keep OS, browser, Pillow, Python and dependencies patched.
- Verify published SHA256 values from the authoritative release. Hashes are not identity signatures.
- No silent updates; download releases from the official repository. Windows/macOS unsigned builds are candidates, not a substitute for verified publisher signing or Apple notarization.

## Remaining release gates
- Independent security review of local HTTP authentication, file import/export, marketplace adapters and desktop packaging.
- Verify GitHub private vulnerability reporting is enabled and the contact path works.
- Verify native Windows/macOS permissions and the actual built dependency/SBOM inventory.
- Complete trademark clearance for stable branding and store listings; a limited preview does not imply clearance.
