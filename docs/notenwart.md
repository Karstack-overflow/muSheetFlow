# Vom Notensatz zum geprüften ZIP

Kurz: Projekt anlegen, Scan hochladen, bei Bedarf **Vorbereiten**, unter **Stimmen** auf **Nach Stimmen trennen**, offene Fälle prüfen, **Weiter zum ZIP**, offene Stimmen kontrollieren, **ZIP erstellen**.

Pro Werk empfiehlt sich ein eigenes Projekt. Die Verarbeitung liest alle aktiven PDFs eines Projekts. Bereits vorsortierte Einzelstimmen kannst du direkt hochladen. Ein vollständiger Satz und die gleichen Stimmen als Einzeldateien können sonst doppelt im Export auftauchen.

## Vorsortierte Einzelstimmen aus einem ZIP

1. Unter **Noten** auf **PDF oder ZIP hinzufügen** klicken. Pro Projekt ein Werk verwenden. Ein Konzertordner mit mehreren Werken wird nicht automatisch nach Titeln getrennt.
2. Das ZIP auswählen und **Upload starten**. Jede PDF bleibt unverändert. Bei identischen Dateinamen erhält die weitere Datei einen Zusatz wie `(2)`. Der ursprüngliche Pfad steht später bei der Stimme. Das ZIP selbst bitte separat aufbewahren.
3. Bereits getrennte Stimmen können direkt über **Weiter zum ZIP** verarbeitet werden. Enthält das ZIP auch einen Gesamtsatz, diesen vorher wie unten beschrieben aufteilen.
4. Im Schritt **ZIP** startet die Verarbeitung von selbst. Hat sich seit dem letzten Mal etwas geändert, wird sie wiederholt. Unveränderte Stimmen mit bestätigter Zuweisung werden dabei übernommen und nicht neu berechnet. Korrekturen werden automatisch gespeichert und gelten nach **Als geprüft markieren** auch im Projekt. **Fertige Noten** listet die Ergebnisse aller Projekte. Gross angezeigt werden nur die offenen Stimmen, die geprüften stehen darunter als Liste und lassen sich zum Korrigieren aufklappen. Ordner und Dateiname allein liefern einen Vorschlag, den du selbst bestätigst. Für die automatische Bestätigung müssen mindestens zwei Quellen übereinstimmen. Eine davon muss aus der PDF stammen (Textschicht, Metadaten oder erkannte Kopfzeile). Widersprüche, einzelne Hinweise und markierte Kopien bleiben offen. Die Karten zeigen die Herkunft der Vorschläge. Ein Klick auf das Notenbild öffnet die Stimme, dort blätterst du mit den Pfeilen durch alle Seiten. Bei widersprüchlichen Angaben die Felder anhand der Vorschau ausfüllen und **Als geprüft markieren** wählen. Beim Aufteilen bestätigte Stimmen erscheinen nur dann wieder als offen, wenn du sie bearbeitest oder erneut zur Prüfung öffnest.
5. Bei identischen PDF-Dateien die benötigten Exemplare über **Ins ZIP aufnehmen** auswählen. Gleiche Dateiinhalte können auch beabsichtigte Mehrfachdrucke sein. Die Auswahl gilt ebenfalls im Dialog **ZIP erstellen**.
6. Zum Unterbrechen **Speichern** wählen. Dadurch bleiben Korrekturen, Prüfstatus und Auswahl erhalten. **ZIP erstellen** speichert sie ebenfalls. Vor dem Erstellen den Inhalt des ZIP prüfen. Beim Verlassen der Seite mit ungespeicherten Änderungen erscheint eine Warnung.

ZIP-Archive dürfen höchstens 2 000 Einträge enthalten. Pro Upload sind insgesamt 512 MiB entpackte PDF-Daten aus ZIPs erlaubt. Unterstützt werden unverschlüsselte PDFs in ZIPs mit Deflate oder ohne Komprimierung. Andere Dateitypen und versteckte Dateien werden übersprungen. Fehlerhafte PDFs oder unsichere Pfade verhindern den gesamten Import.

## Wiederkehrende Schreibweise merken

Nach einer Korrektur ein Instrument aus der vorhandenen Liste wählen. Unter **Schreibweise merken** nur den abweichenden Instrumentennamen eintragen, zum Beispiel `Clarinetto soprano`. Titel, Nummer, Stimmung und Schlüssel weglassen. Die Zuordnung wird erst über die Schaltfläche **Für … speichern** dauerhaft übernommen.

Die Schreibweise gilt für künftige Analysen aller Projekte dieser Installation. Laufende Verarbeitungen und gespeicherte Entwürfe behalten ihre bisherigen Angaben. Die Schreibweise lässt sich unter **Instrumente** aus der kommaseparierten Begriffsliste entfernen. Bereits belegte Begriffe werden beim Merken nicht umgehängt.

