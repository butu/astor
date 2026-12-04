"""Project management: archiving, stack metadata, source folder flag and stack lock."""
import json
import os




def _project(base, name="M31", runs=True, roots=None):
    pdir = os.path.join(base, "projects", name)
    os.makedirs(os.path.join(pdir, "stacks"), exist_ok=True)
    plan = {"target": name, "total_frames": 10 if runs else 0, "options": {},
            "runs": [{"name": "RGB", "lightCount": 10, "enabled": True}] if runs else []}
    json.dump(plan, open(os.path.join(pdir, "plan.json"), "w"))
    json.dump({"roots": roots or [], "target": name}, open(os.path.join(pdir, "sources.json"), "w"))
    return pdir


# ------------------------------------------------------------ Fail-closed bei Reanalyse


def test_image_picker_filter_is_valid_for_the_app_window():
    # pywebview rejects filters with spaces between the extensions → a text input fallback used to appear
    import re
    from astrostack.web import desktop as server
    flt = "Bilder (%s)" % server.IMAGE_PATTERNS.replace(" ", ";")
    assert re.search(r'^([\w ]+)\((\*(?:\.(?:\w+|\*))*(?:;\*(?:\.(?:\w+|\*))*)*)\)$', flt)
