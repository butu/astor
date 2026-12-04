"""Stacking mit PixInsight WBPP im Automationsmodus.

Erprobter Ablauf (siehe docs/ERKENNTNISSE.md):
- PixInsight.exe -n --automation-mode -r="WBPP.js,automationMode=true,param=wert,…,dir=…,file=…" --force-exit
- WBPP lädt im Automationsmodus KEINE gespeicherten GUI-Einstellungen – alles kommt über Parameter.
- Dualband an Farbkamera: "separated" debayern ist in WBPP 2.7.8 (Automation) defekt → Farbbild stacken,
  danach Kanäle per PixelMath aufteilen (Ha = R, OIII = (G+B)/2).
- Nur eine PixInsight-Instanz gleichzeitig (alte Instanzen fressen RAM → Absturz 0xC000041D).
- Energiesparmodus während des Laufs verhindern (sonst stundenlange Pausen).
"""
from __future__ import annotations

import datetime
import glob
import hashlib
import json
import os
import shutil
import sys
import re
import time
from dataclasses import dataclass, field

from .. import hotpix, logbook, stackqa, staging, steps, system, wbpplog
from ..fitsmeta import BIAS, DARK, FLAT
from ..i18n import tr

IMAGE_EXT = (".fits", ".fit", ".fts", ".xisf")
STAGES = [("calibrated", "calibrate"), ("cosmetized", "cosmetic"), ("debayered", "debayer"),
          ("registered", "register")]
MAX_CMDLINE = 30000

CRASH_CODES = {
    0xC000041D: "unhandled exception – usually too little memory",
    0xC00000FD: "stack overflow – usually too little memory",
    0xC0000017: "out of memory",
    0xC0000005: "access violation",
    0xC0000409: "program abort",
}

WBPP_DEFAULTS = {
    "imageRegistration": "true",
    "subframeWeightingEnabled": "true",
    "integrate": "true",
    "platesolve": "false",
    "generateRejectionMaps": "true",
    "saveFrameGroups": "false",
    # WBPP schaltet Light-Gruppen ab 200 Frames (vor 3.2.0: ab 150) sonst still auf Fast Integration um –
    # schwächere Ausrichtung und Rejection. b2stacker stackt immer in voller Qualität.
    "autoIntegrationMode": "false",
}


# Gültige Wertebereiche von WBPP-Parametern, die b2stacker selbst setzt (PixInsight 1.9 / WBPP 2.7–3.2).
# Ein Wert außerhalb lässt WBPP mitten im Lauf scheitern („Numeric parameter value out of range“).
WBPP_RANGES = {
    "hotPixelFilterRadius": (0, 2, int),
    "noiseReductionFilterRadius": (0, 50, int),
    "structureLayers": (1, 8, int),
    "minStructureSize": (0, 64, int),
    "sensitivity": (0.0, 1.0, float),
    "peakResponse": (0.0, 1.0, float),
    "maxStarDistortion": (0.0, 1.0, float),
}


def check_wbpp_params(p: dict) -> tuple[dict, list[str]]:
    """Bekannte Parameter auf ihren gültigen Bereich begrenzen → (Parameter, Hinweise)."""
    out, notes = dict(p), []
    for k, (lo, hi, typ) in WBPP_RANGES.items():
        if k not in out:
            continue
        try:
            v = typ(float(out[k]))
        except (TypeError, ValueError):
            notes.append(tr("WBPP parameter %s=%r invalid – left out") % (k, out[k]))
            out.pop(k)
            continue
        c = min(hi, max(lo, v))
        if c != v:
            notes.append(tr("WBPP parameter %s=%s outside %s–%s → %s") % (k, out[k], lo, hi, c))
        out[k] = ("%g" % c) if typ is float else str(c)
    return out, notes


class StackError(Exception):
    pass


class Cancelled(StackError):
    pass


@dataclass
class Status:
    state: str = "pending"            # pending | running | done | failed | cancelled
    run: str = ""
    stage: str = ""
    done: int = 0
    total: int = 0
    message: str = ""
    started: str = ""
    finished: str = ""
    finals: list = field(default_factory=list)
    runs: dict = field(default_factory=dict)
    error: str = ""
    step: str = ""                    # Schlüssel aus steps.STACK
    step_started: float = 0.0
    eta_s: float | None = None
    run_index: int = 0
    runs_total: int = 0
    run_steps: list = field(default_factory=list)
    steps_done: list = field(default_factory=list)
    alert: str = ""                   # letzte Fehlermeldung von PixInsight (live)
    alert_raw: str = ""               # Originalzeile zur Meldung (zum Aufklappen)
    hints: list = field(default_factory=list)      # Hinweise (WBPP-Vorab-Diagnose) – kein Fehler
    substeps: list = field(default_factory=list)   # Unterschritte des aktuellen Schritts (aus dem WBPP-Protokoll)
    causes: list = field(default_factory=list)    # verständliche Ursachen bei Fehlschlag
    failed_step: str = ""
    logdir: str = ""

    def as_dict(self):
        return dict(self.__dict__)


# ---------------------------------------------------------------- Hilfsfunktionen

def pi_path(p: str) -> str:
    return os.path.abspath(p).replace("\\", "/")


def check_item(item: str):
    key, _, val = item.partition("=")
    if "," in item:
        raise StackError(tr("Path contains a comma – PixInsight does not allow that in automation mode: ") + val)
    if "=" in val:
        raise StackError(tr("Path contains an equals sign – WBPP does not allow that: ") + val)
    if '"' in item:
        raise StackError(tr("Path contains quotation marks: ") + val)


def build_command(exe: str, script: str, items: list[str]) -> str:
    for it in items:
        check_item(it)
    r = '-r="' + pi_path(script) + "," + ",".join(items) + '"'
    return '"%s" -n --automation-mode %s --force-exit' % (exe, r)


def _images_below(d: str) -> set[str]:
    res = set()
    for root, _dirs, files in os.walk(d):
        for f in files:
            if f.lower().endswith(IMAGE_EXT):
                res.add(os.path.normcase(os.path.abspath(os.path.join(root, f))))
    return res


