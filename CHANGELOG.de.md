# Änderungen

Neueste Version oben. Der Abschnitt der aktuellen Version erscheint auch im Update-Dialog von Astor. Vor Version 1.0
hieß Astor b2stacker; die Einträge darunter behalten den alten Namen. Die englische Fassung steht in `CHANGELOG.md`.

## 1.3.2 – 2026-12-10

- **Kein Absturz mehr, wenn ein älteres Astor auf neuere Daten trifft:** Wird eine ältere Kopie von Astor (z. B. ein
  alter Download) gestartet, nachdem ein neueres Astor die Daten schon aktualisiert hat, bricht sie nicht mehr mit einem
  Fehlerfenster ab. Gibt es das installierte Astor, wird stattdessen dieses gestartet; sonst bietet Astor an, die
  neueste Version gleich herunterzuladen und zu installieren. Die Daten bleiben in jedem Fall unverändert.
- **Claude startet das richtige Astor:** Zeigt der Eintrag in der Claude-App noch auf eine alte Astor-Kopie, öffnet die
  Claude-Verbindung jetzt das installierte Astor statt dieser Kopie im Hintergrund.
- Die Update-Prüfung nutzt den neuen Repository-Namen (`butu/astor`).

## 1.3.1 – 2026-12-07

- **Sicherere Veröffentlichung:** Eine neue Version kann eine bereits veröffentlichte nicht mehr versehentlich
  ersetzen. Am Programm selbst ändert sich nichts.

## 1.3.0 – 2026-12-05

- **Mehrere Monate gleichzeitig offen:** Auf der Startseite (nach Monat gruppiert) lassen sich beliebig viele Monate
  aufklappen. Die neue Einstellung **Solo-Modus für Listen** stellt das alte Verhalten überall wieder her: pro Gruppe
  ist immer nur ein Monat, Filter oder eine Nacht offen.
- **Die Box „Zu erledigen“ über den Kacheln ist weg** – jede Kachel zeigt ihren Zustand weiterhin auf dem Bild.
- **Eine Farbe pro Filter, überall:** Farbfelder, Karten, Nachtgrafik und der ausführliche Bericht verwenden dieselben,
  eindeutigen Farben (vorher sahen R und Hα gleich aus, und der Bericht färbte nach Reihenfolge). L hellgrau, R rot,
  G grün, B blau, Hα pink, OIII cyan, SII orange, Dual-Band lila, Farbkamera gelb.
- **Mond mit Phase:** Neben der Beleuchtung zeigt jede Nacht ein kleines Mondbild, zunehmend oder abnehmend; auch bei
  „Heute Nacht“.
- **Klarere Nachtgrafik:** Die Zeit außerhalb der astronomischen Nacht ist schattiert, Beginn und Ende sind mit Uhrzeit
  markiert. Der Aufnahmezeitraum erscheint in der Filterfarbe statt grün über den ganzen Chart; nicht verwendete Frames
  sind grau. „Heute Nacht“ markiert die astronomische Nacht genauso.
- **Referenzwerte in der Hilfe:** Die Info-Symbole bei FWHM, Objekthöhe, Sensortemperatur und Mond sagen, was als gut,
  mittel oder schlecht gilt (z. B. FWHM unter 2,5″ gut, über 4″ schlecht).
- **Aus „2 fehlen“ wird „2 Dateien fehlen“** – ein Klick listet die Dateien, die nicht mehr am ursprünglichen Ort
  liegen, mit einem Knopf zum erneuten Analysieren.
- **Galerie:** Ein geöffnetes Bild wird immer in voller Auflösung gezeigt (vorher zeigten Stacks nur ihre Vorschau).
  Zum Hinzufügen gibt es nur noch eine Option, **Ordner hinzufügen …**; Stacks aus anderen Programmen bleiben im
  Projektmenü → Stacks übernehmen.
- **Neuigkeiten schöner:** Der Update-Dialog zeigt die Änderungen formatiert und in deiner Sprache; das Changelog gibt
  es jetzt auch auf Deutsch (`CHANGELOG.de.md`).
- **Neue README** mit Screenshots; die Details bleiben in `docs/`.

## 1.2.0 – 2026-12-05

- **Startseite übersichtlicher:** Jede Kachel zeigt ihren Zustand direkt auf dem Bild („Gestackt vor 3 Tagen“, „2 Nächte
  noch nicht geprüft“), Name und Stunden in einer Zeile und unter dem weißen Belichtungsbalken die Filter mit ihren
  Stunden und der Zahl der Lights. Eine neue Liste **Zu erledigen** über den Kacheln nennt die Projekte, die
  Aufmerksamkeit brauchen, mit einem Knopf direkt dorthin.
- **Projektseite aufgeräumter:** kleinerer Titel, die Kopfzeile sagt „158 von 175 Lights verwendet“, der Reiter Frames
  zeigt die Zahl der Lights. Alle aufklappbaren Bereiche (Heute Nacht, Ausrüstung, Quellordner, Gruppen unter Frames)
  sehen gleich aus und verhalten sich gleich; die Nachtzeilen sind dichter. Alle Knöpfe haben dieselben abgerundeten
  Ecken.
- **Aufgeklappte Nacht neu gestaltet:** Die Bewertung steht als normaler Text da statt in einem Warnkasten; darunter die
  Eckdaten (Frames, Belichtung, Mond, FWHM, Höhe, Sensor) mit ihren Info-Symbolen und der Flats-Block. Das neue
  Höhendiagramm zeigt 0–90° mit dem 30°-Minimum, das Aufnahmefenster grün auf der Kurve des Objekts, einen Strich je
  Frame (rot = nicht verwendet), den Mond mit seiner Beleuchtung, die Dämmerung und den höchsten Punkt. Die Frames
  folgen unter einer Trennlinie.
