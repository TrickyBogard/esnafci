"""Open the local UI without imposing frozen Linux library paths on host browsers."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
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


def in_flatpak():
    return sys.platform.startswith("linux") and Path("/.flatpak-info").is_file()


def open_flatpak(target):
    # Freedesktop's sandbox xdg-open forwards URLs and local files to the
    # desktop portal (OpenURI / OpenFile). Unlike Python's browser discovery,
    # it does not require DISPLAY or WAYLAND_DISPLAY in the sandbox.
    # Pass a single literal path/URL, never an auth code or a shell command.
    try:
        result = subprocess.run(
            ["/usr/bin/xdg-open", str(target)], stdin=subprocess.DEVNULL,
            timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    # Zero means the portal accepted the request, not that a user accepted
    # an application chooser or that the browser rendered the page.
    return result.returncode == 0


def open_local_browser(port):
    url = f"http://127.0.0.1:{port}"
    if in_flatpak():
        return open_flatpak(url)
    with host_library_path():
        return webbrowser.open(url, new=2)


def open_access_page(path):
    # The desktop receives only a file path or URI, never the code itself.
    # The portal passes a read-only file descriptor, without a host/home grant.
    path = path.resolve()
    if in_flatpak():
        return open_flatpak(path)
    with host_library_path():
        return webbrowser.open(path.as_uri(), new=2)
