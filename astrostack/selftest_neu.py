"""Selbsttest der neuen App: kleiner synthetischer Datensatz → automatischer Ablauf → Stacken mit dem echten
PixInsight über die Übergabe (Weg B).

Prüft auf dem echten Rechner, was Linux-Tests nicht sehen: PixInsight- und WBPP-Version, Komma im Ordnernamen,
Netzlaufwerk, Flats je Nacht, von Hand gesetzte Einstellungen (Sternerkennung, Rejection – müssen als richtige
Art bei WBPP ankommen), Wiederverwendung der Master (zweiter Durchlauf). Testdaten werden nur neu angelegt
(``b2stacker-selbsttest, mit Komma``); das Testprojekt liegt in einem eigenen Arbeitsverzeichnis
(``<arbeitsverzeichnis>/selbsttest/neu``) und erscheint nicht in der Projektliste.
"""
from __future__ import annotations

import datetime
import json
import os
import time

from . import flow, handover, library, stacking, system
from .flow import plan as fplan
from .selftest import make_dataset
from .workspace import Workspace
from .i18n import tr


def environment(pixinsight: str, workdir: str, folder: str) -> dict:
    from .engines.pixinsight import is_remote_path
    pi_ok = bool(pixinsight) and os.path.isfile(pixinsight)
    main = handover.wbpp_main(pixinsight) if pixinsight else ""
    version = None
    if pi_ok:
        pi_dir = os.path.dirname(os.path.dirname(pixinsight))
        for cand in (os.path.join(pi_dir, "doc", "PixInsight.txt"), os.path.join(pi_dir, "bin", "version.txt")):
            try:
                with open(cand, encoding="utf-8", errors="replace") as fh:
                    version = fh.readline().strip()[:80]
                break
            except OSError:
                continue
    try:
        free = system.free_disk_gb(workdir)
    except Exception:  # noqa: BLE001
        free = None
    return dict(pixinsight=pixinsight, pixinsight_ok=pi_ok, wbpp_ok=bool(main) and os.path.isfile(main),
                wbpp_main=main, pixinsight_version=version, test_folder=folder,
                test_folder_remote=bool(is_remote_path(folder)), workdir=workdir, workdir_free_gb=free)


def run(pixinsight: str, workdir: str, folder: str, progress=None, cancel=None, runner=handover.run,
        with_pixinsight: bool = True) -> dict:
    """Selbsttest ausführen. → Bericht (auch als JSON in ``<workdir>/selbsttest/bericht-neu-*.json``)"""
    t0 = time.time()
    res = dict(started=datetime.datetime.now().isoformat(timespec="seconds"), steps=[], kind="neu")

    def step(name, ok, detail="", optional=False):
        res["steps"].append(dict(name=name, ok=bool(ok), detail=detail, optional=optional))

    def prog(text, i):
        if progress:
            progress(step=text, done=i, total=5)

    env = environment(pixinsight, workdir, folder)
    res["environment"] = env
    step(tr("PixInsight found"), env["pixinsight_ok"], env["pixinsight"] or tr("not set"))
    step(tr("WBPP found"), env["wbpp_ok"], env["wbpp_main"])
    step(tr("Test folder on a network drive"), True, "ja" if env["test_folder_remote"] else tr("no (local)"), optional=True)
    prog(tr("Create test data"), 0)
    root = make_dataset(folder, log=lambda *_: None)
    step("Testdaten", os.path.isdir(root), root)
    ws = Workspace(os.path.join(workdir, "selbsttest", "neu")).ensure()
    db = ws.open_db()
    try:
        prog(tr("Read and measure test data"), 1)
        pid = db.value("SELECT id FROM projects WHERE name = ?", (tr("Self-test"),))
        if pid is None:
            pid = library.create_project(db, ws, tr("Self-test"), folders=[root])
        cancel_fn = (lambda: cancel.is_set()) if cancel is not None else None
        flow.run_project(db, ws, pid, workers=2, cancel=cancel_fn)
        plan = fplan.update_plan(db, pid, ws.root)
        runs = [r for r in plan["runs"] if r["enabled"]]
        lights = sum(r["lights"] for r in runs)
        flats = sum(len(r.get("flats") or []) for r in runs)
        step(tr("Flow (discovery to plan)"), bool(runs) and lights >= 8,
             tr("%d runs, %d lights, %d flat sets") % (len(runs), lights, flats))
        if runs:
            # Einstellungen von Hand wie aus der Oberfläche (Werte als Text eingetippt): Sternerkennung mit allen
            # Werten, Rejection ausdrücklich. Prüft den Weg, an dem vdB 131 (RGB) gescheitert ist – große Sterne,
            # angepasste Sternerkennung – mit dem echten WBPP.
            manual = {"star_detection": {"hotPixelFilterRadius": "2", "noiseReductionFilterRadius": "1",
                                         "minStructureSize": "4", "structureLayers": "5", "sensitivity": "0,5",
                                         "peakResponse": "0.5", "maxStarDistortion": "0.6"},
                      "rejection": "winsorized"}
            try:
                plan = fplan.edit_plan(db, pid, ws.root, runs={r["id"]: manual for r in runs})
                vals = [s["value"] for r in plan["runs"] if r["enabled"] for s in r["settings"]
                        if s["key"] == "star_detection"]
                ok = bool(vals) and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                        for d in vals for v in d.values())
                step(tr("Settings by hand (star detection, rejection)"), ok,
                     tr("stored as numbers") if ok else tr("not stored as numbers: %s") % vals)
            except ValueError as e:
                step(tr("Settings by hand (star detection, rejection)"), False, str(e))
        if with_pixinsight and env["pixinsight_ok"] and env["wbpp_ok"]:
            for i, label in ((2, tr("first pass")), (3, tr("second pass (reuse masters)"))):
                if cancel is not None and cancel.is_set():
                    break
                prog(tr("Stacking with PixInsight – ") + label, i)
                out = stacking.stack_project(db, ws, pid, pixinsight, progress=None, cancel=cancel, runner=runner,
                                             origin="selftest")
                ok = bool(out) and all(r["status"] == "done" for r in out)
                det = "; ".join("%s: %s" % (r["run"], r["error"] or ", ".join(os.path.basename(f) for f in r["files"]))
                                for r in out)
                step(tr("Stacking – ") + label, ok, det)
                res.setdefault("stacks", []).append(out)
                if i == 3 and ok:
                    reused = [m for r in out for m in r.get("masters") or [] if m["reused"]]
                    kinds = sorted({m["kind"] for m in reused})
                    step(tr("Masters reused"), bool(reused),
                         "%d Master (%s)" % (len(reused), ", ".join(kinds) or "none"))
                if not ok:
                    break
        else:
            step(tr("Stacking with PixInsight"), False, tr("skipped (PixInsight/WBPP not found)"))
    finally:
        db.close()
    prog(tr("Write report"), 4)
    res["ok"] = all(s["ok"] for s in res["steps"] if not s["optional"])
    res["duration_s"] = round(time.time() - t0, 1)
    os.makedirs(os.path.join(workdir, "selbsttest"), exist_ok=True)
    out = os.path.join(workdir, "selbsttest", "bericht-neu-%s.json" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2, ensure_ascii=False, default=str)
    res["report"] = out
    return res