- **Verlauf:** eine Karte je Tag mit der Zahl der Ereignisse.
- **Galerie:** Das Abzeichen „Projektbild“ ist weg; der Stern markiert das Projektbild.
- Englische Oberfläche: Der Knopf „Stack RGB“, „Effective“, Datumsangaben, Mondauf- und -untergang und die Herkunft des
  Standorts waren teils deutsch; jetzt übersetzt.

## 1.1.0 – 2026-12-05

- **Bildtyp je Quellordner:** Beim Hinzufügen eines Ordners (und im Dialog für ein neues Projekt) wählst du „Automatisch
  erkennen“ oder einen festen Typ wie „Nur Flats“. Praktisch für Aufnahmen, deren Header keinen Bildtyp hat. Unter
  Quellordner lässt sich das später je Ordner ändern; die Bilder werden dann neu eingelesen.
- **Fortschrittsfenster neu gestaltet, ruhig und einspaltig:** ein Fortschrittsring mit dem Titel des Laufs, eine Zeile
  mit Lights, Flats, Belichtung und Nächten (prüf sie und brich früh ab, wenn etwas nicht stimmt), Rest- und bisherige
  Zeit und die Phasen als Zeitleiste – erledigt, jetzt (mit dem, was gerade passiert), als Nächstes. WBPP-Schritte und
  das Live-Protokoll stehen unter „Einzelheiten“; „Stacken abbrechen“ sitzt ganz unten, weg vom Schließen-Knopf. Passt
  auch aufs Handy. Das Fenster öffnet sich über die Fortschrittszeile unter dem Projektnamen und über den laufenden
  Stack in der Aufgabenliste rechts oben.
- **Galerie:** Ein Klick auf einen Stack öffnet die Großansicht mit Qualität und Notiz; das Menü liegt auf der rechten
  Maustaste. Auch andere Bilder haben ein Rechtsklick-Menü.
- **Vergleich:** beide Bilder in voller Auflösung, und B wird anhand der Struktur des Nebels an die Helligkeit von A
  angeglichen statt anhand der hellsten Pixel – Ha gegen RGB wirkt nicht mehr wie schwach gegen stark.
- **Doppelklick auf eine Kopfzeile** (Filterkarte, Nacht, Gruppe unter Frames) klappt alle ihrer Art zu; noch einmal
  öffnet alle.
- Den Status ausgewählter Frames zu setzen, aktualisiert die Liste sofort (bisher erst nach Zu- und Aufklappen).
- Die Belichtungsbalken auf den Kacheln der Startseite sind weiß.
- Die Übersicht hat unter den Stacks keine Statuszeile und kein „Alle stacken“ mehr; jeder Filter wird mit seinem
  eigenen Knopf gestackt.
- Handy: Die Nachttabelle passt auf den Bildschirm, die Reiter sind kompakter, Ordner hinzufügen ist ausgeblendet (dafür
  braucht es den Computer).
- Auto-Crop zeigte in der englischen Oberfläche „an“; jetzt übersetzt.
- **Neues Logo:** der Schriftzug „ASTOR“ in der Kopfzeile, im README und als `docs/logo.svg`.

## 1.0.0 – 2026-12-04

**Aus b2stacker wird Astor – Astrophotography Organizer,** und ein Open-Source-Projekt.

- **Neuer Name, gleiches Programm:** Das Update ersetzt b2stacker.exe durch Astor. Die Startseite bietet danach an,
  Astor an seinen neuen Platz zu verschieben (`%LOCALAPPDATA%\Astor\Astor.exe`); die Startmenü-Verknüpfung und die
  Claude-Verbindung ziehen mit, die alte Datei wird entfernt. Projekte, Einstellungen und das Arbeitsverzeichnis
  bleiben, wie sie sind.
- In der Claude-Desktop-App heißen die Werkzeuge jetzt `astor` (bisher: `b2stacker`); der Eintrag wird automatisch
  umbenannt. Für andere KI-Werkzeuge kopierst du den neuen Eintrag aus Einstellungen → KI-Bedienung.

- **Englisch oder Deutsch:** Die ganze Oberfläche, der Bericht und alle Meldungen gibt es auf Englisch und Deutsch.
  Einstellungen → Sprache; „Automatisch“ folgt der Systemsprache.
- **Lizenz:** Astor ist freie Software unter der GNU General Public License v3 (oder später).
- Die alte Oberfläche aus 0.10 (`B2_OLD_UI=1`) und ihre Kommandozeilenbefehle (`scan`, `report`, `plan`, …) sind
  entfernt. Die Befehle der aktuellen App (`projects`, `project`, `refresh`, `frames`, `stack`, `stacks`, `history`)
  brauchen das Präfix `neu` nicht mehr.
- Die Protokolle eines fehlgeschlagenen Stacks liegen jetzt im Ordner `logs/` im Stack-Ordner (bisher: `protokoll/`).
- Code, Dokumentation und das Changelog sind jetzt auf Englisch.

## 0.16.0 – 2026-12-04

- **Ha- und OIII-Master bei Dualband:** Ein HaO3-Stack von der Farbkamera liefert jetzt direkt ein **Ha**- und ein
  **OIII**-Bild statt drei Farbkanälen – wie in Astro Pixel Processor. Ha kommt aus dem roten Kanal, OIII aus Grün und
  Blau zusammen, gewichtet nach Signal und Rauschen. Genauso bei SII/OIII-Filtern (SII + OIII) und bei Ha- oder
  SII-Einzelfiltern.
- Die Kanal-Master R/G/B bleiben erhalten, im Unterordner „Kanäle“ des Stacks. „In PixInsight öffnen“ öffnet nur Ha und
  OIII.
- Schon gestackte Dualband-Stacks werden beim nächsten Öffnen des Projekts automatisch nachträglich getrennt.

## 0.15.3 – 2026-12-04

- **Handy koppeln:** Nach dem Scannen des QR-Codes mit der Kamera- oder Lens-App zeigte das Handy „Dieses Gerät ist noch
  nicht gekoppelt“. Jetzt erscheint kurz „✓ Gekoppelt“ und b2stacker öffnet sich. Wer das schon einmal probiert hat:
  QR-Code einfach noch einmal scannen.
