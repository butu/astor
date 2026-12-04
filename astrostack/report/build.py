"""Report helpers: rendering into the HTML template, stretching and thumbnails."""
from __future__ import annotations

import base64
import html
import io
import json
import os
import re

import numpy as np
from PIL import Image

from ..analyze import thumb_name
from ..calibcheck import public
from ..i18n import catalog, language, tr

TEMPLATE = os.path.join(os.path.dirname(__file__), "template.html")
CHARTJS = os.path.join(os.path.dirname(__file__), "vendor", "chart.umd.js")
REPORT_DATA = os.path.join("analysis", "report-data.json")


def _read_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, default=str)
    os.replace(tmp, path)


_T_CALL = re.compile(r"_t\('((?:[^'\\]|\\.)*)'")


def report_strings(tpl: str, lang: str) -> dict[str, str]:
    """Catalog entries the report template needs: ``_t('…')`` calls in its script and static HTML text."""
    keys = {re.sub(r"\\(.)", r"\1", m) for m in _T_CALL.findall(tpl)}
    body = tpl[tpl.find("<body"):tpl.find("<script", tpl.find("<body"))]
    keys |= {html.unescape(t.strip()) for t in re.findall(r">([^<]+)<", body) if t.strip()}
    keys |= set(re.findall(r'(?:title|aria-label)="([^"]+)"', body))
    cat = catalog(lang)
    return {k: cat[k] for k in keys if k in cat}


def _render(data: dict, target: str) -> str:
    tpl = open(TEMPLATE, encoding="utf-8").read()
    # Chart.js embedded: the report works without internet at the observatory.
    chartjs = open(CHARTJS, encoding="utf-8").read()
    tpl = tpl.replace('<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>',
                      "<script>" + chartjs.replace("</script", "<\\/script") + "</script>")
    # only the catalog entries the template uses (the report stays small and works offline)
    lang = language()
    tpl = tpl.replace("/*__I18N__*/", "window.B2_I18N=" + json.dumps({"lang": lang, "strings": report_strings(tpl, lang)},
                                                                     ensure_ascii=False)
                      .replace("</", "<\\/") + ";", 1)
    return tpl.replace("/*__DATA__*/null", json.dumps(public(data), ensure_ascii=False, default=str).replace("</", "<\\/")).replace(
        "__TITLE__", html.escape(target + tr(" – raw data")))


def stretch(t: np.ndarray) -> np.ndarray:
    if t.size == 0:
        return np.zeros((1, 1))
    t = np.nan_to_num(t.astype(float))
    med = np.median(t)
    mad = 1.4826 * np.median(np.abs(t - med)) + 1e-3
    lo = med - 2.8 * mad
    span = max(t.max() - lo, 1e-6)
    x = np.clip((t - lo) / span, 0, 1)
    m = np.clip((med - lo) / span, 1e-6, 1)
    tg = 0.25
    b = m * (tg - 1) / ((2 * tg - 1) * m - tg)
    return np.clip(((b - 1) * x) / ((2 * b - 1) * x - b), 0, 1)


def thumb_b64(analysis_dir: str, path: str, width: int = 440, npy: str | None = None) -> str:
    p = npy or os.path.join(analysis_dir, "thumbs", thumb_name(path))
    if not os.path.exists(p):
        return ""
    im = Image.fromarray((stretch(np.load(p)) * 255).astype(np.uint8))
    im = im.resize((width, max(1, int(width * im.height / im.width))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=72)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


_DATA_MARKER = re.compile(r"const\s+D\s*=\s*")


