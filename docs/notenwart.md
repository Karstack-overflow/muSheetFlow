# Vom Notensatz zum geprüften ZIP

Pro Werk empfiehlt sich ein eigenes Projekt. Der Verarbeitungsauftrag liest alle aktiven PDFs eines Projekts. Bereits vorsortierte Einzelstimmen kannst du direkt hochladen. Ein vollständiger Satz und die gleichen Stimmen als Einzeldateien können sonst doppelt im Export auftauchen.

## Vorsortierte Einzelstimmen aus einem ZIP

1. Unter **PDFs verwalten** auf **PDF oder ZIP hinzufügen** klicken. Pro Projekt ein Werk verwenden. Ein Konzertordner mit mehreren Werken wird nicht automatisch nach Titeln getrennt.
2. Das ZIP auswählen und **Upload starten**. Jede PDF bleibt unverändert. Bei identischen Dateinamen erhält die weitere Datei einen Zusatz wie `(2)`. Der ursprüngliche Pfad steht später bei der Stimme. Das ZIP selbst bitte separat aufbewahren.
3. Bereits getrennte Stimmen können direkt über **Exporteinstellungen** verarbeitet werden. Enthält das ZIP auch einen Gesamtsatz, diesen vor der Verarbeitung wie unten beschrieben aufteilen.
4. Im Auftrag **Nur offene Fälle** wählen. Ordner und Dateiname allein liefern einen Vorschlag, den du selbst bestätigst. Für die automatische Bestätigung müssen mindestens zwei Quellen übereinstimmen. Eine davon muss aus der PDF stammen (Textschicht, Metadaten oder erkannte Kopfzeile). Widersprüche, einzelne Hinweise und markierte Kopien bleiben offen. Die Karten zeigen die Herkunft der Vorschläge. Bei widersprüchlichen Angaben die Felder anhand der Vorschau ausfüllen und **Als geprüft markieren** wählen. Beim Aufteilen bestätigte Stimmen erscheinen nur dann wieder als offen, wenn du sie bearbeitest oder erneut zur Prüfung öffnest.
5. Bei identischen PDF-Dateien die benötigten Exemplare über **Ins ZIP aufnehmen** auswählen. Gleiche Dateiinhalte können auch beabsichtigte Mehrfachdrucke sein. Die Auswahl gilt ebenfalls in **ZIP-Export vorbereiten**. Der Filter ändert sie nicht.
6. Zum Unterbrechen **Zwischenspeichern** wählen. Dadurch bleiben Korrekturen, Prüfstatus und Auswahl in diesem Auftrag erhalten. **ZIP erstellen** speichert sie ebenfalls. Vor dem Download die Zielpfade prüfen. Wer den Tab mit ungespeicherten Änderungen schliesst, wird vom Browser gewarnt.

ZIP-Archive dürfen höchstens 2 000 Einträge enthalten. Pro Upload sind insgesamt 512 MiB entpackte PDF-Daten aus ZIPs erlaubt. Unterstützt werden unverschlüsselte PDFs in ZIPs mit Deflate oder ohne Komprimierung. Andere Dateitypen und versteckte Dateien werden übersprungen. Fehlerhafte PDFs oder unsichere Pfade verhindern den gesamten Import.

## Wiederkehrende Schreibweise merken

Nach einer Korrektur ein Instrument aus der vorhandenen Liste wählen. Unter **Schreibweise merken** nur den abweichenden Instrumentennamen eintragen, zum Beispiel `Clarinetto soprano`. Titel, Nummer, Stimmung und Schlüssel weglassen. Die Zuordnung wird erst über die Schaltfläche **Für … speichern** dauerhaft übernommen.

Die Schreibweise gilt für künftige Analysen aller Projekte dieser Installation. Laufende Aufträge und gespeicherte Entwürfe behalten ihre bisherigen Angaben. Die Schreibweise lässt sich in der Instrumentenzuordnung aus der kommaseparierten Begriffsliste entfernen. Bereits belegte Begriffe werden beim Merken nicht umgehängt.

## PDF vor der Stimmerkennung vorbereiten