def compress_paths(paths: list[str]) -> list[str]:
    """Pfade → WBPP-Argumente. Ganzer Ordner als dir=, wenn genau alle Bilder darin (rekursiv) gewählt sind."""
    by_dir: dict[str, list[str]] = {}
    for p in paths:
        by_dir.setdefault(os.path.dirname(os.path.abspath(p)), []).append(p)
    items = []
    for d, ps in sorted(by_dir.items()):
        chosen = {os.path.normcase(os.path.abspath(p)) for p in ps}
        if ".." not in d and _images_below(d) == chosen:
            items.append("dir=" + pi_path(d))
        else:
            items += ["file=" + pi_path(p) for p in sorted(ps)]
    return items


def fix_calibration(paths: list[str], ftype: str, cache_dir: str) -> list[str]:
    """Kalibrierframes so bereitstellen, dass WBPP sie richtig erkennt – WBPP richtet sich nur nach dem Header:
    * falscher IMAGETYP (z. B. NINA-Snapshot-Bias mit IMAGETYP=LIGHT) → korrigierte Kopie
    * fertige Masters ohne „Master“ im IMAGETYP (z. B. masterBias.fits mit IMAGETYP=BIAS) → „Master Bias“,
      sonst würde WBPP sie als einzelnes Rohbild behandeln."""
    import hashlib
    from astropy.io import fits
    want = {BIAS: "Bias Frame", DARK: "Dark Frame", FLAT: "Flat Frame"}[ftype]
    want_master = {BIAS: "Master Bias", DARK: "Master Dark", FLAT: "Master Flat"}[ftype]
    # eigener Ordner je Satz (Hash über die Pfade), damit dir= nie fremde Dateien mitnimmt
    cache_dir = os.path.join(cache_dir, ftype + "_" + hashlib.sha1(
        "|".join(sorted(os.path.abspath(p) for p in paths)).encode()).hexdigest()[:12])
    out = []
    for p in paths:
        low = p.lower()
        is_xisf = low.endswith(".xisf")
        try:
            hdr = _header(p)
        except Exception:  # noqa: BLE001
            out.append(p)
            continue
        cur = str(hdr.get("IMAGETYP", hdr.get("FRAME", ""))).lower()
        from .. import fitsmeta
        master = "master" in cur or os.path.basename(low).startswith("master") or \
            fitsmeta.from_header(hdr, p).is_master                 # u. a. APP-Masters (MB-/MD-/MF-, NCOMBINE)
        target = want_master if master else want
        if ftype.lower() in cur and (not master or "master" in cur):
            out.append(p)
            continue
        os.makedirs(cache_dir, exist_ok=True)
        dst = os.path.join(cache_dir, hashlib.sha1(os.path.abspath(p).encode()).hexdigest()[:8] + "_" + os.path.basename(p))
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(p):
            if is_xisf:
                from .. import stackqa, xisf
                img = xisf.read_image(p, 0)
                kw = stackqa.keywords_of(p)
                kw["IMAGETYP"] = target
                xisf.write_image(dst, img.astype("float32") if img.dtype.kind == "f" else img.astype("float32") / 65535.0,
                                 kw, color=img.shape[0] == 3)
            else:
                with fits.open(p) as hd:
                    hd[0].header["IMAGETYP"] = target
                    hd.writeto(dst, overwrite=True)
        out.append(dst)
    return out


def _header(p: str) -> dict:
    if p.lower().endswith(".xisf"):
        from .. import xisf
        return xisf.read_header(p)
    from astropy.io import fits
    return dict(fits.getheader(p))


def find_master(outdir: str, since: float | None = None) -> str | None:
    """Master-Light dieses Laufs. ``since``: nur Dateien, die nach dem Start dieses Versuchs entstanden sind –
    nie auf ein Ergebnis eines früheren (verworfenen) Versuchs zurückfallen (Bericht 2 §13)."""
    ms = sorted(glob.glob(os.path.join(outdir, "master", "masterLight*.xisf")), key=os.path.getmtime)
    if since is not None:
        ms = [m for m in ms if os.path.getmtime(m) >= since - 2]
    if not ms:
        return None
    combined = [m for m in ms if not any(m.endswith(s) for s in ("_R.xisf", "_G.xisf", "_B.xisf"))]
    # Drizzle- / Autocrop-Varianten bevorzugt nicht nehmen: die "normale" Master-Datei
    plain = [m for m in combined if "drizzle" not in os.path.basename(m).lower() and "autocrop" not in os.path.basename(m).lower()]
    return (plain or combined or ms)[-1]


def stage_progress(outdir: str, n_lights: int) -> tuple[str, int, int]:
    """Fortschritt aus den Zwischenordnern von WBPP ablesen → (Schritt-Schlüssel, erledigt, gesamt)."""
    if glob.glob(os.path.join(outdir, "master", "masterLight*.xisf")):
        return "integrate", 1, 1
    last = ("calibrate", 0, n_lights)
    for sub, key in STAGES:
        d = os.path.join(outdir, sub)
        if os.path.isdir(d):
            n = sum(1 for _r, _d, fs in os.walk(d) for f in fs if f.lower().endswith(".xisf"))
            last = (key, min(n, n_lights), n_lights)
    if last[0] == "register" and last[1] >= n_lights * 0.9:
        return "integrate", 0, 0        # Registrieren fertig → Local Normalization + Integration
    return last


def estimate_max_path(outdir: str, lights: list[str]) -> int:
    """Längster Pfad, den WBPP beim Kalibrieren/Debayern/Registrieren erzeugt (Schätzung):
    Lauf-Ordner + Zwischenordner + Gruppenordner (z. B. ``Light_BIN-1_4144x2822_EXPOSURE-180.00s_FILTER-IR_CFA``,
    ~52 Zeichen) + längster Dateiname + Suffix (``_c_cc_d_r.xisf``). Bericht 2: geschätzt 183, tatsächlich 175."""
    if not lights:
        return 0
    longest = max(len(os.path.splitext(re.split(r"[\\/]", p)[-1])[0]) for p in lights)
    base = outdir if re.match(r"^([A-Za-z]:)?[\\/]", outdir) else os.path.abspath(outdir)
    return len(base) + len("\\calibrated\\") + 52 + 1 + longest + len("_c_cc_d_r.xisf")