- Hinweis für Android 17: Fragt Chrome nach „Geräte in der Nähe“, die Erlaubnis geben und Chrome danach einmal ganz
  schließen (Einstellungen → Apps → Chrome → Beenden erzwingen).

## 0.15.2 – 2026-12-04

Feedback zu 0.15.1.

- **Startseite: geklärt auf einen Blick.** Jede Projektkachel zeigt neben dem Namen einen grünen Haken, wenn alle Nächte
  geklärt sind, sonst ein gelbes Warnzeichen (etwas prüfen) oder ein rotes Zeichen (Flats fehlen). Darüberfahren sagt,
  wie viele.
- **Belichtung statt effektiver Belichtung.** Stunden in der Stack-Karte, bei den Nächten und in den Tipps sind jetzt
  die echte Belichtungszeit der verwendeten Lights. Die effektive Belichtung steht nur noch beim Darüberfahren mit der
  Maus.
- **Akkordeons auf ganzer Breite klickbar** – wie die Stack-Karten: „Heute Nacht“, „Ausrüstung“, „Quellordner“, die
  Monate auf der Startseite und die Gruppen unter „Frames“ klappen mit einem Klick irgendwo auf der Kopfzeile auf und
  zu.

## 0.15.1 – 2026-12-02

Fehler aus dem Test von 0.15.0 mit echten Projekten.

- **Übersicht nach dem Einlesen:** War die Übersicht offen, während die Analyse fertig wurde, blieben effektive
  Belichtung und Qualität auf dem alten Stand (z. B. HaO3 ohne Werte, „0 min“). Jetzt wird nachgeladen.
- **Flats-Auswahl:** Flats eines anderen Filters stehen mit Filter da („20 Flats HaO3 vom 18.03.2025“), die automatische
  Wahl ist mit „(automatisch)“ markiert.
- **Optionen:** Eine gerade gewählte Einstellung (z. B. das Referenzbild) sprang manchmal kurz auf „Automatisch“ zurück.
- **Vergleichen:** Die beiden Auswahlfelder oben zeigten nicht, welche Bilder verglichen werden.
- Die Analyse heißt auch in der Statuszeile „… analysieren“.

## 0.15.0 – 2026-12-01

Die Projektansicht ist neu aufgebaut. Die Startseite bleibt, wie sie war.

**Übersicht**
- **Eine Stack-Karte je Filter** statt eigenem Plan: Belichtung, Nächte mit Qualität, Mond und Status, darunter der
  Knopf zum Stacken. Grün heißt geklärt, Gelb prüfen, Rot Flats fehlen.
- **Einzelne Filter stacken** oder „Alle stacken“. Nur „Alle stacken“ richtet die Filter aufeinander aus.
- **Fehlen Flats,** lässt sich der Filter erst stacken, wenn du Flats wählst oder „Ohne Flats“ bestätigst. Auffällige
  Flats bestätigst du mit **„Passt so“** – das gilt, bis die Nacht andere Flats bekommt.
- **Alle WBPP-Einstellungen in einem Fenster** je Filter (Optionen → Anpassen …).
- „Heute Nacht“, „Ausrüstung“ und „Quellordner“ stehen als aufklappbare Karten darunter. Die Glühbirne erklärt jeden
  Wert.

**Frames und Galerie**
- **Frames:** Filter nach Status, Filter und Nacht, eine Ansicht-Auswahl (sortieren, gruppieren, Größe) und eine Leiste
  unten für die Auswahl.
- **Galerie:** Stacks und Bilder an einem Ort; der Reiter Stacks entfällt. Ein Klick auf einen Stack öffnet sein Menü,
  ein laufender Stack zeigt den Fortschritt.

**Projekt**
- **Aus der Liste entfernen** blendet ein Projekt nur aus; in den Einstellungen holst du es zurück. Daten werden dabei
  nicht gelöscht.
- **Projektordner öffnen** im Menü ⋮; „Neu prüfen“ heißt jetzt „Neu analysieren“.

## 0.14.2 – 2026-11-28

- **Stacken ging nicht mehr, wenn b2stacker über Claude gestartet wurde.** PixInsight stürzte nach wenigen Sekunden ab
  („PixInsight hat das Startskript nicht ausgeführt“), weil es den Arbeitsordner `C:\Windows\System32` erbte – damit
  startet PixInsight 1.9.6 nicht. PixInsight startet jetzt immer in seinem eigenen Programmordner, egal wie b2stacker
  gestartet wurde. Betrifft Stacken, Selbsttest, eigene PixInsight-Skripte und „In PixInsight öffnen“.
- **Einstellungsdatei aus dem Editor:** Eine `settings.json`, die mit Windows-Editor oder PowerShell gespeichert wurde
  (UTF-8 mit BOM), galt als kaputt und wurde durch die Standardwerte ersetzt. Sie wird jetzt normal gelesen.
- **Claude findet b2stacker zuverlässiger,** auch wenn b2stacker unter einer festen Adresse läuft.

## 0.14.1 – 2026-11-07

- **Heute Nacht:** Beim Mond stehen nur noch Auf- und Untergang innerhalb der Nacht, in Klartext („geht um 05:03 auf“).
  Der Untergang am Nachmittag davor verwirrte.

## 0.14.0 – 2026-11-06

Feedback zu 0.13.1. Grundregel ab jetzt überall: **Ruhe, wenn alles passt** – Hinweise nur, wenn es etwas zu tun oder zu
wissen gibt.

**Flats und Kalibrierung**
- **Eine Stelle sagt, was verwendet wird.** Gibt es aus den Flats einer Nacht schon einen Master, steht bei der Nacht
  „Master Flat 14.04. (aus 68 Flats) · wird wiederverwendet“ – nicht mehr oben „68 Flats“ und unten „Master
  wiederverwendet“.
