# Changelog

Newest version first (German: [CHANGELOG.de.md](CHANGELOG.de.md)). The section of the current version also appears
in Astor's update dialog. Astor was called b2stacker before version 1.0; the entries below keep the old name.

## 1.3.2 – 2026-12-10

- **No more crash when an older Astor meets newer data:** if an older copy of Astor (e.g. an old download) is started
  after a newer Astor has already updated the data, it no longer dies with an error window. If the installed Astor
  exists, that one is started instead; otherwise Astor offers to download and install the newest version right away.
  The data stays untouched either way.
- **Claude starts the right Astor:** if the Claude app's entry still points to an old copy of Astor, the Claude
  connection now opens the installed Astor instead of that copy in the background.
- The update check uses the new repository name (`butu/astor`).

## 1.3.1 – 2026-12-07

- **Safer releases:** a new version can no longer accidentally replace an already published release. Nothing changes
  in the program itself.

## 1.3.0 – 2026-12-05

- **Several months open at once:** on the start page, grouped by month, any number of months can be open. The new
  setting **Solo mode for lists** brings back the old behaviour everywhere: only one month, filter or night of a group
  open at a time.
- **The "To do" box above the tiles is gone** – each tile still shows its state on the picture.
- **One colour per filter, everywhere:** swatches, the cards, the night chart and the detailed report use the same,
  distinct colours (before, R and Hα looked the same and the report coloured by order). L light grey, R red, G green,
  B blue, Hα pink, OIII cyan, SII orange, dual band purple, colour camera yellow.
- **Moon with its phase:** next to the illumination each night shows a small moon picture, waxing or waning; also in
  "Tonight".
- **Clearer night chart:** the time outside the astronomical night is shaded, and its start and end are marked with the
  time. The captured span is drawn in the filter colour instead of green across the whole chart; frames not used are
  grey. "Tonight" marks the astronomical night the same way.
- **Reference values in the help:** the info icons for FWHM, object altitude, sensor temperature and moon say what
  counts as good, medium or poor (e.g. FWHM below 2.5″ good, above 4″ poor).
- **"2 missing" is now "2 files missing"** – a click lists the files that are no longer at their original place, with a
  button to analyse again.
- **Gallery:** an opened image is always shown in full resolution (before, stacks showed only their preview). Adding
  images is down to one option, **Add folder …**; stacks from other programs stay under the project menu → Import
  stacks.
- **What's new, nicer:** the update dialog shows the changes formatted and in your language; the changelog now also
  exists in German (`CHANGELOG.de.md`).
- **New README** with screenshots; the details stay in `docs/`.

## 1.2.0 – 2026-12-05

- **Start page clearer:** each tile shows its state on the picture ("Stacked 3 days ago", "2 nights not checked
  yet"), name and hours in one line, and below the white exposure bar the filters with their hours and the number of
  lights. A new **To do** list above the tiles names the projects that need attention, with a button straight to them.
- **Project page tidier:** smaller title, the header says "158 of 175 lights used", the Frames tab shows the number of
  lights. All collapsible sections (tonight, equipment, source folders, Frames groups) look and behave the same;
  night rows are denser. All buttons have the same rounded corners.
- **Expanded night redesigned:** the assessment is plain text instead of a warning box; below it the key figures
  (frames, exposure, moon, FWHM, altitude, sensor) with their info icons and the flats block. The new altitude chart
  shows 0–90° with the 30° minimum, the capture window in green on the object's curve, one tick per frame (red = not
  used), the moon with its illumination, twilight and the highest point. The frames follow below a divider.
- **History:** one card per day with the number of events.
- **Gallery:** the "Project picture" badge is gone; the star marks the project picture.
- English interface: "Stack RGB" button, "Effective", dates, moon rise/set and the location source were partly German;
  now translated.

## 1.1.0 – 2026-12-05

- **Image type per source folder:** when adding a folder (and in the new project dialog) choose "Detect
  automatically" or a fixed type such as "Only flats". Useful for captures whose header has no image type. It can be
  changed later per folder under Source folders; the images are then read again.
- **Progress window redesigned, calm and in one column:** a progress ring with the run's title, one line with lights,
  flats, exposure and nights (check them and cancel early if something is wrong), remaining and elapsed time, and the
  phases as a timeline – done, now (with what it does), next. WBPP steps and the live log are under "Details";
  "Cancel stacking" sits at the bottom, away from the close button. Also fits the phone. The window opens from the
  progress line below the project name and from the running stack in the task list at the top right.
