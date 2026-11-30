"""Open the local UI without imposing frozen Linux library paths on host browsers."""
from contextlib import contextmanager
import os
import sys
import webbrowser


@contextmanager
def host_library_path():
    # Startup invokes this before the HTTP request loop. PyInstaller's Linux
    # bootloader changes LD_LIBRARY_PATH for its bundled libraries.
    if not (sys.platform.startswith("linux") and getattr(sys, "frozen", False)):
        yield
        return
    key = "LD_LIBRARY_PATH"
    current = os.environ.get(key)
    original = os.environ.get(key + "_ORIG")
    try:
        if original is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = original
        yield
    finally:
        if current is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = current


def open_local_browser(port):
    with host_library_path():
        return webbrowser.open(f"http://127.0.0.1:{port}", new=2)


def open_access_page(path):
    # The browser receives only a file URI, never the authentication code.
    with host_library_path():
        return webbrowser.open(path.resolve().as_uri(), new=2)
