# Findings – astro stacking (as of 2026-10-31)

Dated engineering notes from real captures and from working with WBPP. Some entries describe approaches that were
later superseded (they are marked as such or corrected by a later entry); always check against the current code.

## Setup
- ATR2600C (IMX571, colour camera), gain 100 / offset 50, high conversion gain, sensor -10 °C
- Lacerta 1200 mm f/4 (Newtonian, coma corrector), 0.646"/px, filters RGB and HaO3
- No darks; dithering in NINA; bias from 2024-11-05 (copies with IMAGETYP=BIAS in calib\)

## Flats
- NOT too bright: from about 48k ADU the brightest channel (green) is compressed non-linearly.
  Result: a round colour ring in the stack (centre green, edge magenta); the star test does not notice it.
- NINA flat wizard: target about 35 %, tolerance 10 %. Brightest channel in the centre < 40k ADU,
  darkest channel at the edge > 5k ADU. Let the panel warm up for 5–10 min.
- Proven (2026-10-31): RGB 0.047 s → G centre 35.8k; HaO3 1.0 s → G 35.1k, R 14k; colour fall-off < 1 %.
- Series brightness → colour error at the edge (R/B vs. G):
  39–46k: -1…-1.5 % | 47–48.5k: -1.5…-2 % | 49k: -3 % | 49.6k: -5.5…-6.4 %
- Every filter needs its own flats (dust on the filter, spectrum). 0.05 s exposure is fine (no flicker).
- Readout mode/gain/offset of lights, flats and bias must be identical.
- Problematic sets: FLAT_2025-07-13 (49k, ~3 %), HaO3 sky flats 2025-03-18 (49.6k),
  FLAT_2026-10-31_Serie1_verworfen (49.6k, ~6 %), FLAT_2026-04-14 (6 LCG frames), FLAT_2025-02-05 (LCG).

## WBPP 3.2.0 (PixInsight 1.9.6, checked 2026-11-04 against the source)
- Installed version according to `BPP-global.js`: WBPP 3.2.0 (2026-10-12); the file headers still say 3.1.2.
- Fast integration: `autoIntegrationMode` is `true` by default and silently switches light groups of 200 frames or
  more (before 3.2.0: 150) to fast integration. It is not in the `paramList` help, but in automation mode it is taken
  over like any parameter (`importParametersUnguarded`) → b2stacker passes `autoIntegrationMode=false` (since 0.10.1).
- `bestFrameRefernceMethod` (old spelling) is still read as an alias of `bestFrameReferenceMethod` in 3.2.0.
- Custom scripts need `#engine v8` as the first line (mandatory, before all other directives). Without that line a
  `-r=` script does not run under 1.9.6 and PixInsight still exits with code 0 – without any message.
  Event scripts and pipeline builder scripts on the other hand have no `#engine` (WBPP compiles them itself).
- "Allow execution of unsigned scripts" is on at Benjamin's; WBPP is signed, custom scripts are not.
- In automation mode WBPP does not save intermediate progress (`persistProgress`) → no recovery dialog after an abort.
- Progress is officially available through the event script (`onPipelineStart`, `onOperationStart`,
  `onOperationDone`, `onPipelineEnd`; example `BatchPreprocessing/examples/event-script-example.js`).
- Parameter list: `automationMode=true,paramList` or Alt+A in the WBPP dialog; source `BPP-automation.js`.

## Route B with the real PixInsight (2026-11-04, PixInsight 1.9.6 build 1713, WBPP 3.2.0)
Tested via the MCP tool `run_pixinsight_script` with the self-test data set (8 lights in 2 nights, 5 flats each,
5 bias, folder name with a comma) and 210 small test lights. Scripts: `astrostack/pjsr/b2launch.js`.