def crash_text(code: int) -> str:
    c = code & 0xFFFFFFFF
    if c in CRASH_CODES:
        return tr("PixInsight crashed (0x%08X: %s).") % (c, tr(CRASH_CODES[c]))
    return tr("PixInsight exited with code %d.") % code


def safe_file(name: str) -> str:
    return "".join(ch for ch in name if ch.isalnum() or ch in "-_") or "Ziel"


# ---------------------------------------------------------------- Ausführung


def wbpp_items(plan: dict, run: dict, outdir: str, reference: str | None, calib: dict,
               notes: list | None = None) -> list[str]:
    opt = plan.get("options", {})
    items = ["automationMode=true", "outputDirectory=" + pi_path(outdir)]
    p = dict(WBPP_DEFAULTS)
    p.update({
        "distortionCorrection": str(bool(opt.get("distortion_correction", True))).lower(),
        "localNormalization": str(bool(opt.get("local_normalization", True))).lower(),
        "autocrop": str(bool(opt.get("autocrop", False))).lower(),
        "lightsLargeScaleRejectionHigh": str(bool(opt.get("large_scale_rejection", True))).lower(),
        "subframesWeightsMethod": {"psf_signal": "0", "psf_snr": "1", "snr": "2"}.get(opt.get("weighting", "psf_signal"), "0"),
    })
    if run["mode"] in ("debayer", "extract"):
        p["debayerOutputMethod"] = "0"      # combined (separated ist in Automation defekt)
    if reference:
        p["bestFrameRefernceMethod"] = "0"  # (sic) Schreibweise wie in WBPP
        p["referenceImage"] = pi_path(reference)
    else:
        p["bestFrameRefernceMethod"] = "1"
    p.update({k: str(v) for k, v in ((run.get("star_detection") or {}).get("params") or {}).items()})
    p.update({k: str(v) for k, v in (run.get("wbpp") or {}).items()})   # Experten-Überschreibungen
    p, fixes = check_wbpp_params(p)
    if notes is not None:
        notes += fixes
    items += ["%s=%s" % kv for kv in p.items()]
    for key in ("bias", "darks", "darkflats", "flats"):
        items += compress_paths(calib.get(key, []))
    items += compress_paths(run["lights"])
    return items


# ---------------------------------------------------------------- Flats je Nachtgruppe (Grouping Keyword)

GROUP_KEYWORD = "ASFLAT"


def _is_link(p: str) -> bool:
    if os.path.islink(p):
        return True
    isj = getattr(os.path, "isjunction", None)
    if isj and isj(p):
        return True
    if sys.platform == "win32":
        try:
            return bool(os.lstat(p).st_file_attributes & 0x400)       # FILE_ATTRIBUTE_REPARSE_POINT
        except (OSError, AttributeError):
            return False
    return False


def is_remote_path(path: str) -> bool:
    """UNC-Freigabe (\\\\server\\share) oder verbundenes Netzlaufwerk – dorthin darf keine Junction zeigen."""
    if str(path).startswith(("\\\\", "//")):
        return True
    p = os.path.abspath(path)
    if sys.platform == "win32":
        drive = os.path.splitdrive(p)[0]
        if drive and len(drive) == 2:
            try:
                import ctypes
                return ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4     # DRIVE_REMOTE
            except Exception:  # noqa: BLE001
                return False
    return False


def remove_link_tree(root: str):
    """Ordnerbaum mit Verknüpfungen entfernen, OHNE je in die Ziele hineinzulöschen (Originaldaten!)."""
    if not os.path.isdir(root) and not _is_link(root):
        return
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        for d in list(dirnames):
            p = os.path.join(dirpath, d)
            if _is_link(p):
                (os.rmdir if sys.platform == "win32" else os.unlink)(p)
                dirnames.remove(d)
    for dirpath, dirnames, filenames in os.walk(root, topdown=False, followlinks=False):
        for f in filenames:                      # sollte leer sein – nur eigene Dateien
            os.unlink(os.path.join(dirpath, f))
        os.rmdir(dirpath)


class WbppTail:
    """Neue Zeilen aus dem WBPP-Protokoll mitlesen, damit das b2stacker-Protokoll während PixInsight nicht stillsteht.
    Nur aussagekräftige Zeilen, gedrosselt (PixInsight schreibt sehr viel)."""
    KEEP = ("error", "warning", "fehler", "**", "master", "calibrat", "register", "integrat", "debayer", "normaliz", "measur",
            "weight", "master", "cosmetic", "drizzle", "* ", "frames", "completed", "processing")

    def __init__(self, logdir: str, limit: int = 8):
        self.logdir, self.limit, self.file, self.pos = logdir, limit, None, 0

    def read_all(self) -> list[str]:
        """Alle neuen vollständigen Zeilen (ungefiltert, ungekürzt) – für Fortschritt und Fehlererkennung."""
        try:
            f = wbpplog.newest_log(self.logdir)
        except Exception:  # noqa: BLE001
            return []
        if not f:
            return []
        if f != self.file:
            self.file, self.pos, self.rest = f, 0, b""
        try:
            with open(f, "rb") as fh:
                fh.seek(self.pos)
                chunk = fh.read(1024 * 1024)
                self.pos = fh.tell()
        except OSError:
            return []
        data = getattr(self, "rest", b"") + chunk
        lines = data.split(b"\n")
        self.rest = lines.pop()                        # unvollständige letzte Zeile beim nächsten Mal
        out = []
        for raw in lines:
            line = " ".join(raw.decode("utf-8", "replace").split())
            if len(line) >= 4 and not set(line) <= set("*=-_. "):
                out.append(line)
        return out

    def flush(self) -> list[str]:
        """Nach dem Ende: auch die letzte Zeile ohne Zeilenumbruch."""
        out = self.read_all()
        rest = " ".join(getattr(self, "rest", b"").decode("utf-8", "replace").split())
        self.rest = b""
        return out + ([rest] if len(rest) >= 4 else [])

    def keep(self, line: str) -> bool:
        return any(k in line.lower() for k in self.KEEP)


