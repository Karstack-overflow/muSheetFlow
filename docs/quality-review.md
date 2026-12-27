# muSheetFlow im Einsatz als Notenwart

Prüfbasis ist `Karstack-overflow/muSheetFlow`, `master` bei `eef1489` nach PR 46.
Der gemeinsam getestete Code steht bei `707ddd0`.
Die lokale Zusammenstellung `qa/production-review` enthält die einzeln prüfbaren
Änderungen. Die [englischen PR-Entwürfe](review-pull-requests.md) nennen die
Abhängigkeiten. Es wurde nichts an GitHub oder GHCR geschrieben.

**Empfehlung für die erste Übernahme.** Zuerst die sicheren Druckvergleiche und
die ausdrückliche Bestätigung offener Stimmen prüfen. Danach die Zuordnung der
Auftragsdateien, den Schutz vor veralteten ZIPs und die Trennung gleichnamiger
Projekte übernehmen. Erst dann Erkennung, Bildqualität und Betrieb getrennt
bewerten. Die vorsichtigere Dublettenprüfung erzeugt bei Mehrfachscans mehr
Prüfarbeit. Dafür bleibt jede abweichende Fassung zunächst ausgewählt.

## Bestandsaufnahme

| Bereich | Bereits in der Prüfbasis | Geprüfte Grenze oder Änderung |
| --- | --- | --- |
| Anwendung | React, TypeScript, TanStack Query und Router. FastAPI liefert die gebaute Oberfläche und die API unter `/api`. Ein Produktionscontainer. | Keine neue Laufzeitabhängigkeit, Datenbank oder externe KI. Der Entwicklungsaufbau bleibt getrennt. |
| Daten | `DATA_DIR/uploads` mit einem Verzeichnis pro Projekt. JSON für Einstellungen, Herkunft, Zuordnungen, Vorbereitung und Entwürfe. `exports` enthält Aufträge, PDFs, Ergebnisse und ZIPs. | Projektname und Auftrags-ID unterscheiden. Prüfsummen schützen Zuordnungen bei geänderten Dateien. Ehemalige Aufträge werden beim Wiederverwenden eines Namens getrennt. |
| Ein Stück, viele Stimmen | PDF, Ordner oder ZIP importieren. Vorbereiten mit Drehung, verschiebbarer Teilung, Rändern und Ausnahmen. Titel und Werkangaben pro Projekt. | Hoch- und Querformat, zwei Notenseiten auf einem Blatt und einseitiger Rest sind abgedeckt. Bei mehreren Werken pro Datei ist die Trennung in Werke weiterhin Handarbeit. |
| Erkennung | Textschicht je Seite, lokale Tesseract-Rückfallebene für Scans und unlesbare Schriftkodierung, Kopf- und Fusszeilen, Seitenzahlen, Layout, wiederkehrende Titel und Schlüssel. | Mehrsprachige Namen, römische Ziffern, zusammengeklebte Texte und unsichere Lesarten geprüft. DE und EN sind Ausgabesprachen, DE, EN, IT und FR die Sprachen der Stimmerkennung. Der separate durchsuchbare PDF-Kopf verwendet weiterhin EN, DE und IT. |
| Seitenarten | Partitur, Deckblatt, Verzeichnis, Werbung, leere und unbekannte Seiten werden unterschieden. | Die Auswahl für Begleitmaterial bleibt separat. Keine Garantie für beliebige Verlagslayouts. Unlesbare Instrumente bleiben offen. |
| Überprüfung | Vergrösserte Seiten, Dropdowns mit Freitext, Begründungen, nächste offene Stimme, Entwürfe je Vorlage, erneutes Aufteilen mit vorigen Fassungen. | Reihenfolge beim Verschieben bleibt die des Satzes. Vor dem Aufteilen genügt eine gemeinsame Entscheidung über verbleibende Vorschläge. Kein Zusatzdialog bei abgeschlossener Prüfung. |
| Export | Projektangaben und eingebettete PDF-Daten, Vorschau, Konfliktprüfung, optionale Originalkopie, Manifest, CSV und ZIP. Ein Registerordner, keine Werkunterordner. | Standard bleibt `{title} - {instrument} {voice}.pdf`. Stimmung und Schlüssel unterscheiden Konflikte, weitere Kollisionen erhalten eindeutige Namen. Änderung einer gespeicherten Stimmenauswahl oder Zuordnung macht den bisherigen ZIP-Download kenntlich. |
| Eine Stimme, viele Stücke | Lokale Vorschläge für Titel, Komponist und Arrangeur, manuelle Bestätigung, bekannte Namen, eigener flacher ZIP-Export. | Bestätigungen, Titelkorrektur per Tastatur, PDF-Text und Vektoren im Browserablauf geprüft. Für die Werkdaten liegt keine repräsentative Genauigkeitsmessung vor. |
| Betrieb | Docker Compose, lokale Persistenz, Statusdateien für Jobs, GitHub Actions mit AMD64 und nativem ARM64, GHCR. | Sicherer Standard für den Port, konfigurierbare UID/GID, Startprüfung, Stop-Frist und Sicherungsprobe. Kein eingebauter Anmeldeschutz. |