- **Gallery:** a click on a stack opens the large view with quality and note; the menu is on the right click. Other
  images also have a right-click menu.
- **Comparison:** both images in full resolution, and B is matched to A's brightness by the nebula's structure instead
  of the brightest pixels – Ha against RGB no longer looks weak against strong.
- **Double click on a header** (filter card, night, Frames group) collapses all of its kind; again opens all.
- Setting the status of selected frames updates the list at once (before: only after collapsing and opening).
- The exposure bars on the start page tiles are white.
- The overview no longer has the status line and "Stack all" below the stacks; each filter is stacked with its own
  button.
- Phone: the night table fits the screen, the tabs are more compact, adding folders is hidden (it needs the computer).
- Auto-crop showed "an" in the English interface; now translated.
- **New logo:** the word mark "ASTOR" in the header, in the README and as `docs/logo.svg`.

## 1.0.0 – 2026-12-04

**b2stacker is now Astor – Astrophotography Organizer,** and an open source project.

- **New name, same program:** the update replaces b2stacker.exe with Astor. The start page then offers to move Astor to
  its new place (`%LOCALAPPDATA%\Astor\Astor.exe`); the Start menu shortcut and the Claude connection move along, the
  old file is removed. Projects, settings and the working directory stay as they are.
- In the Claude desktop app the tools are now called `astor` (before: `b2stacker`); the entry is renamed
  automatically. For other AI tools, copy the new entry from Settings → AI control.

- **English or German:** the whole user interface, the report and all messages are available in English and German.
  Settings → Language; "Automatic" follows the system language.
- **License:** Astor is free software under the GNU General Public License v3 (or later).
- The old user interface from 0.10 (`B2_OLD_UI=1`) and its command line commands (`scan`, `report`, `plan`, …) are
  removed. The commands of the current app (`projects`, `project`, `refresh`, `frames`, `stack`, `stacks`,
  `history`) no longer need the `neu` prefix.
- The logs of a failed stack are now kept in a `logs/` folder inside the stack folder (before: `protokoll/`).
- Code, documentation and this changelog are now in English.

## 0.16.0 – 2026-12-04

- **Ha and OIII masters for dual-band:** a HaO3 stack from the colour camera now delivers an **Ha** and an **OIII**
  image directly instead of three colour channels – as in Astro Pixel Processor. Ha comes from the red channel, OIII
  from green and blue combined, weighted by signal and noise. The same for SII/OIII filters (SII + OIII) and for Ha or
  SII single filters.
- The channel masters R/G/B are kept, in the stack's subfolder "Kanäle". "Open in PixInsight" only opens Ha and OIII.
- Dual-band stacks stacked before are split automatically the next time the project is opened.

## 0.15.3 – 2026-12-04

- **Pairing the phone:** after scanning the QR code with the camera or Lens app, the phone showed "This device is not
  paired yet". Now "✓ Paired" appears briefly and b2stacker opens. If you already tried: simply scan the QR code again.
- Note for Android 17: if Chrome asks about "devices nearby", allow it and then close Chrome completely once
  (Settings → Apps → Chrome → Force stop).

## 0.15.2 – 2026-12-04

Feedback on 0.15.1.

- **Start page: clear at a glance.** Every project tile shows a green tick next to the name when all nights are clear,
  otherwise a yellow warning sign (something to check) or a red sign (flats missing). Hovering says how many.
- **Exposure instead of effective exposure.** Hours in the stack card, for the nights and in the tips are now the real
  exposure time of the used lights. The effective exposure only appears on hover.
- **Accordions clickable across the full width** – like the stack cards: "Tonight", "Equipment", "Source folders", the
  months on the start page and the groups under "Frames" open and close with a click anywhere on the header.

## 0.15.1 – 2026-12-02

Bugs from testing 0.15.0 with real projects.

- **Overview after import:** if the overview was open while the analysis finished, effective exposure and quality
  stayed at the old state (e.g. HaO3 without values, "0 min"). Now it reloads.
- **Flat selection:** flats of another filter are shown with their filter ("20 flats HaO3 from 18.03.2025"), the
  automatic choice is marked "(automatic)".
- **Options:** a setting that had just been chosen (e.g. the reference frame) sometimes jumped back to "Automatic"
  briefly.
