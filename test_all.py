#!/usr/bin/env python3
"""One local command: all six synthetic channels, then entire regression suite.

The guard forbids non-loopback DNS/connect and applies to all tests.
Existing local HTTP integration tests can still use 127.0.0.1.
"""
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

ALLOWED_OS_SKIPS = {
    ("test_v012.PrivateDB.", "POSIX permissions"): lambda: os.name != "posix",
    ("test_release_candidate.ReleaseCandidateTests.test_macos_launcher_passes_special_paths_safely_without_terminal", "POSIX permissions"): lambda: os.name != "posix",
    ("test_v019.TestRelease.", "Linux XDG path"): lambda: not (os.name == "posix" and sys.platform != "darwin"),
    ("test_v019.TestRelease.", "Windows path"): lambda: os.name != "nt",
    ("test_v019.TestRelease.", "macOS path"): lambda: sys.platform != "darwin",
}


def classify_skips(skipped):
    """Allow only explicitly registered OS-dependent skips; reject all other skips."""
    allowed = []
    unexpected = []
    for test, reason in skipped:
        test_id = test.id() if hasattr(test, "id") else str(test)
        matched = any(
            test_id.startswith(prefix) and reason == expected_reason and condition()
            for (prefix, expected_reason), condition in ALLOWED_OS_SKIPS.items()
        )
        if matched:
            allowed.append((test_id, reason))
        else:
            unexpected.append((test_id, reason))
    return allowed, unexpected


def configure_stdio():
    """Use UTF-8 for redirected output on Windows and other platforms."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main():
    configure_stdio()
    os.chdir(Path(__file__).resolve().parent)
    connect,connect_ex,resolve=socket.socket.connect,socket.socket.connect_ex,socket.getaddrinfo
    loopback={"127.0.0.1","::1","localhost",b"127.0.0.1",b"::1",b"localhost"}
    attempts=[]
    def fail():
        attempts.append(1)
        raise AssertionError("Dış ağ bağlantısı engellendi.")
    def guarded(fn):
        def invoke(self,addr):
            if not isinstance(addr,tuple) or addr[0] not in loopback: fail()
            return fn(self,addr)
        return invoke
    def lookup(host,*args,**kwargs):
        if host is not None and host not in loopback: fail()
        return resolve(host,*args,**kwargs)
    socket.socket.connect=guarded(connect)
    socket.socket.connect_ex=guarded(connect_ex)
    socket.getaddrinfo=lookup
    try:
        from marketplace.__main__ import all_checks
        print("===== ALTI KANAL / OFFLINE =====",flush=True)
        result=all_checks()
        for row in result["checks"]:
            print(f"{row['channel']:<16} {row['resource']:<9} {row['result']:<5} {row['mode']}",flush=True)
        print(f"Örnek okuma: {result['passed']}/{result['total']}\n===== TÜM REGRESYON TESTLERİ =====",flush=True)
        suite=unittest.defaultTestLoader.discover("tests")
        with patch("http.server.BaseHTTPRequestHandler.log_message",lambda *args:None):
            tests=unittest.TextTestRunner(verbosity=1).run(suite)
        node=shutil.which("node")
        js_result="NOT_RUN_NODE_MISSING"
        if node:
            print("===== YEREL JAVASCRIPT BİRİM TESTLERİ =====",flush=True)
            result_js=subprocess.run([node,"--test","tests/workspace.test.js","tests/extension.test.js","tests/locales.test.js"],check=False)
            js_result="PASS" if result_js.returncode==0 else "FAIL"
        print("JS_RESULT="+js_result,flush=True)
        allowed_skips, unexpected_skips = classify_skips(tests.skipped)
        healthy=js_result!="FAIL" and tests.wasSuccessful() and not attempts and result["passed"]==result["total"]
        success=healthy and not unexpected_skips and js_result=="PASS"
        verdict="PASS" if success else "INCOMPLETE" if healthy else "FAIL"
        print(
            f"TESTS={tests.testsRun}; FAIL={len(tests.failures)}; ERRORS={len(tests.errors)}; "
            f"SKIPPED={len(tests.skipped)}; ALLOWED_OS_SKIPS={len(allowed_skips)}; UNEXPECTED_SKIPS={len(unexpected_skips)}",
            flush=True,
        )
        if unexpected_skips:
            for tid, reason in unexpected_skips:
                print(f"UNEXPECTED_SKIP={tid} ({reason})", flush=True)
        print(f"EXTERNAL_NETWORK_ATTEMPTS={len(attempts)}; LIVE_API_VERIFIED=NO; RESULT={verdict}",flush=True)
        return 0 if success else 1
    finally:
        socket.socket.connect=connect
        socket.socket.connect_ex=connect_ex
        socket.getaddrinfo=resolve

if __name__=="__main__":
    sys.exit(main())