Die App endet beim Download. Die Verteilung erfolgt manuell ausserhalb der App.
Weder Musiker- und Archivverwaltung noch WebDAV, ein nativer Installer oder weitere
Container gehören zum Änderungssatz.

## Prioritäten und Aufwand

Die Schätzungen umfassen Umsetzung und fokussierte Regressionstests in Personentagen.
Die Nummer verweist auf den zugehörigen PR-Entwurf.

| Priorität | Befund und betroffene Stelle | Lösung und praktischer Nutzen | Aufwand | Stand |
| --- | --- | --- | --- | --- |
| P0 | Der Tintenvergleich in `voice_split._copies` konnte einen abweichenden Druck trotz geänderter Note oder farbiger Anmerkung ausblenden. | Alle Seiten mit 300 dpi in Farbe samt sichtbaren Anmerkungen und Schlüssel vergleichen. Ähnliche Scans bleiben wählbar. | 1 | PR 1 |
| P0 | `VoiceReview` speicherte beim Aufteilen auch ungeprüfte Vorschläge als bestätigt. | Offene Gruppen mit Seiten vorlegen, bewusste Sammelbestätigung, unbesetzte Instrumente unbestätigt lassen. | 0,5–1 | PR 2 |
| P0 | `api_jobs` übernahm unvollständige oder vertauschte Verknüpfungen aus einer gespeicherten Prüfung. | Server prüft jede Quelldatei und verarbeitete PDF genau einmal. Herkunft und Reihenfolge bleiben erhalten. | 1 | PR 3 |
| P0 | Korrigierte Aufträge boten weiter das alte ZIP an. Eine ältere Prüfung konnte neuere Projektangaben überschreiben. | Alte Fassung kennzeichnen, normalen Abruf mit 409 ablehnen, erst nach Erfolg ersetzen. Neuere Änderungen behalten. | 1 | PR 4 |
| P0 | Löschen oder automatische Bereinigung konnten eine laufende ZIP-Erstellung treffen. | Exklusive Auftragssperre vor dem ersten Löschvorgang. Bei Konkurrenz 409 oder spätere Bereinigung. | 0,5 | PR 4 |
| P0 | Bei erneuter Benutzung eines Projektnamens konnten frühere Aufträge auf neue Originale zugreifen. | Historie von neuen Daten trennen, aktuelle Aufträge konsistent wählen. | 1 | PR 5 |
| P0 | Einzelne PDFs umgingen das Budget der ZIP-Extraktion in `score_import`. | Tatsächliche Bytes pro Auftrag beim Einlesen zählen. Fehlerhafte Mischung vollständig verwerfen. | 0,5 | PR 10 |
| P0 | Der Produktionsport war ohne Anmeldung auf allen Netzwerkschnittstellen erreichbar. | Standard auf Loopback beschränken, bewusste LAN-Freigabe dokumentieren. | 0,5 | PR 14 |
| P1 | Trotz verschiedener Seitenzahlen oder Formate konnte die Gruppierung Blätter verbinden. Abweichende Nummern konnten unauffällig bleiben. | Widersprüche trennen und unsichere Folgeseiten kennzeichnen. | 0,5–1 | PR 6 |
| P1 | Mehrere Instrumente, Doppelbezeichnungen und fremdsprachige Begriffe blieben unbekannt. | Wörterbuch, zwei eindeutige Kombinationsmuster und Registervorschläge ergänzen. Unklare Stimmungen sichtbar lassen. | 1 | PR 7 |
| P1 | Auto-Kontrast entfernte Farbe. Unbearbeitete digitale PDFs wurden als JPEG gespeichert. | Gemeinsame Farbkurve und unveränderte Seiteninhalte im passenden Ausgabemodus. | 1 | PR 9 |
| P1 | Ein manueller ARM64-Testlauf konnte den allgemeinen Tag aktualisieren. | Beim manuellen Feature-Build nur den Commit-Tag freigeben. | 0,5 | PR 13 |
| P1 | Der produktive Dienst hatte keine Prüfung der Erreichbarkeit von API und Oberfläche. | Healthcheck, Wiederherstellungsprobe, dokumentierter Betrieb ohne Root im Container. | 0,5–1 | PR 14 |
| P2 | Wartende Scans hielten grosse Bilder. Gleiche Ränder wurden mehrfach gelesen. | Warteschlange begrenzen, identische Eingaben nur im aktuellen Lauf teilen, OCR-Aufrufe pro Prozess begrenzen. | 1–2 | PR 8 |
| P2 | Die Benchmark-Zählung wich von der Startauswahl im Dialog ab. Durchgehende Browserabnahme fehlte. | Offene Gruppen und Referenzabweichungen trennen. Beide Arbeitsabläufe und vier Lastgrössen wiederholbar prüfen. | 1–2 | PR 11–12 |
| P2 | Ungebundene Backend-Pakete und bewegliche Basisimages ändern das Ergebnis eines Neubaus. | Abhängigkeiten für beide Architekturen mit überprüften Versionen und Hashes festhalten, Updates regelmässig testen. | 1–2 | offen |
| P2 | Unbegrenzte Seitengrösse und das vorgelagerte Multipart-Spooling können trotz Importbudget Ressourcen erschöpfen. | HTTP- und Speichergrenzen setzen. Zulässige Pixelzahl mit echten grossen Formaten abstimmen und vor dem Rendern prüfen. | 1 | offen |
| P3 | Vite meldet einen grossen Hauptblock. | Vor einem Aufteilen die Ladezeit auf den tatsächlichen Vereinsgeräten messen. | 0,5 | optional |

