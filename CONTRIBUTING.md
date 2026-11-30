# Contributing to Esnafci / Katkıda bulunma

Esnafci welcomes contributions in English or Turkish. This repository is in private release preparation; public contributions will open after the maintainer approves the release.

## Documentation languages

English is the primary repository language for the README, technical documentation,
issue and pull request templates, commit messages and release notes. Preserve existing
Turkish documentation and welcome contributions or reports in Turkish. Keep the
[Turkish user guide](docs/README-tr.md) linked from the main README. The 30 application
and browser-extension UI locales are a separate translation effort; matching full
repository documentation in every UI language is not required.

## Where to start

- Report a bug using the bug template.
- Propose a marketplace profile with a public official template or anonymized, synthetic example.
- Improve a translation, documentation or accessibility.
- Propose a new adapter only with official documentation, permitted test access, and explicit read/write capabilities.

## Workflow

1. Discuss scope in an issue; fork and create a focused branch after public launch.
2. Use synthetic data. Keep the change small and describe the expected user benefit.
3. Add targeted regression tests; run the project's documented tests and relevant platform smoke tests.
4. Submit a pull request with evidence and known limitations. Never claim a simulated integration is live. Until the maintainer explicitly opens public contributions, do not assume a PR is accepted.
5. Maintainer approval and required checks are needed before merge once protections are enabled.

Preserve local-first operation, all existing features, 30 UI locales, data compatibility, explicit confirmation and fail-closed behavior. Do not add paid dependencies, telemetry, forced accounts, remote executable profiles or unexpected host permissions. Do not collect account passwords, session cookies, MFA codes, API keys in fixtures, or personal data. Never paste private email addresses, absolute home-directory paths, tokens, or personal machine logs into commits or issues. Configure Git commits to use GitHub's verified noreply address before contributing; do not rewrite shared history without maintainer coordination.

Contributions are under the existing Apache-2.0 project license. By contributing, you confirm you have the rights to submit the work under that license. Third-party material needs compatible licensing and attribution.

AI-MAM Core is a separate project. Do not include its private source, evidence, or credentials.

Türkçe: Önce bir issue açın, küçük bir değişiklik yapın, sentetik veriyle test edin ve kanıtları PR'a ekleyin. Gerçek satıcı/müşteri bilgisi paylaşmayın. Ana koda katılım, proje sahibinin incelemesi ve onayıyla gerçekleşir.
