# Agent Notes — Toolbox4Mixxx

## Projekt

- Lokale Web-App (Python-Standardbibliothek + HTML/CSS/JS) in `mixxx-studio/`.
- Datenbank wird grundsätzlich read-only gelesen. Schreibende Funktionen
  (Rekordbox-Rückimport, Genre-Crates, Bibliothekspflege, Sync-Restore) müssen
  Mixxx geschlossen voraussetzen, vorher ein Backup anlegen und eine Vorschau
  bieten.
- Tests: `python -m unittest discover -s tests -v` aus dem Projektordner.
- Windows-Paket: `python scripts/build_windows.py --python-runtime <CPython-Pfad>`.

## Zukünftiges Projekt: Danceability / Energy

Noch **nicht** umgesetzt. Bei Gelegenheit als eigenes Projekt aufnehmen:

- Ziel: Danceability-/Energy-Werte für Tracks ergänzen und eventuell für
  Ratings, Filter und die Live-Vorschläge nutzen.
- Voraussetzung: Ein **kostenloser API-Zugang** eines Dienstes, der diese
  Audio-Features bereitstellt. Vor der Umsetzung aktuelle Anbieter, Limits,
  Konditionen und Datenschutz prüfen. Keine kostenpflichtigen Abos und keine
  Secrets im Repository.
- Alte Standalone-Skripte (Spotify Audio Features, MusicBrainz/AcousticBrainz)
  sind nur eine historische Referenz und werden nicht integriert. Keine
  Zugangsdaten oder Secrets aus solchen Skripten übernehmen oder kopieren.
- Umsetzung später mit Vorschau, Backup, Mixxx-geschlossen-Prüfung und
  selektiver Übernahme; keine externen Abhängigkeiten ohne Rücksprache.

## Wichtige Verhaltensregeln

- Live-Seite darf die Datenbank nur abfragen, solange die Seite geöffnet ist,
  und höchstens alle 5 Sekunden.
- Live-Vorschläge bewerten die Tonart immer über das Camelot-Wheel
  (gleiche Tonart, ±1 gleicher Buchstabe, relative Dur-/Moll-Tonart). Keys in
  Camelot-, OpenKey- und traditioneller Schreibweise werden vorher normalisiert.
  Genre-, BPM- und Tonart-Tags zeigen die Passung farblich (Grün = volle
  Übereinstimmung); der BPM-Tag bekommt einen schrägen Pfeil nach oben oder
  unten, je nachdem ob das Kandidaten-Tempo höher oder niedriger ist. Bei
  gleicher Eignung werden neuere Songs bevorzugt (Erscheinungsjahr, danach
  Hinzufügedatum).
- Hauptgenres und ihre manuellen Untergenre-Zuordnungen leben in
  `settings.json` (`genreSettings`). Beim ersten Öffnen werden die zehn
  häufigsten Genres als Hauptgenres erkannt; danach bleibt die Auswahl fest, bis
  der Nutzer sie ändert oder über „Top 10 neu ermitteln“ neu berechnet.
  Jedes angehakte Genre ist ein Hauptgenre und bekommt immer einen eigenen Crate.
  Jedes Genre kann zusätzlich genau einem Hauptgenre untergeordnet werden; das
  gilt auch für Hauptgenres (z. B. Deephouse als Hauptgenre unter House). Der
  Crate des übergeordneten Hauptgenres enthält dann auch die Songs des
  untergeordneten Genres und von dessen untergeordneten Genres; der eigene Crate
  des untergeordneten Hauptgenres bleibt bestehen. Zyklen sind ungültig.
  `Genre Zuordnen` bleibt der Auffang-Crate für nicht zugeordnete Songs.
  Bestehende Mixxx-Crate-Beziehungen werden nicht als Zuordnung importiert.
  Manuell benannte Crates bleiben unangetastet.
  Vorher Vorschau, Backup und Mixxx-geschlossen-Prüfung. Ein Genre kann nur mit
  ausdrücklicher Warnung und Backup umbenannt werden.
- Rekordbox-Rückimport: Änderungen immer als Diff anzeigen. PlayCounts werden
  addiert (nur neue Rekordbox-Zählungen seit dem letzten Import), nie
  überschrieben oder verringert.
- Cover-Art wird ausschließlich lokal gelesen: eingebettete Bilder aus MP3-ID3,
  M4A/MP4-`covr` oder FLAC-PICTURE sowie die von Mixxx hinterlegte Cover-Datei.
  Fehlt ein Cover, wird ein farbiger Platzhalter mit Initialen erzeugt. Es gibt
  keine externen Cover-Dienste. Anzeige in Songlisten, Dashboard-Top-Tracks,
  Live, Insights und Rekordbox-Diff.
