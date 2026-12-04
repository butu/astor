"""Watcher: regularly check source folders and project folders for changes (concept: folders & watcher).

Standard library only, without ``watchdog``: a background thread looks every ``interval`` seconds (default 45).
Cheap, because no file is opened and no image file is queried individually – only the folders themselves:
name, modification time and number of entries per subfolder (a folder's modification time changes when a file
is added, removed or renamed in it – the same on Windows/NTFS, SMB and Linux).

- Source folder changed → ``core.refresh`` for the project (the known automatic pipeline; duplicate triggers
  are merged). Debounced: only once the folder has not changed for two passes, so not in the middle of
  copying and not for every frame NINA writes during the night.
- Project folder changed → new images into the gallery (``gallery.scan_project_dir``), not while stacking.
- Offline sources (NAS off, disk unplugged) cost nothing: every folder is checked with a short timeout; one
  that does not answer is skipped for a few passes.
- The first pass only records the state (``refresh_all`` checks everything at startup anyway).
"""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from . import gallery
from .i18n import tr

DEFAULT_INTERVAL = 45.0
PROBE_TIMEOUT = 2.0          # how long a source folder may take for its first answer
OFFLINE_SKIP = 4             # then pause for this many passes


def signature(root: str, skip=None, max_dirs: int = 20000) -> tuple | None:
    """Fingerprint of a folder tree from folder timestamps and entry counts. None = unreachable."""
    skip = {s.lower() for s in (skip or ())}
    out = []
    stack = [root]
    try:
        while stack and len(out) < max_dirs:
            d = stack.pop()
            try:
                st = os.stat(d)
                with os.scandir(d) as it:
                    entries = list(it)
            except OSError:
                if d == root:
                    return None
                continue
            out.append((d, st.st_mtime_ns, len(entries)))
            for e in entries:
                try:
                    if e.is_dir(follow_symlinks=False) and e.name.lower() not in skip and not e.name.startswith("."):
                        stack.append(e.path)
                except OSError:
                    pass
    except OSError:
        return None
    return tuple(sorted(out))


class Watcher:
    """Background thread; ``get_core`` returns the current ``Core`` (it can change, e.g. after a
    restore). ``tick()`` is a single pass (for tests without a thread)."""

    def __init__(self, get_core, interval: float = DEFAULT_INTERVAL):
        self.get_core = get_core
        self.interval = max(0.05, float(interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen: dict[tuple, tuple | None] = {}       # (kind, key) → last fingerprint
        self._pending: dict[tuple, tuple | None] = {}    # changed, waiting for quiet
        self._skip: dict[str, int] = {}                  # offline: path → passes still to skip
        self._core_id = None
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="watch-probe")
        self.ticks = 0
        self.triggered: list[tuple] = []                 # (kind, project) – for tests and the log

    # ------------------------------------------------------------ Thread
    def start(self) -> "Watcher":
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="watcher", daemon=True)
            self._thread.start()
        return self

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        th = self._thread
        if th is not None and th is not threading.current_thread():
            th.join(timeout)
        self._pool.shutdown(wait=False, cancel_futures=True)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 – the watcher must never die
                try:
                    from . import logbook
                    logbook.error("Watcher")
                except Exception:  # noqa: BLE001
                    pass
            finally:
                try:
                    self.get_core().db.release()
                except Exception:  # noqa: BLE001
                    pass
            self._stop.wait(self.interval)

    # ------------------------------------------------------------ one pass
    def _probe(self, path: str, skip=None) -> tuple | None | bool:
        """Fingerprint with timeout; False = skipped (offline, will be retried later)."""
        if self._skip.get(path, 0) > 0:
            self._skip[path] -= 1
            return False
        fut = self._pool.submit(signature, path, skip)
        try:
            sig = fut.result(timeout=PROBE_TIMEOUT)
        except FutureTimeout:
            self._skip[path] = OFFLINE_SKIP           # hangs (network drive gone): leave it alone for a while
            return False
        if sig is None:
            self._skip[path] = 1                       # not there: skip the next pass
        return sig

    def _changed(self, key: tuple, sig) -> bool:
        """Debounced: True if the state has changed and has been quiet since the last pass."""
        if key not in self._seen:
            self._seen[key] = sig
            return False
        if sig == self._seen[key]:
            self._pending.pop(key, None)
            return False
        if key in self._pending and self._pending[key] == sig:
            self._pending.pop(key)
            self._seen[key] = sig
            return True
        self._pending[key] = sig
        return False

    def tick(self) -> list[tuple]:
        """Check all projects once. → triggered actions [(kind, project_id)]"""
        core = self.get_core()
        if self._core_id != id(core):                   # new Core (e.g. after a restore): start over
            self._seen.clear()
            self._pending.clear()
            self._core_id = id(core)
        self.ticks += 1
        done: list[tuple] = []
        projects = core.db.query("SELECT id, folder FROM projects ORDER BY id")
        for p in projects:
            if self._stop.is_set():
                break
            pid = int(p["id"])
            busy = core.tasks.active(pid)
            # Quellordner
            folders = core.db.query("SELECT id, path, online FROM source_folders WHERE project_id = ?", (pid,))
            src_changed = False
            for f in folders:
                sig = self._probe(f["path"])
                if sig is False:
                    continue
                if self._changed(("src", pid, f["path"]), sig):
                    src_changed = True
                elif sig is not None and not f["online"] and ("src", pid, f["path"]) in self._seen:
                    src_changed = True                 # was offline, is back
                    self._seen[("src", pid, f["path"])] = sig
            if src_changed:
                core.refresh(pid, reason=tr("new or changed files"))
                done.append(("refresh", pid))
            # project folder (gallery)
            pdir = core.ws.project_dir(p["folder"])
            sig = self._probe(pdir, skip=gallery.SKIP_DIRS)
            if sig is False:
                continue
            key = ("proj", pid, p["folder"])
            if self._changed(key, sig):
                if any(t.lane == "stack" for t in busy):
                    self._seen[key] = None              # look again after stacking
                    continue
                res = gallery.scan_project_dir(core.db, core.ws, pid)
                if res["new"] or res["back"] or res["missing"]:
                    core._notify("project", id=pid)
                    core._notify("projects")
                done.append(("gallery", pid))
        self.triggered += done
        return done