- **Master in der Auswahl:** je Nacht lassen sich auch Master-Flats aus der Kalibrier-Bibliothek wählen (auch aus
  anderen Projekten, wenn Filter und Kamera-Einstellungen passen).
- **Nichts mehr abhaken:** Der Abstand zwischen Nacht und Flats ist kein Befund mehr; „Passt, Setup unverändert“
  entfällt. Von Hand gewählte Nächte sind grün abgehakt, ihre Befunde nur noch Hinweise.
- **Kalibrierframes verlinkt:** Ein Klick auf Flats, Bias oder Darks im Plan zeigt genau diese Frames.

**Fehler**
- **Datum überall TT.MM.** (mit Jahr, wenn es nicht das laufende ist). Die Master im Plan hießen „Flats für 06.18“ statt
  „18.06.“.
- **Übernommene Stacks mit Gesamtbelichtung:** aus `NCOMBINE`, dem PixInsight-Verlauf in der Datei oder dem Dateinamen
  von 0.10 („…_4.7h“). Geht nichts davon, „Belichtung eintragen …“ am Stack. Bereits übernommene Stacks (NGC 1999)
  werden nachgetragen.
- **Frames:** Sind alle Gruppen zugeklappt, rutscht die Hilfezeile nicht mehr ins Akkordeon.

**Übersicht**
- **Sichtbarkeit heute Nacht:** Objekthöhe, Mond (Phase, Auf-/Untergang), Dämmerung und die beste Zeit über 30°.
- „Bereit zum Stacken … Zum Plan“ entfällt, „Was auffällt“ erscheint nur, wenn etwas auffällt.
- **Quellordner** eingeklappt; Ordner hinzufügen über das Ordner-Symbol neben „Neu prüfen“.
- **Nächte und Rig-Hinweise** sind einklappbar. Die Nachttabelle hat die Spalte **Kalibriert** – dieselbe Aussage wie im
  Plan; dort stehen bei jeder Nacht jetzt auch Stunden und Note.

**Bedienung**
- Reiter heißt **Stacks**, ohne „bereit“. In der Kopfzeile steht im Ruhezustand nur noch das Häkchen.
- **Ein Akkordeon für alles** (Startseite, Frames, Übersicht, Plan, Verlauf): immer eines offen, gleiches Aussehen.
- **Verlauf mit Details:** Klick klappt auf – Planänderungen mit alt → neu, neue Aufnahmen je Nacht, gestackte Läufe,
  das neue Projektbild. „Öffnen“ führt zum Inhalt.
- **Frames:** die Zahl steht im Filterknopf („Verwendet 158“); „x von y angezeigt“ entfällt.
- **Gleiche Symbole** für dieselben Begriffe (Nacht = Mond, Filter, Quellordner …). Hilfetexte in kurzen Absätzen und
  Listen.
- **Im Explorer zeigen** bei Frames, Bildern, Stacks und Mastern: Ordner öffnet sich, die Datei ist markiert.

**Quellordner hinzufügen**
- **Mehrere Ordner auf einmal** im Dialog (Strg-/Umschalt-Klick).
- **Häufig verwendet:** Ordner anderer Projekte (z. B. der gemeinsame Flat-/Bias-Ordner) als Ein-Klick-Vorschläge.
- **Hineinziehen:** Ordner aus dem Explorer ins Fenster ziehen.

**Unter der Haube**
- Beim Schließen des Fensters wartet b2stacker auf laufende Anfragen, bevor die Datenbank zugeht.

## 0.13.1 – 2026-11-05

- **„Was auffällt“ zeigt bei Flats den echten Grund.** Bisher stand dort je Nacht eine rote Zeile „Flats vom … (7 Tage
  entfernt)“. Rot war aber die Helligkeit der Flats („Flats zu hell“), nicht der Abstand. Jetzt gibt es eine Zeile je
  Flat-Satz mit dem Grund und den Nächten, für die er gilt. Mehr als 14 Tage Abstand erscheinen nur als Info und
  verschwinden mit „Passt, Setup unverändert“.
- Claude sieht im Projektüberblick ebenfalls den Grund (`findings`) statt nur den Abstand.
- **Rig-Hinweise laufen auf echten Daten.** 0.13.0 meldete „array type dtype('float16') not supported“: Die
  Vorschaubilder sind float16, damit rechnet die Dithering-Erkennung nicht. Sie werden jetzt vorher umgewandelt; ein
  Test rechnet mit echten Thumbnails statt einer Attrappe. Eine Fehlermeldung an dieser Stelle hat jetzt ein Warnsymbol
  statt eines grünen Hakens.
- **Keine leeren Ansichten mehr durch „NaN“.** Fehlt ein Messwert, schrieb der Server „NaN“ ins JSON, und der Browser
  verwarf die ganze Antwort. Der Server liefert jetzt überall „leer“ statt NaN.
- Beim Beenden wartet der Server, bis laufende Anfragen fertig sind, bevor die Datenbank geschlossen wird (sonst konnte
  Windows beim Schließen abstürzen).
- Einstellungen → KI-Bedienung: Die Claude-App aus dem Microsoft Store wird auch erkannt, wenn sie noch keine
  Konfigurationsdatei hat. Wird sie nicht gefunden, steht da, wo gesucht wurde.
- **Ältere Stacks heißen wie ihr Ordner** (z. B. „2026-11-05 RGB 8h30“ statt „RGB“). Selbst vergebene Namen bleiben.

## 0.13.0 – 2026-11-05

**Dein Feedback zu 0.12.2 – alles in einem Update.**

**Behoben**
- **Auswahlfelder** übernehmen wieder jede Auswahl (die Liste lag unter einer unsichtbaren Fläche). Ein Test klickt
  jetzt jedes Auswahlfeld einmal durch.
