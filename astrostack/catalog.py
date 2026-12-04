"""Shared catalog cache (workdir/cache/catalog) for headers, light metrics, thumbnails and flat statistics.

Items are keyed by the SHA256 of file content. ``index.json`` maps canonical paths to a stat signature
and hash so unchanged files are not re-hashed on every scan. Only content-derived results are cached.
"""
from __future__ import annotations

import hashlib
import os
import threading


HEADER_VERSION = 1      # raw header dict (content only)
LIGHT_VERSION = 1       # light measurement (analyze.measure, without context columns); also the CSV metrics_ver
FLAT_VERSION = 1        # flat statistics (calibcheck.flat_frame_stats, without path)
_HASH_CHUNK = 1 << 20


def file_sig(path: str) -> str:
    """Cheap change check; ctime is included so backdated mtimes are still detected."""
    st = os.stat(path)
    return "%d:%d:%d" % (st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def canonical(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_HASH_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write(path: str, write) -> None:
    # Unique temp name per process/thread; os.replace is atomic, so readers never see partial files.
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    try:
        with open(tmp, "wb") as fh:
            write(fh)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


    # ------------------------------------------------------------------ light / flat


