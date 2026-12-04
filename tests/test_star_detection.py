"""Report 2 §14: StarAlignment parameters from the measured stars; plausibility of the stack."""
from astrostack import plan

NGC3486 = dict(fwhm_p10=6.8, fwhm_med=7.7, fwhm_p90=8.4, ecc_med=0.66, ecc_p90=0.70)


def test_small_round_stars_keep_wbpp_defaults():
    assert plan.star_detection(dict(fwhm_p10=2.2, fwhm_med=2.6, fwhm_p90=3.0, ecc_p90=0.45)) is None
    assert plan.star_detection(None) is None


def test_huge_stars_get_more_layers():
    p = plan.star_detection(dict(fwhm_p10=14, fwhm_med=17, fwhm_p90=20, ecc_p90=0.4))["params"]
    assert p["structureLayers"] == 6


def test_light_stats_percentiles():
    fr = [dict(fwhm=f, ecc=0.5 + f / 100, nstars=100) for f in range(1, 11)]
    st = plan.light_stats(fr)
    assert st["fwhm_med"] == 5.5 and st["n"] == 10 and st["nstars_med"] == 100
    assert plan.light_stats(fr[:2]) is None