- **Frame- und Stack-Auswahl** sehen wieder richtig aus: dezenter Rahmen, Vorschaubild und Haken bleiben sichtbar; die
  Stack-Karte schrumpft nicht mehr.
- **Stacks groß ansehen und vergleichen:** Ein Klick aufs Vorschaubild öffnet den Stack groß; dort „Vergleichen …“ und
  ein zweites Bild wählen – Stacks, bearbeitete Bilder aus der Galerie oder beides gemischt.
- **„Neu prüfen“** holt fehlende Messwerte und Vorschaubilder wirklich nach und sagt danach, was es getan hat. Nach
  einem Update mit neuen Messwerten passiert das beim Start von selbst.
- **Vorschaubilder für Flats, Bias, Darks und Dark-Flats.**
- **Rig-Hinweise** sagen genau, was fehlt und was zu tun ist, statt „zu wenige Messwerte“.
- **Flat-Bewertung:** Abstand bis 14 Tage ist kein Thema; darüber nur ein Hinweis (egal ob davor oder danach), den du
  mit „Passt, Setup unverändert“ fürs Projekt bestätigen kannst. Rot sind Flats nur noch bei echten Problemen – und das
  Kästchen sagt, welches (bei vdB 131: „Flats zu hell“, 48k ADU).
- **Nach dem Update** laufen keine Prozesse der alten Version mehr weiter. Wer Claude verbunden hat: die Claude-App
  danach einmal neu starten.
- **Handy:** eingebauter Verbindungstest (Einstellungen → Handy → „Verbindung testen“): Adresse am Handy öffnen, und
  b2stacker zeigt live, ob die Anfrage ankommt. Statt des Netzwerknamens stehen Adapter und IP da; eine zusätzliche
  Firewall (z. B. vom Virenschutz) wird erkannt.

**Bedienung**
- **Neuer Reiter „Stacking“** statt „Plan“ und „Stacks“: alle Stacks als Kacheln (auch fehlgeschlagene), vorne „Neuer
  Stack“ – führt zum Plan und von dort zum Start.
- **Stack-Einstellungen:** je Zeile „Automatisch (an)“ oder ein fester Wert. Feste Werte sind markiert und bleiben, auch
  wenn sich die Automatik (z. B. durch „nur die besten Frames“) ändert.
- **Gruppieren nach** Nacht, Filter, Status, Aussortiergrund, Belichtungszeit oder Quellordner; Gruppen lassen sich auf-
  und zuklappen (auch die Monate auf der Startseite).
- **Stack-Namen** wie der Ergebnisordner, z. B. „2026-11-05 RGB 8h30 · beste 50 %“.
- **„Stacks übernehmen …“** ist ins Projekt-Menü (⋯) gewandert.
- **Nächte:** sortierbare Spalten (zweiter Klick dreht um), klare Beschriftung „verwendet / aufgenommen“ mit Erklärung,
  größere Punkte im Diagramm, Kamera und Bildmaßstab bei den Rig-Hinweisen.
- **Tipps** nur noch, wenn sie konkret sind (z. B. eine unscharfe Nacht aussortieren, wie viele Stunden ein Filter noch
  braucht).
- **Plan zeigt die Master-Wiederverwendung:** welcher Master-Bias/-Flat/-Dark wiederverwendet wird – oder warum nicht.
- Kurze Prüfungen blitzen nicht mehr auf; der Hinweis erscheint erst nach einer Sekunde.

**Neu**
- **Stacks in der Galerie** (als Stack gekennzeichnet) – zum direkten Vergleich mit dem fertigen Bild.
- **Verlauf verlinkt:** „Gestackt …“ öffnet die Stacks, „neue Lights“ die Frames, neue Bilder die Galerie.
- **„Flats anzeigen“** je Nacht in der Nachtübersicht – mit Vorschaubildern und Sprung zu genau diesen Flats.
- **Vorhandene Stacks erkennen:** Liegen masterLight-Dateien in deinen Ordnern, bietet „Stacking“ an, sie zu übernehmen.

## 0.12.3 – 2026-11-05

- **Rig-Hinweise** in der Übersicht erscheinen jetzt auch mit echten Daten (statt „konnten nicht berechnet werden“):
  Nachführung, Optik, Fokus, Taupunkt, Kühlung, Offset, Dithering.

## 0.12.2 – 2026-11-05

**Fehler wie beim RGB-Stack von vdB 131 an der Wurzel verhindert.** Damals ging eine Einstellung als Text statt als Zahl
an PixInsight – erst nach Minuten scheiterte das Ausrichten, und am Ende stand nur „kein Master“.

- **Jede Einstellung wird vor dem Start geprüft:** b2stacker kennt alle WBPP-Einstellungen, die es setzt, samt Art
  (Zahl, ja/nein, Text) und gültigem Bereich – abgeglichen mit dem echten WBPP 3.2.0. Was nicht passt, wird eindeutig
  umgewandelt oder stoppt den Lauf sofort mit Klartext, bevor PixInsight startet.
- **Startprüfung in PixInsight:** Bevor WBPP rechnet, vergleicht b2stacker jede Einstellung mit den Voreinstellungen der
  installierten WBPP-Version. Ein Fehler fällt nach Sekunden auf statt nach etlichen Minuten.
- **Werte im Plan:** Von Hand eingegebene Sternerkennungs-Werte werden beim Speichern geprüft (Komma oder Punkt egal)
  und als Zahlen gespeichert; Unsinn wird mit Hinweis abgelehnt.
- **Selbsttest** stackt jetzt auch mit von Hand gesetzter Sternerkennung und Rejection – genau dem Weg, an dem vdB 131
  gescheitert ist.

## 0.12.1 – 2026-11-05

- **Handy kam nicht durch:** b2stacker prüft jetzt die Windows-Firewall. Sperrt sie (z. B. weil der Hinweis beim ersten
  Start weggeklickt wurde) oder ist das WLAN als „Öffentlich“ eingestuft, steht das unter Einstellungen → Handy, und
  **„Freigeben“** richtet die Freigabe ein – nur für Geräte aus dem Heimnetz und aus dem VPN. Windows fragt dabei einmal
  nach Administratorrechten.
