"""Cross-drive references: assets stay usable and stack previews stay allow-listed."""
import json
import ntpath
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from astrostack import assets, project
from astrostack.settings import Settings


def _pdir(tmp_path):
    pdir = os.path.join(str(tmp_path), "work", "projects", "Test")
    for sub in ("final", "stacks", "analysis"):
        os.makedirs(os.path.join(pdir, sub))
    return pdir


@pytest.mark.parametrize("root, source", [
    (r"G:\b2stacker\projects\Test", r"F:\Astro\Test\stack.jpg"),
    (r"G:\b2stacker\projects\Test", r"\\nas\astro\Test\stack.jpg"),
    (r"\\nas\work\projects\Test", r"\\nas\photos\stack.jpg"),
])
def test_stored_cross_drive_reference_stays_absolute(monkeypatch, root, source):
    monkeypatch.setattr(assets, "os", SimpleNamespace(path=ntpath))
    assert assets._stored(root, source) == source


def test_stored_internal_reference_stays_relative(monkeypatch):
    monkeypatch.setattr(assets, "os", SimpleNamespace(path=ntpath))
    assert assets._stored(r"G:\b2stacker\projects\Test",
                          r"G:\b2stacker\projects\Test\stacks\stack.jpg") == "stacks/stack.jpg"


def test_missing_external_asset_is_metadata_not_an_error(tmp_path):
    pdir = _pdir(tmp_path)
    missing = os.path.join(str(tmp_path), "mounted", "gone.jpg")
    entry = assets._entry(pdir, missing, "linked")
    assert entry["exists"] is False and entry["path"] == missing


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