## Vorbereiten: drehen, teilen, Ränder

Enthält jedes Blatt schon genau eine Notenseite, kannst du direkt zum Schritt **Stimmen** gehen. Bei gedrehten Scans, zwei Notenseiten auf einem Blatt oder störenden Scanrändern gehst du so vor.

1. Den Schritt **Vorbereiten** öffnen und oben das PDF wählen. Quer liegende Noten zuerst mit **Links** oder **Rechts** aufrichten.
2. Für zwei Notenseiten pro Blatt **Oben / unten** oder **Links / rechts** wählen. Die Linie in der Vorschau ziehen oder den Schieberegler mit den Pfeiltasten verstellen. Der mittige Schnitt liegt bei 50 %. Unter **Ränder zuschneiden** kannst du die vier Aussenränder einzeln einstellen. Für reinen Randzuschnitt **Ungeteilt** wählen. Die Schnittposition bezieht sich auf den Bereich innerhalb der Ränder.
3. Die Einstellung gilt zunächst für alle Blätter. Bei einem abweichenden Blatt **zuerst** zu diesem Blatt wechseln und **Nur Blatt … anpassen** wählen. Dann z. B. **Nur oben**, eine andere Schnittposition oder **Ungeteilt** einstellen. Die Ausnahmen sind über ihre Blattnummer erreichbar. **Wieder Standard verwenden** entfernt die Ausnahme.
4. In **Ergebnis** die behaltenen Ausschnitte in Lesereihenfolge prüfen. Die Nummern beziehen sich auf die Seiten der anschliessenden Stimmprüfung. Bei 33 Blättern mit je zwei Seiten übereinander und einer leeren unteren Hälfte auf dem letzten Blatt ergibt **Oben / unten** mit der Ausnahme **Nur oben** auf Blatt 33 genau 65 Seiten.
5. Bei gemischten Sätzen **Nur Querformat-Blätter teilen** ankreuzen. A3-Blätter werden dann geteilt, A4-Seiten im Hochformat bleiben ganz. **Auch für die … anderen PDFs übernehmen** überträgt den Standard auf die übrigen PDFs, deren Ausnahmen bleiben.
6. Änderungen werden automatisch gespeichert. Danach **Weiter zu den Stimmen** wählen. **Alles zurücksetzen** entfernt die Vorbereitung.

Das Original bleibt unverändert. Die Vorbereitung wird pro PDF in `.pdf-preparations/` abgelegt. Ein Prüfentwurf ist an den Schnitt gebunden. Vor einer Änderung muss das Verwerfen des Entwurfs angekreuzt werden. Bereits erzeugte Stimmen bleiben bis zum erfolgreichen erneuten Aufteilen aktiv. Danach den Schritt **ZIP** öffnen.

Die Vorbereitung gilt für die Stimmerkennung und die Verarbeitung. Drehung, A3-Teilung und Zuschnitt aus früheren Versionen galten für das ganze Projekt. Sind sie noch gesetzt, zeigt **Vorbereiten** einen Hinweis und **Entfernen** hebt sie auf. Der Zuschnitt ist keine sichere Schwärzung. In den Projekt-PDFs können ausserhalb des sichtbaren Bereichs noch Daten des ursprünglichen Blatts enthalten sein.

## Vollständigen Satz prüfen und unterbrechen