- Sync-Inhalte sind einzeln auswählbar: Datenbank, Waveform-Analyse (`analysis/`),
  `mixxx.cfg`, portable Toolbox4Mixxx-Einstellungen, `soundconfig.xml`, Sampler
  inklusive WAVs, Controller-Mappings und Effekt-Presets. Die Waveform-Analyse
  ist standardmäßig aktiv, kann sehr groß werden und ist an die Analyse-IDs der
  Datenbank gebunden; sie sollte zusammen mit der Datenbank übertragen werden.
  Das Sync-Paket wird außerhalb des Sync-Ordners aufgebaut und erst fertig in
  den Ordner übernommen, damit Cloud-Sync-Clients keine halbfertige Datei
  hochladen. Die Fortschrittsanzeige zeigt nur den aktuellen Schritt.
  Die portablen Toolbox-Einstellungen enthalten Sprache, Theme, Funktionen,
  Hauptgenres/Zuordnungen, Startup-Auswahl und Exportoptionen; gerätespezifische
  Pfade bleiben lokal.
- M3U-Sync ist strikt einseitig: M3U-Dateien aus einem Ordner werden in
  Mixxx-Playlists übernommen; Änderungen werden nie in die M3U-Dateien
  zurückgeschrieben. Nicht vorhandene Songs werden übersprungen. Studio merkt
  sich die Playlist-IDs dauerhaft in den eigenen Einstellungen und aktualisiert
  nur diese Playlists. Vorher Vorschau, Backup und Mixxx-geschlossen-Prüfung.
- Die Songlisten lassen sich pro Genre, für `Ohne Genre`, für `Genre Zuordnen`
  und über „Alle Songs“ öffnen und durchsuchen.
- Startup-Sync steht im Sync-Bereich: ausgewählte Schritte werden in einem
  gemeinsamen Vorschau-/Bestätigungsablauf ausgeführt. Die Reihenfolge ist
  Sync-Paket laden, M3U-Sync und – nur bei aktivierter Genre-Funktion –
  Genre-Crates synchronisieren. Der Sync-Paket-Schritt lädt nur; das Sichern
  bleibt am Ende einer Sitzung manuell beim Nutzer.
- Die beiden Spezialfunktionen **Bibliothekspflege** und **Genre-Crates** sind
  über die Einstellungen schaltbar. Genre-Crates sind standardmäßig aktiv,
  Bibliothekspflege standardmäßig aus (`features.library`/`features.genres`).
  Deaktivieren blendet Reiter und Startup-Schritt aus, ohne Daten in der
  Mixxx-Datenbank zu verändern.
- Die Startseite ist ein Launchpad mit live aktualisierten Kacheln für die
  aktivierten Funktionen. Details und Diagramme liegen auf den Zielseiten.
- Insights ist in **Library Insights** (Bestand, Genres, BPM, Künstler) und
  **Playcount Insights** (History-Timeline, Top-Listen, Wochentage, PlayCounts)
  geteilt. Beide Abschnitte sind im Hauptmenü erreichbar, einzeln aufklappbar und
  standardmäßig offen. Genres werden in Insights nur als Hauptgenres plus
  „Sonstige“ gezeigt. Die Next-Track-Übergangsanalyse bleibt ausschließlich für
  den Live-Modus erhalten und wird dort aus `[Setlist]`-Playlists gespeist.
- Die Oberfläche ist zweisprachig Deutsch/Englisch. Die Einstellung `language`
  (`auto`/`de`/`en`) steuert die Sprache; `auto` folgt der Browsersprache. Alle
  UI-Texte und serverseitigen Meldungen werden über
  `mixxx_studio/web/assets/i18n.en.js` übersetzt.
- Einstellungen haben eine Schema-Version (`SETTINGS_VERSION` in `settings.py`).
  Neue Einstellungen immer in `_defaults()` aufnehmen und die Version erhöhen;
  ältere Dateien werden beim Start migriert, fehlende Defaults ergänzt und zu
  neue Dateien gesichert statt überschrieben. `lastRoute` darf nicht auf eine
  standardmäßig ausgeblendete Seite zeigen.
- Gestaltung: Designsystem **Umzi & iKhowudi** mit Karoo Night (`#161514`,
  `#211F1D`, `#2C2926`) und Umkhanya Limewash (`#F4F0E8`, `#EAE3D5`),
  Pigmenten Ocker/Terrakotta/Indigo/Sage/Mustard, scharfen Kanten (0px),
  dunklen Konturen und harten Offset-Schatten. Keine Glas-Blur-, Neon- oder
  weichen Pill-Effekte; Muster nur als schmale Borte/Header-Streifen. Theme
  heißt `theme` (`dark`/`light`), nicht mehr `accent`. Schriften Space Grotesk,
  IBM Plex Sans und JetBrains Mono liegen lokal unter
  `mixxx_studio/web/assets/fonts/`; keine externen Font-Dienste. Icons sind ein
  geometrisches 64×64-System.
- Overengineering vermeiden: einfache, nachvollziehbare Bedienung.
