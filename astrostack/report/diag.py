"""Rig-Diagnose: sucht Hinweise auf Probleme mit Fokus, Nachführung, Optik, Dithering, Kamera, Wetter."""
import datetime
import json
import os

import numpy as np

from ..analyze import thumb_name
from ..i18n import tr


def _f(x):
    try: return float(x)
    except (TypeError, ValueError): return float('nan')

def _thumb(path):
    """Thumbnails liegen als float16 (scipy kann damit nicht rechnen); übergelaufene Sterne (inf) kappen."""
    t = np.load(path).astype(np.float32)
    return np.nan_to_num(t, nan=0.0, posinf=65535.0, neginf=0.0)


def _shift(a, b):
    from scipy import ndimage as ndi
    def prep(t):
        t = t - ndi.gaussian_filter(t, 8); sd = t.std() or 1
        return np.clip(t, -3 * sd, 20 * sd)
    a, b = prep(a), prep(b)
    F = np.fft.fft2(a) * np.conj(np.fft.fft2(b)); c = np.fft.fftshift(np.fft.ifft2(F / np.maximum(np.abs(F), 1e-9)).real)
    y, x = np.unravel_index(np.argmax(c), c.shape); cy, cx = np.array(c.shape) // 2
    def sub(v0, vm, vp):
        d = vm - 2 * v0 + vp; return 0.0 if d == 0 else 0.5 * (vm - vp) / d
    y1, x1 = min(max(y, 1), c.shape[0] - 2), min(max(x, 1), c.shape[1] - 2)
    dy = y - cy + sub(c[y1, x1], c[y1 - 1, x1], c[y1 + 1, x1]); dx = x - cx + sub(c[y1, x1], c[y1, x1 - 1], c[y1, x1 + 1])
    return float(np.hypot(dy, dx) * 16)   # Thumbnail-Pixel = 16 native Pixel