Enthält jedes Blatt schon genau eine Notenseite, kannst du direkt **Nach Stimmen trennen** wählen. Bei zwei Notenseiten auf einem Blatt oder störenden Scanrändern gehst du so vor.

1. Unter **PDFs verwalten** beim Original **PDF vorbereiten** öffnen.
2. **Oben / unten** oder **Links / rechts** wählen. Die Linie in der Vorschau ziehen oder den Schieberegler mit den Pfeiltasten verstellen. Der mittige Schnitt liegt bei 50 %. Unter **Ränder zuschneiden** kannst du die vier Aussenränder einzeln einstellen. Für reinen Randzuschnitt **Ungeteilt** wählen. Die Schnittposition bezieht sich auf den Bereich innerhalb der Ränder.
3. Die Einstellung gilt zunächst für alle Blätter. Bei einem abweichenden Blatt **zuerst** zu diesem Blatt wechseln und **Nur Blatt … anpassen** wählen. Dann z. B. **Nur oben**, eine andere Schnittposition oder **Ungeteilt** einstellen. Die Ausnahmen sind über ihre Blattnummer erreichbar. **Wieder Standard verwenden** entfernt die Ausnahme.
4. In **Ergebnis** die behaltenen Ausschnitte in Lesereihenfolge prüfen. Die Nummern beziehen sich auf die Seiten der anschliessenden Stimmprüfung. Bei 33 Blättern mit je zwei Seiten übereinander und einer leeren unteren Hälfte auf dem letzten Blatt ergibt **Oben / unten** mit der Ausnahme **Nur oben** auf Blatt 33 genau 65 Seiten.
5. **Nach Stimmen trennen** speichert die Vorbereitung und öffnet die Analyse. **Speichern** allein legt nur die Einstellungen für später ab. Die Projektliste zeigt beim Original einen Hinweis. Zum Entfernen der Vorbereitung **Alles zurücksetzen** und **Speichern** wählen.

Das Original bleibt unverändert. Die Vorbereitung wird pro PDF in `.pdf-preparations/` abgelegt. Ein Prüfentwurf ist an den Schnitt gebunden. Bei Änderungen fragt die App vor dem Verwerfen des Entwurfs nach. Bereits erzeugte Stimmen bleiben bis zum erfolgreichen erneuten **Splitten** aktiv. Erst danach einen neuen Exportauftrag starten.

Die A3-Teilung beim Export wird für so vorbereitete Stimmen übersprungen. Der allgemeine Exportzuschnitt wirkt weiterhin zusätzlich. Für unveränderte Ränder den gesamten Bereich im Reiter **Zuschnitt** wählen. Der Zuschnitt ist keine sichere Schwärzung. In den Projekt-PDFs können ausserhalb des sichtbaren Bereichs noch Daten des ursprünglichen Blatts enthalten sein.

## Vollständigen Satz prüfen und unterbrechen

1. Unter **PDFs verwalten** beim Original **Nach Stimmen trennen** öffnen. Die Fortschrittsleiste nennt den aktuellen Arbeitsschritt und zeigt den Zähler für diesen Schritt. Bei Scans laufen Kopfzeilen-OCR und bei Bedarf Fusszeilen-OCR getrennt.
2. **Nur offene Fälle** einschalten. Den Hinweis und die Seitenbilder jeder Gruppe prüfen. **Seite … vergrössern** öffnet zuerst die Kopfzeile in hoher Auflösung. Mit **Ganze Seite** kannst du bei Bedarf den Rest lesen. Die Auswahlpfeile bei **Instrument**, **Stimme**, **Stimmung** und **Notenschlüssel** öffnen die jeweilige Liste. Eigene Werte bleiben in beiden Prüfansichten möglich. Fehlende Angaben kannst du leer lassen. Bei mehreren Drucken mit derselben Bezeichnung besonders auf Stimmung, Notenschlüssel und abweichende Noten achten.
3. Zum Verschieben einer Seite oder Entfernen einer Gruppe zuerst alle Gruppen anzeigen. Beim Entfernen gehen die Seiten an die vorherige sichtbare, für den Export ausgewählte Gruppe. Fehlt sie, nimmt die nächste passende Gruppe die Seiten auf. Gibt es kein solches Ziel, bleibt die Gruppe zur manuellen Zuordnung stehen. Nach Änderungen an der Seiteneinteilung die betroffenen Gruppen erneut prüfen.
4. Instrument, Stimme, Stimmung und Notenschlüssel korrigieren. Beim Export werden die Stimmungen `B`, `B♭` und `Bb` einheitlich als `Bb` ausgegeben. **Als geprüft markieren** nimmt einen Fall aus dem Filter. Der Filter beeinflusst die Auswahl für den Export nicht. Auch ausgeschlossene Gruppen in der Gesamtansicht kontrollieren.
5. Bei einer Pause **Entwurf speichern** wählen oder den Dialog über **Schliessen** verlassen. Vor dem Schliessen des Browser-Tabs die Speicherung abwarten. Es gibt einen gemeinsamen Entwurf pro Original. Gleichzeitige Bearbeitung in mehreren Fenstern vermeiden.
6. **Splitten** übernimmt die Zuordnungen. Ein leeres Instrument führt beim Verarbeiten zu einem neuen OCR-Vorschlag. Der erfolgreiche Vorgang beendet den Entwurf.

