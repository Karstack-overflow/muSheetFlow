# Vom Notensatz zum geprüften ZIP

Pro Werk empfiehlt sich ein eigenes Projekt. Der Verarbeitungsauftrag liest alle aktiven PDFs eines Projekts. Bereits vorsortierte Einzelstimmen kannst du direkt hochladen. Ein vollständiger Satz und die gleichen Stimmen als Einzeldateien können sonst doppelt im Export auftauchen.

## Prüfen und unterbrechen

1. Unter **PDFs verwalten** beim Original **Nach Stimmen trennen** öffnen.
2. **Nur offene Fälle** einschalten. Den Hinweis und die Seitenbilder jeder Gruppe prüfen. Bei mehreren Drucken mit derselben Bezeichnung besonders auf Stimmung, Notenschlüssel und abweichende Noten achten.
3. Zum Verschieben einer Seite oder Entfernen einer Gruppe zuerst alle Gruppen anzeigen. Dadurch siehst du auch die Zielgruppe. Nach Änderungen an der Seiteneinteilung die betroffenen Gruppen erneut prüfen.
4. Instrument, Stimme, Stimmung und Schlüssel korrigieren. **Als geprüft markieren** nimmt einen Fall aus dem Filter. Der Filter beeinflusst die Auswahl für den Export nicht. Auch ausgeschlossene Gruppen in der Gesamtansicht kontrollieren.
5. Bei einer Pause **Entwurf speichern** wählen oder den Dialog über **Schliessen** verlassen. Vor dem Schliessen des Browser-Tabs die Speicherung abwarten. Es gibt einen gemeinsamen Entwurf pro Original. Gleichzeitige Bearbeitung in mehreren Fenstern vermeiden.
6. **Splitten** übernimmt die Zuordnungen. Ein leeres Instrument führt beim Verarbeiten zu einem neuen OCR-Vorschlag. Der erfolgreiche Vorgang beendet den Entwurf.

## Eine Korrektur exportieren

Beim erneuten Aufteilen dasselbe Original öffnen. Den vollständigen Satz prüfen und aufteilen, auch wenn nur eine Stimme geändert wurde. Der Vorgang ersetzt alle eindeutig zugeordneten Stimmen dieses Originals. Während eines laufenden Exports warten, bis die Verarbeitung beendet ist.

Danach unter **Exporteinstellungen** einen **neuen** Auftrag starten. Frühere Aufträge behalten ihren damaligen Stand. Unter **ZIP-Export vorbereiten** die Dateiauswahl prüfen, **Zielpfade anzeigen** wählen und erst danach **ZIP erstellen**. Bei einer Korrektur von Klarinette 3 auf Klarinette 2 darf im neuen ZIP nur die korrigierte Stimme dieses Drucks stehen.

- Frühere Fassungen bleiben im Projekt unter `.previous-voice-splits/` erhalten. Sie belegen Speicherplatz und werden beim Löschen des Projekts mit entfernt.
- Ältere Dateien ohne Herkunftsnachweis und manuell hinzugefügte PDFs bleiben aktiv. Diese bei Bedarf im ZIP-Dialog abwählen.
- Wurde eine erzeugte Stimme selbst erneut aufgeteilt, blockiert die Anwendung den Austausch des übergeordneten Satzes. Vor einer Bereinigung die abgeleiteten Stimmen und das Projekt sichern.
- Das ZIP enthält standardmässig einen Ordner pro Register und ein `manifest.json`. Das unveränderte Original lässt sich zusätzlich auswählen.

## Sicherung und Wiederherstellung mit Docker Compose

Vor einem Update alle Aufträge beenden. Im Installationsverzeichnis bei der Standardkonfiguration das **gesamte** Datenverzeichnis einschliesslich der versteckten Ordner sichern. Das Archiv enthält auch Noten und Vorschaubilder. Zugriff beschränken und eine Kopie ausserhalb des Hosts aufbewahren.

```bash
umask 077
docker compose -f docker-compose.prod.yml stop
tar -czf "../musheetflow-$(date +%Y%m%d-%H%M%S).tar.gz" data
docker compose -f docker-compose.prod.yml start
```

Zur Wiederherstellung den Dienst stoppen, das vorhandene Verzeichnis `data` unter einem freien Namen zur Seite verschieben und die geprüfte Sicherung im Installationsverzeichnis entpacken. Schreibrechte für den Container prüfen. Danach den Dienst starten und ein Projekt, einen Entwurf und einen ZIP-Export kontrollieren. Die bisherige Kopie bis zur erfolgreichen Kontrolle behalten.