def _one_run(plan, run, settings, jobdir, masters, finaldir, st, log, save, cancel, runner_factory) -> str:
    name = run["name"]
    orig_run = run
    outdir = os.path.join(jobdir, safe_file(name))
    _isolate_attempt(outdir, log)
    os.makedirs(outdir, exist_ok=True)
    n = len(run["lights"])
    if run.get("_retry") or run.get("_lock_retry"):
        log("=== Repeating run %s: %d lights ===" % (name, n))
    else:
        log("=== Run %s: %d lights ===" % (name, n))
    missing = [p for p in run["lights"] if not os.path.exists(p)]
    if missing:
        raise StackError(tr("%d lights missing, e.g. %s") % (len(missing), missing[0]))
    # Platz + RAM + andere PixInsight-Instanzen
    free = system.free_disk_gb(outdir)
    need = run.get("gb") or 0
    if free is not None and free < need:
        raise StackError(tr("Not enough space in the working directory: %.0f GB needed, %.0f GB free.") % (need, free))
    others = system.pixinsight_processes()
    if others:
        raise StackError(tr("PixInsight is already running (%d instance(s), %s MB). Please close it – two instances share the memory and crash.") % (
                             len(others), "/".join("%.0f" % (o["mem_mb"] or 0) for o in others)))
    fr, tot = system.ram_gb()
    want = min(run.get("ram_gb") or settings.min_free_ram_gb, settings.min_free_ram_gb)
    if fr is not None and fr < want:
        raise StackError(tr("Only %.1f GB of memory free (at least %.0f GB needed). Close other programs.") % (fr, want))
    log("  Space: %s GB free / ~%.0f GB needed · RAM: %s GB free" % (
        "%.0f" % free if free is not None else "?", need, "%.1f" % fr if fr is not None else "?"))
    # Referenz
    ref = None
    r = run.get("reference") or "auto"
    if r.startswith("master:"):
        src = r[7:]
        ref = masters.get(src)
        if not ref:
            from .. import project as _project
            ref = _project.latest_output(plan["workdir"], src)
        if not ref:
            log("  Reference master %s not available – WBPP chooses itself." % src)
    elif r.startswith("file:"):
        ref = r[5:]
        if not os.path.exists(ref):
            raise StackError(tr("Reference image not found: ") + ref)
    # Kalibrierung (Header-Typ ggf. korrigieren)
    cache = os.path.join(settings.workdir, "cache", "calib_fixed")
    calib = dict(bias=fix_calibration(run.get("bias", []), BIAS, cache),
                 darks=fix_calibration(run.get("darks", []), DARK, cache),
                 darkflats=fix_calibration(run.get("darkflats", []), DARK, cache),
                 flats=fix_calibration(run.get("flats", []), FLAT, cache))
    if not calib["flats"]:
        log("  WARNING: no flats – vignetting and dust stay in the image.")
    run = _cosmetic(plan, run, settings, jobdir, calib, st, log, save, cancel)
    script = settings.wbpp_script
    _preflight_calibration(run, calib, log)
    # Bereitstellen (Auswahl, Flat-Gruppen, Sonderzeichen, Länge) – zentral in staging.prepare.
    # Reste eines vorherigen Versuchs (Wiederholung ohne fehlregistrierte Frames) zuerst entfernen.
    remove_link_tree(os.path.join(jobdir, "_grp"))
    fg = [dict(g, flats=fix_calibration(g.get("flats", []), FLAT, cache)) for g in (run.get("flat_groups") or [])]
    lay = staging.prepare(dict(run, flat_groups=fg), calib, ref, jobdir, os.path.join(settings.workdir, "cache"),
                          MAX_CMDLINE, log=log,
                          cmd_len=lambda L: len(",".join(wbpp_items(plan, dict(run, lights=L.lights), outdir, L.reference, L.calib))))
    if lay.grouping:
        log("  Camera orientation changes between nights → %d groups with their own flats:" % len(lay.groups))
        for g in lay.groups:
            log("    Group %s: nights %s · %d lights · flats %s (%d)" % (g.key, ", ".join(g.nights), len(g.lights),
                                                                       g.flat_set or "none", len(g.flats)))
        run = dict(run, wbpp=dict(run.get("wbpp") or {}, groupingKeywordsEnabled="true", keywords="%s pre" % GROUP_KEYWORD))
        logbook.event("flat_groups", run=name, groups=[dict(key=g.key, nights=g.nights, lights=len(g.lights),
                                                             flats=len(g.flats), flat_set=g.flat_set) for g in lay.groups])
    for note in lay.notes:
        log("  " + note)
    log("  " + lay.summary())
    logbook.event("staging", run=name, grouping=lay.grouping, lights=len(lay.lights), **lay.stats)
    if len(lay.lights) != n:                       # Invariante: genau die gewählten Lights
        raise StackError(tr("Internal error: %d lights staged, %d chosen.") % (len(lay.lights), n))
    run = dict(run, lights=lay.lights)
    calib, ref = lay.calib, lay.reference
    fixes = []
    items = wbpp_items(plan, run, outdir, ref, calib, notes=fixes)
    for f in fixes:
        log("  Note: " + f)
    sd = run.get("star_detection") or {}
    if sd.get("params"):
        log("  Star detection adjusted (%s): %s" % (sd.get("why", ""), ", ".join(
            "%s=%s" % kv for kv in sd["params"].items())))
    max_path = estimate_max_path(outdir, run["lights"])
    if staging.long_paths_enabled() is False and max_path:
        if max_path > 256:
            raise StackError(tr("PixInsight's intermediate files would get paths of about %d characters – without “long paths” Windows only allows 256. Remedy: choose a shorter working directory (e.g. D:\\b2) or enable long paths in Windows (once, as administrator: LongPathsEnabled = 1).")
                             % max_path)
        if max_path > 236:
            log("  WARNING: longest intermediate path about %d of 256 characters – tight. A shorter working directory is recommended."
                % max_path)
    runner = runner_factory()
    t_attempt = time.time()
    cmd = runner.start(script, items)
    log("  PixInsight started")
    open(os.path.join(outdir, "command.txt"), "w", encoding="utf-8").write(cmd)
    t0 = time.time()
    timing = steps.load_timing(settings.workdir)
    last = None
    tail = WbppTail(os.path.join(outdir, "logs"))
    tracker = wbpplog.CalibTracker(n, len(calib.get("flats") or []))
    st.alert, st.hints, st.substeps = "", [], []

    def read_lines(final=False):
        lines = tail.flush() if final else tail.read_all()
        shown = [x for x in lines if tail.keep(x)]
        quiet = set(shown[:-(40 if final else tail.limit)])            # Protokoll gedrosselt, Erkennung vollständig
        for line in lines:
            kind = wbpplog.classify(line)
            tracker.feed(line)
            if kind is None and (line in quiet or not tail.keep(line)):
                continue
            if kind == "alert":
                c = wbpplog.diagnose_text(line)
                st.alert = c[0]["text"] if c else re.sub(r"^\W*(\[[^\]]*\]\s*)?", "", line)
                st.alert_raw = line
                log("  ⚠ PixInsight: " + line)
            elif kind == "hint":
                h = wbpplog.hint_text(line, max_path)
                if h not in st.hints and not line.rstrip().endswith("Problems found before the execution:"):
                    st.hints.append(h)
                log("    PI (note): " + line)
            else:
                log("    PI: " + line)
    while True:
        code = runner.poll()
        key, d, total = stage_progress(outdir, n)
        if key != st.step:
            _finish_step(st, settings.workdir, n)
            _set_step(st, key, d, total)
            log("  → %s" % steps.BY_KEY[key]["title"])
        read_lines()
        if key == "calibrate":                  # Zählung aus dem Protokoll – Ordner enthalten auch kalibrierte Flats
            d, total = tracker.lights_done, n
            st.substeps = tracker.as_list()
        else:
            st.substeps = []
        st.done, st.total = d, total
        st.eta_s = _eta(st, n, timing)
        st.stage = steps.BY_KEY[key]["title"]
        st.message = "%s · run running since %s" % (st.stage, _elapsed(time.time() - t0))
        save()                                  # alle 3 s: Fortschritt + Restzeit aktuell halten
        last = (key, d)
        if code is not None:
            break
        if cancel.wait(3):
            runner.kill()
            raise Cancelled(tr("cancelled"))
    st.message = "PixInsight finished – evaluating the result …"
    st.logdir = os.path.join(outdir, "logs")
    save()
    read_lines(final=True)                      # letzte Zeilen nach dem Ende
    _finish_step(st, settings.workdir, n)
    logbook.event("pixinsight_exit", run=name, code=code, code_hex="0x%08X" % (code & 0xFFFFFFFF) if code else "0",
                  duration_s=round(time.time() - t0, 1), command=cmd[:3000], wbpp_logs=os.path.join(outdir, "logs"),
                  master=find_master(outdir, since=t_attempt))
    master = find_master(outdir, since=t_attempt)
    if not master:
        causes = wbpplog.diagnose(outdir)
        st.causes = causes
        errs = [c["text"] for c in causes if c["level"] == "error"]
        why = errs[0] if errs else (crash_text(code) if code else tr("PixInsight finished but created no master."))
        logbook.event("stack_diagnosis", run=name, causes=causes)
        raise StackError(tr("Stacking failed at %s: %s") % (steps.BY_KEY.get(st.step, {}).get("title", tr("Stacking")), why))
    log("  Master: %s (%s)" % (os.path.basename(master), _elapsed(time.time() - t0)))
    notes = list(orig_run.get("_notes") or [])
    if run.get("_cc_pixinsight"):
        cc = cc_check(outdir)
        logbook.event("cosmetic", run=name, engine="pixinsight", **{k: v for k, v in cc.items() if k != "log"})
        if cc["ok"]:
            log("  Hot pixel correction (PixInsight CosmeticCorrection) done")
        else:
            log("  WARNING: PixInsight did not run the hot pixel correction (%s) – the stack is recalculated with b2stacker's own hot pixel removal." % (
                    "parameters not applied" if cc["applied"] else "pipeline script not active"))
            mark_pi_cosmetic_broken(settings, "parameters not applied" if cc["applied"] else "pipeline script not active")
            _discard(master)
            return _one_run(plan, dict(orig_run, _force_cosmetic=True,
                                       _notes=notes + [tr("PixInsight hot pixel correction not available – b2stacker's replacement used.")]),
                            settings, jobdir, masters, finaldir, st, log, save, cancel, runner_factory)
    retry = _check_registration(orig_run, outdir, master, notes, log)
    if retry is not None:
        remove_link_tree(os.path.join(jobdir, "_grp", safe_file(name)))
        return _one_run(plan, retry, settings, jobdir, masters, finaldir, st, log, save, cancel, runner_factory)
    _set_step(st, "finalize", 0, 0)
    save()
    previewdir = os.path.join(plan["workdir"], "stacks")
    outputs = stackqa.process_master(
        master, run, plan["target"], finaldir, previewdir, datetime.date.today().isoformat(),
        pixscale=plan.get("pixscale"), fix_fringes=plan.get("options", {}).get("fix_fringes", True), log=log)
    st.steps_done.append("finalize")
    _set_step(st, "quality", 0, 0)
    save()
    for o in outputs:
        k = o["kpi"]
        log("  Quality %s: noise %.2f ADU · FWHM %s · %d stars · ecc. %s · gradient %.1f %%" % (
            o["name"], k["noise"], ('%.2f"' % k["fwhm_as"]) if k.get("fwhm_as") else ("%.2f px" % k["fwhm_px"] if k.get("fwhm_px") else "–"),
            k["stars"], k["ecc"] if k["ecc"] is not None else "–", k["gradient_pct"]))
    st.steps_done.append("quality")
    bad = fwhm_implausible(run.get("star_stats") or orig_run.get("star_stats"), outputs)
    if bad:
        log("  WARNING: " + bad)
        for o in outputs:
            _discard_file(o["file"])
        _discard(master)
        if not orig_run.get("_lock_retry"):
            log("  → New attempt: hot pixels are removed and star detection filters more strongly.")
            wb = dict(orig_run.get("wbpp") or {}, hotPixelFilterRadius="2", noiseReductionFilterRadius="2")
            wb.pop("usePipelineBuilderScript", None)
            wb.pop("pipelineBuilderScriptFile", None)
            return _one_run(plan, dict(orig_run, _lock_retry=True, _force_cosmetic=True, wbpp=wb,
                                       _notes=notes + [tr("First attempt implausible (%s) – recalculated.") % bad]),
                            settings, jobdir, masters, finaldir, st, log, save, cancel, runner_factory)
        st.failed_step = "register"
        raise StackError(tr("The stack is unusable: %s PixInsight probably aligned on hot pixels (sensor) instead of the stars. Remedy: choose matching darks, dither while capturing.") % bad)
    finals = [o["file"] for o in outputs]
    st.finals += finals
    logbook.event("stack_run", project=os.path.basename(plan["workdir"]), run=name, lights=n, hours=run.get("hours"),
                  minutes=round((time.time() - t0) / 60, 1),
                  outputs=[dict(name=o["name"], file=os.path.basename(o["file"]), kpi=o["kpi"]) for o in outputs])
    st.runs[name] = dict(master=master, finals=finals, outputs=outputs, minutes=round((time.time() - t0) / 60, 1),
                         lights=n, hours=run.get("hours"), nights=run.get("nights"), filter=run.get("filter"),
                         mode=run.get("mode"), flats=len(run.get("flats", [])), bias=len(run.get("bias", [])),
                         darks=len(run.get("darks", [])), reference=run.get("reference"), notes=notes,
                         excluded=orig_run.get("_excluded") or [])
    if settings.cleanup_intermediate:
        for d in os.listdir(outdir):
            full = os.path.join(outdir, d)
            if os.path.isdir(full) and d not in ("master", "logs"):
                shutil.rmtree(full, ignore_errors=True)
        for old in glob.glob(glob.escape(outdir) + ".versuch-*"):      # frühere Versuche: nur Protokolle behalten
            for d in os.listdir(old):
                full = os.path.join(old, d)
                if d != "logs" and os.path.isdir(full):
                    shutil.rmtree(full, ignore_errors=True)
        shutil.rmtree(os.path.join(jobdir, "_lights", safe_file(name)), ignore_errors=True)
        shutil.rmtree(os.path.join(jobdir, "_cosmetic", safe_file(name)), ignore_errors=True)
        log("  Intermediate files deleted")
    remove_link_tree(os.path.join(jobdir, "_grp", safe_file(name)))
    save()
    return master


