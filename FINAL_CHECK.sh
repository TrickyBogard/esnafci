#!/usr/bin/env bash
# Local release candidate check. No sudo, live marketplace requests, push or publication.
set -u -o pipefail
cd -- "$(dirname -- "$0")"
PYTHON="${PYTHON:-python3}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="$PWD/release-artifacts/rc3-final-$stamp"
mkdir -p "$out"
report="$out/ESNAFCI_RC3_FINAL_REPORT.md"
status=0
run() {
    local name="$1"; shift
    printf '\n===== %s =====\n' "$name"
    "$@" 2>&1 | tee "$out/$name.log"
    local rc=${PIPESTATUS[0]}
    printf '%s_EXIT=%s\n' "$name" "$rc" | tee -a "$report"
    if (( rc != 0 )); then status=1; fi
}
printf '# Esnafci — RC3 local validation\n\nPlatform: %s\n\n' "$(uname -srm)" > "$report"
run DEPENDENCIES "$PYTHON" -c 'import importlib.metadata as m, sys; import imports; expected={"openpyxl":"3.1.5","et-xmlfile":"2.0.0","defusedxml":"0.7.1","Pillow":"13.0.0"}; actual={n:m.version(n) for n in expected}; print("PYTHON="+sys.version.replace(chr(10)," ")); print("Python dependencies:",actual); mismatches={n:(actual[n],v) for n,v in expected.items() if actual[n]!=v}; print("DEPENDENCY_PIN_MISMATCH="+repr(mismatches)); imports._safe_xlsx_backend(); sys.exit(1 if mismatches else 0)'
run AUDIT_TOOL "$PYTHON" -c 'import importlib.metadata as m; expected="2.10.1"; actual=m.version("pip-audit"); print("pip-audit="+actual); raise SystemExit(actual!=expected)'
run BUILD_DEB "$PYTHON" packaging/build_deb.py
run BUILD_PORTABLE "$PYTHON" packaging/build_portable.py
run BUILD_EXTENSIONS "$PYTHON" packaging/build_extensions.py
run CHECKSUMS bash -c 'cd dist && sha256sum *.deb *.tar.gz *.zip > SHA256SUMS && sha256sum -c SHA256SUMS'
# All tests in one invocation, with genuine browser checks when available.
run REGRESSION "$PYTHON" verify_linux.py --browser --firefox
run DEPENDENCY_AUDIT_RUNTIME "$PYTHON" -m pip_audit -r requirements.txt --format cyclonedx-json --output "$out/runtime-sbom.cdx.json"
run DEPENDENCY_AUDIT_NATIVE "$PYTHON" -m pip_audit -r requirements-native-build.txt --format cyclonedx-json --output "$out/native-build-sbom.cdx.json"
printf '\nWINDOWS_NATIVE=NOT_RUN\nMACOS_NATIVE=NOT_RUN\nLIVE_API_VERIFIED=NO\nGITHUB_PUBLICATION=NOT_PERFORMED\n' >> "$report"
if (( status == 0 )); then
    printf 'LOCAL_GATE=PASS (native builds and release review remain)\n' | tee -a "$report"
else
    printf 'LOCAL_GATE=BLOCKED_OR_FAIL (inspect nonzero logs; do not publish)\n' | tee -a "$report"
fi
(cd "$out" && sha256sum ESNAFCI_RC3_FINAL_REPORT.md > ESNAFCI_RC3_FINAL_REPORT.md.sha256 && sha256sum *.log > LOGS.sha256)
# Presentation copies only; canonical evidence remains under release-artifacts.
if [[ -d "$HOME/Masaüstü" ]]; then
    cp -- "$report" "$report.sha256" "$HOME/Masaüstü/"
fi
printf '\nCanonical report: %s\n' "$report"
exit "$status"