- **Compare:** the two select boxes at the top did not show which images were being compared.
- The analysis is also called "… analyzing" in the status line.

## 0.15.0 – 2026-12-01

The project view has been rebuilt. The start page stays as it was.

**Overview**
- **One stack card per filter** instead of a separate plan: exposure, nights with quality, moon and status, with the
  stack button below. Green means clear, yellow to check, red flats missing.
- **Stack single filters** or "Stack all". Only "Stack all" registers the filters to each other.
- **If flats are missing,** the filter can only be stacked once you choose flats or confirm "Without flats".
  Conspicuous flats are confirmed with **"Looks good"** – this holds until the night gets other flats.
- **All WBPP settings in one dialog** per filter (Options → Adjust …).
- "Tonight", "Equipment" and "Source folders" are collapsible cards below. The light bulb explains every value.

**Frames and gallery**
- **Frames:** filter by status, filter and night, a view menu (sort, group, size) and a bar at the bottom for the
  selection.
- **Gallery:** stacks and images in one place; the Stacks tab is gone. Clicking a stack opens its menu, a running stack
  shows its progress.

**Project**
- **Remove from list** only hides a project; you get it back in the settings. No data is deleted.
- **Open project folder** in the ⋮ menu; "Check again" is now called "Analyze again".

## 0.14.2 – 2026-11-28

- **Stacking no longer worked when b2stacker was started through Claude.** PixInsight crashed after a few seconds
  ("PixInsight did not run the launch script") because it inherited the working folder `C:\Windows\System32` –
  PixInsight 1.9.6 does not start there. PixInsight now always starts in its own program folder, no matter how
  b2stacker was started. Affects stacking, self-test, custom PixInsight scripts and "Open in PixInsight".
- **Settings file from the editor:** a `settings.json` saved with Windows Notepad or PowerShell (UTF-8 with BOM) was
  treated as broken and replaced with the defaults. It is now read normally.
- **Claude finds b2stacker more reliably,** also when b2stacker runs at a fixed address.

## 0.14.1 – 2026-11-07

- **Tonight:** for the moon only rise and set within the night are shown, in plain language ("rises at 05:03"). The
  set in the afternoon before was confusing.

## 0.14.0 – 2026-11-06

Feedback on 0.13.1. The rule everywhere from now on: **quiet when everything is fine** – notes only when there is
something to do or to know.

**Flats and calibration**
- **One place says what is used.** If a master already exists from the flats of a night, the night says "Master flat
  14.04. (from 68 flats) · reused" – no longer "68 flats" at the top and "master reused" at the bottom.
- **Masters in the selection:** master flats from the calibration library can be chosen per night (also from other
  projects, if filter and camera settings match).
- **Nothing to tick off any more:** the distance between night and flats is no longer a finding; "Fine, setup
  unchanged" is gone. Nights chosen by hand are ticked green, their findings are only notes.
- **Calibration frames linked:** clicking flats, bias or darks in the plan shows exactly these frames.

**Bugs**
- **Dates everywhere DD.MM.** (with the year if it is not the current one). The masters in the plan were called
  "Flats for 06.18" instead of "18.06.".
- **Imported stacks with total exposure:** from `NCOMBINE`, the PixInsight history in the file or the 0.10 file name
  ("…_4.7h"). If none of that works, "Enter exposure …" on the stack. Stacks already imported (NGC 1999) are filled in.
- **Frames:** when all groups are collapsed, the help line no longer slides into the accordion.

**Overview**
- **Visibility tonight:** object altitude, moon (phase, rise/set), twilight and the best time above 30°.
- "Ready to stack … To the plan" is gone, "What stands out" only appears when something stands out.
- **Source folders** collapsed; add folders via the folder icon next to "Check again".
- **Nights and rig notes** are collapsible. The nights table has the column **Calibrated** – the same statement as in
  the plan; there every night now also shows hours and grade.

**Usage**
- The tab is called **Stacks**, without "ready". In the idle state the header only shows the tick.
- **One accordion for everything** (start page, frames, overview, plan, history): always one open, same look.
- **History with details:** a click expands – plan changes with old → new, new captures per night, stacked runs, the
  new project picture. "Open" leads to the content.
- **Frames:** the count is in the filter button ("Used 158"); "x of y shown" is gone.
- **Same icons** for the same terms (night = moon, filter, source folder …). Help texts in short paragraphs and lists.
- **Show in Explorer** for frames, images, stacks and masters: the folder opens with the file selected.

