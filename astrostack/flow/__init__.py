"""Automatic flow: everything is automatic except stacking.

Per file, once, in the background:
  1. Discover (``discover``)  – path, size, date, without opening the file
  2. Read headers (``headers``) – type, filter, camera, gain, exposure …
  3. Measure (``measure``)    – read the file exactly once: checksum, measurements, thumbnail
Per project, from the database:
  4. Assign & rate, 5. update the plan (follow)

Every step stores its version number; if a step changes, it only recalculates the affected files.
``run_project`` runs the steps for one project one after another.
"""
from __future__ import annotations

from .assess import ASSESS_VERSION, assess_project, decide
from .discover import discover_project
from .headers import HEADER_VERSION, read_headers
from .measure import MEASURE_VERSION, measure_files, prepare_fast

__all__ = ["ASSESS_VERSION", "HEADER_VERSION", "MEASURE_VERSION", "assess_project", "decide", "discover_project",
           "measure_files", "prepare_fast", "read_headers", "run_project"]


def run_project(db, ws, pid: int, progress=None, cancel=None, workers: int = 2) -> dict:
    """Steps 1–4 for one project. → summary per step"""
    out = {"discover": discover_project(db, pid, progress=progress, cancel=cancel)}
    out["headers"] = read_headers(db, pid, progress=progress, cancel=cancel)
    out["measure"] = measure_files(db, ws, pid, progress=progress, cancel=cancel, workers=workers)
    out["assess"] = assess_project(db, pid, progress=progress)
    return out
