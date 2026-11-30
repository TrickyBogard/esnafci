# Third-party notices / Üçüncü taraf bildirimleri

This is a preliminary inventory for the declared source dependencies and proposed native runtime. It is **not a complete SBOM or final binary-bundle audit**. Before shipping Windows/macOS binaries, inspect each actual PyInstaller bundle, all transitive Python distributions and all compiled/native libraries; preserve every applicable license and copyright notice in the release archive.

## Direct runtime dependencies

| Component | Version | License indicated by upstream | Included notice |
|---|---:|---|---|
| CPython runtime | 3.14.10 (macOS CI); 3.12.3 (Mint AppImage host) | Python Software Foundation License plus historical notices | [3.14.10 license](licenses/CPython-3.14.10-LICENSE.txt) and [third-party notices](licenses/CPython-3.14.10-NOTICES.txt); [3.12.3 license](licenses/CPython-3.12.3-LICENSE.txt) and [third-party notices](licenses/CPython-3.12.3-NOTICES.txt) |
| Pillow | 13.0.0 | MIT-CMU plus third-party notices for libraries bundled in its platform wheels | [Pillow base license](licenses/Pillow-MIT-CMU.txt); the Windows/macOS build scripts explicitly copy the complete `pillow-13.0.0.dist-info/licenses/LICENSE` to `licenses/Pillow-wheel-LICENSE.txt` inside each native bundle and Windows portable ZIP |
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

## Windows portable candidate — native runtime handling

