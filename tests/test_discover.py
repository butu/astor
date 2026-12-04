
from astrostack import fitsmeta as fm



def test_type_from_string():
    assert fm.type_from_string("LIGHT") == (fm.LIGHT, False)
    assert fm.type_from_string("Light Frame") == (fm.LIGHT, False)
    assert fm.type_from_string("'Master Flat'") == (fm.FLAT, True)
    assert fm.type_from_string("Flat Dark") == (fm.DARKFLAT, False)
    assert fm.type_from_string("DARKFLAT") == (fm.DARKFLAT, False)
    assert fm.type_from_string("Bias Frame") == (fm.BIAS, False)
    assert fm.type_from_string("Offset") == (fm.BIAS, False)