CC_ICON = "b2stacker_CC"
CC_HOT_SIGMA = 3.0
CC_COLD_SIGMA = 3.0


def cc_builder_script(workdir: str, hot: float = CC_HOT_SIGMA, cold: float = CC_COLD_SIGMA) -> str:
    """WBPP-Pipeline-Builder-Script (PixInsight CosmeticCorrection, Auto Detect) in den Cache schreiben → Pfad."""
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pjsr", "cc_builder.js")
    code = open(src, encoding="utf-8").read().replace("__HOT__", "%.2f" % hot).replace("__COLD__", "%.2f" % cold)
    d = os.path.join(workdir, "cache", "pjsr")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "cc_builder_%s.js" % hashlib.sha1(code.encode("utf-8")).hexdigest()[:8])
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(code)
    return path


def cc_check(outdir: str) -> dict:
    """Hat WBPP unsere CosmeticCorrection wirklich ausgeführt? (Protokoll des letzten Laufs)"""
    log = wbpplog.newest_log(os.path.join(outdir, "logs"))
    text = ""
    if log:
        try:
            text = open(log, encoding="utf-8", errors="replace").read()
        except OSError:
            pass
    applied = ("applying %s process icon" % CC_ICON) in text
    params_ok = "hotAutoCheck = true" in text and "useAutoDetect = true" in text
    done = "End cosmetic correction of light frames" in text
    return {"log": log, "applied": applied, "params_ok": params_ok, "done": done, "ok": applied and params_ok and done}


