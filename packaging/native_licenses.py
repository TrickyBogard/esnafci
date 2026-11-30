"""Locate third-party license files that must accompany frozen native bundles."""
from importlib.metadata import distribution
from pathlib import Path


def pillow_license_path():
    """Return the complete Pillow wheel license/third-party notice file.

    The short repository Pillow license covers Pillow itself only. The wheel's
    dist-info license file carries notices for the native codec libraries.
    Fail closed if the installed wheel does not expose exactly one such file.
    """
    dist = distribution("Pillow")
    matches = [
        item for item in (dist.files or ())
        if str(item).lower().endswith(".dist-info/licenses/license")
    ]
    if len(matches) != 1:
        raise RuntimeError(
            "Pillow wheel license inventory is missing or ambiguous; refusing native packaging."
        )
    path = Path(dist.locate_file(matches[0])).resolve()
    if not path.is_file() or path.stat().st_size < 1000:
        raise RuntimeError("Complete Pillow wheel license file is missing or unexpectedly small.")
    return path