## Erkennung und Prüfarbeit

**Synthetische Referenz mit elf Seiten.** Beide Stände haben neun Gruppen,
eine mögliche Kopie und null abweichende Seiten für Instrument, Stimme, Stimmung
und geordnete Gruppierung. Der neue Bericht zählt zwei offene Gruppen mit drei
Seiten. Ein Prüfhinweis ist keine festgestellte Falschzuordnung. Die kleine
Referenz enthält keine verlässlichen Schlüssel für eine Schlüsselquote.

**Lokal bereitgestelltes Beispiel.** Für 33 Blätter wurde die bereits getrennte
Arbeitskopie mit 65 Seiten verwendet, beim letzten Blatt nur die obere Hälfte.
Der Vergleich nutzt dieselbe Zählweise der offenen Gruppen auf beiden Ständen.
Es wurden nur Kennzahlen übernommen.

| Merkmal | master | Lokaler Stand |
| --- | ---: | ---: |
| Gefundene der 51 eindeutig notwendigen Wechsel | 51 | 51 |
| Weitere Gruppengrenzen ausser dem ersten Blatt | 10 | 10 |
| Gruppen insgesamt | 62 | 62 |
| Unterschiedliche Instrument-, Nummer- und Stimmungskombinationen | 46 | 50 |
| Unbekannte Seiten | 6 | 1 |
| Als ähnlich gemeldete Paare | 8 | 5 |
| Offene Gruppen bei der ersten Prüfung | 17 | 28 |