MIN_RAW_CALIB = 3
CALIB_NAMES = {"bias": "Bias", "darks": "Darks", "darkflats": "Dark-Flats", "flats": "Flats"}


def _preflight_calibration(run: dict, calib: dict, log) -> None:
    """Vor PixInsight prüfen: Roh-Kalibrierbilder unter 3 Stück kann WBPP nicht integrieren (Bericht 0.8 §8)."""
    from .. import fitsmeta
    if not run.get("lights"):
        raise StackError(tr("Run “%s” has no lights – include some under Frames or switch the run off.")
                         % run.get("name"))
    sets = [(k, v) for k, v in calib.items() if v]
    for g in run.get("flat_groups") or []:
        if g.get("lights") and g.get("flats"):
            sets.append(("flats", g["flats"]))
    for kind, paths in sets:
        masters = 0
        for p in paths:
            try:
                masters += bool(fitsmeta.from_header(_header(p), p).is_master)
            except Exception:  # noqa: BLE001
                pass
        raw = len(paths) - masters
        if masters == 0 and 0 < raw < MIN_RAW_CALIB:
            name = CALIB_NAMES.get(kind, kind)
            raise StackError(tr("Only %d %s image%s – PixInsight needs at least %d raw images to make a master from them. Is “%s” perhaps already a finished master (e.g. from Astro Pixel Processor)? Change the set under Stacking → Calibration or add more images.") % (
                                 raw, name, "" if raw == 1 else "er", MIN_RAW_CALIB, os.path.basename(paths[0])))


def _cc_marker(settings) -> str:
    return os.path.join(settings.workdir, "cache", "pixinsight-cosmetic-broken.json")