**Adding source folders**
- **Several folders at once** in the dialog (Ctrl/Shift-click).
- **Frequently used:** folders of other projects (e.g. the shared flat/bias folder) as one-click suggestions.
- **Drag and drop:** drag folders from Explorer into the window.

**Under the hood**
- When the window is closed, b2stacker waits for running requests before the database is closed.

## 0.13.1 – 2026-11-05

- **"What stands out" shows the real reason for flats.** Before, each night had a red line "Flats from … (7 days
  away)". But the red came from the brightness of the flats ("flats too bright"), not from the distance. Now there is
  one line per flat set with the reason and the nights it applies to. More than 14 days of distance only appear as
  info and disappear with "Fine, setup unchanged".
- Claude also sees the reason (`findings`) in the project overview instead of only the distance.
- **Rig notes work on real data.** 0.13.0 reported "array type dtype('float16') not supported": the thumbnails are
  float16, which the dithering detection cannot compute with. They are now converted first; a test computes with real
  thumbnails instead of a dummy. An error message at this place now has a warning icon instead of a green tick.
- **No more empty views because of "NaN".** If a measurement was missing, the server wrote "NaN" into the JSON, and
  the browser discarded the whole answer. The server now returns "empty" instead of NaN everywhere.
- On shutdown the server waits until running requests are finished before the database is closed (otherwise Windows
  could crash on closing).
- Settings → AI control: the Claude app from the Microsoft Store is also detected when it has no config file yet. If
  it is not found, the places searched are listed.
- **Older stacks are named like their folder** (e.g. "2026-11-05 RGB 8h30" instead of "RGB"). Names you gave
  yourself stay.

## 0.13.0 – 2026-11-05

**Your feedback on 0.12.2 – all in one update.**

**Fixed**
- **Select boxes** take every selection again (the list was under an invisible layer). A test now clicks through every
  select box once.
- **Frame and stack selection** look right again: subtle border, thumbnail and tick stay visible; the stack card no
  longer shrinks.
- **View and compare stacks large:** clicking the thumbnail opens the stack large; there "Compare …" and choose a
  second image – stacks, processed images from the gallery or both mixed.
- **"Check again"** really catches up on missing measurements and thumbnails and says afterwards what it did. After an
  update with new measurements this happens by itself at start.
- **Thumbnails for flats, bias, darks and dark flats.**
- **Rig notes** say exactly what is missing and what to do, instead of "too few measurements".
- **Flat rating:** a distance of up to 14 days is no issue; beyond that only a note (before or after), which you can
  confirm for the project with "Fine, setup unchanged". Flats are only red for real problems – and the box says which
  (for vdB 131: "flats too bright", 48k ADU).
- **After the update** no processes of the old version keep running. If you connected Claude: restart the Claude app
  once afterwards.
- **Phone:** built-in connection test (Settings → Phone → "Test connection"): open the address on the phone, and
  b2stacker shows live whether the request arrives. Instead of the network name, adapter and IP are shown; an
  additional firewall (e.g. from the antivirus) is detected.

**Usage**
- **New tab "Stacking"** instead of "Plan" and "Stacks": all stacks as tiles (also failed ones), with "New stack" at
  the front – leads to the plan and from there to the start.
- **Stack settings:** per row "Automatic (on)" or a fixed value. Fixed values are marked and stay, even if the
  automatic value changes (e.g. through "only the best frames").
- **Group by** night, filter, status, reason, exposure time or source folder; groups can be expanded and collapsed
  (also the months on the start page).
- **Stack names** like the result folder, e.g. "2026-11-05 RGB 8h30 · best 50 %".
- **"Import stacks …"** moved to the project menu (⋯).
- **Nights:** sortable columns (second click reverses), clear label "used / captured" with an explanation, larger dots
  in the chart, camera and image scale in the rig notes.
- **Tips** only when they are concrete (e.g. sort out a blurry night, how many hours a filter still needs).
- **The plan shows master reuse:** which master bias/flat/dark is reused – or why not.
- Short checks no longer flash; the note only appears after one second.

**New**
- **Stacks in the gallery** (marked as a stack) – for a direct comparison with the finished image.
- **Linked history:** "Stacked …" opens the stacks, "new lights" the frames, new images the gallery.
- **"Show flats"** per night in the night overview – with thumbnails and a jump to exactly these flats.
- **Detect existing stacks:** if there are masterLight files in your folders, "Stacking" offers to import them.

