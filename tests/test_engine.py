"""Stacking-Engine mit simuliertem PixInsight (prüft Befehl, Kalibrier-Korrektur, Aufteilen, Aufräumen)."""
import os


from astrostack.engines import pixinsight as pi



CC_OK = """[x] IC.cosmeticCorrectionHigh = false;
[x] CC.useAutoDetect = true;
[x] CC.hotAutoCheck = true;
[x] Cosmetic Correction: applying b2stacker_CC process icon.
[x] * End cosmetic correction of light frames
"""


def cc_text(items):
    return CC_OK if "usePipelineBuilderScript=true" in items else ""


class FakePI:
    calls = []
    cc_works = True

    def __init__(self, fail=False):
        self.fail = fail
        self.code = None

    def start(self, script, items):
        cmd = pi.build_command("PixInsight.exe", script, items)
        FakePI.calls.append((os.path.basename(script), items, cmd))
        kv = [i.split("=", 1) for i in items]
        d = {}
        for k, v in kv:
            d.setdefault(k, []).append(v)
        if script.endswith("split.js"):
            for k in d:
                if k.startswith("out"):
                    open(d[k][0], "wb").write(b"XISF0100")
        elif not self.fail:
            out = d["outputDirectory"][0]
            os.makedirs(os.path.join(out, "registered"), exist_ok=True)
            open(os.path.join(out, "registered", "a_r.xisf"), "wb").close()
            os.makedirs(os.path.join(out, "master"), exist_ok=True)
            from astrostack import xisf
            from .test_stackqa import synth_master
            xisf.write_image(os.path.join(out, "master", "masterLight_BIN-1_FILTER-HaO3_RGB.xisf"),
                             synth_master(shape=(300, 450)), {"OBJECT": "vdB 131"})
        self.code = 0xC000041D if self.fail else 0
        if type(self) is FakePI and not script.endswith("split.js") and not self.fail:
            out = dict(i.split("=", 1) for i in items if i.startswith("outputDirectory="))["outputDirectory"]
            os.makedirs(os.path.join(out, "logs"), exist_ok=True)
            k = len(os.listdir(os.path.join(out, "logs")))
            open(os.path.join(out, "logs", "w%d.log" % k), "w").write(cc_text(items) if FakePI.cc_works else "")
        return cmd

    def poll(self):
        return self.code

    def kill(self):
        pass


