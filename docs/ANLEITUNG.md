# b2stacker – Anleitung

b2stacker sammelt deine Astro-Aufnahmen je Objekt, prüft jeden Frame, ordnet Flats, Bias und Darks zu, schlägt
die WBPP-Einstellungen vor und stackt mit einem Klick in PixInsight. Alles außer dem Stacken läuft von selbst im
Hintergrund. Technische Details stehen in [NEUBAU.md](NEUBAU.md), Erfahrungen mit PixInsight in
[ERKENNTNISSE.md](ERKENNTNISSE.md).

**Inhalt**

1. [Installieren und erster Start](#1-installieren-und-erster-start)
2. [Projekte](#2-projekte)
3. [Was automatisch passiert](#3-was-automatisch-passiert)
4. [Frames sichten](#4-frames-sichten)
5. [Frames löschen](#5-frames-löschen)
6. [Stacken](#6-stacken)
7. [Stacks ansehen und vergleichen](#7-stacks-ansehen-und-vergleichen)
8. [Galerie](#8-galerie)
9. [Verlauf](#9-verlauf)
10. [Kalibrier-Bibliothek](#10-kalibrier-bibliothek)
11. [Einstellungen, Sicherung, Selbsttest](#11-einstellungen-sicherung-selbsttest)
12. [Bedienung durch Claude und andere KI-Werkzeuge](#12-bedienung-durch-claude-und-andere-ki-werkzeuge)
    · [Am Handy](#am-handy)
13. [Was b2stacker mit deinen Daten macht – und was nicht](#13-was-b2stacker-mit-deinen-daten-macht--und-was-nicht)
14. [Wenn etwas schiefgeht](#14-wenn-etwas-schiefgeht)

---

## 1. Installieren und erster Start

1. Unter [Releases](https://github.com/butu/b2stacker/releases/latest) **`b2stacker.exe`** herunterladen und
   doppelklicken. SmartScreen-Warnung: „Weitere Informationen“ → „Trotzdem ausführen“.
2. Läuft b2stacker aus dem Download-Ordner, bietet die Startseite **Installieren** an. b2stacker liegt dann immer
   unter `%LOCALAPPDATA%\b2stacker\b2stacker.exe`, bekommt eine Verknüpfung im Startmenü, und Updates
   funktionieren zuverlässig. Die heruntergeladene Datei kann danach weg.
3. Beim ersten Start fragt b2stacker nach dem **Arbeitsverzeichnis** (Datenbank, Vorschauen, Ergebnisse – eine
   große, schnelle Platte, nicht OneDrive) und nach **PixInsight** (meist
   `C:\Program Files\PixInsight\bin\PixInsight.exe`; ein Häkchen zeigt, dass auch WBPP gefunden wurde).
4. Neue Versionen meldet oben rechts ein Knopf **Update x.y.z**. „Jetzt aktualisieren“ lädt die neue Version,
   ein kleines Fenster zeigt den Austausch, und b2stacker startet neu. Geht etwas schief, bleibt die alte Version.

Die alte Oberfläche (bis 0.10) startet noch mit der Umgebungsvariable `B2_OLD_UI=1`. Projekte der alten Version
werden nicht übernommen; ihre Ordner im Arbeitsverzeichnis bleiben unangetastet.

## 2. Projekte

Die **Startseite** zeigt alle Projekte als Kacheln mit Belichtungsstunden je Filter, letztem Stack und Hinweisen
(„Quelle offline“, „3 neue Nächte seit dem letzten Stack“). Neben dem Namen steht, ob alles **geklärt** ist: grüner
Haken = alle Nächte geklärt, gelbes Warnzeichen = etwas prüfen, rotes Zeichen = Flats fehlen (Details beim Darüberfahren).
Suchen nach Name oder Objekt, sortieren, nach Monat gruppieren. Aufklappbare Bereiche öffnen sich mit einem Klick
irgendwo auf ihrer Kopfzeile.

**Neues Projekt** → Name, optional eine Beschreibung, und ein oder mehrere Ordner mit Aufnahmen. Lights, Flats,
Bias und Darks dürfen gemischt in Unterordnern liegen: b2stacker erkennt die Art **am Header**, nie am Ordnernamen.
Ordner mit `_rejected`, `_verworfen` oder `_alt` im Namen gelten als aussortiert. Ordner lassen sich später ergänzen
(Menü **⋮**) oder in der Übersicht unter **Quellordner** hinzufügen und entfernen; die Dateien selbst bleiben, wo sie sind.

Ordner hinzufügen geht auf drei Wegen:

- **Durchsuchen …** – im Windows-Dialog mehrere Ordner auf einmal markieren (Strg- oder Umschalt-Klick).
- **Häufig verwendet** – Ordner, die schon andere Projekte nutzen (z. B. der gemeinsame Flat- und Bias-Ordner), mit
  einem Klick.
- **Hineinziehen** – Ordner aus dem Explorer ins b2stacker-Fenster ziehen. Auf der Startseite entsteht daraus ein
  neues Projekt, in einem Projekt kommen sie als Quellordner dazu.

Ein Projekt hat die Reiter **Übersicht**, **Frames**, **Galerie** und **Verlauf**. Im Menü **⋮** rechts oben stehen
„Neu analysieren“ (sucht neue Dateien, holt fehlende Messwerte und Vorschaubilder nach; deine Auswahl bleibt), der
ausführliche Bericht, Projektordner öffnen, Quellordner hinzufügen, „Stacks übernehmen …“ und **„Aus der Liste
entfernen …“**. Letzteres blendet das Projekt nur aus; unter Einstellungen holst du es zurück. Den Namen änderst du mit
dem Stift, die Beschreibung per Klick darauf (fehlt sie: Menü ⋮).

Grundregel überall: **Ruhe, wenn alles passt.** Hinweise und Warnungen erscheinen nur, wenn es etwas zu tun oder zu
wissen gibt – „bereit“ oder „passt“ wird nicht eigens angezeigt.

Die **Übersicht** zeigt für jeden Filter einen **Stapel**: oben die Belichtung der verwendeten Lights und ein Balken je
Nacht (Höhe = Belichtung, Farbe = Qualität), darunter eine Zeile je Nacht mit Belichtung, Qualität (Gut/Mittel/Schwach),
Mond und **Status**. Die **effektive** Belichtung (nach Rauschen gewichtet – so viel ist die Nacht wirklich wert) steht
beim Darüberfahren mit der Maus; für die Stunden zählt immer die echte Belichtungszeit. Ein Klick auf eine Spalte
sortiert, ein Klick auf den Kopf klappt den Stapel zu. Der Status sagt, was zu tun ist:

- **Grün, Geklärt:** nichts zu tun.
- **Gelb, prüfen:** Flats oder einzelne Frames sind auffällig. Stacken geht trotzdem.
- **Rot, Flats fehlen:** Dieser Filter lässt sich erst stacken, wenn du Flats gewählt oder „Ohne Flats“ bestätigt hast.

Ein Klick auf eine Nacht zeigt die Flats (auswählbar), Begründung, Messwerte, die **Himmelsbahn** und die **Frames**
dieser Nacht. **Passt so** bestätigt auffällige Flats; das gilt, bis die Nacht andere Flats bekommt. **Ohne Flats …**
geht für eine oder für alle betroffenen Nächte. Beides lässt sich rückgängig machen. Auffällige Frames bestätigst du mit
**V** oder sortierst sie mit **N** aus.

Darunter stehen drei aufklappbare Karten:

- **Heute Nacht:** Objekthöhe, Mond, Dämmerung und die beste Zeit (astronomisch dunkel und hoch genug). Standort aus den
  Einstellungen, sonst aus den Aufnahmen; die Koordinaten des Objekts aus den Headern.
- **Ausrüstung:** aus den Frames gemessen – Schärfe, Nachführung, Fokus, Dithering, Kühlung, Taupunkt, Offset,
  Belichtung, dazu Tipps. Rot kostet Frames, Gelb solltest du dir ansehen, Blau ist gut zu wissen, Grün passt.
- **Quellordner:** Ordner mit Anzahl der Dateien, hinzufügen und entfernen.

Der kleine runde Knopf mit der **Glühbirne** erklärt überall, was ein Wert bedeutet.

## 3. Was automatisch passiert

Beim Programmstart, beim Öffnen eines Projekts, nach dem Hinzufügen eines Ordners und wenn der **Watcher** neue
Dateien sieht (Einstellung „Neue Dateien suchen alle … s“), läuft im Hintergrund:

1. **Entdecken** – welche Bilddateien liegen in den Ordnern (nur Name, Größe, Datum).
2. **Header lesen** – Art, Filter, Kamera, Gain, Belichtung, Nacht.
3. **Vermessen** – Sterne, FWHM, Sternform, Hintergrund, Rauschen, Vorschaubild. Jede Datei wird genau einmal
   gelesen; unveränderte Dateien nie wieder.
4. **Bewerten** – unscharfe, verwackelte oder bewölkte Frames werden mit Grund in Klartext aussortiert; Flats,
   Bias und Darks werden über den Header zugeordnet.
5. **Plan** – je Filter ein Lauf mit allen WBPP-Einstellungen und einer Begründung für jede.

Oben rechts zeigt ein kleiner Hinweis, was gerade läuft, mit Restzeit; ein Klick zeigt alle Aufträge und lässt
sie abbrechen. Der Watcher wartet, bis ein Ordner sich zwei Runden lang nicht mehr ändert – er stört also nicht,
während NINA noch aufnimmt. Ein ausgeschaltetes NAS wird übersprungen („Quelle offline“), nichts geht verloren.

## 4. Frames sichten

Der Reiter **Frames** zeigt alle Frames einer Art (Lights, Flats, Bias, Darks), gruppiert nach Nacht, auch bei tausenden
Frames ohne Blättern. Oben filterst du nach **Status** (Prüfen, Verwendet, Nicht verwendet, Zum Löschen, Manuell),
**Filter** und **Nacht**. Das Symbol rechts öffnet die Ansicht: **sortieren** (Aufnahmezeit, FWHM, Sternform, Sterne,
Rauschen, Hintergrund, Belichtung, Dateiname), **gruppieren** (Nacht, Filter, Status, Aussortiergrund, Belichtungszeit,
Quellordner) und **Größe** der Vorschaubilder; das wird gemerkt.

Gelb umrandete Frames werden verwendet, sind aber auffällig („Sterne leicht oval“); graue werden nicht verwendet, der
Grund steht im Bild. Ein Schloss heißt: von dir entschieden. Mehrere auswählen: Kästchen anklicken, **Shift**+Klick für
einen Bereich, **Strg**+Klick einzeln oder „Alle auswählen“ je Gruppe. Dann unten in der Leiste (oder mit V, N, A)
Verwenden / Nicht verwenden / Automatik / Zum Löschen vormerken. Dasselbe geht in der Übersicht bei den Frames einer
Nacht.

**Großansicht** (Klick auf eine Kachel):

| Taste | Wirkung |
|---|---|
| ← → | blättern (bleibt am letzten Bild stehen) |
| V / N | verwenden / nicht verwenden, dann weiter |
| A | zurück auf Automatik |
| Entf | zum Löschen vormerken, dann weiter |
| S | erkannte Sterne einblenden |
| Klick ins Bild | auf 100 % zoomen (volle Auflösung), nochmal Klick = einpassen |
| Mausrad, + / −, 0 | Zoom, 0 = einpassen |
| Esc | schließen |

Die Großansicht erscheint sofort in voller Bildschirmgröße (b2stacker bereitet die Bilder beim Vermessen vor und lädt
die Nachbarn voraus). Rechts stehen Messwerte und Aufnahmedaten: Temperatur, Gain/Offset, Kamera, Teleskop,
Koordinaten, Objekthöhe, Mond, HFR aus dem Dateinamen und mehr.

**Sterne einblenden** zeigt b2stackers eigene Sternerkennung als Ellipsen: Größe = FWHM, Form und Richtung =
Exzentrizität; grün = rund, gelb = leicht oval, rot = länglich. Darunter: Anzahl, FWHM, Sternform. Die Sterne sind
ohne Wartezeit da; die Einstellung bleibt für das nächste Bild.

Am Handy: wischen nach links/rechts blättert, nach oben = verwenden, nach unten = nicht verwenden, zwei Finger
zoomen.

Deine Entscheidungen bleiben bei jeder neuen Prüfung erhalten. „Automatik“ gibt einen Frame wieder an die
Bewertung zurück.

## 5. Frames löschen

Löschen ist die **einzige** Aktion, bei der b2stacker deine Rohdaten verändert – und nur so:

1. Frames **zum Löschen vormerken** (Auswahl unten oder **Entf** in der Großansicht). Vorgemerkte Frames werden
   nicht gestackt, aber noch nicht gelöscht. „Zum Löschen vormerken“ ist etwas anderes als „nicht verwenden“.
2. Über den roten Hinweis **Liste ansehen und löschen …** siehst du alle vorgemerkten Frames mit Größe. Einzelne
   kannst du dort noch **behalten**.
3. Der Knopf nennt Anzahl und Größe („12 Frames, 1,4 GB löschen“). Erst dieser Klick löscht.

- Auf lokalen Platten landen die Dateien im **Papierkorb**.
- Auf einem NAS oder USB-Stick gibt es keinen Papierkorb: Diese Dateien sind markiert, und gelöscht wird erst, wenn
  du „Ja, endgültig löschen“ ankreuzt.
- Ein Frame, den ein anderes Projekt noch verwendet, wird nicht gelöscht.
- Jede Löschung steht im Verlauf (mit Dateinamen) und im Protokoll.
- Claude und andere KI-Werkzeuge können **nie** löschen oder vormerken. Am Handy lässt sich nur vormerken.

## 6. Stacken

Gestackt wird in der **Übersicht**: **„RGB stacken“** stackt nur diesen Filter, **„Alle stacken“** ganz unten alle
eingeschalteten nacheinander. Nur bei „Alle stacken“ werden die weiteren Filter auf das erste Ergebnis ausgerichtet, damit
alle pixelgenau übereinanderliegen. Die Statuszeile daneben sagt, ob alles bereit ist oder was fehlt. Einen Lauf gibt
es je Filter (bei unterschiedlichem Gain oder Binning getrennt); der Stift neben dem Namen benennt ihn um.

- **Flats** wählst du je Nacht (Klick auf die Nacht): andere Flats, einen **Master aus der Kalibrier-Bibliothek** oder
  „Keine Flats“. Gibt es aus genau diesen Flats schon einen Master, wird er wiederverwendet. Der Abstand zwischen Nacht
  und Flats ist kein Befund. Ein Klick auf die Anzahl zeigt genau diese Frames.
- **Bias und Darks** stehen unten im Stapel; ein Klick auf das Wort zeigt die Frames.
- **Optionen → Anpassen …** öffnet alle WBPP-Einstellungen des Filters. **„Automatisch (an)“** folgt der Empfehlung in
  Klammern; die Glühbirne nennt den Grund. Ein **fester Wert** ist blau umrandet und bleibt, auch wenn sich die
  Empfehlung ändert. Dazu: nur die **besten X %** der Frames, das **Referenzbild**, einzelne Werte der
  **Sternerkennung**, der Platzbedarf und ob der Filter bei „Alle stacken“ dabei ist. „Alles auf Automatik“ setzt
  zurück.

Das Ergebnis landet im Projektordner, ein Ordner je Stack, z. B. `2026-11-04 Ha 12h30` (Master, WBPP-Protokoll), und in
der Galerie. Master-Bias, -Darks und -Flats werden aufgehoben und beim nächsten Mal wiederverwendet (siehe
Kalibrier-Bibliothek). Liegen in deinen Ordnern schon fertige `masterLight`-Dateien, bietet die Galerie an, sie zu
übernehmen.

**Während des Stackens** zeigt die Galerie eine Kachel mit Fortschritt; ein Klick darauf öffnet den Ablauf: welche Phasen erledigt sind (Kalibrier-Master,
Lights kalibrieren, Debayern, Vermessen, Ausrichten, Normalisieren, Integrieren), was gerade läuft und was noch kommt,
jeweils mit Dauer, dazu alle WBPP-Schritte, eine grobe Restzeit und das **Live-Protokoll** von PixInsight zum
Aufklappen.

Schlägt ein Stack fehl, steht die Ursache in Klartext an der Kachel; im Menü der Kachel zeigt „Protokoll öffnen“ das
aufgehobene WBPP-Protokoll.

**Dual- und Schmalbandfilter an der Farbkamera** (HaO3, SII/OIII, Ha oder SII allein): WBPP trennt die Farbkanäle
und stackt jeden einzeln. Danach macht b2stacker daraus die Linien, wie die Ha-OIII-Extraktion in Astro Pixel
Processor: **Ha** (bzw. SII) aus dem roten Kanal, **OIII** aus Grün und Blau, gewichtet nach Signal und Rauschen
(der rauschärmere Kanal zählt mehr). Im Stack-Ordner liegen dann `…_Ha.xisf` und `…_OIII.xisf`; die drei
Kanal-Master R/G/B liegen im Unterordner `Kanäle`. Ältere Dualband-Stacks, die nur R/G/B haben, trennt b2stacker
beim nächsten Öffnen des Projekts nachträglich.

Vor dem Start prüft b2stacker den freien Arbeitsspeicher (Einstellung „Mind. freier RAM“). Während des Stackens
bleibt der PC wach. Ist „Ergebnis nach dem Stacken in PixInsight öffnen“ an, öffnet PixInsight das Ergebnis.

## 7. Stacks ansehen und vergleichen

Stacks stehen in der **Galerie** vor den übrigen Bildern. Ein Klick auf einen Stack öffnet sein Menü: **In PixInsight
öffnen**, **Als Projektbild**, **Ordner öffnen**, **Ansehen, Qualität und Notiz** (Schärfe, Rauschen, Sterne, Sternform,
Verlauf – mit der Maus darauf steht, was der Wert bedeutet), **Vergleichen …**, **Spickzettel** (Reihenfolge der
Bearbeitung in PixInsight, passend zu RGB oder Ha/OIII) und **Löschen** (löscht nur, was b2stacker erzeugt hat – eigene
Dateien im Ordner bleiben).

**Stacks übernehmen …** (Projekt-Menü ⋯) holt vorhandene Ergebnisse in die Liste: den Projektordner eines 0.10-Projekts (mit Datum,
Belichtung und Notiz aus `stacks.json`), einen WBPP-Ausgabeordner (alle `masterLight`-Dateien) oder einzelne
XISF/FITS/TIFF. Vorschau und Qualität werden berechnet; die Dateien bleiben, wo sie sind, und „Löschen“ entfernt bei
übernommenen Stacks nur den Eintrag. Die **Gesamtbelichtung** liest b2stacker aus `NCOMBINE` oder dem
PixInsight-Verlauf in der Datei, sonst aus dem Dateinamen von 0.10 („…_4.7h.xisf“); geht beides nicht, trägst du
sie im Menü des Stacks mit **Belichtung eintragen …** ein.

**Vergleichen:** im Menü eines Stacks, aus der Großansicht oder im Menü ⋮ der Galerie („Neuesten Stack vergleichen“). Beide Bilder liegen übereinander, mit gleicher
Streckung; der Schieber zeigt links A, rechts B. b2stacker richtet B auf A aus – auch wenn die Kamera gedreht wurde.
Rechts stehen die Werte mit „besser/schlechter“. Mausrad oder Doppelklick zoomt; ziehen neben dem Schieber
verschiebt das Bild.

## 8. Galerie

Bearbeitete Bilder (JPEG, PNG, TIFF, PSD, XISF, FITS) gehören zum Projekt: im Menü **⋮** der Galerie **Bilder
hinzufügen …**, **Ordner hinzufügen …** oder **Pfad eingeben …**, oder einfach in den Projektordner legen – der Watcher findet sie. Die Dateien bleiben, wo sie
sind. Ein Bild kann **Projektbild** der Startseiten-Kachel werden. „Aus der Galerie entfernen“ blendet es nur aus.

Die Großansicht zeigt alles zum Bild: Pixelmaße, Kanäle, Bittiefe, Bildmaßstab und Bildfeld, gemessene Sterne,
FWHM, Rundheit, Rauschen und Hintergrund sowie den kompletten FITS-Header bzw. die EXIF-Daten. **Vergleichen …** legt zwei beliebige Bilder übereinander –
etwa den Stack und dein bearbeitetes Ergebnis – mit Schieber und den gemessenen Werten nebeneinander.

## 9. Verlauf

Der **Verlauf** (je Projekt oder oben rechts für alle Projekte) erzählt in Klartext, was passiert ist: „20 neue
Lights · Ha · 2,0 h, Nacht vom 02.11.2026“, „Gestackt: Ha 12h30“, Entscheidungen von Hand, Planänderungen,
Löschungen. Gleichartige Einträge werden zusammengefasst. Ein Klick klappt die **Einzelheiten** auf: neue Aufnahmen
je Nacht und Filter, gestackte Läufe, das neue Projektbild oder jede Planänderung mit **alt → neu**. **Öffnen** führt
direkt zum Inhalt: zu den Frames, zur Galerie oder zur Übersicht.

Bei Frames, Bildern, Stacks und Mastern öffnet **Im Explorer zeigen** den Ordner, die Datei ist markiert.

## 10. Kalibrier-Bibliothek

Oben rechts **Kalibrierung** zeigt alle Master, die b2stacker beim Stacken aufgehoben hat, über alle Projekte: Art,
Anzahl Frames, Filter, Belichtung, Gain, Offset, Temperatur, Nächte und in welchen Stacks sie verwendet wurden.

Unter **Rohframes** stehen alle Flats, Bias und Darks aus allen Projekten, gruppiert danach, wie sie zusammen einen
Master ergeben (Typ, Kamera, Gain/Offset, Belichtung, Binning; Bias/Darks je Temperatur, Flats je Filter und
Nacht) – mit Anzahl, Nächten, Projekten, Größe und fehlenden Dateien.

Braucht ein Stack – in irgendeinem Projekt – **genau dieselben Kalibrier-Rohframes**, nimmt b2stacker den fertigen
Master, statt ihn neu zu rechnen. Kommt ein Frame dazu oder fällt einer weg, entsteht ein neuer Master. Gespart wird
das Erzeugen der Master; Kalibrieren und Registrieren der Lights bleibt bei jedem Stack.

Entfernen löscht nur den gespeicherten Master (eine von b2stacker erzeugte Datei), nie die Rohframes.

## 11. Einstellungen, Sicherung, Selbsttest

Zahnrad oben rechts:

| Einstellung | Bedeutung |
|---|---|
| Arbeitsverzeichnis | Datenbank, Vorschauen, Temp-Ordner, Ergebnisse. |
| PixInsight-Programm | Pfad zu `PixInsight.exe`. |
| Gleichzeitige Vermessungen | Mehr = schneller, je ~1 GB Arbeitsspeicher. |
| Neue Dateien suchen alle (s) | So oft schaut der Watcher in deine Ordner. |
| Mind. freier RAM (GB) | Darunter startet kein Stacken. |
| Ersatz-Standort | Breite, Länge, Höhe – wenn die Aufnahmen keinen Standort enthalten (Nacht, Mondstand). |
| PC wach halten | Kein Energiesparmodus während des Stackens. |
| Ergebnis öffnen | Nach dem Stacken in PixInsight öffnen. |

Die ganze Oberfläche lässt sich oben rechts (− 100 % +) oder mit **Strg + Plus/Minus/0** bzw. **Strg + Mausrad**
vergrößern; die Einstellung wird gemerkt.

**Wartung:** Datenbank jetzt sichern, Temp-Dateien löschen, ein **zusätzlicher Sicherungsort** (z. B. NAS) und die
Liste der Sicherungen. **Wiederherstellen** spielt eine Sicherung sofort zurück (vorher wird der jetzige Stand
gesichert). Bilddateien und Stacks auf der Platte bleiben dabei, wie sie sind.

**Selbsttest mit PixInsight:** legt in einem Ordner deiner Wahl (für den NAS-Test einen Ordner auf dem NAS) einen
kleinen Testdatensatz an (`b2stacker-selbsttest, mit Komma`: zwei Nächte, gedrehte Kamera, Flats je Nacht, Bias),
liest ihn ein und stackt ihn zweimal mit PixInsight – das zweite Mal mit den gespeicherten Mastern. Das Testprojekt
erscheint nicht in der Projektliste. Der Bericht liegt unter `<Arbeitsverzeichnis>/selbsttest/bericht-neu-*.json`;
die letzten Ergebnisse stehen in den Einstellungen.

## 12. Bedienung durch Claude und andere KI-Werkzeuge

b2stacker lässt sich von KI-Werkzeugen bedienen (MCP), z. B. „Schau dir die neuen M-31-Nächte an, sortier
unscharfe Frames aus und stack Ha“. Unter **Einstellungen → KI-Bedienung (MCP)** stehen die Adresse
(`http://127.0.0.1:8775/mcp`) und der Schlüssel, dazu fertige Einträge für **OpenCode**, **Claude Code** und andere
Werkzeuge zum Kopieren. Die Adresse ist nur auf diesem Rechner erreichbar; den Schlüssel wie ein Passwort behandeln
(„Neu erzeugen“ macht den alten ungültig). Für die **Claude-Desktop-App** genügt **Mit Claude verbinden** in
denselben Einstellungen; danach die Claude-App ganz beenden und neu starten.

**Was die KI kann:** Projekte, Frames mit Messwerten und Gründen, Plan, Stacks mit Qualität, Verlauf und
Kalibrier-Bibliothek ansehen, Nachtübersicht und Rig-Hinweise abfragen; Projekte anlegen, vorhandene Stacks übernehmen, Ordner hinzufügen, Frames verwenden/weglassen, den Plan ändern,
stacken, Aufträge verfolgen und abbrechen, Notizen setzen, Stacks vergleichen, Ergebnisse in PixInsight öffnen,
Einstellungen ändern, den Selbsttest starten und eigene PixInsight-Skripte zur Diagnose ausführen. Aufträge der KI
tragen „· per Claude“ im Titel.

**Was die KI nicht kann:** Bilddateien löschen, vormerken, verschieben oder verändern.

### Am Handy

**Einstellungen → Handy (Heimnetz)** einschalten. Es erscheint ein QR-Code: mit der Kamera des Handys scannen, und
b2stacker öffnet sich im Browser des Handys (Tipp: „Zum Startbildschirm hinzufügen“). Fragt Windows beim ersten Mal
nach der Firewall, „Private Netzwerke“ erlauben. Der Computer muss laufen und b2stacker offen sein.

- Erreichbar nur im eigenen Netz (private Adressen) und nur für gekoppelte Geräte – wer den QR-Code nicht gescannt
  hat, sieht nichts. **Alle Handys abmelden** erzeugt einen neuen QR-Code.
- Am Handy geht: Projekte und Frames ansehen, wischen zum Aussortieren, Plan ändern, Stacken, Stacks vergleichen,
  Galerie, Verlauf. Frames zum Löschen vormerken geht, **gelöscht wird nur am Computer**. Einstellungen, Sicherung,
  Update und Beenden gibt es am Handy nicht.
- **Klappt es nicht?** Unter **Verbindung testen** steht eine Adresse (`http://<IP>:8875/test`). Am Handy öffnen:
  Kommt „Verbindung zu b2stacker klappt“, fehlt nur das Koppeln. Kommt „nicht erreichbar“, erreicht die Anfrage den
  Computer nicht – in den Einstellungen siehst du live, ob etwas angekommen ist. Ursachen sind dann die
  Windows-Firewall (**Freigeben** richtet sie ein), eine zusätzliche Firewall vom Virenschutz, ein Gäste-WLAN, das
  Geräte voneinander trennt, oder eine Adresse, die zu einem anderen Netzwerkadapter gehört. Über VPN (z. B.
  WireGuard) geht es genauso.
- **Android 17:** Chrome fragt beim ersten Aufruf „Mit Geräten in der Nähe verbinden?“. Erlauben und Chrome danach
  einmal ganz schließen (Einstellungen → Apps → Chrome → Beenden erzwingen) – sonst lädt die Seite trotz Erlaubnis
  nicht. Steht in Chrome unter Website-Einstellungen „Lokales Netzwerk: Blockiert“, auf „Zulassen“ stellen.

## 13. Was b2stacker mit deinen Daten macht – und was nicht

- Rohdaten werden nur **gelesen**. Einzige Ausnahme: das Löschen vorgemerkter Frames nach deiner Bestätigung
  (Abschnitt 5).
- Alles, was b2stacker erzeugt, liegt im Arbeitsverzeichnis: `projects/<Projekt>/` (ein Ordner je Stack,
  `masters/`), `temp/` (vor und nach jedem Stack geleert, darf jederzeit gelöscht werden) und `system/`
  (Datenbank, Sicherungen, Vorschauen, Protokolle).
- Fehlt eine Datei, heißt sie „Datei fehlt“ – Entscheidungen bleiben erhalten, falls sie wiederkommt.
- Eigene Dateien im Projektordner (z. B. `final_final.tif` in einem Stack-Ordner) bleiben immer unangetastet.

## 14. Wenn etwas schiefgeht

- Ein fehlgeschlagener Stack steht mit Grund in der Galerie und im Verlauf; die anderen Läufe laufen weiter.
  Das WBPP-Protokoll liegt im Stack-Ordner unter `protokoll/`.
- Der **Selbsttest** zeigt, ob PixInsight, WBPP und das NAS mitspielen.
- Protokolle: `<Arbeitsverzeichnis>/logs/` (`events-JJJJ-MM.jsonl`). Für Fehlermeldungen an Entwickler oder
  KI-Werkzeuge: `b2stacker.exe logs --kind error --trace`.