## 0.12.3 – 2026-11-05

- **Rig notes** in the overview now also appear with real data (instead of "could not be computed"): tracking,
  optics, focus, dew point, cooling, offset, dithering.

## 0.12.2 – 2026-11-05

**Errors like in the RGB stack of vdB 131 prevented at the root.** Back then a setting went to PixInsight as text
instead of a number – registration only failed after minutes, and in the end there was only "no master".

- **Every setting is checked before the start:** b2stacker knows every WBPP setting it sets, with its type (number,
  yes/no, text) and valid range – matched against the real WBPP 3.2.0. Whatever does not fit is converted
  unambiguously or stops the run immediately with plain text, before PixInsight starts.
- **Start check in PixInsight:** before WBPP computes, b2stacker compares every setting with the defaults of the
  installed WBPP version. An error shows up after seconds instead of after many minutes.
- **Values in the plan:** star detection values entered by hand are checked when saving (comma or point does not
  matter) and stored as numbers; nonsense is rejected with a note.
- **Self-test** now also stacks with star detection and rejection set by hand – exactly the path on which vdB 131
  failed.

## 0.12.1 – 2026-11-05

- **The phone could not get through:** b2stacker now checks the Windows firewall. If it blocks (e.g. because the
  prompt at first start was dismissed) or the Wi-Fi is classified as "Public", this is shown under Settings → Phone,
  and **"Allow"** sets up access – only for devices from the home network and the VPN. Windows asks once for
  administrator rights.
- Phone via VPN: addresses of Tailscale & co. (100.64.x–100.127.x) are accepted as well; the phone still has to be
  paired. Rejected addresses are shown in the settings instead of the connection silently failing.

## 0.12.0 – 2026-11-05

**What was missing in 0.11 is back – and more.**

**Fixed**
- **RGB stack failed ("WBPP did not create a master"):** b2stacker passed the star detection values to PixInsight as
  text instead of numbers, so registration rejected every frame. Now all settings go to WBPP as numbers, and for such
  an error the right cause is shown.
- **The update stayed at the old version:** if a process of the version before last was still running (e.g. the Claude
  connection), the old file could not be replaced. The update now moves aside, cleans up old versions at start and
  says why if something still goes wrong.

**Overview**
- **Night overview:** per night and filter frames, exposure, effective time, FWHM, moon, object altitude and a grade
  with reason and recommendation. A click shows the sky path (object, moon, twilight, captures), "Frames" jumps to
  exactly this night.
- **Rig notes:** sharpness, tracking, focus (also the temperature relation), dithering, cooling, dew point, offset and
  exposure – each with what stands out, why and what to do.
- **Detailed report** as in 0.10, also savable as an HTML file.

**Stacks**
- **Sequence while stacking:** which phases are done, what is running and what comes next, all WBPP steps with
  duration, a rough remaining time and the PixInsight live log.
- **Cheat sheet** per result: order of processing in PixInsight, matching RGB or Ha/OIII.
- **Import existing stacks:** 0.10 project folders, WBPP output or single masters – with preview, quality and
  comparison. The files stay where they are.
- Explanations of the quality values (with guide values) directly at every value.

**Frames and large view**
- Large view immediately at full size (prepared and preloaded), stars without waiting, a click zooms to 100 %, much
  more info (temperature, coordinates, gain/offset, camera, telescope, altitude, moon, HFR).
- Sort by capture time, FWHM, star shape, stars, noise, background, exposure; filter by filter and night; group by
  night; size slider for the thumbnails (remembered).
- Help: how frames are rated and what you can do.

**Plan**
- Expandable per run: **calibration** (flats per night, bias/darks – also by hand) with an explanation of how
  b2stacker chooses, and **options**: best X %, reference frame, rename the run, every star detection value
  individually.
- Old flats are only a note with a reason, no exclusion.
- Understandable space display: "needs about 42 GB · free on G: 54 GB of 1.8 TB".

**Gallery and calibration**
- Gallery: all image info – pixel dimensions, bit depth, image scale and field, stars, FWHM, roundness, noise,
  background and the complete FITS header or EXIF.
- Calibration library: besides the masters also all raw frames (flats, bias, darks) from all projects, grouped by how
  they belong together.