The Windows build deliberately excludes Microsoft Visual C++ runtime, UCRT and API-set forwarder DLLs
from PyInstaller's collected binaries/data and verifies their absence in the
actual executable archive before creating the portable ZIP. If needed, users
install the [official Microsoft Visual C++ Redistributable (x64)](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
separately. The Esnafci ZIP does not redistribute that installer.
The exact CPython PCbuild dependency notices for bzip2, libffi, mpdecimal, XZ,
zlib-ng and Zstandard are included under [licenses/windows-cpython](licenses/windows-cpython/SOURCES.txt).
SQLite upstream identifies its deliverable library as public domain.
The actual corrected Windows portable ZIP from [CI run 46504738326](https://github.com/TrickyBogard/esnafci/actions/runs/46504738326) and embedded notices were checked against the R2 inventory: all 27 native library hashes match, full Pillow wheel and CPython/native component notices are present, and Microsoft VC/UCRT/API-set DLLs are absent. Its scoped runtime/build dependency SBOMs accompany the preview. These additions do not constitute a blanket legal clearance of every binary.

## Transitive / compiled components still requiring verification

- Pillow 13.0.0's platform wheel carries an upstream `dist-info/licenses/LICENSE` containing notices for Brotli, bzip2, dav1d, FreeType, HarfBuzz, LCMS2, libavif, libjpeg, liblzma, libpng, libtiff, libwebp, libyuv, OpenJPEG, RAQM, XCB and zlib. Both macOS ZIP artifacts from CI run 46435490559 were inspected and contained the 70,307-byte upstream wheel notice. The initial AppImage and Flatpak inventories also identify the full wheel notice. Verify the matching notice in each newly built artifact, including the Windows R2 portable ZIP (the R2 notice check passed). The short repository copy `Pillow-MIT-CMU.txt` is only the base Pillow license and is not a substitute for the complete wheel license file.
- CPython's base license does not replace separate notices for linked native libraries. The full official tagged CPython documentation license/notice files are retained byte-for-byte; the [source and hash manifest](licenses/NATIVE-NOTICE-SOURCES.txt) identifies them. Both macOS CI candidates used CPython 3.14.10 and OpenSSL 3.5.9; their inventories include libssl and libcrypto. The exact upstream [OpenSSL 3.5.9 license](licenses/OpenSSL-3.5.9-LICENSE.txt) is now included in the source tree. The exact macOS ZIPs from run 46435490559 have been inspected for native dependencies and supplemented with the version-matched notices in [licenses/macos-native](licenses/macos-native). The preview modifies only notice entries, not the original binaries; this is a scoped inventory, not formal license clearance. Reverify future builds and inspect the remaining DMG and installer candidates separately.
- The Mint AppImage host uses CPython 3.12.3 and Ubuntu Noble libraries. The [host copyright inventory](licenses/appimage-ubuntu/README.txt) and common license texts are candidate evidence, not a verified binary-to-source mapping. The initial frozen payload contained GNU Readline, which the app does not need. The revised recipe excludes the Python readline module and rejects a frozen payload containing the module or shared library; an actual rebuild must verify its absence. Other libraries (including GCC runtime libraries) require their own terms and provenance checks.
- The type-2 AppImage runtime is statically linked. The maintainer collected the exact tagged [20251108 runtime source](https://github.com/AppImage/type2-runtime/tree/20251108) (archive SHA-256: `70129e551d44571a438b06640cd12ea3b6db67f31b142b607dcccf66d5dbc320`). Its build scripts pin libfuse 3.15.0 and squashfuse 0.5.2, patch libfuse mount.c, and link additional Alpine libraries. The upstream project license alone does not satisfy all dependency terms. Identify exact linked library versions, patches and corresponding sources; prepare and verify appropriate source/relinking materials under the applicable licenses, including [LGPL-2.1 section 6](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html). The remaining Alpine package provenance is not pinned by the upstream script. Do not publicly distribute the AppImage until these gates are closed.
- Flatpak's Freedesktop runtime is separate from the application bundle. The Ubuntu host evidence is not an inventory of that runtime; verify the exact runtime commit and bundled wheel libraries independently.
- PyInstaller bootloader and any other collected native libraries must be identified from each built artifact.
- Debian package system dependencies remain separately licensed by the OS distribution; preserve upstream package notices.
- The previous Windows CI environment also resolved altgraph 0.17.5, pefile 2024.8.26, pyinstaller-hooks-contrib 2026.10, pywin32-ctypes 0.2.3, setuptools 84.2.1 and packaging 26.4. Treat these as build-time distributions unless the final artifact inventory proves otherwise; classify them from the actual SBOM.

The source dependency pins are not the same as the final binary's complete dependency inventory. Do not claim license completeness until each platform artifact's contents and notices are checked.

## Türkçe

Bu liste kaynak bağımlılıkları ve planlanan yerel paketleme çalışma zamanı için ön envanterdir; tamamlanmış SBOM veya nihai ikili paket lisans denetimi değildir. Windows/macOS paketleri dağıtılmadan önce her PyInstaller çıktısındaki geçişli Python paketleri, derlenmiş kütüphaneler ve telif/lisans metinleri incelenmelidir. CPython 3.12.3 ve 3.14.10 bildirimleri ile OpenSSL 3.5.9 lisansı kaynak depoya eklendi; iki macOS adayındaki tam Pillow wheel bildirimi doğrulandı. Mint AppImage için Ubuntu ana makine lisansları toplandı ancak ikili dosya ile kaynak sürümü eşleştirmesi, statik AppImage çalışma zamanı kaynak/yeniden bağlama koşulları, yeni paketlerin tam envanteri ve Windows/Inno Setup incelemesi henüz bitmedi. Düzeltilmiş [Windows x64 taşınabilir ön sürümü](https://github.com/TrickyBogard/esnafci/releases/tag/v0.22.1-rc3-windows-preview) (CI 46504738326) gerçek içerik ve bildirim kontrollerini geçti: 27 yerel kütüphane R2 ile birebir aynı, Microsoft VC/UCRT/API-set DLL'leri dahil değildir. Linux ve macOS ZIP ön sürümleri ayrı sunulur. DMG, AppImage, Flatpak ve Inno Setup kurucusu kalan incelemeler kapanana kadar bekletilir. Bu durum tüm ikili paketlere ilişkin kesin hukuki uygunluk garantisi değildir.