def rig_diagnostics(rows, scale, analysis_dir):
    """Looks for problems with the rig. Returns checks (good/warning/critical/info) plus chart data."""
    rr = [r for r in rows if r.get('tiles_fwhm') and r.get('night')]   # ohne Nacht keine Zeitverläufe
    if not rr: return None
    rr.sort(key=lambda r: r['t'])
    use = [r for r in rr if r['status'] not in ('rejected', 'suggest')]
    checks = []
    def add(level, area, title, text): checks.append(dict(level=level, area=area, title=title, text=text))
    # ---- star size / HFR realism
    hfr = [_f(r['hfr_name']) for r in use if not np.isnan(_f(r['hfr_name']))]
    if hfr and scale:
        hm = float(np.median(hfr)); fw_as = 2 * hm * scale
        lvl = 'good' if fw_as < 4.5 else 'warning' if fw_as < 6 else 'critical'
        add(lvl, tr("Sharpness"), tr("HFR realistic: %.2f px = %.1f\" (≈ FWHM %.1f\")") % (hm, hm * scale, fw_as),
            tr("At %.2f\"/px and typical Central European seeing of 2–4\", %.1f\" FWHM is %s. Range of the nights: %.2f–%.2f px.") % (
                scale, fw_as, tr("plausible and good") if lvl == 'good' else tr("rather soft – check seeing, focus or tracking"),
                min(np.median([_f(r['hfr_name']) for r in use if r['night'] == n]) for n in set(r['night'] for r in use)),
                max(np.median([_f(r['hfr_name']) for r in use if r['night'] == n]) for n in set(r['night'] for r in use))))
    # ---- eccentricity realism (from frame metrics)
    ecc = [r['ecc'] for r in use if r['ecc']]
    if ecc:
        em = float(np.median(ecc))
        lvl = 'good' if em < 0.45 else 'warning' if em < 0.55 else 'critical'
        add(lvl, tr("Tracking"), tr("Eccentricity %.2f") % em,
            {'good': tr("Below 0.45: round stars, tracking and guiding are fine."), 'warning': tr("0.45–0.55: slightly oval stars. Check guiding log, balance and wind."),
             'critical': tr("Above 0.55: clearly elongated stars. Check tracking, guiding or optics.")}[lvl])
    # ---- pier side (meridian flip) comparison
    piers = {}
    for side in ('East', 'West'):
        s = [r for r in use if r['pier'] == side]
        if len(s) >= 8:
            piers[side] = dict(n=len(s), coh=float(np.nanmedian([_f(r['coherence']) for r in s])), ecc=float(np.nanmedian([r['ecc'] for r in s if r['ecc']])),
                               hfr=float(np.nanmedian([_f(r['hfr_name']) for r in s])))
    if len(piers) == 2:
        e, w = piers['East'], piers['West']; worse = 'West' if w['coh'] > e['coh'] else 'East'
        ratio = max(w['coh'], e['coh']) / max(min(w['coh'], e['coh']), 0.05)
        side_de = {'East': tr("east side"), 'West': tr("west side")}
        if ratio > 1.5 and max(w['coh'], e['coh']) > 0.25:
            add('warning', tr("Tracking"), tr("Stars on the %s elongated in the same direction") % side_de[worse],
                tr("Direction coherence %s %.2f compared with %.2f on the other side (0 = random, 1 = all in the same direction). Since the optics are the same on both sides, this points to the mount: balance after the meridian flip, backlash in DEC/RA or cable drag. Compare the guiding RMS of both sides.") % (side_de[worse], max(w['coh'], e['coh']), min(w['coh'], e['coh'])))
        else:
            add('good', tr("Tracking"), tr("East and west side equally good"), tr("Star shape before and after the meridian flip without noticeable difference (coherence %.2f / %.2f).") % (e['coh'], w['coh']))
    # ---- field: curvature / tilt / spacing
    maps = {}
    for f in sorted(set(r['filter'] for r in use)):
        s = [r for r in use if r['filter'] == f]
        T = np.array([[np.nan if v is None else v for v in json.loads(r['tiles_fwhm'])] for r in s], dtype=float)
        E = np.array([[np.nan if v is None else v for v in json.loads(r['tiles_ecc'])] for r in s], dtype=float)
        A = np.array([[np.nan if v is None else v for v in json.loads(r['tiles_ang'])] for r in s], dtype=float)
        Tn = T / T[:, 4:5]
        ang = []
        for k in range(9):
            col = A[:, k][~np.isnan(A[:, k])]
            z = np.mean(np.exp(2j * np.radians(col))) if len(col) else 0
            ang.append(round(float(np.degrees(np.angle(z)) / 2), 1) if len(col) else None)
        maps[f] = dict(fwhm=[round(float(v), 3) for v in np.nanmedian(Tn, 0)], ecc=[round(float(v), 3) for v in np.nanmedian(E, 0)], ang=ang,
                       radial=round(float(np.nanmedian([_f(r['radial']) for r in s])), 2), n=len(s))
    allT = np.array([[np.nan if v is None else v for v in json.loads(r['tiles_fwhm'])] for r in use], dtype=float)
    allT = np.nanmedian(allT / allT[:, 4:5], 0)
    corner = float(np.nanmean(allT[[0, 2, 6, 8]]))
    lr = abs(np.nanmean(allT[[0, 3, 6]]) - np.nanmean(allT[[2, 5, 8]])); tb = abs(np.nanmean(allT[[0, 1, 2]]) - np.nanmean(allT[[6, 7, 8]]))
    if np.isfinite(corner):
        lvl = 'good' if corner < 1.12 else 'warning' if corner < 1.3 else 'critical'
        add(lvl, tr("Optics"), tr("Field: corners %+.0f %% compared with the centre") % ((corner - 1) * 100),
            tr("Up to ~+12 %% is very good for a Newtonian with coma corrector and APS-C sensor. %s") % (
                '' if lvl == 'good' else tr("Clearly larger stars at the edge: check the coma corrector–sensor distance (backfocus).")))
    else:
        add('info', tr("Optics"), tr("Field: not measurable"), tr("Too few stars in the corners to compare centre and edge."))
    if np.isfinite(lr) and np.isfinite(tb):
        lvl = 'good' if max(lr, tb) < 0.06 else 'warning'
        add(lvl, tr("Optics"), tr("Tilt: %s") % (tr("none visible") if lvl == 'good' else tr("Hint")),
            tr("Star sharpness differs by %.0f %% left/right and by %.0f %% top/bottom.%s") % (lr * 100, tb * 100, '' if lvl == 'good' else tr(" One side is softer: check sensor tilt or collimation.")))
    for f, m in maps.items():
        ce = [m['ecc'][k] for k in (0, 2, 6, 8)]
        spread = max(ce) - min(ce)
        if spread > 0.15:
            names = [tr("top left"), tr("top right"), tr("bottom left"), tr("bottom right")]; worst = names[int(np.argmax(ce))]
            add('warning', tr("Optics"), tr("%s: stars %s more elongated") % (f, worst),
                tr("Eccentricity in the corners %s. A single conspicuous corner points to slight tilt, collimation or coma corrector position.") % ', '.join('%.2f' % v for v in ce))
    rad = float(np.nanmedian([_f(r['radial']) for r in use]))
    if not np.isfinite(rad):
        pass
    elif abs(rad) > 0.35:
        add('warning', tr("Optics"), tr("Elongation %s to the image edge") % ('radial' if rad > 0 else 'tangential'),
            'Radial-Score %.2f. %s' % (rad, tr("Radially stretched stars at the edge: typical coma, check the backfocus of the coma corrector.") if rad > 0 else tr("Tangentially stretched: astigmatism or field curvature, check collimation.")))
    else:
        add('good', tr("Optics"), tr("Coma/astigmatism inconspicuous"), tr("No systematic radial or tangential stretching at the edge (score %.2f).") % rad)
    # ---- focus: autofocus runs and drift
    from itertools import groupby
    focus = []; bad_af = []; seg_len = []; drift = []
    for night, v in groupby(rr, key=lambda r: r['night']):
        v = list(v); hn = float(np.nanmedian([_f(r['hfr_name']) for r in v]))
        t0 = datetime.datetime.fromisoformat(v[0]['t'][:19])
        pts = [dict(h=round((datetime.datetime.fromisoformat(r['t'][:19]) - t0).total_seconds() / 3600, 3), hfr=_f(r['hfr_name']),
                    focpos=_f(r['focpos']), temp=_f(r['foctemp']), filter=r['filter'], frame=r['frame'], status=r['status']) for r in v]
        for fp, sgi in groupby(pts, key=lambda q: q['focpos']):
            sg = list(sgi); hs = [q['hfr'] for q in sg]
            seg_len.append(len(sg))
            if len(sg) >= 3 and (np.median(hs) > 1.15 * hn or hs[-1] / hs[0] > 1.3):
                bad_af.append(tr("%s position %d (HFR %.2f→%.2f, night median %.2f)") % (night[5:].replace('-', '.'), fp, hs[0], hs[-1], hn))
        hh = np.array([q['h'] for q in pts]); hv = np.array([q['hfr'] for q in pts]); am = np.array([r['airmass'] or 1 for r in v])
        if len(v) >= 5 and hh.max() > 1:
            slope = np.polyfit(hh, hv, 1)[0] / np.median(hv) * 100
            slope_c = np.polyfit(hh, hv / am ** 0.6, 1)[0] / np.median(hv / am ** 0.6) * 100
            if slope > 6 and slope_c > 6: drift.append('%s (+%.0f %%/h)' % (night[5:].replace('-', '.'), slope))
        focus.append(dict(night=night, pts=pts, median=hn))
    if bad_af:
        add('warning', tr("Focus"), tr("Autofocus runs with a weak result: %d") % len(bad_af),
            tr("Afterwards the HFR was clearly higher or rose quickly: ") + '; '.join(bad_af) + tr(". Look at the autofocus curve of these runs in NINA (too few steps, clouds, seeing spike?)."))
    else:
        add('good', tr("Focus"), tr("Autofocus reliable"), tr("All autofocus runs gave an HFR in the range of the night's median."))
    if drift:
        add('warning', tr("Focus"), tr("Focus drifts during the night"), tr("HFR rises faster than the falling altitude explains: ") + ', '.join(drift) + tr(". Trigger autofocus more often or by temperature."))
    else:
        add('good', tr("Focus"), tr("No focus drift"), tr("The HFR trend within the nights is explained by altitude and seeing."))
    if seg_len:
        add('info', tr("Focus"), tr("Autofocus about every %.0f frames") % np.median(seg_len),
            tr("That is about %.0f minutes. Often enough; if time is lost, trigger on temperature change (e.g. 1 °C) instead of a fixed frame count.") % (np.median(seg_len) * (rows[0]['exp'] or 600) / 60))
    tp = [(q['temp'], q['focpos']) for n in focus for q in n['pts'] if not np.isnan(q['temp']) and not np.isnan(q['focpos'])]
    if len(set(tp)) > 8:
        x = np.array([a for a, b in tp]); y = np.array([b for a, b in tp]); rcoef = float(np.corrcoef(x, y)[0, 1]); sl = float(np.polyfit(x, y, 1)[0])
        if abs(rcoef) > 0.8:
            add('info', tr("Focus"), tr("Temperature coefficient %.1f steps/°C") % sl, tr("Focus position follows the temperature very clearly (r = %.2f). Enter it as temperature compensation in NINA.") % rcoef)
        else:
            add('info', tr("Focus"), tr("No clear temperature relation"), tr("Focus position and temperature correlate only weakly (r = %.2f, %.1f steps/°C). Autofocus by time/HFR stays right.") % (rcoef, sl))
    # ---- dithering
    dith = []; frac = []; amp = []
    for night, v in groupby(rr, key=lambda r: r['night']):
        v = [r for r in v if r['status'] != 'rejected']; sh = []
        for a, b in zip(v, v[1:]):
            if a['pier'] != b['pier']: continue
            if callable(analysis_dir):          # neue Arbeitsweise: Thumbnails nach Prüfsumme
                pa, pb = analysis_dir(a), analysis_dir(b)
            else:
                pa = os.path.join(analysis_dir, 'thumbs', thumb_name(a['path']))
                pb = os.path.join(analysis_dir, 'thumbs', thumb_name(b['path']))
            if not (os.path.exists(pa) and os.path.exists(pb)): continue
            d = _shift(_thumb(pb), _thumb(pa))
            if d < 200: sh.append(round(d, 1))
        if sh:
            dith.append(dict(night=night, shifts=sh)); frac.append(np.mean(np.array(sh) > 2)); amp += [x for x in sh if x > 2]
    if dith:
        fr = float(np.mean(frac)); am_ = float(np.median(amp)) if amp else 0
        if fr > 0.8 and am_ >= 5: lvl, txt = 'good', tr("Almost every frame shifted (%.0f %%), offset %.0f px. Ideal for rejection without darks.") % (fr * 100, am_)
        elif fr > 0.3: lvl, txt = 'warning', tr("Only %.0f %% of the frames shifted (about every %.0f.), offset %.0f px. Usually enough, but without darks better dither every frame: otherwise hot pixels and walking noise are not completely removed.") % (fr * 100, 1 / max(fr, 0.01), am_)
        else: lvl, txt = 'critical', tr("Hardly any offset between the frames (%.0f %%). Dithering does not seem to be active. Without darks hot pixels stay in the stack.") % (fr * 100)
        add(lvl, 'Dithering', 'Dithering %s' % {'good': tr("active"), 'warning': tr("only every %.0f. frame") % (1 / max(fr, 0.01)), 'critical': tr("not detectable")}[lvl], txt)
    # ---- cooling, dew, clipping
    bad_t = sorted(set(r['night'] for r in rr if r['temp'] is not None and r['settemp'] is not None and abs(r['temp'] - r['settemp']) > 1))
    add('warning' if bad_t else 'good', tr("Camera"), tr("Cooling") + (tr(" not reached") if bad_t else tr(" stable")),
        (tr("Target temperature missed in: ") + ', '.join(n[5:].replace('-', '.') for n in bad_t) + tr(". Cooling power is not enough on warm nights; then set the target e.g. to −5 °C so that all frames are the same.")) if bad_t else tr("The sensor held the target temperature in all nights."))
    sets = sorted(set(r['settemp'] for r in rr if r['settemp'] is not None))
    if len(sets) > 1:
        per = {}
        for r in rr: per.setdefault(r['settemp'], set()).add(r['night'][5:].replace('-', '.'))
        add('info', tr("Camera"), tr("Different sensor temperatures"),
            tr("Targets: ") + '; '.join('%.0f °C (%s)' % (k, ', '.join(sorted(v))) for k, v in sorted(per.items())) + tr(". Not critical without darks, the noise is a bit higher with a warmer sensor. For later darks choose a fixed target the camera also reaches in summer."))
    dew = []
    for night, v in groupby(rr, key=lambda r: r['night']):
        v = list(v); sp = [_f(r['ambtemp']) - _f(r['dewpoint']) for r in v]
        sp = [x for x in sp if not np.isnan(x)]
        if sp and np.median(sp) < 1.5: dew.append('%s (%.1f °C)' % (night[5:].replace('-', '.'), np.median(sp)))
    if dew:
        add('warning', tr("Weather"), tr("Dew point almost reached in %d nights") % len(dew),
            tr("Distance between air and dew point temperature: ") + ', '.join(dew) + tr(". Check the dew shield and heater for secondary mirror/corrector; fogged optics show as falling star counts and growing halos."))
    p001 = [_f(r['p001']) for r in rr]; sat = [_f(r['sat_frac']) for r in rr]
    add('good' if np.nanmin(p001) > 5 else 'warning', tr("Camera"), 'Offset ' + (tr("fits") if np.nanmin(p001) > 5 else tr("too low")),
        tr("Darkest pixels are at %.0f ADU: %s") % (np.nanmin(p001), tr("no clipping in the blacks.") if np.nanmin(p001) > 5 else tr("blacks are clipped, raise the offset.")))
    add('good' if np.nanmax(sat) < 1e-3 else 'warning', tr("Camera"), tr("Exposure ") + (tr("fits") if np.nanmax(sat) < 1e-3 else tr("too long")),
        tr("Saturated pixels: max. %.3f %% of the image.") % (np.nanmax(sat) * 100))
    order = {'critical': 0, 'warning': 1, 'info': 3, 'good': 2}
    checks.sort(key=lambda c: order[c['level']])
    return dict(checks=checks, maps=maps, focus=focus, dither=dith, piers=piers)