**Other**
- Select boxes in the app's style, zoom of the whole interface (Ctrl + plus/minus/0 or mouse wheel).
- Settings: "Connect to Claude" is back.
- For Claude (MCP): new tools `insights` (nights, rig notes) and `import_stacks`.

## 0.11.2 – 2026-11-05

- If a stack fails, the cause is shown in plain language (from the WBPP log), and the log is kept in the project
  folder ("Open log" in the stack list).
- The QR code for the phone is no longer cut off.
- Large view: the sidebar no longer sticks out over the edge; the swipe hints only appear on the phone.

## 0.11.1 – 2026-11-05

**b2stacker on the phone.** Turn on Settings → Phone (home network), scan the QR code with the phone – done. Then you
can review frames all over the house, sort them out by swiping, change the plan, stack and compare stacks.

- Only in your own network and only for paired devices; "Sign out all phones" makes a new QR code.
- Deleting raw data, settings, backup and update only work on the computer.
- Windows asks about the firewall when you turn it on the first time: allow "Private networks".

## 0.11.0 – 2026-11-05

**The new b2stacker interface.** b2stacker has been rebuilt from scratch: everything except stacking now happens by
itself in the background, and stacking takes one click. Your previous projects from 0.10 are not taken over – simply
create them again, the import is fast. The old folders stay untouched.

**New**
- **Install:** if b2stacker runs from the download folder, the start page offers to install it to
  `%LOCALAPPDATA%\b2stacker` – with a Start menu shortcut. Updates show the swap in a small window; if something goes
  wrong, the previous version starts.
- **Automatic:** find new files, read headers, measure, rate, match flats/bias/darks and compute the plan – at start,
  when a project is opened and as soon as new nights land in your folders (watcher). Every file is read only once. A
  NAS that is switched off is skipped.
- **Start page** with tiles (hours per filter, last stack, new nights), search, sorting, month groups.
- **Review frames** without paging, even with thousands of frames. Large view with stars (S), zoom (mouse wheel,
  double click 1:1) and keyboard (V/N/A). On the phone: swipe.
- **Delete frames:** mark, check the list, confirm – into the recycle bin, on the NAS only after explicit
  confirmation. The AI can never delete.
- **Plan:** every WBPP setting with a reason; your changes stay, even when new frames come in.
- **Stacking** via the new handover to WBPP: one folder per stack in the project folder, all filters pixel-exactly
  on top of each other, masters are kept and reused.
- **Stacks:** list with quality values, notes, preview, "Open in PixInsight"; **comparison** of two stacks on top of
  each other with a slider and zoom – even if the camera was rotated.
- **Calibration library:** all kept master bias, darks and flats across all projects; if a stack needs the same
  calibration frames, the finished master is taken.
- **Gallery** for processed images, **project picture**, **history** in plain language.
- **Backup** of the database with an additional backup location and restore without restart.
- **Self-test** with PixInsight (also for the NAS): stacks a test data set twice, the second time with the stored
  masters.
- **AI control:** the settings show the MCP address and key with ready-made entries for OpenCode, Claude Code and
  other tools. The Claude desktop app gets its tools from the running app.

The old interface still starts with the environment variable `B2_OLD_UI=1`.

## 0.10.2 – 2026-11-04

**For further development:** Claude can now run custom PixInsight scripts from the working directory (MCP tool
`run_pixinsight_script`). With this, Claude tests the new handover to WBPP directly on your computer, without you
having to double-click files.

- Runs as a normal job in the queue: visible in the window, cancellable, never at the same time as stacking.
- Only scripts (`.js`, `.scp`) in the working directory; raw data and the PixInsight installation stay untouched.
- PixInsight's output is in the job's log and completely under `logs/pixinsight-scripts/`.

## 0.10.1 – 2026-11-04

**More image quality with many frames.** WBPP silently switched groups of 200 lights or more (older versions: 150) to
"Fast Integration" – with weaker registration and pixel rejection. b2stacker now turns this automatic off, every run
is stacked at full quality.

## 0.10.0 – 2026-11-04

**Claude can now operate b2stacker.** b2stacker has an MCP server: you can ask Claude, for example, to look at the
new nights, sort out blurry frames and stack RGB.

**New**
- **Connect to Claude** (Settings → AI control): registers b2stacker in the Claude desktop app, with a backup of the
  configuration; other entries stay unchanged. Then restart the Claude app.