Die fünf neuen Vorschläge betreffen zwei Flöte/Piccolo-Seiten, Bassflügelhorn,
Althorn und Basstrompete. Zwei unlesbare Stimmungen bleiben leer und erhalten
einen Hinweis. Seite 65 bleibt unbekannt. Ein unplausibler Nummernvorschlag
auf Seite 34 erfordert weiterhin eine Prüfung. Die fünf ähnlichen Paare
bleiben separat. Eine optische Übereinstimmung bei 300 dpi ist kein Beweis
identischer Quelldaten. Bei veränderten Schlüsseln bleiben Versionen getrennt.

Die markierten Wechsel sind eine Teilreferenz. Die zehn weiteren Grenzen
können Wiederholungen sein. Für den realen Satz fehlt eine vollständige,
bestätigte Referenz für alle Felder und alle Kopien. Deshalb sind keine
Trefferquote und keine tatsächliche Korrekturzahl angegeben. Zwei früher
genannte grosse ZIP-Sätze standen wegen des Übertragungslimits lokal nicht zur
Verfügung. Reale Notensätze und Zugangsdaten wurden dem Repository nicht hinzugefügt.

## Lastmessung unter Linux

Vier CPU-Kerne als cgroup-Limit, 16 GiB verfügbare RAM-Grenze, keine GPU.
Python 3.12.14, PyMuPDF 2.2, Tesseract 5.5.0 mit vier Sprachen und
`OMP_THREAD_LIMIT=1`. Für jede Zeile ein eigener Python-Prozess. Die Messung
vergleicht `eef1489` mit dem kombinierten Erkennungsstand `e01c3ae`.
Die spätere Markierung fehlender Stimmungen betrifft keines der fünf
Instrumente dieser Serie. Ablauf und Aufruf stehen im [technischen Leitfaden](technical.md#local-voice-analysis-benchmark).

Je 25 zweiseitige Stimmen mit gescannter Titelseite und digitaler Folgeseite.
Ab 100 Seiten wiederholt der Test genau diese 50 Seiten. Die Tabelle zeigt
jeweils den Wert vorher und nachher. Die Analysezeit umfasst Vorschauen,
OCR, Gruppierung, Schlüssel und Kopien. Die CPU-Zeit enthält Kindprozesse.
Der maximale residente Speicher bezieht sich auf den Python-Prozess.
Die ZIP-Zeit umfasst Planung und Schreiben aller Referenzstimmen ohne erneute
Bildaufbereitung. Einträge, Namen und CRC wurden kontrolliert.

| Seiten | Analyse in s | CPU in s | RAM in MiB | ZIP in s | Gruppen | Kopierkandidaten | Abweichende Seiten |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 23,10 → 26,10 | 76,65 → 87,16 | 453 → 282 | 0,309 → 0,420 | 25 | 0 | 0 → 0 |
| 100 | 63,22 → 50,65 | 176,87 → 113,44 | 723 → 327 | 0,625 → 0,437 | 50 | 25 | 0 → 0 |
| 200 | 111,33 → 86,21 | 352,88 → 160,81 | 1.262 → 446 | 1,759 → 2,224 | 100 | 75 | 0 → 0 |
| 300 | 166,85 → 160,62 | 521,99 → 255,02 | 1.790 → 555 | 1,055 → 1,609 | 150 | 125 | 0 → 0 |

**Einordnung.** Bei 300 Seiten sank der maximale Python-Speicher um rund
69 Prozent. Die CPU-Arbeit halbierte sich etwa. Die verstrichene Zeit sank
nur leicht. Der kleine Durchlauf ohne Wiederholung war langsamer. Auf einem
geteilten Rechner mit zeitweise parallelen Tests sind Einzelmessungen kein
Geschwindigkeitsversprechen. Der strengere Farbvergleich kostet zusätzliche
Rechenzeit. Bei 50, 100, 200 und 300 Seiten hatten jeweils 5, 10, 20 und 30
Gruppen mindestens einen Hinweis, einschliesslich ungewählter Kopien. Die
Zuordnungen blieben auf der Referenz gleich. Der eingecheckte Testtreiber
lief zusätzlich unter Python 3.15.2 mit 50 Seiten in 23,21 Sekunden bei 300 MiB
Spitzenverbrauch, 25 Gruppen und null abweichenden Seiten.

Eine Stichprobe alle 100 ms erfasste bei 300 Seiten vorher 151 und nachher 26
Tesseract-Prozesse einschliesslich möglicher Versionsabfragen. Sie kann kurze
Prozesse übersehen. Temporäre Tesseract-Dateien belegten in der Stichprobe
zuvor höchstens 6,22 MiB, nachher 4,98 MiB. Bis zu vier gleichzeitige Aufrufe
pro App-Prozess, je 60 Sekunden Zeitlimit. Mehrere gleichzeitig laufende
Anwendungen haben getrennte Grenzen. Ein Proxmox-System mit 4–8 GiB wurde
nicht als solcher Host nachgestellt.

Während einer echten lokalen HTTP-Analyse mit 50 Seiten wurden 52 Antworten
des Fortschrittsendpunkts gemessen. Median 141 ms, 95. Perzentil 706 ms,
Maximum 719 ms, bei konkurrierender Testlast. Beobachtet wurden Rendering,
Kopfzeilen, Gruppierung und Schlüssel. Die Messung betrifft die API. Eine Messung der Bildrate im Browser steht aus.

## Technische Abnahme

| Prüfung | Ergebnis |
| --- | --- |
| Unveränderte Basis | 168 Backend-Tests mit 248 Untertests, 41 Frontend-Tests. ESLint, TypeScript, Build und Compose-Konfigurationen bestanden. |
| Kombinierter Stand | 191 Backend-Tests mit 272 Untertests unter Python 3.15.2. Hinweise zu PyMuPDF und zum veralteten TestClient-Transport. Ein früherer Lauf unter Python 3.12 wurde durch Speichermangel auf der Cloud-Platte ungültig. Der vollständige 3.15-Lauf verwendete ein separates temporäres Verzeichnis. |
| Oberfläche | 47 Frontend-Tests, ESLint, TypeScript und Vite-Produktionsbuild mit Node 24.22.3 bestanden. Die CI verwendet Node 22. DE und EN enthalten jeweils dieselben 501 Schlüssel. Ein Vite-Hinweis zum Hauptblock mit 638 kB bleibt. |
| Chromium und FastAPI | Beide Abläufe von Upload bis Download bestanden. Horn 1 zu Horn 2 korrigiert, Entwurf wieder geöffnet, Bestätigung abgebrochen, bestätigt und ZIP kontrolliert. Beim zweiten Modus zwei Titel per Tastatur korrigiert und den flachen ZIP-Inhalt samt Vektoren geprüft. |
| PDFs | Synthetische Tests prüfen unter anderem Farbmarkierung, dünne Vektorlinie, Ink-Anmerkungen, Text, Reihenfolge, leere Werte, Metadaten, Originalbytes, Drehung und Zuschnitt. Beschädigte und passwortgeschützte Dateien werden abgewiesen. |
| Docker Compose | Entwicklungs- und Produktionskonfiguration gültig. Neutrales Testverzeichnis, lokaler Zufallsport, UID 10001, alle vier Sprachdaten, API und Weboberfläche gesund. Geordneter Stopp mit Exit 0, gesichertes Testverzeichnis wiederhergestellt, PDF bytegleich und Einstellung per API lesbar. |
| CI und Images der Basis | [Actions-Lauf 51999606170](https://github.com/Karstack-overflow/muSheetFlow/actions/runs/51999606170) mit Backend, Frontend, Image und nativem ARM64-Job erfolgreich. GHCR-Tags `sha-eef1489` für AMD64 und `arm64-eef1489` für ARM64 getrennt geprüft. Lokale Workflowänderung per YAML, Shell-Syntax und simulierten Tag-Listen geprüft. Keine Action für die lokalen Änderungen ausgelöst. |

**Grenzen der Docker-Probe.** Der Speicher für einen vollständigen Neubau
mit dem VFS-Treiber reichte nicht. Der Test verwendete einen lokalen, nur für
diese Prüfung erzeugten Container mit dem aktuellen Code und Produktionsbuild.
Das Verzeichnis `/usr` aus den per Digest geprüften AMD64-Laufzeitschichten
des veröffentlichten Basisstands wurde schreibgeschützt eingehängt. Das prüft
die Anwendung mit diesen Bibliotheken und die Compose-Einstellungen. Der
vollständige Dockerfile-Build, die lokale ARM64-Ausführung und ein Test auf
dem tatsächlichen Proxmox-Host stehen aus. Die Probe betraf lokale synthetische
Daten. Ein echtes Vereinsbackup wurde weder verwendet noch verändert.

**Abhängigkeiten.** `npm audit --omit=dev` fand im Lockfile keine bekannte
Produktionslücke. Im gesamten Baum blieb der niedrig bewertete Hinweis
[GHSA-g7r4-m6w7-qqqr](https://github.com/advisories/GHSA-g7r4-m6w7-qqqr)
zum Windows-Entwicklungsserver von esbuild. `pip-audit` meldete bei den
28 Python-Paketen des AMD64-Images und bei der Neuauflösung für Python 3.15
Pillow 13.0.0 mit [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
Die betroffene ImageMath-Operation wird im Anwendungscode nicht aufgerufen.
Zum Prüfzeitpunkt war im Bericht keine korrigierte Version genannt. Hinweise
weiter beobachten und Updates nachtesten. Systembibliotheken und die
ARM64-Pakete wurden nicht separat auf Sicherheitsmeldungen untersucht.

## Betrieb und Restabnahme

1. Vor dem Wechsel alle laufenden Aufträge beenden. Das gesamte Datenverzeichnis
   einschliesslich versteckter Ordner und die Konfiguration sichern. Bei einem
   bestehenden benannten Volume dessen tatsächliche Einbindung prüfen. Die
   [deutsche Anleitung](notenwart.md#sicherung-und-wiederherstellung-mit-docker-compose)
   beschreibt den Ablauf für den Bind-Mount.
2. Für den Test eine Kopie verwenden. Den Dienstbenutzer mit
   `MUSHEETFLOW_USER` passend zu allen Schreibrechten setzen. Ohne Angabe bleibt
   der Image-Benutzer der Basis erhalten, derzeit Root. Auch nach dem Restore
   Besitz und Rechte testen. Eine gesunde API allein garantiert keinen
   Lesezugriff auf jedes Projekt. Bei der Probe verhinderte eine zu restriktive
   Berechtigung am wiederhergestellten Testordner zunächst den Zugriff. Nach
   Freigabe der Leserechte für den Dienst war die Wiederholung erfolgreich. Auf dem Host ist der Port standardmässig an
   Loopback gebunden. Externen Zugriff durch TLS, Anmeldung am Proxy für alle
   Pfade und Netzregeln schützen.
3. Alte Entwürfe behalten ihre Auswahl einschliesslich früher ausgeblendeter
   Kopien. Vor der ersten Verteilung diese einzeln ansehen oder neu analysieren.
   Bereits vor dem Update unter demselben Namen neu erstellte Projekte sind
   rückwirkend nicht immer erkennbar. Aufträge bei Zweifel neu erstellen.
4. Eine digitale Stimme mit **Genau wie zugeschnitten** und ohne Bildkorrekturen
   prüfen. Unbearbeitete Seiten behalten ihre Vektoren, bestehende Textebene
   und sichtbaren Anmerkungen. Zuschnitt kann Daten ausserhalb des sichtbaren
   Bereichs erhalten. Nur vertrauenswürdige Dokumente weitergeben. Bei Scans
   kann die Rasterverarbeitung weiterhin sinnvoll sein.
5. ZIP-Vorschau, Auswahl, Register, Reihenfolge, Dateinamen und Metadaten mit
   einer bestätigten Referenz vergleichen. Ein Druck- und Gerätetest in
   MobileSheets und forScore bleibt erforderlich. Beide Apps wurden hier
   nicht gestartet. Erst nach fachlicher Freigabe ausserhalb der App verteilen.

Bei der Abnahme mit weiteren Sätzen sollten zusätzlich falsch vorgeschlagene
Gruppen **ohne** Warnung, echte Korrekturen und die Zeit bis zur Freigabe
festgehalten werden. Der aktuelle Referenzvergleich zählt Seiten mit einer
Abweichung, keine einzelnen Bedienhandlungen. Die nächste sinnvolle Optimierung
ist ein direkter Vergleich der Drucke bei gleicher Bezeichnung, falls die neue
zusätzliche Prüfarbeit im Verein deutlich ins Gewicht fällt.
