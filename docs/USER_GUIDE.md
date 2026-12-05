# Astor – user guide

Astor collects your astro captures per object, checks every frame, matches flats, bias and darks, suggests the
WBPP settings and stacks with one click in PixInsight. Everything except stacking runs by itself in the background.
Technical details are in [ARCHITECTURE.md](ARCHITECTURE.md), experience with PixInsight in [FINDINGS.md](FINDINGS.md).

The user interface is available in English and German (**Settings → Language**; "Automatic" follows the system
language). This guide uses the English labels.

**Contents**

1. [Installation and first start](#1-installation-and-first-start)
2. [Projects](#2-projects)
3. [What happens automatically](#3-what-happens-automatically)
4. [Reviewing frames](#4-reviewing-frames)
5. [Deleting frames](#5-deleting-frames)
6. [Stacking](#6-stacking)
7. [Viewing and comparing stacks](#7-viewing-and-comparing-stacks)
8. [Gallery](#8-gallery)
9. [History](#9-history)
10. [Calibration library](#10-calibration-library)
11. [Settings, backup, self-test](#11-settings-backup-self-test)
12. [Control by Claude and other AI tools](#12-control-by-claude-and-other-ai-tools)
    · [On the phone](#on-the-phone)
13. [What Astor does with your data – and what it doesn't](#13-what-astor-does-with-your-data--and-what-it-doesnt)
14. [When something goes wrong](#14-when-something-goes-wrong)

---

## 1. Installation and first start

1. Download **`Astor.exe`** from [Releases](https://github.com/butu/b2stacker/releases/latest) and double-click
   it. SmartScreen warning: "More info" → "Run anyway".
2. If Astor runs from the download folder, the start page offers **Install**. Astor then always lives in
   `%LOCALAPPDATA%\Astor\Astor.exe`, gets a Start menu shortcut, and updates work reliably. The downloaded
   file can be deleted afterwards.
3. On first start Astor asks for the **working directory** (database, previews, results – a large, fast disk, not
   OneDrive) and for **PixInsight** (usually `C:\Program Files\PixInsight\bin\PixInsight.exe`; a tick shows that WBPP
   was found as well).
4. New versions are announced by an **Update x.y.z** button in the top right. "Update now and restart" downloads the
   new version, a small window shows the swap, and Astor restarts. If something goes wrong, the old version stays.

**Coming from b2stacker:** Astor was called b2stacker before version 1.0. The normal update installs Astor in place of
b2stacker.exe; the start page then says "b2stacker is now called Astor" and offers **Install**, which moves the program to
`%LOCALAPPDATA%\Astor\`, replaces the Start menu shortcut and the Claude entry and removes the old file. Projects,
settings and the working directory stay as they are.

## 2. Projects

The **start page** shows all projects as tiles with the total exposure, one bar with the share of each filter, the
hours per filter, the number of lights and notes ("Source offline", "3 new nights since
the last stack"). A label on the picture tells the state: when it was stacked, how many nights still need a check, or
that flats are missing. Search by name or object, sort, group by month – several months can be open at once (unless
**solo mode** is on, see Settings). Collapsible sections open with a click anywhere on their header.

The project header sums up exposure, lights used and nights. If files of the project are no longer at their original
place (moved, renamed, deleted, drive not connected), it says e.g. **"2 files missing"**; a click lists them, with a
button to analyse again.

**New project** → name, optionally a description, and one or more folders with captures. Lights, flats, bias and darks
may be mixed in subfolders: Astor detects the type **from the header**, never from the folder name. If a folder holds
only one type and its files carry no usable header (e.g. flats without `IMAGETYP`), choose the **image type** next to
the folder – "Only flats", "Only lights", "Only darks" or "Only bias"; "Detect automatically" is the default. This works
when adding the folder, in the new project dialog and later per folder under **Source folders**. Folders with
`_rejected`, `_verworfen` or `_alt` in their name count as sorted out. Folders can be added later (menu **⋮**) or added
and removed in the overview under **Source folders**; the files themselves stay where they are.

There are three ways to add folders:

- **Browse …** – select several folders at once in the Windows dialog (Ctrl- or Shift-click).
- **Frequently used** – folders that other projects already use (e.g. the shared flat and bias folder), with one
  click.
- **Drag and drop** – drag folders from Explorer into the Astor window. On the start page this creates a new
  project; inside a project they are added as source folders.

A project has the tabs **Overview**, **Frames**, **Gallery** and **History**. The **⋮** menu in the top right contains
"Analyze again" (looks for new files, catches up on missing measurements and thumbnails; your choices stay), the
detailed report, open project folder, add source folder, "Import stacks …" and **"Remove from list …"**. The latter
only hides the project; you get it back under Settings. Change the name with the pencil, the description by clicking
it (if there is none: menu ⋮).

The rule everywhere: **quiet when everything is fine.** Notes and warnings only appear when there is something to do
or to know – "ready" or "fine" is not shown separately.

The **overview** shows a **stack card** for each filter: at the top the exposure of the used lights and a bar per night
(height = exposure, colour = quality), below it one row per night with exposure, quality (Good/Medium/Weak), moon (with
a small picture of its phase) and **status**. Every filter has one fixed colour – in the swatches, the cards, the night
chart and the report: L light grey, R red, G green, B blue, Hα pink, OIII cyan, SII orange, Hα/OIII dual band purple,
colour camera without filter yellow. The **effective** exposure (weighted by noise – what the night is really worth) appears when you hover
over it; the hours always count the real exposure time. Clicking a column sorts, clicking the header collapses the
card. A **double click** on a header (a filter card, a night, a group in the Frames tab) collapses all of its kind at
once; another double click opens them all again. The status tells you what to do:

- **Green, Clear:** nothing to do.
- **Yellow, to check:** flats or single frames are conspicuous. Stacking works anyway.
- **Red, Flats missing:** this filter can only be stacked once you have chosen flats or confirmed "Without flats".

Clicking a night shows its flats (selectable), the reasoning, measurements, the **sky path** and the **frames** of that
night. The info icons next to FWHM, altitude, sensor temperature and moon give rough reference values (good / medium /
poor). The sky path shows the object's altitude, the moon and the captured span in the filter colour, one tick per
frame (grey = not used); the time outside the astronomical night (sun above −18°) is shaded, and its start and end are
marked with the time. **Looks good** confirms conspicuous flats; this holds until the night gets other flats. **Without flats …** works
for one or for all affected nights. Both can be undone. You confirm conspicuous frames with **V** or sort them out with
**N**.

Below are three collapsible cards:

- **Tonight:** object altitude, moon, twilight and the best time (astronomically dark and high enough). Location from
  the settings, otherwise from the captures; the object's coordinates from the headers.
- **Equipment:** measured from the frames – sharpness, tracking, focus, dithering, cooling, dew point, offset,
  exposure, plus tips. Red costs frames, yellow is worth a look, blue is good to know, green is fine.
- **Source folders:** folders with the number of files and their image type, add and remove.

The small round button with the **light bulb** explains everywhere what a value means.

## 3. What happens automatically

At program start, when a project is opened, after a folder is added and when the **watcher** sees new files (setting
"Look for new files every … s"), the following runs in the background:

1. **Discover** – which image files are in the folders (only name, size, date).
2. **Read headers** – type, filter, camera, gain, exposure, night.
3. **Measure** – stars, FWHM, star shape, background, noise, thumbnail. Every file is read exactly once; unchanged
   files never again.
4. **Rate** – blurry, shaken or cloudy frames are sorted out with a plain-language reason; flats, bias and darks are
   matched via the header.
5. **Plan** – one run per filter with all WBPP settings and a reason for each one.

A small note in the top right shows what is running, with the remaining time; a click shows all jobs and lets you
cancel them. The watcher waits until a folder has not changed for two rounds – so it does not interfere while NINA is
still capturing. A NAS that is switched off is skipped ("Source offline"); nothing is lost.

## 4. Reviewing frames

The **Frames** tab shows all frames of one type (lights, flats, bias, darks), grouped by night, without paging even
for thousands of frames. At the top you filter by **status** (Check, Used, Not used, To delete, Manual), **filter**
and **night**. The icon on the right opens the view options: **sort** (capture time, FWHM, star shape, stars, noise,
background, exposure, file name), **group** (night, filter, status, reason, exposure time, source folder) and the
**size** of the thumbnails; this is remembered.

Frames with a yellow border are used but conspicuous ("stars slightly oval"); grey ones are not used, the reason is
shown in the image. A lock means: decided by you. To select several: click the checkboxes, **Shift**+click for a range,
**Ctrl**+click for single frames or "Select all" per group. Then use the bar at the bottom (or V, N, A): Use / Don't
use / Auto / Mark for deletion. The same works in the overview for the frames of a night.

**Large view** (click a tile):

| Key | Effect |
|---|---|
| ← → | page (stops at the last image) |
| V / N | use / don't use, then next |
| A | back to automatic |
| Del | mark for deletion, then next |
| S | show detected stars |
| Click into the image | zoom to 100 % (full resolution), click again = fit |
| Mouse wheel, + / −, 0 | zoom, 0 = fit |
| Esc | close |

The large view appears immediately at full screen size (Astor prepares the images while measuring and preloads
the neighbours). On the right are measurements and capture data: temperature, gain/offset, camera, telescope,
coordinates, object altitude, moon, HFR from the file name and more.

**Show detected stars** shows Astor's own star detection as ellipses: size = FWHM, shape and direction =
eccentricity; green = round, yellow = slightly oval, red = elongated. Below: count, FWHM, star shape. The stars are
there without waiting; the setting stays for the next image.

On the phone: swipe left/right to page, up = use, down = don't use, two fingers zoom.

Your decisions are kept at every new check. "Auto" hands a frame back to the automatic rating.

## 5. Deleting frames

Deleting is the **only** action in which Astor changes your raw data – and only like this:

1. **Mark frames for deletion** (selection bar at the bottom or **Del** in the large view). Marked frames are not
   stacked, but not deleted yet. "Mark for deletion" is something different from "Don't use".
2. The red note **Review list and delete …** shows all marked frames with their size. You can still **keep** single
   ones there.
3. The button states the number and size ("Delete 12 frames, 1.4 GB"). Only this click deletes.

- On local disks the files go to the **recycle bin**.
- On a NAS or USB stick there is no recycle bin: these files are marked, and they are only deleted once you tick
  "Yes, delete permanently".
- A frame that another project still uses is not deleted.
- Every deletion is recorded in the history (with file names) and in the log.
- Claude and other AI tools can **never** delete or mark frames. On the phone you can only mark them.

## 6. Stacking

Stacking happens in the **overview**: **"Stack RGB"** stacks this filter. Several filters can be queued one after
another; they run in turn. (Registering all filters to the first result, so that they line up pixel-exactly, is
available through the AI tools' `stack` command for all enabled filters.) There is one run per filter (separate for different gain or binning); the pencil next to the name renames it.

- **Flats** are chosen per night (click the night): other flats, a **master from the calibration library** or "No
  flats". If a master from exactly these flats already exists, it is reused. The distance between night and flats is
  not a finding. Clicking the count shows exactly these frames.
- **Bias and darks** are at the bottom of the stack card; clicking the word shows the frames.
- **Options → Adjust …** opens all WBPP settings of the filter. **"Automatic (on)"** follows the recommendation in
  brackets; the light bulb gives the reason. A **fixed value** has a blue border and stays, even if the
  recommendation changes. Also: only the **best X %** of the frames, the **reference frame**, single values of the
  **star detection**, the space needed and whether the filter is included when all filters are stacked. "Everything automatic"
  resets.

The result goes into the project folder, one folder per stack, e.g. `2026-11-04 Ha 12h30` (master, WBPP log), and into
the gallery. Master bias, darks and flats are kept and reused the next time (see calibration library). If your folders
already contain finished `masterLight` files, the gallery offers to import them.

**While stacking**, the gallery shows a tile with progress. Clicking it – or the progress line below the project
name, or the running stack in the task list at the top right – opens the progress window. At the top it shows the
numbers to check early: **elapsed time**, remaining time, **lights**, **flats**, resulting **exposure** and nights. If
something does not fit, cancel right there; finished calibration masters are kept. Below follow the phases
(calibration masters, calibrating lights, debayering, measuring, registration, normalization, integration) with their
durations, all WBPP steps and the PixInsight **live log** to expand.

**Dual- and narrowband filters on a colour camera** (HaO3, SII/OIII, Ha or SII alone): WBPP separates the colour
channels and stacks each one. Astor then makes the lines from them, like the Ha-OIII extraction in Astro Pixel
Processor: **Ha** (or SII) from the red channel, **OIII** from green and blue, weighted by signal and noise (the less
noisy channel counts more). The stack folder then holds `…_Ha.xisf` and `…_OIII.xisf`; the three channel masters
R/G/B are in the subfolder `Kanäle`. Older dual-band stacks that only have R/G/B are split the next time the project
is opened.

If a stack fails, the cause is shown in plain language on the tile; "Open log" in the tile's menu shows the kept WBPP
log.

Before starting, Astor checks the free memory (setting "Min. free RAM"). While stacking the PC stays awake. If
"Open the result in PixInsight after stacking" is on, PixInsight opens the result.

## 7. Viewing and comparing stacks

Stacks are shown in the **gallery** before the other images. Clicking a stack opens the large view with **quality and
note** (sharpness, noise, stars, star shape, gradient – hovering explains what each value means). A **right click**
opens its menu: **Open in PixInsight**, **As project picture**, **Open folder**, **View, quality and note**,
**Compare …**, **Cheat sheet** (order of processing in PixInsight, matching
RGB or Ha/OIII) and **Delete** (deletes only what Astor created – your own files in the folder stay).

**Import stacks …** (project menu ⋮) brings existing results into the list: the project folder of a 0.10 project
(with date, exposure and note from `stacks.json`), a WBPP output folder (all `masterLight` files) or single
XISF/FITS/TIFF files. Preview and quality are computed; the files stay where they are, and "Delete" only removes the
entry for imported stacks. Astor reads the **total exposure** from `NCOMBINE` or the PixInsight history in the
file, otherwise from the 0.10 file name ("…_4.7h.xisf"); if neither works, enter it in the stack's menu with **Enter
exposure …**.

**Compare:** in a stack's menu, from the large view or in the gallery's ⋮ menu ("Compare newest stack"). Both images
lie on top of each other in **full resolution** and with the same stretch – B is matched to A's brightness by the
nebula's structure, so an Ha and an RGB stack look alike; the slider shows A on the left and B on the right. Astor registers
B to A – even if the camera was rotated. The values with "better/worse" are on the right. The mouse wheel or a double
click zooms; dragging next to the slider pans the image.

## 8. Gallery

Processed images (JPEG, PNG, TIFF, PSD, XISF, FITS) belong to the project: in the gallery's **⋮** menu use **Add folder …**,
or simply put them into the project folder – the watcher finds them. Stacks made with other programs are taken over as
stacks with **Import stacks …** in the project menu. The
files stay where they are. An image can become the **project picture** of the start page tile. "Remove from the
gallery" only hides it.

Opened images are always shown in full resolution. The large view shows everything about the image: pixel dimensions, channels, bit depth, image scale and field of view,
measured stars, FWHM, roundness, noise and background as well as the complete FITS header or the EXIF data. **Compare
…** lays any two images on top of each other – for example the stack and your processed result – with a slider and the
measured values side by side.

## 9. History

The **history** (per project or in the top right for all projects) tells in plain language what happened: "20 new
lights · Ha · 2.0 h, night of 02.11.2026", "Stacked: Ha 12h30", decisions by hand, plan changes, deletions. Entries of
the same kind are grouped. A click expands the **details**: new captures per night and filter, stacked runs, the new
project picture or every plan change with **old → new**. **Open** leads directly to the content: to the frames, the
gallery or the overview.

For frames, images, stacks and masters, **Show in Explorer** opens the folder with the file selected.

## 10. Calibration library

**Calibration** in the top right shows all masters that Astor kept while stacking, across all projects: type,
number of frames, filter, exposure, gain, offset, temperature, nights and the stacks they were used in.

**Raw frames** lists all flats, bias and darks from all projects, grouped by how they form a master together (type,
camera, gain/offset, exposure, binning; bias/darks per temperature, flats per filter and night) – with count, nights,
projects, size and missing files.

If a stack – in any project – needs **exactly the same raw calibration frames**, Astor takes the finished master
instead of computing it again. If a frame is added or removed, a new master is created. This saves creating the
masters; calibrating and registering the lights still happens for every stack.

Removing deletes only the stored master (a file created by Astor), never the raw frames.

## 11. Settings, backup, self-test

The gear in the top right:

| Setting | Meaning |
|---|---|
| Language | English, German, or automatic (system language). |
| Working directory | Database, previews, temp folder, results. |
| PixInsight program | Path to `PixInsight.exe`. |
| Simultaneous measurements | More = faster, ~1 GB of memory each. |
| Look for new files every (s) | How often the watcher looks into your folders. |
| Min. free RAM (GB) | Below this, no stacking starts. |
| Fallback location | Latitude, longitude, height – when the captures contain no location (night, moon position). |
| Keep the PC awake | No sleep mode while stacking. |
| Open the result | Open it in PixInsight after stacking. |
| Solo mode for lists | Only one entry per group is open at a time (months on the start page, filters, nights): opening one closes the others. Off by default. |

The whole interface can be enlarged in the top right (− 100 % +) or with **Ctrl + plus/minus/0** or **Ctrl + mouse
wheel**; the setting is remembered.

**Maintenance:** back up the database now, delete temp files, an **additional backup location** (e.g. a NAS) and the
list of backups. **Restore** brings a backup back immediately (the current state is backed up first). Image files and
stacks on disk stay as they are.

**Self-test with PixInsight:** creates a small test data set in a folder of your choice (for the NAS test, a folder on
the NAS) (`b2stacker-selbsttest, mit Komma`: two nights, rotated camera, flats per night, bias), imports it and stacks
it twice with PixInsight – the second time with the stored masters. The test project does not appear in the project
list. The report is stored under `<working directory>/selbsttest/bericht-neu-*.json`; the latest results are shown in
the settings.

## 12. Control by Claude and other AI tools

Astor can be controlled by AI tools (MCP), e.g. "Look at the new M 31 nights, sort out blurry frames and stack
Ha". **Settings → AI control (MCP)** shows the address (`http://127.0.0.1:8775/mcp`) and the key, plus ready-made
entries for **OpenCode**, **Claude Code** and other tools to copy. The address is only reachable on this computer;
treat the key like a password ("Regenerate" invalidates the old one). For the **Claude desktop app**, **Connect to
Claude** in the same settings is enough; then quit the Claude app completely and start it again.

**What the AI can do:** view projects, frames with measurements and reasons, the plan, stacks with quality, history and
the calibration library, query the night overview and rig notes; create projects, import existing stacks, add folders,
use/skip frames, change the plan, stack, follow and cancel jobs, set notes, compare stacks, open results in
PixInsight, change settings, start the self-test and run custom PixInsight scripts for diagnosis. Jobs started by the
AI carry "· via Claude" in their title.

**What the AI cannot do:** delete, mark, move or modify image files.

### On the phone

Turn on **Settings → Phone (home network)**. A QR code appears: scan it with the phone's camera, and Astor opens
in the phone's browser (tip: "Add to home screen"). If Windows asks about the firewall the first time, allow "Private
networks". The computer must be running and Astor must be open.

- Reachable only in your own network (private addresses) and only for paired devices – whoever has not scanned the
  QR code sees nothing. **Sign out all phones** creates a new QR code.
- On the phone you can: view projects and frames, swipe to sort out, change the plan, stack, compare stacks, gallery,
  history. Marking frames for deletion works, **deleting only happens on the computer**. Settings, backup, update and
  quitting are not available on the phone.
- **Not working?** **Test connection** shows an address (`http://<IP>:8875/test`). Open it on the phone: if it says
  that the connection to Astor works, only pairing is missing. If it is "not reachable", the request does not reach
  the computer – the settings show live whether anything arrived. The causes are then the Windows firewall (**Allow**
  sets it up), an additional firewall from the antivirus, a guest Wi-Fi that isolates devices, or an address that
  belongs to a different network adapter. It works the same over a VPN (e.g. WireGuard).
- **Android 17:** Chrome asks "Connect to devices nearby?" on the first visit. Allow it and then close Chrome
  completely once (Settings → Apps → Chrome → Force stop) – otherwise the page does not load despite the permission.
  If Chrome's site settings say "Local network: Blocked", set it to "Allow".

## 13. What Astor does with your data – and what it doesn't

- Raw data is only **read**. The only exception: deleting marked frames after your confirmation (section 5).
- Everything Astor creates is in the working directory: `projects/<project>/` (one folder per stack,
  `masters/`), `temp/` (emptied before and after every stack, may be deleted at any time) and `system/` (database,
  backups, previews, logs).
- If a file is missing, it is shown as "File missing" – decisions are kept in case it comes back.
- Your own files in the project folder (e.g. `final_final.tif` in a stack folder) always stay untouched.

## 14. When something goes wrong

- A failed stack is shown with its reason in the gallery and in the history; the other runs continue. The WBPP log is
  in the stack folder under `logs/` (`protokoll/` before version 1.0).
- The **self-test** shows whether PixInsight, WBPP and the NAS cooperate.
- Logs: `<working directory>/logs/` (`events-YYYY-MM.jsonl`). For error reports to developers or AI tools:
  `Astor.exe logs --kind error --trace`.
