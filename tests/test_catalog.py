import csv
import os
import re

import numpy as np

from astrostack import discover
from tests.conftest import NINA_LIGHT, make_fits


def _light(path, seed, header=None):
    rng = np.random.default_rng(seed)
    arr = rng.normal(1000, 10, (64, 96))
    arr[20, 30] += 3000
    arr[40, 60] += 2500
    make_fits(path, header or NINA_LIGHT, data=np.clip(arr, 0, 65535).astype(np.uint16))
    return path


def _touch_newer(path):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))


def _counts(logs):
    line = next(x for x in logs if x.startswith("Katalog:"))
    m = re.search(r"(\d+) aus Projekt-CSV, (\d+) aus Katalog, (\d+) neu, (\d+) geändert", line)
    assert m, line
    return dict(zip(("csv", "cat", "new", "changed"), map(int, m.groups())))


def _rows(outdir):
    with open(os.path.join(outdir, "metrics.csv"), encoding="utf-8") as fh:
        return {os.path.basename(r["path"]): r for r in csv.DictReader(fh)}


def _errors(outdir):
    import json
    with open(os.path.join(outdir, "measure_errors.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_atomic_write_removes_tmp_on_failure(tmp_path):
    import pytest
    from astrostack import catalog
    target = str(tmp_path / "x.json")
    def partial_then_fail(fh):
        fh.write(b"partial")
        raise OSError(28, "No space left on device")
    with pytest.raises(OSError):
        catalog._atomic_write(target, partial_then_fail)
    assert os.listdir(tmp_path) == []


def test_normalize_roots_canonical(tmp_path):
    r = tmp_path / "data"
    r.mkdir()
    link = tmp_path / "link"
    os.symlink(r, link)
    assert discover.normalize_roots([str(r), str(r) + os.sep, str(link)]) == [os.path.realpath(r)]


def test_overlapping_roots_yield_each_file_once(tmp_path):
    r = str(tmp_path / "data")
    _light(f"{r}/sub/a.fits", 1)
    files = discover.find_files([r, f"{r}/sub"], discover.ScanOptions())
    assert len(files) == 1


