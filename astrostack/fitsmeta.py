"""Header translator: FITS/XISF headers of various capture programs → uniform FrameMeta.

Supported (detected via SWCREATE/CREATOR/file names/folders):
  NINA, ASIAIR, KStars/Ekos, SharpCap, APT, SGP, MaxIm, PixInsight (masters).

The frame type is determined in this order:
  1. IMAGETYP / FRAME / FRAMETYP
  2. plausibility rule: exposure <= 1 ms → bias (NINA "snapshot" bias has IMAGETYP=LIGHT)
  3. folder and file names (Light/Flat/Dark/Bias/DarkFlat …)
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime

from . import filters as flt
from .i18n import tr

LIGHT, FLAT, DARK, BIAS, DARKFLAT, UNKNOWN = "light", "flat", "dark", "bias", "darkflat", "unknown"
APP_PREFIX = re.compile(r"^(MDF|MB|MD|MF|BPM)-", re.I)
APP_KINDS = {"MB": "bias", "MD": "dark", "MF": "flat", "MDF": "darkflat", "BPM": None}
FITS_EXT = (".fits", ".fit", ".fts")
XISF_EXT = (".xisf",)


@dataclass
class FrameMeta:
    path: str
    source: str = "unknown"            # nina | asiair | ekos | sharpcap | apt | sgp | maxim | pixinsight | unknown
    type: str = UNKNOWN
    type_reason: str = ""              # where the type came from (header | exposure | path)
    is_master: bool = False
    object: str | None = None
    filter: str | None = None
    filter_kind: str = flt.UNKNOWN
    exposure: float | None = None
    gain: float | None = None
    offset: float | None = None
    readout: str | None = None
    usb: float | None = None
    binning: int = 1
    width: int | None = None
    height: int | None = None
    planes: int = 1                     # NAXIS3: >1 = colour image/cube, not a raw frame
    bayer: str | None = None            # RGGB … or None (mono)
    ccd_temp: float | None = None
    set_temp: float | None = None
    date_obs: str | None = None         # ISO UTC
    date_loc: str | None = None
    night: str | None = None            # date of the observing night (evening date, local)
    camera: str | None = None
    telescope: str | None = None
    focal_length: float | None = None
    pixel_size: float | None = None
    focus_pos: float | None = None
    focus_temp: float | None = None
    rotator: float | None = None
    pier_side: str | None = None
    ra: float | None = None
    dec: float | None = None
    alt: float | None = None
    airmass: float | None = None
    site_lat: float | None = None
    site_lon: float | None = None
    site_elev: float | None = None
    ambient_temp: float | None = None
    dew_point: float | None = None
    humidity: float | None = None
    wind: float | None = None
    software: str | None = None
    hfr_from_name: float | None = None  # NINA pattern $$HFR$$ at the start of the file name
    site_fallback: bool = False         # location from the settings instead of the header
    excluded: bool = False              # lies in _rejected/_alt/… → not used by default
    warnings: list[str] = field(default_factory=list)

    @property
    def is_osc(self) -> bool:
        return bool(self.bayer)

    @property
    def pixel_scale(self) -> float | None:
        if self.pixel_size and self.focal_length:
            return 206.265 * self.pixel_size * self.binning / self.focal_length
        return None

    def settings_key(self) -> tuple:
        """Camera settings that must match between lights/flats/bias/darks."""
        return (camera_norm(self.camera), self.gain, self.offset, (self.readout or "").lower(), self.binning, self.width, self.height)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["is_osc"] = self.is_osc
        d["pixel_scale"] = self.pixel_scale
        return d


# ----------------------------------------------------------------------------- helpers

def _f(h, *keys):
    for k in keys:
        if k in h:
            v = h[k]
            if isinstance(v, str):
                v = v.strip()
                if v == "":
                    continue
                try:
                    return float(v.replace(",", "."))
                except ValueError:
                    continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
    return None


def _s(h, *keys):
    for k in keys:
        if k in h and h[k] not in (None, ""):
            return str(h[k]).strip().strip("'").strip()
    return None


_TYPE_WORDS = [
    (DARKFLAT, ("darkflat", "flatdark", "dark flat", "flat dark", "flat-dark", "dark-flat", "flatdarks", "darkflats")),
    (BIAS, ("bias", "offset", "zero", "biasframe")),
    (FLAT, ("flat", "flatfield", "flat field", "flatframe", "skyflat", "flats")),
    (DARK, ("dark", "darkframe", "darks")),
    (LIGHT, ("light", "science", "object", "lightframe", "lights")),
]


# The same camera reports itself differently depending on the driver (native / ASCOM / Alpaca / older version).
CAMERA_ALIASES = {
    "atr3cmos26000kpa": "atr2600c",      # ToupTek/Altair ATR2600C – native driver 2024
    "atr3cmos26000kmb": "atr2600m",
}


def camera_norm(name: str | None) -> str | None:
    """Normalize camera names: case, driver suffixes like (USB2.0), "ZWO CCD", whitespace."""
    if not name:
        return name
    n = name.lower()
    n = re.sub(r"\((usb\s*[23](\.0)?|usb)\)", "", n)
    n = re.sub(r"\b(zwo|ccd|camera|kamera|ascom|alpaca|driver|touptek|altair)\b", "", n)
    n = re.sub(r"[^a-z0-9]+", "", n)
    return CAMERA_ALIASES.get(n, n) or name


def type_from_string(s: str | None) -> tuple[str, bool]:
    """'Master Flat' → (flat, True); 'Light Frame' → (light, False)."""
    if not s:
        return UNKNOWN, False
    low = s.lower().strip()
    master = "master" in low
    low = low.replace("master", "").replace("frame", "").strip(" _-")
    compact = re.sub(r"[^a-z]", "", low)
    for t, words in _TYPE_WORDS:
        for w in words:
            if re.sub(r"[^a-z]", "", w) == compact:
                return t, master
    for t, words in _TYPE_WORDS:   # contains …
        if any(re.sub(r"[^a-z]", "", w) in compact for w in words):
            return t, master
    return UNKNOWN, master


def type_from_path(path: str) -> str:
    parts = [p.lower() for p in re.split(r"[\\/]", path)]
    name = parts[-1]
    # file name first (ASIAIR: "Light_M31_300.0s_…", SharpCap: "Dark_…")
    m = re.match(r"^(light|flat|dark|bias|darkflat|flatdark|offset)[ _\-]", name)
    if m:
        return type_from_string(m.group(1))[0]
    for p in reversed(parts[:-1]):
        t, _ = type_from_string(p)
        if t != UNKNOWN:
            return t
    return UNKNOWN


def detect_source(h, path: str) -> str:
    sw = (_s(h, "SWCREATE", "CREATOR", "PROGRAM", "SOFTWARE", "SWOWNER") or "").lower()
    name = os.path.basename(path)
    if "n.i.n.a" in sw or sw.startswith("nina"):
        return "nina"
    if "asiair" in sw or "asi air" in sw:
        return "asiair"
    if "kstars" in sw or "ekos" in sw or "indi" in sw:
        return "ekos"
    if "sharpcap" in sw:
        return "sharpcap"
    if "astro photography tool" in sw or sw.startswith("apt"):
        return "apt"
    if "sequence generator" in sw or "sgpro" in sw:
        return "sgp"
    if "maxim" in sw:
        return "maxim"
    if "pixinsight" in sw:
        return "pixinsight"
    if re.match(r"^(Light|Flat|Dark|Bias)_.+_Bin\d_.+_gain\d+_\d{8}-\d{6}", name):
        return "asiair"
    if "Autorun" in path or "Plan" in path.split(os.sep):
        return "asiair"
    return "unknown"


def _iso(s: str | None) -> str | None:
    if not s:
        return None
    s = s.strip().replace(" ", "T")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:26], fmt).isoformat()
        except ValueError:
            continue
    try:                                            # e.g. time zone "+00:00" or "Z" at the end
        return datetime.fromisoformat(s.rstrip("Z")).replace(tzinfo=None).isoformat()
    except ValueError:
        return None                                 # unreadable ("last night") → treat as missing


_PATH_DATE = (re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)[_T ](\d\d)[-:](\d\d)[-:](\d\d)"),   # NINA 2026-10-20_21-05-00
              re.compile(r"(?<!\d)(20\d\d)(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)(?!\d)"))              # ASIAIR 20261020-213000
_PATH_DAY = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")


def night_from_path(path: str) -> str | None:
    """Fallback when the capture time is missing from the header: timestamp in the file name, otherwise the date folder."""
    from datetime import timedelta
    base = os.path.basename(path)
    for rx in _PATH_DATE:
        mm = rx.search(base)
        if mm:
            try:
                t = datetime(*map(int, mm.groups()))
            except ValueError:
                continue
            return (t - timedelta(hours=12)).date().isoformat()
    for part in reversed(os.path.dirname(path).replace("\\", "/").split("/")):
        mm = _PATH_DAY.search(part)
        if mm:
            try:
                return datetime(*map(int, mm.groups())).date().isoformat()   # NINA folder = evening date
            except ValueError:
                continue
    return None


def night_of(date_loc: str | None, date_obs: str | None, lon: float | None) -> str | None:
    """Observing night = local date minus 12 h (a frame taken at 02:00 belongs to the night before)."""
    from datetime import timedelta
    t = None
    if date_loc:
        try:
            t = datetime.fromisoformat(date_loc[:19])
        except ValueError:
            t = None
    if t is None and date_obs:
        try:
            t = datetime.fromisoformat(date_obs[:19]) + timedelta(hours=(lon or 15.0) / 15.0)
        except ValueError:
            return None
    if t is None:
        return None
    return (t - timedelta(hours=12)).date().isoformat()


def _sexa(s: str | None, hours: bool) -> float | None:
    if not s:
        return None
    try:
        parts = re.split(r"[:\s]+", s.strip())
        sign = -1 if parts[0].startswith("-") else 1
        v = abs(float(parts[0])) + float(parts[1]) / 60 + (float(parts[2]) if len(parts) > 2 else 0) / 3600
        return sign * v * (15 if hours else 1)
    except (ValueError, IndexError):
        return None


# ----------------------------------------------------------------------------- main

_FB_CACHE: dict = {}


def fallback_site():
    """(lat, lon, elev) from the settings or None. Re-reads the file only when it has changed."""
    from .settings import Settings
    p = Settings.path()
    try:
        key = (p, os.path.getmtime(p))
    except OSError:
        return None
    if _FB_CACHE.get("key") != key:
        try:
            d = json.load(open(p, encoding="utf-8"))
            lat, lon = d.get("site_lat"), d.get("site_lon")
            val = (float(lat), float(lon), float(d.get("site_elev") or 0)) \
                if lat not in (None, "") and lon not in (None, "") else None
        except (OSError, ValueError, TypeError):
            val = None
        _FB_CACHE.update(key=key, val=val)
    return _FB_CACHE["val"]


def from_header(h, path: str) -> FrameMeta:
    """Header-Mapping (astropy Header oder dict) → FrameMeta."""
    m = FrameMeta(path=path)
    m.source = detect_source(h, path)
    m.software = _s(h, "SWCREATE", "CREATOR", "PROGRAM")

    raw_type = _s(h, "IMAGETYP", "FRAME", "FRAMETYP", "IMAGETYPE")
    t, master = type_from_string(raw_type)
    base = os.path.basename(path)
    m.is_master = master or base.lower().startswith("master")
    m.exposure = _f(h, "EXPTIME", "EXPOSURE", "EXP")
    # finished masters from Astro Pixel Processor: MB-/MD-/MF-/MDF- in the file name, usually without IMAGETYP (report 0.8 §8)
    app = APP_PREFIX.match(base)
    sw_all = (_s(h, "SOFTWARE", "SWCREATE", "CREATOR", "PROGRAM") or "").lower()
    if app:
        kind = APP_KINDS[app.group(1).upper()]
        if kind is None:                                  # BPM-: bad pixel map – never a calibration frame
            m.type, m.type_reason = UNKNOWN, "app-bpm"
            m.warnings.append(tr("Bad pixel map from Astro Pixel Processor – not used"))
            m.source = detect_source(h, path)
            return m
        t, master = kind, True
        m.is_master = True
        m.type_reason = "app"
        if m.exposure is None:
            e = re.search(r"-E_?(\d+(?:\.\d+)?)s", base)
            m.exposure = float(e.group(1)) if e else None
    elif "astro pixel processor" in sw_all and not raw_type and str(h.get("BITPIX", "")) == "-32":
        m.is_master = True
    try:
        if int(h.get("NCOMBINE") or 0) > 1:
            m.is_master = True
    except (TypeError, ValueError):
        pass
    if t != UNKNOWN:
        m.type, m.type_reason = t, "header"
    if m.exposure is not None and m.exposure < 0:
        m.warnings.append(tr("Exposure time in the header invalid (%g s) – ignored") % m.exposure)
        m.exposure = None
    if m.exposure is not None and m.exposure <= 0.001 and not m.is_master and m.type in (LIGHT, UNKNOWN, DARK):
        if m.type == LIGHT:
            m.warnings.append(tr("IMAGETYP=%s, but exposure %.4f s → treated as bias") % (raw_type, m.exposure))
        m.type, m.type_reason = BIAS, "exposure"
    if m.type == UNKNOWN:
        pt = type_from_path(path)
        if pt != UNKNOWN:
            m.type, m.type_reason = pt, "path"

    m.object = _s(h, "OBJECT", "OBJNAME", "TARGET")
    m.filter = _s(h, "FILTER", "FILTER1", "FILTNAME", "INSFLNAM")
    m.gain = _f(h, "GAIN", "EGAIN_SET", "CAM-GAIN")
    if m.gain is None:                                      # APP: "…-IG_120.0-…" in the file name
        g = re.search(r"(?:^|[-_])IG_(\d+(?:\.\d+)?)", base)
        m.gain = float(g.group(1)) if g else None
    m.offset = _f(h, "OFFSET", "BLKLEVEL", "BLACKLEV", "PEDESTAL")
    m.readout = _s(h, "READOUTM", "READMODE", "READOUT")
    m.usb = _f(h, "USBLIMIT", "USBTRAFF", "USB")
    m.binning = int(_f(h, "XBINNING", "BINNING", "CCDXBIN") or 1)
    m.width = int(_f(h, "NAXIS1") or 0) or None
    m.height = int(_f(h, "NAXIS2") or 0) or None
    if int(_f(h, "NAXIS") or 0) >= 3:
        m.planes = int(_f(h, "NAXIS3") or 1)
    m.bayer = _s(h, "BAYERPAT", "COLORTYP", "CFAPATT", "BAYER")
    if m.bayer and m.bayer.upper() not in ("RGGB", "BGGR", "GRBG", "GBRG"):
        m.bayer = None
    elif m.bayer:
        m.bayer = m.bayer.upper()
    m.ccd_temp = _f(h, "CCD-TEMP", "CCD_TEMP", "SENSOR-T", "TEMPERAT")
    m.set_temp = _f(h, "SET-TEMP", "SET_TEMP", "SETTEMP")
    m.date_obs = _iso(_s(h, "DATE-OBS", "DATE_OBS"))
    m.date_loc = _iso(_s(h, "DATE-LOC", "DATE_LOC", "LOCALTIM"))
    m.camera = _s(h, "INSTRUME", "CAMERA")
    m.telescope = _s(h, "TELESCOP")
    m.focal_length = _f(h, "FOCALLEN", "FOCAL", "FOCLEN")
    m.pixel_size = _f(h, "XPIXSZ", "PIXSIZE1", "PIXSIZE")
    if m.pixel_size and m.binning > 1 and m.source in ("nina",):
        m.pixel_size = m.pixel_size / m.binning   # NINA writes XPIXSZ including binning
    m.focus_pos = _f(h, "FOCPOS", "FOCUSPOS", "FOCUSER")
    m.focus_temp = _f(h, "FOCTEMP", "FOCUSTEM", "FOCUSTMP")
    m.rotator = _f(h, "ROTATOR", "ROTATANG", "ROTANGLE", "POSANGLE")
    m.pier_side = _s(h, "PIERSIDE", "PIER-SID")
    m.ra = _f(h, "RA", "RA_OBJ") or _sexa(_s(h, "OBJCTRA"), True)
    m.dec = _f(h, "DEC", "DEC_OBJ") or _sexa(_s(h, "OBJCTDEC"), False)
    m.alt = _f(h, "CENTALT", "OBJCTALT", "ALTITUDE")
    m.airmass = _f(h, "AIRMASS")
    m.site_lat = _f(h, "SITELAT", "OBSLAT", "LATITUDE") or _sexa(_s(h, "SITELAT"), False)
    m.site_lon = _f(h, "SITELONG", "OBSLONG", "LONGITUD") or _sexa(_s(h, "SITELONG"), False)
    m.site_elev = _f(h, "SITEELEV", "OBSALT", "ELEVATIO")
    if m.site_lat is None or m.site_lon is None:
        fb = fallback_site()
        if fb:
            m.site_lat, m.site_lon = fb[0], fb[1]
            if m.site_elev is None:
                m.site_elev = fb[2]
            m.site_fallback = True
    m.ambient_temp = _f(h, "AMBTEMP", "AOCAMBT", "TEMPEXT")
    m.dew_point = _f(h, "DEWPOINT", "AOCDEW")
    m.humidity = _f(h, "HUMIDITY", "AOCHUM")
    m.wind = _f(h, "WINDSPD", "AOCWIND")
    raw_date = _s(h, "DATE-OBS", "DATE_OBS")
    if raw_date and m.date_obs is None:
        m.warnings.append(tr("Capture time in the header unreadable (DATE-OBS = %r)") % raw_date[:40])
    m.night = night_of(m.date_loc, m.date_obs, m.site_lon)
    if m.night is None and m.type in (LIGHT, FLAT):
        m.night = night_from_path(path)
        if m.night:
            m.warnings.append(tr("Night taken from the file/folder name (%s) because the capture time is missing") % m.night)
    mm = re.match(r"^(\d+\.\d+)_", os.path.basename(path))
    if mm and m.source == "nina":
        m.hfr_from_name = float(mm.group(1))
    return m


def finalize(m: FrameMeta, custom_filters: dict[str, str] | None = None) -> FrameMeta:
    m.filter_kind = flt.classify(m.filter, custom_filters)
    if m.type in (BIAS, DARK, DARKFLAT):
        m.filter_kind = flt.UNKNOWN if m.filter is None else m.filter_kind
    return m


def read_header(path: str):
    """Header of a FITS or XISF file as a dict-like object."""
    low = path.lower()
    if low.endswith(FITS_EXT):
        from astropy.io import fits
        with fits.open(path, memmap=True, lazy_load_hdus=True) as hd:
            return dict(hd[0].header)
    if low.endswith(XISF_EXT):
        from .xisf import read_header as xh
        return xh(path)
    raise ValueError("unknown format: " + path)


class FrameUnusable(ValueError):
    """File was read but is unusable as a single frame. The message is already worded for humans."""


def friendly_error(e: BaseException) -> str:
    """Translate technical read errors into an understandable sentence (the original stays in the log)."""
    msg = str(e)
    low = msg.lower()
    if isinstance(e, FrameUnusable):
        return msg
    if isinstance(e, FileNotFoundError):
        return tr("File no longer present (moved or deleted?)")
    if isinstance(e, PermissionError):
        return tr("no read access to the file (locked or missing permissions)")
    if isinstance(e, MemoryError):
        return tr("too little memory to load this image")
    if "empty or corrupt fits" in low or "empty file" in low:
        return tr("File is empty or damaged")
    if "no simple card" in low or "does not appear to be a valid fits" in low:
        return tr("not a valid FITS file (content does not match the file extension)")
    if "cannot reshape array" in low or "truncated" in low or "buffer is too small" in low:
        return tr("File incomplete (copy or download interrupted?)")
    if "unknown format" in low or "xisf" in low:
        return msg
    return tr("File not readable: ") + msg


def read_meta(path: str, custom_filters: dict[str, str] | None = None) -> FrameMeta:
    return finalize(from_header(read_header(path), path), custom_filters)