| Test item | Result |
|---|---|
| 1 Versions, parameters | PixInsight 1.9.6.0 build 1713, WBPP 3.2.0. Parameter names = properties of `engine` (`BPP-ParametersManager.js`). |
| 2 Paths with spaces and commas | works: real paths from the JSON job file, no linking/copying. Only script and job are on the command line. |
| 3 Route A vs. B | **Route B** (own launch script, WBPP via `#include "…/BPP-main.js"`) works and was chosen. Route A is not needed. |
| 4 Fast integration | Route B: 210 lights, without setting → post group `fastIntegration: true`; with `autoIntegrationMode=false` → off. Old CLI route (0.10.1): without the switch WBPP plans "Fast Integration", with `autoIntegrationMode=false` normal integration. |
| 5 Flat groups without ASFLAT | works: grouping keyword `B2SESSION` as `fileItem.fileKeywords` before `engine.rebuild()`; "Master Flat automatic match" picks the right master flat per night. Bias without a keyword matches all. |
| 6 Drizzle per group | works: in the launch script `group.setDrizzleData({enabled, scale, dropShrink})` on the light groups after calibration → additional master `…_drizzle_2x.xisf` (2400×1600 from 1200×800). |
| 7 Separate debayering | **works in 3.2.0** via route B: `debayerOutputMethod=1` → channels registered separately (`…_c_d_R_r.xisf`), masters R/G/B mono, without CFA pattern (checkerboard deviation < 0.05 %). The 2.7.8 bug is therefore solved for the rewrite. (The app still uses combined output, see AGENTS.md.) |
| 8 Event script | works: `onPipelineStart/OperationStart/OperationDone/PipelineEnd` write a status file (index, name, end time). The index has gaps (only tracked steps) – progress = index/total. Event script without `#engine` (WBPP compiles it). |
| 9 Abort / recovery | checked: aborting in the middle of the pipeline ends PixInsight (code 1), the result file is at phase "run", `ok: false`. The next run starts normally right away, no recovery dialog (automation mode saves no intermediate state). Note: commands over the remote connection arrive up to ~10 s late. |
| 10 Signature | not needed as long as "Allow execution of unsigned scripts" is on (on at Benjamin's). `#engine v8` as the first line is mandatory. |
| 11 NAS | checked with 0.11.0 (2026-11-05): self-test of the app with test data on the NAS (`A:\test`, network drive) – import, measuring and stacking twice in 44 s, as fast as locally (54 s). Paths with commas on the network drive go directly to WBPP. |
| 12 Reusing masters | checked with 0.11.0: master bias, dark and two master flats from the first run are accepted by WBPP in the second run; if the same raw data also lie on the NAS (same checksums), that stack also takes the stored masters. |

Further findings:
- `engine.rejection[]` contains ImageIntegration constants, not 0–5: convert numbers with
  `engine.rejectionFromIndex()` (otherwise 1 is read as MinMax). Order as in the help: 0 Percentile, 1 Winsorized,
  2 Linear Fit, 3 ESD, 4 RCR, 5 Auto.
- `autocrop=false` is respected (no `_autocrop` variant).
- With LN, WBPP puts an `LN_Reference_…xisf` in the master folder; the light master starts with `masterLight`.
- Master bias/flats are created in the master folder with the keyword in the name (`…_B2SESSION-S1.xisf`). Reuse
  checked: renamed (`bias_<key>.xisf`) and passed as bias/flat, WBPP detects them from the header
  (`IMAGETYP = 'Master Bias'`/`'Master Flat'`), matches flats via the grouping keyword and only integrates the lights.
- PixInsight's stdout only contains Chromium GPU messages (harmless) and `:LOGFILE:<path>:LOGFILE:`.
- A tool server registered in the Claude app is its own copy of the exe: after an update it stays old until the entry
  points to the new file (at the time: `b2stacker (12).exe` instead of `(13).exe`).

## WBPP automation (PixInsight, WBPP 2.7.8) – superseded by route B / WBPP 3.2.0
- Channel separation (debayerOutputMethod=separated) is BROKEN in automation mode: WBPP does split, but then
  registers/stacks the unsplit CFA frames → a single-channel, unusable master.
- Therefore: stack HaO3 as a colour image, then Ha = R, OIII = (G+B)/2 (today `pjsr/split.js`). Per-channel
  registration is lost → in processing, register OIII to Ha with StarAlignment (offset for vdB 131 ~0.6").
- "Register RGB separately" for low objects therefore does not work automatically either.
- Warning "negative pixel values after calibration" for dark HaO3 frames: WBPP adds a pedestal automatically
  (17 DN), not critical.
- Watcher changes only take effect after the watcher is restarted.

## Methods of checking
- Colour ring: background colour map of the stack (B/G, R/G) + share "purely radial"; compare the flat colour fall-off
  centre → edge. Additive errors (pedestal, stray light, non-linear flat) do NOT show up in star colours.
- Channel offset RGB (atmospheric dispersion): for vdB 131 ~0.2" (RGB, high) or ~0.6" (HaO3, low) → registering RGB
  separately only below about 30° altitude.

## Rig findings vdB 131
- West side (after the meridian flip): stars elongated in the same direction (coherence 0.40 vs 0.18) →
  balance/backlash/cable drag.
- RGB: bottom right corner more elongated (e 0.70 vs 0.49–0.59) → slight hint of collimation/tilt.
- Dithering only about every 3rd frame, ~7 px → better every frame (no darks!).
- Dew point within < 1.5 °C in 6 nights → check heater/dew shield.
- Autofocus on 12.10. at position 2158 weak (HFR 2.8 → 4.1).
- Realistic HFR: ~2.6 px = 1.7" (FWHM ~3.4"), eccentricity 0.42, flat field (+5 % in the corners).

## Open items / TODO (2026-10-31)
- Extend the diagnosis: flat brightness per channel (> 45k warning), colour fall-off per flat frame,
  readout mode match, round colour ring in the stack.
- vdB 131: re-stack RGB with new flats (35 %), HaO3 with new HaO3 flats.
- Check Sh2 82 (flats from 2025-07-13 too bright).

## Addendum 2026-11-01
- Crashes in ImageIntegration (0xC000041D, 0xC00000FD) and "Out of memory" came from too little free memory (crashed
  PixInsight instances stayed in memory, plus the Linux VM of the Claude app). After cleaning up, HaO3 with 113 frames
  ran through in 1:24 h.
- The PC went to sleep at night → local normalization "took" 8 h.
- Result vdB 131 (flats at 35 %): colour ring gone (B/G radial 5 %, before 45 %); HaO3 congruent with RGB
  (Ha 0.28 px, OIII 0.30 px, OIII-Ha 0.36 px).

## Addendum 2026-11-01 (b2stacker 0.2)

- **With NINA, bias frames often lie under `Bias/SNAPSHOT/…`** (snapshot mode, IMAGETYP=LIGHT, 0 s). Snapshot folders
  must therefore not be skipped wholesale: use calibration frames from them, but not test lights.
- **Sky flats have a different exposure per frame** (twilight). Group flats by *session* (time gap > 10 min or an
  exposure jump > 2.5×), not by exposure – otherwise a sky flat series falls apart into single frames, and in the worst
  case a single flat is used (happened with vdB 15, 01.11.).
- **The number of flats belongs in the rating**: below 5 frames rate strongly down, below 15 slightly. Never use
  folders with `_alt`/`_verworfen`.
- **Colour fringes**: WBPP registers the debayered colour image as a whole. The remaining R/B offset (atmospheric
  dispersion) is measured on the stars of the master and corrected by a subpixel shift from 0.15 px on. For dual-band
  this puts Ha exactly on OIII.
- **Quality key figures** on the linear master: noise (from neighbouring pixel differences, insensitive to nebula),
  FWHM/HFR, star count, eccentricity, colour offset, gradient. Comparable within the same camera/settings.
- **File names**: `Target_Filter_Date_Hours.xisf` – unique, nothing is overwritten; history in `stacks.json` with paths
  relative to the project (the working directory can be moved). (0.10; today: one folder per stack.)
- **Camera names differ depending on the driver** (e.g. `ATR3CMOS26000KPA` native 2024 vs. `ATR2600C(USB2.0)`,
  `ZWO CCD ASI2600MC Pro` vs. `ZWO ASI2600MC Pro`). Names are normalized; a different name with the same sensor size,
  gain, offset, readout mode and binning is only a note, not an exclusion (vdB 15, 01.11.).
- **Flats per night group**: if the camera is rotated between nights (rotator, also by hand), flats only fit their
  orientation. The orientation per night comes from `ROTATOR` in the header, otherwise it is measured from the star
  field (pair vectors, modulo 180° because of the meridian flip). From 2° difference on: own group with its own flats.
  WBPP implementation in automation mode (0.x): `groupingKeywordsEnabled=true`, `keywords=ASFLAT pre`; the keyword
  value comes from the path (`…/ASFLAT_1/…`) – lights and flats were linked in via directory links (Windows junctions,
  no copies). Bias/darks without a keyword apply to all groups (WBPP: calibration groups without a keyword match every
  value). Cleanup only removes the links, never the targets. (Route B today sets `B2SESSION` directly, see above.)
- **Log for agents**: `<working directory>/logs/events-YYYY-MM.jsonl` (+ `b2stacker.log`, README there).
  `b2stacker logs --kind error --trace` shows the latest errors.
- **Target names** are normalized (catalogue prefixes M/NGC/IC/Sh2/vdB/LDN/LBN/Abell/…, spaces, hyphens, leading
  zeros). Without that, several projects were created for the same object. Before creating, a preview scan shows all
  targets; coordinates < 0.5° apart → note "probably the same field".
- **Master calibration files** (masterBias/-Dark/-Flat, FITS or XISF) are detected and preferred. WBPP only detects
  masters by IMAGETYP ("Master Bias" etc.) – if that is missing, a corrected copy is passed, otherwise WBPP would treat
  the master as a single raw frame.

## Addendum 2026-11-01: ghost stars from wrong registration (NGC 1999)

- Symptom: "dark holes" with spikes and colour fringes at the top left of the stack, star count 46,772 (otherwise
  ~1,000), eccentricity 0.67.
- Cause: StarAlignment registered **one** normal frame (`…_0034`) wrongly – only 18 of 527 star pairs (inliers 3 %),
  scale 0.953. WBPP still reports "Registration successful" and does not abort. The distortion correction then bent the
  image; bright stars of the Pleiades corner ended up at the top left. Pixel rejection removed the cores, halos/spikes
  stayed → holes.
- Fix (0.5.1, `wbpplog.py`): read the WBPP log after every run; frames with scale ≠ 1 (±1 %), inliers < 5 % or
  quality < 0.40 are left out and the run is repeated **once** (WBPP cache → only normalization + integration again).
  The note goes into the stack and into the log (`registration_check`). Frames with low but plausible quality (0.42,
  scale 0.999) stay in.
- Side findings: local normalization was skipped (2 frames without a scale estimate → "Unable to determine the LN
  reference frame"); flats with ROTATOR 0 vs. lights 92.6°.

## Addendum 2026-11-01 (2): the real cause – registration on hot pixels (NGC 1999)

- 0.5.1 left out the wrongly registered frame – the ghost stayed identical. That one frame was a side issue.
- Real cause: no darks, no dithering → ~23,000 hot/warm pixels per 600 s frame, about half of them at identical sensor
  positions. StarAlignment takes the 2,000 brightest "stars"; after debayering ~300 of them are hot pixels at fixed
  positions. Result: almost all frames "fit" the reference with 0.00 px / 0.00° – including the frames after the
  meridian flip (really rotated by 180°) and those of the second night (really offset by ~20 px). The east frames
  rotated by 180° create the rotated ghost copy of the Pleiades corner at the top left.
- Proof: cross-correlation of raw frame west (0000) against east (0016): peak at 180° (96 σ) instead of 0° (24 σ);
  but WBPP reports for 0016 a shift of 0.04 px, rotation 0.00°.
- Fixes (0.5.2):
  1. `hotpix.py`: without darks, hot/cold pixels are replaced before WBPP (Bayer-aware: deviation from the median of
     the same-colour neighbours > 6 σ and all direct neighbours inconspicuous → stars stay untouched; star flux
     99.9 %). Plus `hotPixelFilterRadius=2` for StarAlignment (settable via WBPP automation).
     Simulation: top-2000 detections at identical sensor positions 301 → 1.
  2. `wbpplog.judge(…, info)`: frames from another night or from the other side of the meridian with < 0.5 px and
     < 1° to the reference = "registered on the sensor" (lock). Then once more with hot pixel removal (also with
     darks) and `hotPixelFilterRadius=3`, `noiseReductionFilterRadius=2`; if it fails again → error instead of a ghost
     stack. (`hotPixelFilterRadius=3` was out of range – see addendum 2026-11-03 (2).)
- WBPP automation: any engine parameter via `name=value` (Parameters.set → importParameters), among others
  hotPixelFilterRadius, noiseReductionFilterRadius, minStructureSize, sensitivity, rigidTransformations, maxStars.
  CosmeticCorrection only works in WBPP through a process icon – not usable in automation (solved the next day).

## Addendum 2026-11-02: hot pixels with PixInsight itself – from the command line

- WBPP knows two cosmetic routes: (a) `IC.cosmeticCorrectionHigh` in ImageCalibration – needs a master dark;
  (b) a CosmeticCorrection step after calibration – only via a process icon (`ccData.CCTemplate`,
  `ProcessInstance.fromIcon`). In automation (`-n`) there are no icons.
- Solution without an icon: WBPP loads `usePipelineBuilderScript=true` and `pipelineBuilderScriptFile=<path>` (engine
  parameters, `importParameters`). The script (`pjsr/cc_builder.js`) is run by WBPP in the engine context: it returns
  a CosmeticCorrection with auto detect (hot/cold 3 σ) for `fromIcon("b2stacker_CC")`, sets
  `setCcTemplate("b2stacker_CC")` on all light groups and then builds the normal light pipeline
  (`buildPipelineForLight`). This runs WBPP's own CC step (folder `cosmetized/`, cache, log).
- Check after the run (`cc_check`): the log must contain "applying b2stacker_CC process icon",
  `useAutoDetect = true`, `hotAutoCheck = true` and "End cosmetic correction". Otherwise once more with the Python
  cleanup (`hotpix.py`, fallback).

## Addendum 2026-11-03: Windows report on b2stacker 0.8 (solved in 0.9)
- **Comma in the folder name** (`Bias, Darks, Flats`): PixInsight splits `-r="script,arg,…"` at every comma, there is
  no escape → torn arguments, WBPP did not find the calibration data. Fix: staging via links with safe names
  (`staging.py`), original folders stay untouched. (Route B passes paths in a JSON file and no longer has this issue.)
- **Junctions on a network drive**: `mklink /J` to a UNC target → WinError 123. Junctions only locally; for files on
  the NAS symlinks (developer mode) or a one-time copy in the cache.
- **Flat groups** must be restricted to the selected lights, otherwise WBPP gets groups without lights.
- **Too few raw calibration frames** (1 bias): WBPP aborts the integration, then the flat calibration fails. At least
  3 raw frames or a master; this is now checked before starting.
- **Astro Pixel Processor masters** (`MB-…`, `MF-…`, `BITPIX -32`, no `IMAGETYP`) were read as lights/unclear;
  detection via file prefix, software tag and `NCOMBINE`.
- **ASIAIR without `OBJECT`**: folders like `25.-27.12.2024` or `Dual` were read as objects → several pseudo targets.
  The object now comes from the file name first (`Light_IC434_180.0s_…`).
- According to the Adam Block forum, WBPP also reads grouping keywords from the FITS header (the path has priority) –
  a possible later option to form flat groups without links.

## Addendum 2026-11-03 (2): report 2 – NGC 3486, C11 + ASI294MC Pro (0.33"/px)
- **Critical:** after a detected hot pixel lock, the retry sent `hotPixelFilterRadius=3` – valid is 0–2. WBPP aborted
  the registration ("No active frames to be integrated"), and b2stacker then found the `_autocrop` file of the
  discarded first attempt and delivered it as "done". Fixed: own folder per attempt, masters only from that attempt,
  discard all variants, clamp parameters before starting.
- **Suspected cause of the lock:** the WBPP default `maxStarDistortion = 0.60`. A star with eccentricity e has the
  measure π/4·√(1−e²); at e = 0.66 that is ≈ 0.59, at 0.70 ≈ 0.56 – most real (slightly oval) stars fail, round hot
  pixels remain. Plus `minStructureSize = 0`. b2stacker now sets these values from the measurements (for NGC 3486:
  `maxStarDistortion 0.46`, `minStructureSize 7`, hot pixel/noise filter 2). Not yet confirmed on real data.
- Plausibility limit: stack FWHM 2.44 px versus 7.7 px in the single frames → registered on hot pixels.
- WBPP 3.x reports "Diagnostics: Cannot create files with a path longer than 256 characters" before starting as soon
  as LongPathsEnabled is off – regardless of the actual paths (here max. 175 characters).

## Addendum 2026-11-04: hardening with deliberately broken and realistic data (0.9.3)
- **A single frame with an unreadable `DATE-OBS`** crashed the whole report (night = None while sorting). Now: date
  from NINA/ASIAIR file names or the date folder, otherwise a frame without a night – never a crash.
- **A satellite trail** was sorted out as "blurry (FWHM 10 px instead of 2.8 px)": the trail falls apart into a chain
  of strongly elongated pseudo stars. Difference to a tracking error: trail detections lie on a straight line, stars
  elongated by tracking are parallel but scattered. Older measurements that look "blurry" are measured again once;
  everything else stays in the cache (26 MP ≈ 0.9 s measurement per frame).
- **Identical files in two source folders** (original + backup) were stacked twice. Detection via SHA-256.
- **Filter "Ha/OIII 7nm"** was detected as pure OIII (substring), "OIII-SII" as pure SII.
- **Same filter, different gain/binning/format** gave two runs with the same name – which then even shared the same
  lights (the run name is the key for edits and frame assignment).
- `bool("false")` is `True` in Python: plan options that arrived as text stayed enabled. Now all input via API and
  CLI is checked and normalized; invalid input is never stored.
- Do not pack test images for star measurement too densely: neighbouring stars in the 15×15 measuring window inflate
  the FWHM.

## Addendum 2026-11-05: route B – WBPP checks parameter types (vdB 131, RGB)

When setting the engine properties directly (route B, `b2launch.js`), WBPP does not accept numbers as text.
`hotPixelFilterRadius = "2"` led during registration to
`StarAlignment.hotPixelFilterRadius(): Invalid argument type: numeric value expected` – for **every** frame;
calibration, debayering and ImageAnalysis ran cleanly before (51/51). Result: no light for the integration, so "no
master". The cause were the star detection values in the plan (stored as text from the UI).
Solved at the root since 0.12.2 (four layers):
1. `wbppschema.SCHEMA` lists every setting with type and range; `handover._check` converts unambiguously or aborts
   before starting. Unknown names are an error. `plan.star_detection` returns numbers from the start, and
   `flow.plan.edit_plan` checks input when saving.
2. Before computing, `b2launch.js` compares every setting with `typeof` of the engine default (and reports
   `paramTypes`). Measured on PixInsight 1.9.6 / WBPP 3.2.0: all 30 settings in the schema exist with exactly this
   type; the old vdB 131 job was rejected in 7 s with the four text values.
3. The fake PixInsight of the tests checks the same types (`tests/wbpp_engine_types.json`, measured); a test keeps
   the schema and the measured types identical.
4. The self-test sets star detection and rejection by hand (typed as text) and stacks with them in the real WBPP.