- Claude sees the same projects, frames, measurements, reasons, rig notes and plans as you and can search folders,
  create and analyze projects, use/skip frames, change the plan, queue stacking, follow the progress, read logs and
  open results in PixInsight.
- Everything runs visibly in the b2stacker window and in the same queue; jobs from Claude carry "· via Claude" and
  can be cancelled as usual. If b2stacker is not running, Claude starts it.
- Claude cannot delete, move or modify image files; all changes are reversible. Every call is logged.
- Command line: new commands `frames`, `reanalyze` and `selftest`. `stack` queues in the running app instead of
  starting a second PixInsight.
- Stack only selected runs without changing the saved plan; many frame decisions at once with only one recomputation
  of the plan.

**Fixed**
- A file with several image planes (already debayered or processed) counted as a good light and then made stacking
  of the whole run fail. It is now sorted out during analysis with a note, even if it was already measured by an
  older version.
- When b2stacker restarts itself (after an update or when Claude opens it), the new instance now really runs on its
  own. Before, it shared the temp folder of the old instance.

## 0.9.3 – 2026-11-04

Hardening: b2stacker was tested with deliberately broken, unusual and large data sets, with nonsensical input via the
interface and the command line, and with mutation tests. Result: fewer crashes, better frame selection, less
unnecessary work.

**More image quality**
- Satellite and aircraft trails no longer count as "blurry". Before, a frame with a trail was sorted out because the
  trail distorted the star measurement (e.g. FWHM 10 px instead of 2.8 px). Now the trail is removed from the
  measurement, the frame stays in the stack and rejection removes the trail. Tracking errors are still detected.
  Projects already analyzed: only frames that counted as blurry are measured again once.
- Duplicate files (same content in two source folders, e.g. original and backup copy) are detected, measured only
  once and not stacked twice.
- Filters like "Ha/OIII 7nm", "OIII/Ha" or "SII 6nm + OIII 6nm" are detected as dual-band (before partly as pure OIII
  or SII). For tri-band filters b2stacker asks instead of guessing.
- The same filter with a different gain, binning or image format gives its own runs like "RGB (Gain 0)" instead of
  two runs with the same name that shared the frames.

**No more crashes with odd data**
- A frame with an unreadable or missing capture date crashed the whole analysis. The night now comes from the file
  name (NINA, ASIAIR) or the date folder.
- Tiny, empty (only black/white), NaN or truncated files end as a clear note on the frame instead of a crash or
  nonsensical measurements.
- A negative exposure time in the header is ignored instead of sorting the frame in as a bias.
- A damaged settings file no longer prevents the start: it is backed up, the defaults apply, and a note appears at
  start.
- Project names like "CON" or very long names work on Windows.

**More understandable messages**
- Read errors in plain language ("File incomplete – copy aborted?" instead of astropy error messages).
- Runs are named like the filter ("Ha/OIII 7nm" instead of "Ha_OIII 7nm").
- Frames: the count line names every number only once.
- Empty projects show "No frames yet" instead of "Filter unknown".
- If all runs are switched off, b2stacker says exactly that instead of "No valid analysis".
- Runs with fewer than 3 lights get a note in the plan (no rejection possible).

**Faster, less unnecessary work**
- Unchanged broken files are not read again at every analysis.
- Project tiles only ask for an image if there is one (no failed requests); project pictures are cached.
- The remaining time appears earlier, as soon as enough frames are measured.

**Input is checked (interface, command line, AI control)**
- Settings: invalid values (e.g. 0 simultaneous measurements, text instead of a number, "false" as text) are rejected
  with a note instead of being stored and only noticed at the next analysis.
- Plan changes: unknown runs and options, invalid values and expert parameters with a comma or "=" (which would break
  the PixInsight call) are rejected. Before, e.g. an option sent as the text "false" stayed enabled.
- Manual frame decisions only for image files; source folders as a single text are no longer split into single
  letters.
- Command line: `astrostack plan <project>` always crashed in text output – fixed. Missing "=", unknown runs
  (`--only`, `--disable`) and wrong settings values give a clear message instead of a traceback;
  `settings --set site_lat=48,5` stores a number.

**For developers**
- About 120 new regression tests (`tests/test_hardening.py`), backed by mutation tests: the tests detect deliberately
  introduced bugs in the hardened functions at 90–96 %.
- The release text on GitHub and in the update dialog comes from this changelog.
