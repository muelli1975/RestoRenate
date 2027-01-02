# RestoRenate 1.8 · Entwicklungsstand

[Programmordner, Dokumentation und Prüfablauf](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#programmordner-und-projektstruktur)

Maßgeblich ist der [gemeinsame Gestaltungs- und Bedienstandard 0.18](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md). Er enthält die Regeln für Ausgabeprofile, Abstände, Bedienhilfen, Vorschau und Fensterstart. Die folgenden Nachweise sind versionsgebunden.

Bei einer Bildschirmbreite bis 1.080 logischen Pixeln liegen 12 px zwischen Einstellbereich und Vorschau. Die Vorschau erhält dann 8 px seitlichen Innenrand. Die äußeren Kanten und die Breiten der Bedienelemente bleiben erhalten.

## Geltungsbereich und Nachweise

- [Startgeschwindigkeit und Bedienbarkeit](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#startgeschwindigkeit-und-bedienbarkeit) gelten für die Paketprüfung. Für alle geöffneten Menüs gilt [Variante A](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#native-menüs-variante-a). Die Regeln für die getrennte [Eingabe und Ausgabe](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#eingabe-und-ausgabe) und [ExifTool und Bildmetadaten](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#exiftool-und-bildmetadaten) bleiben bestehen. Fassung 0.16 legt die beiden Varianten für [Status und Fortschritt](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#status-und-fortschritt) fest. Fassung 0.15 ergänzt die [Rückmeldung direkt am Auslöser](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#rückmeldung-direkt-am-auslöser). Weiterhin gelten die Regeln für den [sichtbaren Tastaturfokus](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#sichtbarer-tastaturfokus) und die [Sicherheitsabfrage beim Zurücksetzen](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md#sicherheitsabfrage-beim-zurücksetzen). Der Tk-Baustein 0.18 bündelt Menüfarben und Auswahlzeichen.

- Die [lokale Normfassung 0.18](docs/standards/Gestaltungs-und-Bedienstandard_0.18.md) entspricht dem festen Stand in StereoFine (Commit `78209c7eee2a6316dc1345de2f730cd257e7cc18`). Die Git-Dateikennung lautet `7f51aba5e1a486b8cf0d0396dcc9bd83e749d094`. Der Abgleich funktioniert ohne Netzwerk.
- Die Konstante `STANDARD` in [`ui_standard.py`](src/restorenate/ui_standard.py) nennt die Fassung des gemeinsamen Tk-Bausteins. Für Kopfzeilen und das Anwendungsfenster ist der jeweilige Aufrufer zuständig.
- Die Windows-Messung 0.5 prüft in der Messfassung zusätzliche interne Zustände. Die reguläre Fassung wird von außen auf Fensterstart, Bedienung und Schließen geprüft. Maßgeblich sind die tatsächlich ausgeführten Fälle mit Archivprüfsumme. Eine bestandene Quellprüfung lässt noch keine Aussage über den Paketstart zu.
- `python tests/test_ui_actions.py` prüft Normkopie, Baustein, Pflichtaktionen und Gegenproben. Bei einer neuen Fassung Referenz, lokale Kopie und Prüfwerte gemeinsam aktualisieren. Vor dem Austausch die unten aufgeführten Besonderheiten am Programm nachprüfen.

## Besonderheiten und Prüffälle

Das Prompt-Menü bleibt kompakt neben der separaten Assistenz. Satzbausteine, Vorlagen und Vorher-Nachher-Vergleich bleiben erhalten. Nur die laufende Hauptaktion wechselt auf Rot.

## Zuständigkeiten bei der Bedienung

`app.py` steuert die Aufträge und Sperren. `theme.py` liefert den Innenabstand 9 × 5 der Standardschaltflächen und 5 × 2 bei Eingabezeilen. Beim Einblenden zeichnet `ui_standard.py` die Schaltflächen. In RestoRenate 1.8 verwendet der Tk-Baustein versuchsweise 64 × 64 Pixel große Hintergrundgrafiken. Der angeforderte Platz des Bildelements bleibt 14 × 14 Pixel. Das 60 Pixel breite Innenstück enthält zwölf vollständige Strichfolgen für den Fokusrahmen. `Standard04Keys` behandelt Leertaste, Eingabe und Eingabe am Nummernblock vor der Klassenbindung. Gedrückthalten darf die Aktion nur einmal auslösen.

| Element | Aktion und Maße | Ausnahme |
| --- | --- | --- |
| Start oder Abbrechen | `start_clicked`, Rollenwechsel über `ui.action` bei gleicher Breite | 8 Pixel Abstand rechts bei 100 %. Während der Installation ist Start gesperrt |
| Modellliste | 24 × 24 für das Kästchen, die Beschriftung gehört zur Klickfläche | Mitgelieferte, installierte Skalierer sind markiert und gesperrt. Die Schrift bleibt lesbar |
| Prompt-Assistenz | Eigener Dialog mit Senden und Übernahme | Nur die ausdrückliche Übernahme darf den Prompt ersetzen |
| Dialogaktion | `DialogButton` mit Rückgabewert für genau diesen Dialog | Ein lokaler Abbruch darf keinen Hintergrundauftrag beenden |

Alle Maße sind logische Pixel. Das Kästchen und seine Beschriftung bilden ein Tabziel. Die Leertaste schaltet den Wert. Bei Tab und Umschalt+Tab verborgene und gesperrte Optionen überspringen. `tests/checkbox_controls.py` prüft die gezeichneten Zustände, unveränderte Maße und das automatische Nachführen der scrollbaren Liste bei drei Skalierungen.

Beim erneuten Öffnen eines Dialogs darf eine weitere Taste den bereits eingerichteten Stil im selben Tk-Thema nicht neu konfigurieren. Die Maße, die Schriften und die sichtbaren Zustände müssen sich mit denen der ersten Taste decken.

## Wartung

Die lokalen Module [ui_standard.py](src/restorenate/ui_standard.py) ermöglichen den Offline-Betrieb. [Die gemeinsamen Tests](tests/test_ui_standard.py) prüfen den festgelegten Quellstand und die Interaktion mit Tk. Für die grafischen Tests wird eine aktive Anzeige benötigt.

Änderungen an den gemeinsamen Regeln zuerst in der zentralen Referenz dokumentieren. Bei einer Übernahme die Module mit dem gemeinsamen Stand vergleichen, Prüfsummen abgleichen und die Bedienung am jeweiligen Programm prüfen.

## Abnahme vor einer Veröffentlichung

Abschnitt 9 der Referenz gilt auch für diese Fassung. Am fertigen Paket den ersten sichtbaren Fensteraufbau und wiederholt geöffnete Dialoge prüfen. Auf Deutsch und Englisch die längste mitgelieferte Auswahl geöffnet und geschlossen messen. Mit Full HD bei 100 %, 125 % und 150 % beginnen. Maus, Tab in beiden Richtungen, Eingabetasten, laufende Aufträge und Abbruch prüfen. Die automatisierten Quelltests decken nur einen Teil dieser Abnahme ab.
