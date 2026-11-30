# v0.20.0-beta.1 — Localization and Linux Portable

v0.19 kept unchanged. Observed owner screenshot shows v0.19 apt installation and Chrome popup working. This is not proof of all browser behaviors or v0.20 browser verification.

- 30 locale options, 76 messages per locale, shared offline catalog.
- Extension fully localized across currently available calculation, bulk and help UI. Right-to-left locales: Arabic, Persian, Urdu. Native language labels, locale detection and retained manual choices; non-Latin decimal digits normalized, ambiguous thousands separators rejected.
- Desktop login, navigation, safety banners and language selection localized; detailed module content, monetary formatting, reports/forms and some other controls remain Turkish. No user records translated. This is explicitly announced in each non-Turkish desktop shell.
- Linux .deb and separate no-install portable tar.gz (system Python dependency). Both use the same personal database location.
- Chrome/Brave/Edge, Firefox and Opera developer bundles regenerated. Browser runtime tests remain pending for this version; unit and mock-DOM tests do not equal real browser tests.
- Windows build recipes updated with locale resources. No Windows binary was built.
- No ads, sponsorship, paid feature, API write, external telemetry, public repository or store submission.
- Native speaker review and measured global linguistic coverage are outstanding; no claim of 90% coverage.

AppImage/RPM/Flatpak targets not generated: required toolchains and standalone runtime bundling unavailable here.
