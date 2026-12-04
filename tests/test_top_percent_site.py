"""Slider "only the best frames" per run and fallback location from the settings."""


from astrostack import project


def _plan(tmp_path, monkeypatch, n=10):
    lights = [str(tmp_path / ("L%02d.fits" % i)) for i in range(n)]
    scores = {p: (float(i), 300.0) for i, p in enumerate(lights)}           # L09 is the best
    monkeypatch.setattr(project, "_frame_scores", lambda pdir: scores)
    return lights, dict(options={}, runs=[dict(name="RGB", lights=list(lights), lightCount=n, hours=n * 300 / 3600),
                                          dict(name="Ha", lights=list(lights), lightCount=n, hours=n * 300 / 3600)])