## Eine Korrektur exportieren

Beim erneuten Aufteilen dasselbe Original öffnen. Den vollständigen Satz prüfen und aufteilen, auch wenn nur eine Stimme geändert wurde. Der Vorgang ersetzt alle eindeutig zugeordneten Stimmen dieses Originals, auch wenn das Original zwischendurch gelöscht und unverändert neu hochgeladen wurde. Während eines laufenden Exports warten, bis die Verarbeitung beendet ist. Aufteilen, Hochladen und Löschen werden bis dahin mit einem Hinweis abgelehnt.

Danach unter **Exporteinstellungen** einen **neuen** Auftrag starten. Frühere Aufträge behalten ihren damaligen Stand. Öffnest du in einem früheren Auftrag **ZIP-Export vorbereiten**, nennt ein Hinweis die seither geänderten PDFs. Unter **ZIP-Export vorbereiten** die Dateiauswahl prüfen, **Zielpfade anzeigen** wählen und erst danach **ZIP erstellen**. Bei einer Korrektur von Klarinette 3 auf Klarinette 2 darf im neuen ZIP nur die korrigierte Stimme dieses Drucks stehen.

- Frühere Fassungen bleiben im Projekt unter `.previous-voice-splits/` erhalten. Sie belegen Speicherplatz und werden beim Löschen des Projekts mit entfernt.
- Ältere Dateien ohne Herkunftsnachweis und manuell hinzugefügte PDFs bleiben aktiv. Diese bei Bedarf im ZIP-Dialog abwählen.
- Wurde eine erzeugte Stimme selbst erneut aufgeteilt, blockiert die Anwendung den Austausch des übergeordneten Satzes. Vor einer Bereinigung die abgeleiteten Stimmen und das Projekt sichern.
- Das ZIP enthält standardmässig einen Ordner pro Register und ein `manifest.json`. Das Manifest nennt bei jeder Stimme unter `project_file` die PDF im Projekt, aus der sie stammt. Das unveränderte Original lässt sich zusätzlich auswählen.

## Sicherung und Wiederherstellung mit Docker Compose

Vor einem Update alle Aufträge beenden. Im Installationsverzeichnis bei der Standardkonfiguration das **gesamte** Datenverzeichnis einschliesslich der versteckten Ordner sichern. Das Archiv enthält auch Noten und Vorschaubilder. Zugriff beschränken und eine Kopie ausserhalb des Hosts aufbewahren.

```bash
umask 077
docker compose -f docker-compose.prod.yml stop
tar -czf "../musheetflow-$(date +%Y%m%d-%H%M%S).tar.gz" data
docker compose -f docker-compose.prod.yml start
```

Zur Wiederherstellung den Dienst stoppen, das vorhandene Verzeichnis `data` unter einem freien Namen zur Seite verschieben und die geprüfte Sicherung im Installationsverzeichnis entpacken. Schreibrechte für den Container prüfen. Danach den Dienst starten und ein Projekt, einen Entwurf und einen ZIP-Export kontrollieren. Die bisherige Kopie bis zur erfolgreichen Kontrolle behalten.