def pi_cosmetic_broken(settings) -> bool:
    """Hat die Hotpixel-Korrektur in genau dieser PixInsight-Installation schon einmal versagt?"""
    try:
        d = json.load(open(_cc_marker(settings), encoding="utf-8"))
        return d.get("pixinsight") == settings.pixinsight and d.get("mtime") == _pi_mtime(settings)
    except (OSError, ValueError):
        return False


def _pi_mtime(settings):
    try:
        return int(os.path.getmtime(settings.pixinsight))
    except OSError:
        return None


def mark_pi_cosmetic_broken(settings, reason: str) -> None:
    try:
        os.makedirs(os.path.dirname(_cc_marker(settings)), exist_ok=True)
        json.dump(dict(pixinsight=settings.pixinsight, mtime=_pi_mtime(settings), reason=reason,
                       date=datetime.datetime.now().isoformat(timespec="seconds")),
                  open(_cc_marker(settings), "w", encoding="utf-8"))
    except OSError:
        pass


def _cosmetic(plan, run, settings, jobdir, calib, st, log, save, cancel) -> dict:
    """Ohne Darks: Hotpixel entfernen.

    Normalfall: PixInsight selbst (CosmeticCorrection, Auto Detect) – per WBPP-Kommandozeile
    usePipelineBuilderScript/pipelineBuilderScriptFile eingeschleust, läuft als WBPP-Schritt nach dem Kalibrieren.
    Notfall (_force_cosmetic, z. B. wenn PixInsight die Bilder trotzdem am Sensor ausgerichtet hat): eigene
    Bereinigung der Rohbilder in Python vor WBPP."""
    if not run.get("_force_cosmetic") and (calib.get("darks") or plan.get("options", {}).get("hot_pixels", True) is False):
        return run
    if not run.get("_force_cosmetic") and pi_cosmetic_broken(settings):
        log("  Hot pixel correction in PixInsight already failed on this installation → b2stacker's own correction")
        run = dict(run, _force_cosmetic=True)
    if not run.get("_force_cosmetic"):
        script = cc_builder_script(settings.workdir)
        st.run_steps = steps.stack_steps(run["mode"], run.get("is_osc", True), cosmetic="after")
        log("  No darks → PixInsight removes hot pixels (CosmeticCorrection, Auto Detect) after calibration")
        wb = dict(run.get("wbpp") or {}, usePipelineBuilderScript="true", pipelineBuilderScriptFile=pi_path(script))
        wb.setdefault("hotPixelFilterRadius", "2")      # zusätzliche Sicherheit bei der Sternerkennung
        return dict(run, wbpp=wb, _cc_pixinsight=True)
    fits_l = [p for p in run["lights"] if p.lower().endswith((".fits", ".fit", ".fts"))]
    if not fits_l:
        return run
    st.run_steps = steps.stack_steps(run["mode"], run.get("is_osc", True), cosmetic="before")
    _finish_step(st, settings.workdir, len(run["lights"]))
    _set_step(st, "cosmetic", 0, len(fits_l))
    save()
    log("  b2stacker removes hot pixels before stacking (%d lights) …" % len(fits_l))
    cache = os.path.join(jobdir, "_cosmetic", safe_file(run["name"]))
    last = [0.0]

    def prog(d, t):
        st.done, st.total = d, t
        if time.time() - last[0] > 2:
            last[0] = time.time()
            st.eta_s = _eta(st, len(fits_l), steps.load_timing(settings.workdir))
            save()

    mapping, stats = hotpix.clean_lights(fits_l, cache, is_cfa=None if run.get("is_osc", True) else False,
                                         workers=max(1, min(4, (os.cpu_count() or 2) // 2)), log=log,
                                         progress=prog, cancel=cancel)
    if cancel.is_set():
        raise Cancelled(tr("cancelled"))
    if stats:
        px = [s["pixels"] for s in stats]
        log("  Hot pixels replaced: on average %d per image (%d–%d)" % (sum(px) / len(px), min(px), max(px)))
        logbook.event("cosmetic", run=run["name"], frames=len(stats), mean_pixels=round(sum(px) / len(px)),
                      min_pixels=min(px), max_pixels=max(px))
    _finish_step(st, settings.workdir, len(fits_l))
    m = lambda ps: [mapping.get(p, p) for p in ps]                     # noqa: E731
    fg = [dict(g, lights=m(g.get("lights", []))) for g in run.get("flat_groups") or []]
    wb = dict(run.get("wbpp") or {})
    wb.setdefault("hotPixelFilterRadius", "2")          # zusätzliche Sicherheit bei der Sternerkennung
    return dict(run, lights=m(run["lights"]), flat_groups=fg or run.get("flat_groups"), wbpp=wb)


def _check_registration(run: dict, outdir: str, master: str, notes: list, log) -> dict | None:
    """Registrierung im WBPP-Protokoll prüfen. Falsch registrierte Frames → Lauf ohne sie wiederholen (einmal).

    Gibt den Lauf für die Wiederholung zurück oder None (alles gut bzw. keine Wiederholung möglich)."""
    try:
        chk = wbpplog.check_registration(outdir, wbpplog.light_info(run["lights"]))
    except Exception as e:  # noqa: BLE001 – Prüfung darf das Ergebnis nicht gefährden
        log("  Note: registration not checked (%s)" % e)
        return None
    bad = chk["bad"]
    lock = [b for b in bad if b.get("lock")]
    logbook.event("registration_check", run=run["name"], frames=chk["frames"], retry=bool(run.get("_retry")),
                  lock_retry=bool(run.get("_lock_retry")), locked=len(lock), reference=chk.get("reference"),
                  bad=[dict(file=os.path.basename(b["file"]), why=b["why"], scale=b.get("scale"), lock=b.get("lock"),
                            inliers=b.get("inliers"), quality=b.get("quality"), tx=b.get("tx"), ty=b.get("ty"),
                            rotation=b.get("rotation")) for b in bad])
    if not bad:
        if chk["frames"]:
            log("  Registration checked: all %d frames plausible" % chk["frames"])
        return None
    if lock:
        log("  WARNING: %d images from other nights/the other pier side lie “perfectly” (0.0 px) on the reference – PixInsight aligned them on hot pixels (sensor) instead of the stars." % len(lock))
        _discard(master)
        if not run.get("_lock_retry"):
            log("  → New attempt: hot pixels are removed and star detection filters more strongly.")
            wb = dict(run.get("wbpp") or {}, hotPixelFilterRadius="2", noiseReductionFilterRadius="2")
            wb.pop("usePipelineBuilderScript", None)
            wb.pop("pipelineBuilderScriptFile", None)
            return dict(run, _lock_retry=True, _force_cosmetic=True, wbpp=wb,
                        _notes=notes + [tr("First attempt aligned on hot pixels – recalculated with hot pixel removal.")])
        raise StackError(tr("Also in the second attempt PixInsight aligned the images on sensor patterns instead of the stars (%d images). The stack would be unusable (ghost stars). Remedy: capture matching darks and choose them in the plan, dither while capturing. Details: %s") % (len(lock), chk.get("log")))
    for b in bad:
        log("  WARNING: %s registered wrongly (%s)" % (os.path.basename(b["file"]), ", ".join(b["why"])))
    drop = wbpplog.map_to_lights(bad, run["lights"])
    keep = [p for p in run["lights"] if p not in drop]
    if run.get("_retry") or not drop or len(keep) < 3:
        notes.append(tr("%d frame(s) possibly registered wrongly – check the stack for ghost stars: %s") % (
            len(bad), ", ".join(os.path.basename(b["file"]) for b in bad)))
        return None
    log("  → These %d frame(s) would create ghost stars. The stack is recalculated without them." % len(drop))
    _discard(master)
    old_n = len(run["lights"])
    dropped = set(drop)
    fg = []
    for g in run.get("flat_groups") or []:
        fg.append(dict(g, lights=[p for p in g.get("lights", []) if p not in dropped]))
    notes = notes + [tr("%d frame(s) left out because PixInsight registered them wrongly: %s") % (
        len(drop), ", ".join(os.path.basename(p) for p in drop))]
    return dict(run, lights=keep, lightCount=len(keep), flat_groups=fg or run.get("flat_groups"),
                hours=round((run.get("hours") or 0) * len(keep) / old_n, 2) if run.get("hours") else run.get("hours"),
                _retry=True, _notes=notes, _excluded=list(run.get("_excluded") or []) + drop)


def _discard(master: str):
    """Verworfenes Ergebnis umbenennen – **alle** Varianten (normal, _autocrop, Drizzle, Kanäle), damit keine davon
    später als Ergebnis gefunden wird (Bericht 2 §13)."""
    for m in glob.glob(os.path.join(os.path.dirname(master), "masterLight*.xisf")):
        try:
            os.replace(m, m + ".verworfen")
        except OSError:
            pass


def _discard_file(path: str):
    try:
        os.replace(path, path + ".verworfen")
    except OSError:
        pass


def fwhm_implausible(stats: dict | None, outputs: list) -> str | None:
    """Plausibilität nach dem Lauf (Bericht 2 §14): Sterne im Stack sind viel kleiner als in den Einzelbildern →
    ausgerichtet an Hotpixeln. Gibt eine Begründung zurück oder None."""
    ref = (stats or {}).get("fwhm_med")
    if not ref:
        return None
    for o in outputs:
        f = (o.get("kpi") or {}).get("fwhm_px")
        if f and f < 0.5 * ref:
            de = lambda x: ("%.1f" % x).replace(".", ",")          # noqa: E731
            return tr("Stars in the stack %s px instead of %s px as in the single frames (%s).") % (de(f), de(ref), o.get("name", ""))
    return None


def _isolate_attempt(outdir: str, log) -> None:
    """Jeder Versuch bekommt einen leeren Ausgabeordner. Ein vorheriger Versuch wandert nach
    ``<Lauf>.versuch-<n>`` (Protokolle bleiben für die Fehlersuche erhalten)."""
    if not os.path.isdir(outdir) or not os.listdir(outdir):
        return
    k = 1
    while os.path.exists("%s.versuch-%d" % (outdir, k)):
        k += 1
    dst = "%s.versuch-%d" % (outdir, k)
    try:
        os.replace(outdir, dst)
        log("  Previous attempt moved to %s" % os.path.basename(dst))
    except OSError as e:                         # z. B. Datei noch gesperrt – dann wenigstens den Master verwerfen
        for m in glob.glob(os.path.join(outdir, "master", "masterLight*.xisf")):
            _discard(m)
            break
        log("  Note: previous attempt not moved (%s) – old masters discarded" % e)


def _set_step(st: Status, key: str, done: int, total: int):
    st.step, st.done, st.total = key, done, total
    st.step_started = time.time()
    st.stage = steps.BY_KEY.get(key, {}).get("title", key)
    st.eta_s = None


def _finish_step(st: Status, workdir: str, n: int):
    if st.step and st.step not in st.steps_done:
        st.steps_done.append(st.step)
        if st.step_started:
            dur = time.time() - st.step_started
            if st.step != "check":
                steps.learn_timing(workdir, st.step, dur, n)
            logbook.event("stack_step", run=st.run, step=st.step, duration_s=round(dur, 1), frames=n)


def _eta(st: Status, n: int, timing: dict) -> float | None:
    """Restzeit des aktuellen Schritts: aus dem Tempo (gezählte Schritte) oder aus Erfahrungswerten."""
    el = time.time() - st.step_started
    if st.total and st.done >= 3 and el > 20:
        return max(1.0, (st.total - st.done) * el / st.done)
    per = timing.get(st.step)
    if per and per * n - el > 5:            # Erfahrungswert überschritten → ehrlich „wird geschätzt …“ statt 0 s
        return per * n - el
    return None


def _elapsed(sec: float) -> str:
    m = int(sec // 60)
    return "%d:%02d h" % (m // 60, m % 60) if m >= 60 else "%d min" % m