def test_selected_files_use_file_args(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    for n in ("a.fits", "b.fits", "c.fits"):
        (d / n).write_bytes(b"")
    items = pi.compress_paths([str(d / "a.fits"), str(d / "b.fits")])
    assert all(i.startswith("file=") for i in items) and len(items) == 2
    assert pi.compress_paths([str(d / n) for n in ("a.fits", "b.fits", "c.fits")])[0].startswith("dir=")


def test_comma_in_path_rejected():
    import pytest
    with pytest.raises(pi.StackError):
        pi.build_command("pi", "WBPP.js", ["dir=C:/a,b"])


SA_BLOCK = """[2026-11-01 17:49:55] * Begin registration of light frames
%s[2026-11-01 17:51:10] ===== StarAlignment: 4 succeeded, 0 failed, 0 skipped =====
"""
SA_FRAME = """[2026-11-01 17:51:01] * Loading target file: G:/w/debayered/Light_X/%s_c_d.xisf
[2026-11-01 17:51:01] 527 putative star pair matches.
[2026-11-01 17:51:01] %d star pair matches in 472 RANSAC iterations.
[2026-11-01 17:51:01] Inliers       : %.3f
[2026-11-01 17:51:01] Quality       : %.3f
[2026-11-01 17:51:01] rotation      :     -0.36 deg
[2026-11-01 17:51:01] scale         : %.3f
[2026-11-01 17:51:01] scale_x       : 0.973
[2026-11-01 17:51:01] Registration successful.
"""


class FakePIBadReg(FakePI):
    """Erster Lauf: L_0002 falsch registriert (wie NGC 1999). Wiederholung: Cache, keine Registrierung im Protokoll."""

    def start(self, script, items):
        cmd = super().start(script, items)
        out = dict(i.split("=", 1) for i in items if i.startswith("outputDirectory="))["outputDirectory"]
        os.makedirs(os.path.join(out, "logs"), exist_ok=True)
        k = len(os.listdir(os.path.join(out, "logs")))
        frames = "".join(SA_FRAME % ("L_%04d" % i, 18 if i == 2 else 900, 0.034 if i == 2 else 0.66,
                                    0.36 if i == 2 else 0.9, 0.953 if i == 2 else 1.0) for i in range(4))
        open(os.path.join(out, "logs", "run%d.log" % k), "w").write(
            cc_text(items) + (SA_BLOCK % frames if k == 0 else "keine Registrierung\n"))
        return cmd


def test_registration_parser_on_wbpp_log():
    from astrostack import wbpplog
    frames = "".join(SA_FRAME % ("F_%d" % i, 900, 0.6, 0.9, 1.0) for i in range(3)) + SA_FRAME % ("F_9", 35, 0.096, 0.416, 0.999)
    regs = wbpplog.registrations(SA_BLOCK % frames)
    assert len(regs) == 4 and regs[0]["matches"] == 900 and regs[0]["scale"] == 1.0
    assert wbpplog.judge(regs) == []                         # niedrige, aber plausible Qualität ist kein Fehler
    assert wbpplog.stem("G:/x/3.23_NGC 1999_600.00sec_-9.90c_0034_c_d_r.xisf") == "3.23_NGC 1999_600.00sec_-9.90c_0034"


class FakePILocked(FakePI):
    """Erster Lauf: Bilder der Ostseite liegen „perfekt“ auf der Referenz (an Hotpixeln ausgerichtet)."""
    attempts = 0

    def start(self, script, items):
        cmd = super().start(script, items)
        out = dict(i.split("=", 1) for i in items if i.startswith("outputDirectory="))["outputDirectory"]
        os.makedirs(os.path.join(out, "logs"), exist_ok=True)
        k = FakePILocked.attempts               # jeder Versuch hat einen eigenen, leeren Ausgabeordner
        FakePILocked.attempts += 1
        ref = "[2026-11-01 17:49:55] Reference image: G:/w/debayered/L_0000_c_d.xisf\n"
        frames = "".join(SA_FRAME % ("L_%04d" % i, 900, 0.6, 0.9, 1.0) for i in range(4))
        if k:   # zweiter Versuch: echte Verschiebung/Drehung
            frames = frames.replace("rotation      :     -0.36 deg", "rotation      :   +179.80 deg")
        open(os.path.join(out, "logs", "run%d.log" % k), "w").write(cc_text(items) + SA_BLOCK % (ref + frames))
        return cmd


def test_hotpixels_removed_stars_kept():
    import numpy as np
    from astrostack import hotpix
    rng = np.random.default_rng(1)
    img = rng.normal(1000, 20, (400, 600)).astype(np.float32)
    yy, xx = np.mgrid[0:400, 0:600]
    stars = [(50 + 37 * i % 350, 40 + 53 * i % 560, 3000 + 800 * (i % 7)) for i in range(40)]
    for y, x, a in stars:
        img += a * np.exp(-((yy - y) ** 2 + (xx - x) ** 2) / (2 * 1.8 ** 2))
    hot = [(rng.integers(5, 395), rng.integers(5, 595)) for _ in range(300)]
    clean = img.copy()
    for y, x in hot:
        img[y, x] += 5000
    mask, rep = hotpix.detect(img, is_cfa=True)
    found = sum(mask[y, x] for y, x in hot)
    assert found >= 0.9 * len(hot)
    star_px = np.zeros_like(mask)
    for y, x, a in stars:
        star_px |= (yy - y) ** 2 + (xx - x) ** 2 <= 9
    hot_px = np.zeros_like(mask)
    for y, x in hot:
        hot_px[y, x] = True
    assert (mask & star_px & ~hot_px).sum() <= 3          # Sterne bleiben unangetastet


