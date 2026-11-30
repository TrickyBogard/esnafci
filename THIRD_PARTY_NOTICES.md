# Third-party notices / Üçüncü taraf bildirimleri

This is a preliminary inventory for the declared source dependencies and proposed native runtime. It is **not a complete SBOM or final binary-bundle audit**. Before shipping Windows/macOS binaries, inspect each actual PyInstaller bundle, all transitive Python distributions and all compiled/native libraries; preserve every applicable license and copyright notice in the release archive.

## Direct runtime dependencies

| Component | Version | License indicated by upstream | Included notice |
|---|---:|---|---|
| CPython runtime | 3.14.10 (new native-build candidate; current branch not yet CI-verified) | Python Software Foundation License plus historical notices | [CPython 3.14.10 license and notices](licenses/CPython-3.14.10-LICENSE.txt) |
| Pillow | 13.0.0 | MIT-CMU plus third-party notices for libraries bundled in its platform wheels | [Pillow base license](licenses/Pillow-MIT-CMU.txt); retain the Windows/macOS build scripts explicitly copy the complete `pillow-13.0.0.dist-info/licenses/LICENSE` to `licenses/Pillow-wheel-LICENSE.txt` inside each native bundle and Windows portable ZIP |
| openpyxl | 3.1.5 | MIT; contains a separately identified PSF-licensed OrderedDict implementation notice | [openpyxl license text](licenses/openpyxl-MIT.txt) |
| et-xmlfile | 2.0.0 (pinned dependency of openpyxl) | MIT; includes code derived from Python's standard library under PSF-2.0 | [et-xmlfile MIT license](licenses/et-xmlfile-MIT.txt) and [Python PSF license](licenses/Python-PSF-2.0.txt) |
| defusedxml | 0.7.1 | Python Software Foundation License 2.0 | [defusedxml license text](licenses/defusedxml-PSF-2.0.txt) |

Upstream references: [CPython 3.14.10](https://www.python.org/downloads/release/python-31410/), [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/), [openpyxl 3.1.5](https://pypi.org/project/openpyxl/3.1.5/), [et-xmlfile 2.0.0](https://pypi.org/project/et-xmlfile/), and [defusedxml 0.7.1](https://pypi.org/project/defusedxml/0.7.1/).

## Build-time / native packaging

| Component | Use | License / status |
|---|---|---|
| PyInstaller | 6.22.3 (pinned in native CI) | GPL with the PyInstaller bootloader exception; the complete [PyInstaller COPYING text](licenses/PyInstaller-COPYING.txt) is included as an additional notice. |
| pip-audit | 2.10.1 (audit-only) | Apache-2.0 | Used only for vulnerability scanning and CycloneDX SBOM generation; not shipped in application packages. |
| Node.js | JavaScript tests and build workflow | Not shipped in the application bundles according to current packaging scripts; verify before release. |
| Inno Setup | Optional Windows installer | Exact version, edition, redistribution terms and any bundled compiler/runtime notices are **not verified**. Installer build/test remains disabled; do not distribute it until cleared. |

## Transitive / compiled components still requiring verification

- Pillow 13.0.0's platform wheel carries an upstream `dist-info/licenses/LICENSE` containing notices for Brotli, bzip2, dav1d, FreeType, HarfBuzz, LCMS2, libavif, libjpeg, liblzma, libpng, libtiff, libwebp, libyuv, OpenJPEG, RAQM, XCB and zlib. The previous pre-hardening macOS candidate contained this 70,307-byte file. The current branch now explicitly adds the full file from the installed Pillow wheel to both native bundles; the resulting Windows/macOS artifacts must still be inspected to confirm it is present. The short repository copy `Pillow-MIT-CMU.txt` is only the base Pillow license and is not a substitute for the complete wheel license file.
- CPython's license file does not replace separate notices for linked native libraries shipped with a frozen runtime (for example OpenSSL, SQLite, Expat, libffi and compression libraries). Inventory the exact DLLs/dylibs and their licenses from each final bundle.
- PyInstaller bootloader and any other collected native libraries must be identified from each built artifact.
- Debian package system dependencies remain separately licensed by the OS distribution; preserve upstream package notices.
- The previous Windows CI environment also resolved altgraph 0.17.5, pefile 2024.8.26, pyinstaller-hooks-contrib 2026.10, pywin32-ctypes 0.2.3, setuptools 84.2.1 and packaging 26.4. Treat these as build-time distributions unless the final artifact inventory proves otherwise; classify them from the actual SBOM.

The source dependency pins are not the same as the final binary's complete dependency inventory. Do not claim license completeness until each platform artifact's contents and notices are checked.

## Türkçe

Bu liste kaynak bağımlılıkları ve planlanan yerel paketleme çalışma zamanı için ön envanterdir; tamamlanmış SBOM veya nihai ikili paket lisans denetimi değildir. Windows/macOS paketleri dağıtılmadan önce her PyInstaller çıktısındaki geçişli Python paketleri, derlenmiş kütüphaneler ve telif/lisans metinleri incelenmelidir. CPython 3.14.10 native bundle'ındaki OpenSSL/SQLite/Expat gibi kütüphanelerin tam lisans envanteri, Pillow'un tam wheel lisans dosyasının yeni paketlerde korunması ve Inno Setup'ın sürüm/lisans koşulları henüz doğrulanmamıştır. Bu maddeler kapanmadan ikili paket yayımlanmayacaktır.