1. Unter **Stimmen** beim Original **Nach Stimmen trennen** wählen. Während der Erkennung kannst du in der App woanders weiterarbeiten, der Browser-Tab muss offen bleiben. Die Fortschrittsleiste nennt den aktuellen Arbeitsschritt und zeigt den Zähler für diesen Schritt. Bei Scans laufen Kopfzeilen-OCR und bei Bedarf Fusszeilen-OCR getrennt.
2. **Nur offene Fälle** einschalten. Den Hinweis und die Seitenbilder jeder Gruppe prüfen. Ein Klick auf ein Seitenbild öffnet zuerst die Kopfzeile in hoher Auflösung. Mit **Ganze Seite** kannst du bei Bedarf den Rest lesen. Quer gescannte Marschkarten werden aufrecht angezeigt, die PDFs selbst werden dabei nicht gedreht. Ein Klick in **Instrument**, **Stimme**, **Stimmung** oder **Notenschlüssel** öffnet die jeweilige Liste, Tippen filtert sie. Eigene Werte bleiben in beiden Prüfansichten möglich. Fehlende Angaben kannst du leer lassen, das **×** im Feld entfernt eine falsche. Welche Stimmungen und Schlüssel zur Auswahl stehen, legst du unter **Instrumente** im Reiter **Stimmungen und Schlüssel** fest. Bei mehreren Drucken mit derselben Bezeichnung besonders auf Stimmung, Notenschlüssel und abweichende Noten achten.
3. Zum Verschieben einer Seite oder Zusammenlegen von Gruppen zuerst alle Gruppen anzeigen. **Mit Nachbargruppe zusammenlegen** löscht keine Seiten. Sie gehen an die vorherige sichtbare, für den Export ausgewählte Gruppe. Fehlt sie, nimmt die nächste passende Gruppe die Seiten auf. Gibt es kein solches Ziel, bleibt die Gruppe zur manuellen Zuordnung stehen. Ein Versehen lässt sich über **Rückgängig** in der Meldung zurücknehmen. Soll eine Gruppe gar nicht ausgegeben werden, stattdessen **PDF erstellen** abwählen. Einzelne leere Seiten oder Titelblätter nimmt **Seite weglassen** unter dem Seitenbild heraus, **Wieder aufnehmen** holt sie zurück. Das Original bleibt vollständig. Beginnt mitten in einer Gruppe eine andere Stimme, unter dem Seitenbild **Neue Stimme ab hier** wählen. Hat die App ein Exemplar nicht als gleichen Druck erkannt, fasst **Weiteres Exemplar von S. …** es mit dem ersten zusammen. Vorher die Noten vergleichen, denn unter derselben Bezeichnung können auch verschiedene Fassungen liegen. Nach Änderungen an der Seiteneinteilung die betroffenen Gruppen erneut prüfen.
4. Instrument, Stimme, Stimmung und Notenschlüssel korrigieren. Beim Export werden die Stimmungen `B`, `B♭` und `Bb` einheitlich als `Bb` ausgegeben. **Als geprüft markieren** nimmt einen Fall aus dem Filter. Der Filter beeinflusst die Auswahl für den Export nicht. Auch ausgeschlossene Gruppen in der Gesamtansicht kontrollieren.
5. Änderungen werden nach kurzer Zeit automatisch als Entwurf gespeichert, auch beim Wechsel zu einem anderen Schritt. **Prüfung fortsetzen** öffnet den Entwurf wieder. Vor dem Schliessen des Browser-Tabs die Speicherung abwarten. Es gibt einen gemeinsamen Entwurf pro Original. Gleichzeitige Bearbeitung in mehreren Fenstern vermeiden.
6. **… Stimmen erstellen** übernimmt die Zuordnungen. Ein leeres Instrument führt beim Verarbeiten zu einem neuen OCR-Vorschlag. Der erfolgreiche Vorgang beendet den Entwurf. Die Stimmen stehen danach unter ihrem Original, mit Bezeichnung und Notenschlüssel.

## Einzelne Stimme zuweisen

Enthält ein PDF nur eine Stimme, unter **Stimmen** die Zeile aufklappen, Instrument und weitere Angaben eintragen und **Übernehmen** wählen. So korrigierst du auch eine bereits getrennte Stimme. Ohne Instrument schlägt die Verarbeitung eines vor. Der Schritt **ZIP** übernimmt die Änderung beim nächsten Öffnen.

## Quer gescannte Marschkarten aufrichten

Liegen Karten quer im PDF, sie vor dem Aufteilen im Schritt **Vorbereiten** drehen. Ohne dein Zutun bleibt die ganze Seite erhalten. Frühere Versionen schnitten ringsum 5 % ab. Fehlt in älteren fertigen Noten am Rand etwas, im Schritt **ZIP** unter **Darstellung der Noten** auf **Neu verarbeiten** klicken. Für Karten im Querformat dort das Ausgabeformat **A4 Querformat** wählen und neu verarbeiten, sonst werden sie auf die Breite einer Hochformatseite verkleinert.

## Angaben zum Werk vorab eintragen

Titel, Komponist, Arrangeur, Verlag und Archiv-ID kannst du jederzeit im Projekt unter **Angaben zum Werk** eintragen. Sie werden automatisch gespeichert und stehen beim Erstellen des ZIP schon im Dialog. In welchem Ordner jedes Instrument im ZIP landet, legst du unter **Instrumente** im Reiter **Ordner im ZIP** fest. Das gilt für alle Projekte. Einen Ordner benennst du unter **Ordner** für alle seine Instrumente auf einmal um. Instrumente ohne Ordner kommen in den Ordner für alle übrigen. Am Schluss **Speichern** wählen.

## Eine Korrektur exportieren

Beim erneuten Aufteilen dasselbe Original öffnen. Den vollständigen Satz prüfen und aufteilen, auch wenn nur eine Stimme geändert wurde. Der Vorgang ersetzt alle eindeutig zugeordneten Stimmen dieses Originals, auch wenn das Original zwischendurch gelöscht und unverändert neu hochgeladen wurde. Während eines laufenden Exports warten, bis die Verarbeitung beendet ist. Aufteilen, Hochladen und Löschen werden bis dahin mit einem Hinweis abgelehnt.