- Handy über VPN: Auch Adressen von Tailscale & Co. (100.64.x–100.127.x) werden angenommen; gekoppelt werden muss das
  Handy weiterhin. Abgewiesene Adressen stehen in den Einstellungen, statt dass die Verbindung still abbricht.

## 0.12.0 – 2026-11-05

**Was in 0.11 gefehlt hat, ist zurück – und mehr.**

**Behoben**
- **RGB-Stack schlug fehl („WBPP hat kein Master erzeugt“):** b2stacker hat die Werte der Sternerkennung als Text statt
  als Zahl an PixInsight übergeben, deshalb hat das Ausrichten jeden Frame abgelehnt. Jetzt gehen alle Einstellungen als
  Zahlen an WBPP, und bei so einem Fehler steht die richtige Ursache dabei.
- **Update blieb bei der alten Version:** Lief noch ein Prozess der vorletzten Version (z. B. die Claude-Verbindung),
  konnte die alte Datei nicht ersetzt werden. Das Update weicht jetzt aus, räumt Altversionen beim Start auf und sagt,
  falls doch etwas schiefgeht, warum.

**Übersicht**
- **Nachtübersicht:** je Nacht und Filter Frames, Belichtung, effektive Zeit, FWHM, Mond, Objekthöhe und eine Note mit
  Begründung und Empfehlung. Klick zeigt die Himmelsbahn (Objekt, Mond, Dämmerung, Aufnahmen), „Frames“ springt genau zu
  dieser Nacht.
- **Rig-Hinweise:** Schärfe, Nachführung, Fokus (auch Temperatur-Zusammenhang), Dithering, Kühlung, Taupunkt, Offset und
  Belichtung – jeweils was auffällt, warum und was zu tun ist.
- **Ausführlicher Bericht** wie in 0.10, auch als HTML-Datei speicherbar.

**Stacks**
- **Ablauf beim Stacken:** welche Phasen erledigt sind, was gerade läuft und was als Nächstes kommt, alle WBPP-Schritte
  mit Dauer, grobe Restzeit und das Live-Protokoll von PixInsight.
- **Spickzettel** je Ergebnis: Reihenfolge der Bearbeitung in PixInsight, passend zu RGB oder Ha/OIII.
- **Vorhandene Stacks übernehmen:** Projektordner aus 0.10, WBPP-Ausgabe oder einzelne Master – mit Vorschau, Qualität
  und Vergleich. Die Dateien bleiben, wo sie sind.
- Erklärungen zu den Qualitätswerten (mit Richtwerten) direkt an jedem Wert.

**Frames und Großansicht**
- Großansicht sofort in voller Größe (vorbereitet und vorausgeladen), Sterne ohne Wartezeit, Klick zoomt auf 100 %, viel
  mehr Infos (Temperatur, Koordinaten, Gain/Offset, Kamera, Teleskop, Höhe, Mond, HFR).
- Sortieren nach Aufnahmezeit, FWHM, Sternform, Sternen, Rauschen, Hintergrund, Belichtung; filtern nach Filter und
  Nacht; nach Nacht gruppieren; Größenregler für die Vorschaubilder (wird gemerkt).
- Hilfe: wie die Frames bewertet werden und was du tun kannst.

**Plan**
- Je Lauf aufklappbar: **Kalibrierung** (Flats je Nacht, Bias/Darks – auch von Hand) mit Erklärung, wie b2stacker wählt,
  und **Optionen**: beste X %, Referenzbild, Lauf umbenennen, jeder Wert der Sternerkennung einzeln.
- Alte Flats sind nur noch ein Hinweis mit Begründung, kein Ausschluss.
- Platzanzeige verständlich: „braucht etwa 42 GB · frei auf G: 54 GB von 1,8 TB“.

**Galerie und Kalibrierung**
- Galerie: alle Bild-Infos – Pixelmaße, Bittiefe, Bildmaßstab und -feld, Sterne, FWHM, Rundheit, Rauschen, Hintergrund
  und der komplette FITS-Header bzw. EXIF.
- Kalibrier-Bibliothek: neben den Mastern auch alle Rohframes (Flats, Bias, Darks) aus allen Projekten, gruppiert
  danach, wie sie zusammenpassen.

**Sonst**
- Auswahlboxen im Stil der App, Zoom der ganzen Oberfläche (Strg + Plus/Minus/0 oder Mausrad).
- Einstellungen: „Mit Claude verbinden“ ist zurück.
- Für Claude (MCP): neue Werkzeuge `insights` (Nächte, Rig-Hinweise) und `import_stacks`.

## 0.11.2 – 2026-11-05

- Schlägt ein Stack fehl, steht die Ursache in Klartext dabei (aus dem WBPP-Protokoll), und das Protokoll bleibt im
  Projektordner erhalten („Protokoll öffnen“ in der Stack-Liste).
- QR-Code fürs Handy wird nicht mehr abgeschnitten.
- Großansicht: Die Seitenleiste ragt nicht mehr über den Rand; die Wisch-Hinweise erscheinen nur noch am Handy.

## 0.11.1 – 2026-11-05

**b2stacker am Handy.** Einstellungen → Handy (Heimnetz) einschalten, den QR-Code mit dem Handy scannen – fertig. Dann
kannst du im ganzen Haus Frames sichten, wischend aussortieren, den Plan ändern, stacken und Stacks vergleichen.

- Nur im eigenen Netz und nur für gekoppelte Geräte; „Alle Handys abmelden“ macht einen neuen QR-Code.
- Rohdaten löschen, Einstellungen, Sicherung und Update gehen nur am Computer.
- Windows fragt beim ersten Einschalten nach der Firewall: „Private Netzwerke“ erlauben.

## 0.11.0 – 2026-11-05