Danach den Schritt **ZIP** öffnen, die Verarbeitung startet von selbst. Frühere Ergebnisse mit ZIP bleiben unter **Fertige Noten** mit ihrem damaligen Stand erhalten. Automatische Ergebnisse, aus denen kein ZIP erstellt wurde, ersetzt die App durch das neue. Öffnest du dort bei einem früheren Ergebnis **ZIP erstellen**, nennt ein Hinweis die seither geänderten PDFs. Im Dialog **ZIP erstellen** die Dateiauswahl prüfen, **Weiter zum Inhalt** wählen und erst danach **ZIP erstellen**. Bei einer Korrektur von Klarinette 3 auf Klarinette 2 darf im neuen ZIP nur die korrigierte Stimme dieses Drucks stehen.

- Frühere Fassungen bleiben im Projekt unter `.previous-voice-splits/` erhalten. Sie belegen Speicherplatz und werden beim Löschen des Projekts mit entfernt.
- Beim Löschen eines Projekts bleiben seine fertigen Noten und ZIPs erhalten, ausser du setzt im Dialog das Häkchen zum Mitlöschen. Solange die Verarbeitung läuft, lässt sich das Projekt nicht löschen.
- Ältere Dateien ohne Herkunftsnachweis und manuell hinzugefügte PDFs bleiben aktiv. Diese bei Bedarf im ZIP-Dialog abwählen.
- Wurde eine erzeugte Stimme selbst erneut aufgeteilt, blockiert die Anwendung den Austausch des übergeordneten Satzes. Vor einer Bereinigung die abgeleiteten Stimmen und das Projekt sichern.
- Das ZIP enthält standardmässig einen Ordner pro Register und ein `manifest.json`. Das Manifest nennt bei jeder Stimme unter `project_file` die PDF im Projekt, aus der sie stammt. Das unveränderte Original lässt sich zusätzlich auswählen.

## Wo Stimmen und Schlüssel gespeichert sind

Alles liegt im Datenverzeichnis `data` auf deinem Server. Eine Datenbank gibt es nicht.

| Angabe | Ort | Mitnehmen als |
| --- | --- | --- |
| Beim Aufteilen bestätigte Stimmen (Instrument, Stimme, Stimmung, Notenschlüssel) | `uploads/<Projekt>/.voice-assignments/` | Teil der Sicherung |
| Entwürfe der Stimmprüfung | `uploads/<Projekt>/.voice-drafts/` | Teil der Sicherung |
| Zuordnungen der fertigen Noten | `exports/<ID>/results.json` | **Stimmenliste** (CSV für Excel oder LibreOffice), `manifest.json` im ZIP |
| Schreibweisen der Instrumente | `instrument_mapping.json` | Datei kopieren |
| Auswahl der Stimmungen und Schlüssel | `part_options.json` | Datei kopieren |
| Ordner im ZIP und Dateinamen | `export_settings.json` | **Als Datei sichern** unter **Instrumente**, Reiter **Ordner im ZIP** |

Die **Stimmenliste** steht bei den fertigen Noten. Sie enthält alle Stimmen mit Seitenzahl und dem Vermerk, ob sie ins ZIP kommen, und zeigt den Stand auf dem Bildschirm. Die Dateinamen im ZIP enthalten den Notenschlüssel nur, wenn sich zwei Stimmen sonst nicht unterscheiden. Wer ihn immer im Namen will, ergänzt `{clef}` in der Dateinamensvorlage.

## Sicherung und Wiederherstellung mit Docker Compose

Vor einem Update laufende Verarbeitungen abwarten. Im Installationsverzeichnis bei der Standardkonfiguration das **gesamte** Datenverzeichnis einschliesslich der versteckten Ordner sichern. Das Archiv enthält auch Noten und Vorschaubilder. Zugriff beschränken und eine Kopie ausserhalb des Hosts aufbewahren.

```bash
umask 077
docker compose -f docker-compose.prod.yml stop
tar -czf "../musheetflow-$(date +%Y%m%d-%H%M%S).tar.gz" data
docker compose -f docker-compose.prod.yml start
```

Zur Wiederherstellung den Dienst stoppen, das vorhandene Verzeichnis `data` unter einem freien Namen zur Seite verschieben und die geprüfte Sicherung im Installationsverzeichnis entpacken. Schreibrechte für den Container prüfen. Danach den Dienst starten und ein Projekt, einen Entwurf und einen ZIP-Export kontrollieren. Die bisherige Kopie bis zur erfolgreichen Kontrolle behalten.