**Die neue b2stacker-Oberfläche.** b2stacker ist von Grund auf neu gebaut: Alles außer dem Stacken passiert jetzt von
selbst im Hintergrund, und gestackt wird mit einem Klick. Deine bisherigen Projekte aus 0.10 werden nicht übernommen –
lege sie einfach neu an, das Einlesen geht schnell. Die alten Ordner bleiben unangetastet.

**Neu**
- **Installieren:** Läuft b2stacker aus dem Download-Ordner, bietet die Startseite an, es nach
  `%LOCALAPPDATA%\b2stacker` zu installieren – mit Startmenü-Verknüpfung. Updates zeigen den Austausch in einem kleinen
  Fenster; geht etwas schief, startet die bisherige Version.
- **Automatisch:** Neue Dateien finden, Header lesen, vermessen, bewerten, Flats/Bias/Darks zuordnen und den Plan
  rechnen – beim Start, beim Öffnen eines Projekts und sobald neue Nächte in deinen Ordnern landen (Watcher). Jede Datei
  wird nur einmal gelesen. Ein ausgeschaltetes NAS wird übersprungen.
- **Startseite** mit Kacheln (Stunden je Filter, letzter Stack, neue Nächte), Suche, Sortierung, Monatsgruppen.
- **Frames sichten** ohne Blättern, auch bei tausenden Frames. Großansicht mit Sternen (S), Zoom (Mausrad, Doppelklick
  1:1) und Tastatur (V/N/A). Am Handy: wischen.
- **Frames löschen:** vormerken, Liste prüfen, bestätigen – in den Papierkorb, auf dem NAS nur nach ausdrücklicher
  Bestätigung. Die KI kann nie löschen.
- **Plan:** jede WBPP-Einstellung mit Begründung; deine Änderungen bleiben, auch wenn neue Frames dazukommen.
- **Stacken** über die neue Übergabe an WBPP: ein Ordner je Stack im Projektordner, alle Filter pixelgenau übereinander,
  Master werden aufgehoben und wiederverwendet.
- **Stacks:** Liste mit Qualitätswerten, Notizen, Vorschau, „In PixInsight öffnen“; **Vergleich** zweier Stacks
  übereinander mit Schieber und Zoom – auch wenn die Kamera gedreht war.
- **Kalibrier-Bibliothek:** alle aufgehobenen Master-Bias, -Darks und -Flats über alle Projekte; braucht ein Stack
  dieselben Kalibrierframes, wird der fertige Master genommen.
- **Galerie** für bearbeitete Bilder, **Projektbild**, **Verlauf** in Klartext.
- **Sicherung** der Datenbank mit zusätzlichem Sicherungsort und Wiederherstellen ohne Neustart.
- **Selbsttest** mit PixInsight (auch für das NAS): stackt einen Testdatensatz zweimal, das zweite Mal mit den
  gespeicherten Mastern.
- **KI-Bedienung:** In den Einstellungen stehen MCP-Adresse und Schlüssel samt fertiger Einträge für OpenCode, Claude
  Code und andere Werkzeuge. Die Claude-Desktop-App bekommt ihre Werkzeuge von der laufenden App.

Die alte Oberfläche startet noch mit der Umgebungsvariable `B2_OLD_UI=1`.

## 0.10.2 – 2026-11-04

**Für die Weiterentwicklung:** Claude kann jetzt eigene PixInsight-Skripte aus dem Arbeitsverzeichnis ausführen
(MCP-Werkzeug `run_pixinsight_script`). Damit testet Claude die neue Übergabe an WBPP direkt auf deinem Rechner, ohne
dass du Dateien doppelklicken musst.

- Läuft als normaler Auftrag in der Warteschlange: sichtbar im Fenster, abbrechbar, nie gleichzeitig mit dem Stacken.
- Nur Skripte (`.js`, `.scp`) im Arbeitsverzeichnis; Rohdaten und die PixInsight-Installation bleiben unberührt.
- Die Ausgabe von PixInsight steht im Protokoll des Auftrags und vollständig unter `logs/pixinsight-scripts/`.

## 0.10.1 – 2026-11-04

**Mehr Bildqualität bei vielen Frames.** WBPP hat Gruppen ab 200 Lights (ältere Versionen ab 150) bisher still auf „Fast
Integration“ umgeschaltet – mit schwächerer Ausrichtung und Pixel-Rejection. b2stacker schaltet diese Automatik jetzt
ab, jeder Lauf wird in voller Qualität gestackt.

## 0.10.0 – 2026-11-04

**Claude kann b2stacker jetzt bedienen.** b2stacker hat einen MCP-Server: Du kannst Claude z. B. bitten, die neuen
Nächte anzusehen, unscharfe Frames auszusortieren und RGB zu stacken.

**Neu**
- **Mit Claude verbinden** (Einstellungen → KI-Bedienung): trägt b2stacker in der Claude-Desktop-App ein, mit Sicherung
  der Konfiguration; andere Einträge bleiben unverändert. Danach die Claude-App neu starten.
- Claude sieht dieselben Projekte, Frames, Messwerte, Aussortiergründe, Rig-Hinweise und Pläne wie du und kann Ordner
  durchsuchen, Projekte anlegen und analysieren, Frames verwenden/weglassen, den Plan ändern, Stacking einreihen, den
  Fortschritt verfolgen, Protokolle lesen und Ergebnisse in PixInsight öffnen.
- Alles läuft sichtbar im b2stacker-Fenster und in derselben Warteschlange; Aufträge von Claude tragen „· per Claude“
  und lassen sich wie gewohnt abbrechen. Läuft b2stacker nicht, startet Claude es.
- Bilddateien kann Claude nicht löschen, verschieben oder verändern; alle Änderungen sind umkehrbar. Jeder Aufruf steht
  im Protokoll.
- Kommandozeile: neue Befehle `frames`, `reanalyze` und `selftest`. `stack` reiht in die laufende App ein, statt ein
  zweites PixInsight zu starten.
- Stacken nur ausgewählter Läufe, ohne den gespeicherten Plan zu ändern; viele Frame-Entscheidungen auf einmal mit nur
  einer Neuberechnung des Plans.

**Behoben**
- Eine Datei mit mehreren Bildebenen (bereits debayert oder bearbeitet) galt als gutes Light und ließ dann das Stacken
  des ganzen Laufs scheitern. Sie wird jetzt bei der Analyse mit Hinweis aussortiert, auch wenn sie mit einer älteren
  Version bereits vermessen wurde.
- Startet b2stacker sich selbst neu (nach einem Update oder wenn Claude es öffnet), läuft die neue Instanz jetzt
  wirklich eigenständig. Bisher teilte sie sich den Temp-Ordner der alten Instanz.

## 0.9.3 – 2026-11-04

Härtung: b2stacker wurde mit absichtlich kaputten, ungewöhnlichen und großen Datensätzen, mit unsinnigen Eingaben über
Oberfläche und Kommandozeile sowie mit Mutationstests durchgeprüft. Ergebnis: weniger Abstürze, bessere Frame-Auswahl,
weniger unnötige Arbeit.

**Mehr Bildqualität**
- Satelliten- und Flugzeugspuren gelten nicht mehr als „unscharf“. Bisher wurde ein Frame mit Spur aussortiert, weil die
  Spur die Sternmessung verfälschte (z. B. FWHM 10 px statt 2,8 px). Jetzt wird die Spur aus der Messung
  herausgerechnet, der Frame bleibt im Stack und die Rejection entfernt die Spur. Nachführfehler werden weiterhin
  erkannt. Bereits analysierte Projekte: Nur Frames, die bisher als unscharf galten, werden einmalig nachgemessen.
- Doppelte Dateien (gleicher Inhalt in zwei Quellordnern, z. B. Original und Backup-Kopie) werden erkannt, nur einmal
  vermessen und nicht doppelt gestackt.
- Filter wie „Ha/OIII 7nm“, „OIII/Ha“ oder „SII 6nm + OIII 6nm“ werden als Dualband erkannt (bisher teils als reines
  OIII bzw. SII). Triband-Filter fragt b2stacker nach, statt zu raten.
- Gleicher Filter mit anderem Gain, Binning oder Bildformat ergibt eigene Läufe wie „RGB (Gain 0)“ statt zwei
  gleichnamiger Läufe, die sich die Frames teilten.

**Keine Abstürze mehr bei komischen Daten**
- Ein Frame mit unlesbarem oder fehlendem Aufnahmedatum ließ die ganze Analyse abstürzen. Die Nacht kommt jetzt aus dem
  Dateinamen (NINA, ASIAIR) oder dem Datumsordner.
- Winzige, leere (nur schwarz/weiß), NaN- oder abgeschnittene Dateien enden als klarer Hinweis am Frame statt mit
  Absturz oder unsinnigen Messwerten.
- Negative Belichtungszeit im Header wird ignoriert, statt den Frame als Bias einzusortieren.
- Eine beschädigte Einstellungsdatei verhindert den Start nicht mehr: Sie wird gesichert, es gelten Standardwerte, beim
  Start erscheint ein Hinweis.
- Projektnamen wie „CON“ oder sehr lange Namen funktionieren unter Windows.

**Verständlichere Meldungen**
- Lesefehler in Klartext („Datei unvollständig – Kopie abgebrochen?“ statt Fehlermeldungen von astropy).
- Läufe heißen wie der Filter („Ha/OIII 7nm“ statt „Ha_OIII 7nm“).
- Frames: Die Zählzeile nennt jede Zahl nur noch einmal.
- Leere Projekte zeigen „Noch keine Frames“ statt „Filter unbekannt“.
- Sind alle Läufe ausgeschaltet, sagt b2stacker genau das, statt „Keine gültige Analyse“.
- Läufe mit weniger als 3 Lights bekommen im Plan einen Hinweis (keine Rejection möglich).

**Schneller, weniger unnötige Arbeit**
- Unveränderte defekte Dateien werden nicht bei jeder Analyse erneut gelesen.
- Projektkacheln fragen nur noch nach einem Bild, wenn es eines gibt (keine Fehlabrufe); Projektbilder werden
  zwischengespeichert.
- Die Restzeit erscheint früher, sobald genug Frames vermessen sind.

**Eingaben werden geprüft (Oberfläche, Kommandozeile, KI-Bedienung)**
- Einstellungen: ungültige Werte (z. B. 0 gleichzeitige Vermessungen, Text statt Zahl, „false“ als Text) werden mit
  Hinweis abgelehnt statt gespeichert und erst bei der nächsten Analyse bemerkt.
- Plan-Änderungen: unbekannte Läufe und Optionen, ungültige Werte und Experten-Parameter mit Komma oder „=“ (die den
  PixInsight-Aufruf zerlegen würden) werden abgelehnt. Bisher blieb z. B. eine als Text „false“ gesendete Option
  eingeschaltet.
- Manuelle Frame-Entscheidungen nur noch für Bilddateien; Quellordner als einzelner Text werden nicht mehr in einzelne
  Buchstaben zerlegt.
- Kommandozeile: `astrostack plan <Projekt>` stürzte in der Textausgabe immer ab – behoben. Fehlende „=“, unbekannte
  Läufe (`--only`, `--disable`) und falsche Einstellungswerte ergeben eine klare Meldung statt eines Tracebacks;
  `settings --set site_lat=48,5` speichert eine Zahl.

**Für Entwickler**
- Rund 120 neue Regressionstests (`tests/test_hardening.py`), abgesichert mit Mutationstests: Die Tests erkennen
  absichtlich eingebaute Fehler in den gehärteten Funktionen zu 90–96 %.
- Release-Text auf GitHub und im Update-Dialog kommt aus diesem Changelog.
