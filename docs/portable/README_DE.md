# RestoRenate 1.7

Hier öffnet **Prompt-Assistenz …** rechts über dem Promptfeld die lokale Schreibhilfe bei Verfahren mit Texteingabe. Die gewünschte Änderung beschreiben, **Senden** wählen, den englischen Entwurf prüfen und **Prompt übernehmen** wählen. Rückfragen können den Entwurf verfeinern. Die Bildbearbeitung beginnt über „Start“. Neben Qwen3.5-4B als Standard stehen Gemma 4 E4B und eigene GGUF-Dateien im Menü „Sprachmodell“ zur Wahl („GGUF-Datei öffnen …“). Unter „Gerät“ lässt sich unabhängig von der Bildbearbeitung CPU oder unter Windows bei erkannter NVIDIA-Grafikkarte auch NVIDIA (CUDA) wählen. Der Assistent erhält nur Text. Die Modelle werden bei Bedarf heruntergeladen. Windows lädt auch die gewählte llama.cpp-Laufzeit. Unter Linux und macOS ist die CPU-Laufzeit enthalten. Während eines Bildauftrags lässt sich bereits der nächste Prompt entwerfen und übernehmen. Ein CPU-Sprachmodell kann gleichzeitig mit der Bildberechnung laufen. Nutzen beide dieselbe NVIDIA-GPU, wartet der später gestartete Rechenschritt, bis sie frei ist. Qwen und Gemma lassen sich unter **Modelle vorab laden …** einzeln oder gemeinsam herunterladen. Die Downloadgröße zählt die gemeinsame Laufzeit für das im Assistenten gewählte Gerät einmal.

**1.6** · „Nur skalieren“ berechnet die Zielgröße für jedes Bild nach Beschnitt und Drehung. Kleinere Bilder werden mit dem gewählten Upscaler vergrößert, größere mit Lanczos verkleinert. Bilder in Zielgröße werden direkt gespeichert.

Unter „Generative Upscaler“ stehen auch SeedVR2 7B INT8 und Kandinsky ImageSR 2.0 Q8 zur Wahl. SeedVR2 7B teilt den VAE mit 3B. Kandinsky benötigt eine NVIDIA-Grafikkarte mit nativer BF16-Unterstützung und arbeitet mit Kreativität 4. Beide Modelle werden bei Bedarf heruntergeladen und können Details verändern. Bei historischen Fotos insbesondere Gesichter und Schrift mit dem Original vergleichen.

Portable Ausgabe

## Start und Update

Die gesamte ZIP in einen kurzen, beschreibbaren Pfad entpacken, etwa
D:\RestoRenate, und RestoRenate.exe öffnen. Für ein Update RestoRenate beenden
und das neue Paket vollständig in einen neuen Ordner entpacken. Bei Bedarf settings.json,
vorhandene Modelle und bereits eingerichtete Rechenlaufzeiten aus der alten Installation übernehmen.
Persönliche Einstellungen stehen in settings.json.

Eigene Verarbeitungspresets stehen als einzelne JSON-Dateien in `presets/`, gespeicherte Prompts als Textdateien in `prompts/`. Zum Austauschen die Datei in denselben Unterordner kopieren und RestoRenate neu starten.

Linux: Das Archiv entpacken und ./Start.sh in einer grafischen Sitzung starten.
macOS 15+: Die ZIP entpacken und RestoRenate.app aus dem Ordner öffnen.
Gatekeeper kann beim ersten Start eine Meldung zur ad hoc signierten App zeigen.
Die Hinweise zum Öffnen stehen im [Apple-Support](https://support.apple.com/de-de/102445).
Python, Tk und ExifTool sind enthalten. ExifTool verwendet das Perl des Systems.

Ein Bild oder einen Ordner öffnen und ein Verfahren auswählen.
Die Eingabe unterstützt JPEG, PNG, TIFF, WebP, BMP und AVIF. „Beschnitt …“
öffnet einen Rahmen mit Drittel-Raster. Zum Verschieben innerhalb des Rahmens
ziehen, zur Größenänderung an den Griffen. „Original“ ist bei neuen Bildern und nach „Zurücksetzen“ voreingestellt.
Der Rahmen behält beim Beschneiden und beim automatischen Einpassen der Ränder das Seitenverhältnis des Eingabebildes bei.
Zur Wahl stehen auch „Frei“, feste Formate und „Benutzerdefiniert …“ für ein Verhältnis wie 7:5. In einem Ordner lässt sich
jedes Bild einzeln auswählen und beschneiden. „Übernehmen“ zeigt das ausgewählte
Bild in der Hauptansicht. „Horizont“ und „Perspektive“ richten das Bild an einem 9 × 9-Raster aus.
Der Wert lässt sich direkt eingeben. Umschalt + Mausrad über Schiene oder Griff ändert den Wert um einen Schritt.
Ein Doppelklick setzt den jeweiligen Bildbearbeitungsregler auf seinen Standardwert zurück (Horizont 0°, Perspektive 0). Mit dem Fokus auf dem Bild verschieben die Pfeiltasten den Ausschnitt um einen Pixel, mit Strg um fünf Pixel.
Umschalt + ← / → dreht das Bild um 0,1° nach links / rechts. Umschalt + ↑ / ↓ verbreitert
die obere / untere Bildkante. Enter übernimmt, Esc verwirft und F1 öffnet die Bedienhilfe.
„Ränder einpassen“ verkleinert den gewählten Ausschnitt, bis er vollständig im Bild liegt.
Die Vorher-Seite des Ergebnisvergleichs zeigt den ausgerichteten Ausschnitt. „Drehen“ dreht das dort angezeigte Eingabebild um
90° nach links oder rechts oder um 180°. Ein bestehender Beschnitt dreht mit.
Die App dreht vor dem Beschnitt und der Bearbeitung. Die Originaldatei bleibt
erhalten. Die Menüsprache folgt beim ersten Start der Systemsprache und
lässt sich im laufenden Fenster umschalten. Die Vergleichsansicht bleibt
mit Zoom und Reglerposition geöffnet.

„Zweites Bild“ unter der Eingabe steht für Fibo 2.0 Edit Turbo, FLUX.2 [klein]
4B, FLUX 3 Image Klein, Qwen Image Edit 2509 und 2511 einschließlich Nunchaku
sowie FireRed Image Edit 1.1 zur Verfügung. „Bild …“ lädt das zweite Bild in die Vorschau.
Es lässt sich separat beschneiden, drehen, ersetzen oder entfernen.
Bei einem Ordner gilt es für alle Eingabebilder. Im Prompt lässt sich etwa
beschreiben, welche Inhalte aus Bild 2 in Bild 1 übernommen werden sollen.
Für Fibo die Platzhalter `<image_1>` und `<image_2>` verwenden.

## Prompts und Presets

Im Menü „Presets“ setzt „Alle Einstellungen zurücksetzen …“ die Programmeinstellungen und die Auswahl für sämtliche Modelle und Berechnungsgeräte zurück. Nach der Bestätigung öffnet sich das Programmfenster mit den Startvorgaben. Eigene Presets, gespeicherte Prompts, Bilder und installierte Modelle bleiben erhalten.

Der vollständige Promptname steht in einer eigenen Zeile unter dem Menü „Prompt“, direkt über dem Textfeld. Lange Namen werden umgebrochen.
Das Menü enthält die mitgelieferten und eigenen Prompts sowie die Kategorien unter „Satzbausteine“. Ein Baustein hängt einen englischen Satz an den
Prompt an. Rechtsklick im Textfeld öffnet das Textmenü. „Prompt speichern …“
legt den eigenen Text in der gemeinsamen Promptliste ab.
„Allround“ ist der Standard für neue Einstellungen.
Die Modelle mit Texteingabe übernehmen beim Wechsel den aktuellen Prompt.
„Restaurieren und kolorieren 1“ und „Restaurieren und kolorieren 2“ stammen
aus den Beispielworkflows von Weird Wonderful AI Art. Der Modellname bei
einem Prompt kennzeichnet das dafür empfohlene Verfahren.

Unter „Presets“ lassen sich das Verfahren, der Prompt, die Varianten und
die zugehörigen Ausgabe- und Modelleinstellungen speichern. Eingabe und Ausgabeordner
bleiben beim Laden ausgewählt. Die GPU-Startvorgabe und „Standard“ im GPU-Modus
verwenden Fibo 2.0 Edit Turbo, „Allround“ und 4× ClearRealityV1.
„Detailrekonstruktion“ steht im selben Menü im GPU-Modus zur Auswahl und
verwendet bei denselben Einstellungen VOSR 2.0 als Upscaler.
Gespeicherte Einstellungen haben beim Start Vorrang.

Start berechnet und speichert das Ergebnis. Bei Verfahren mit Prompt unter
„Varianten pro Bild“ eine Zahl von 1 bis 100 eintippen oder mit den Pfeilen
einstellen. Bei einer Ordnerauswahl gilt die Anzahl für jedes Bild.
Beim Programmstart ist das Seed-Feld leer und die App wählt Zufallswerte.
Einen festen Seed für die laufende Sitzung eintippen,
mit „Letzten übernehmen“ aus dem zuletzt berechneten Ergebnis übernehmen
oder mit „Aus PNG übernehmen …“ aus den ComfyUI-Metadaten einer PNG-Datei
lesen. Bei mehreren Varianten zählt die App vom festen Seed aus pro Bild
jeweils um eins hoch. Während eines Auftrags lässt sich
der Prompt für den nächsten Auftrag bearbeiten. „Abbrechen“ beendet den
laufenden Auftrag. „Nach Bild stoppen“ beziehungsweise „Nach Variante
stoppen“ lässt das aktuelle Ergebnis fertig werden und ist verfügbar, solange
noch ein weiteres Bild oder eine weitere Variante folgt. Nach einem erfolgreich
abgeschlossenen Auftrag ertönt der Abschlusston.

## Verfahren und Hardware

- Fibo 2.0 Edit Turbo arbeitet mit vier Schritten und einer zum Bild passenden
  Arbeitsfläche um 1 MP. Modell und Textencoder benötigen zusätzlich 13,3 GB.
  Der Bilddecoder wird mit FLUX.2 geteilt. Die Fibo-Gewichte stehen unter
  CC BY-NC 4.0.
- FLUX.2 [klein] 4B skaliert das Bild proportional auf etwa 1 MP und arbeitet
  mit vier Schritten. Die Gewichte stehen unter Apache 2.0.
- Qwen Image Edit 2509 · Nunchaku INT4 skaliert proportional auf etwa 1 MP.
  Das Modell verwendet R32 mit vier integrierten Lightning-Schritten und
  CPU-Offload. Es braucht eine NVIDIA RTX 30 oder 40 mit einem Treiber für
  CUDA 13. Das Verfahren steht nur bei passender NVIDIA-Hardware zur Wahl.
- Qwen Image Edit 2509 und 2511 sind als Basisvariante und mit Lightning
  (vier Schritte) verfügbar. Im CPU-Modus stehen die Lightning-Varianten zur Wahl.
  In der Basisvariante verwendet 2509 20 Schritte, 2511 40 Schritte, jeweils
  mit CFG 4. Pro Modell teilen sich beide Varianten dieselbe Q4_K_M-Datei.
  Je Lightning-LoRA kommen rund 850 MB hinzu.
- FireRed Image Edit 1.1 bietet eine Basisvariante mit 40 Schritten bei
  CFG 4 und Lightning mit acht Schritten. Beide Varianten benötigen eine GPU und nutzen
  dieselbe Q4_K_M-Datei. Für Lightning kommen rund 850 MB für die LoRA hinzu.
  FireRed und die Qwen-Verfahren teilen sich Textencoder und VAE. Die GGUF-Verfahren
  wählen eine Arbeitsfläche um 1 MP. Ergänzte Ränder entfernt die App
  anschließend. Die Gewichte stehen unter Apache 2.0.
- Microsoft · Bringing Old Photos Back to Life restauriert mit bis zu
  2048 px an der langen Seite und liefert ein Ergebnis pro Bild. Es gibt
  separate Optionen für Kratzer und Gesichter. Die Gesichtsverbesserung
  lädt zusätzliche Dateien und nutzt Gesichtspunkte aus iBUG 300-W
  (nicht kommerziell).
- DDColor ModelScope, Paper, Artistic und Tiny sowie DeOldify Stable und Artistic
  kolorieren auf der CPU. Sie kombinieren die geschätzten Farben mit der
  Helligkeitsstruktur des Originals. ONNX Runtime wählt die CPU-Threadzahl.
  „Ohne Nachskalierung“ ist voreingestellt.

Unter „Berechnung“ NVIDIA, CPU oder AMD (ROCm) wählen. Ein Wechsel gilt
nach einem Neustart. Die App merkt sich Verfahren und Skalierung getrennt für
CPU und GPU. Der CPU-Standard ist Microsoft · Bringing Old Photos Back to Life
mit „Ohne Nachskalierung“. Bei einem NVIDIA-Startfehler bietet die App für
geeignete Verfahren an, denselben Auftrag in dieser Sitzung auf der CPU
fortzusetzen. Bei den Edit-Modellen stehen Fibo 2.0 Edit Turbo, FLUX.2 [klein] 4B
und die beiden Qwen-Lightning-Varianten mit je vier Schritten zur Wahl.
Auch diese Modelle können auf der CPU sehr lange laufen
und viel Arbeitsspeicher beanspruchen. Auch KI-Upscaling benötigt Rechenzeit.
Bei GPU-Verfahren hängt die Eignung für 8 GB VRAM von Modell, Bild sowie
verfügbarem Grafik- und Arbeitsspeicher ab.

AMD (ROCm) ist experimentell. Die App verwendet das offizielle portable
ComfyUI-Paket v0.45.0 für AMD mit ROCm 7.2 und prüft bei der Einrichtung einen
GPU-Rechenvorgang. Vorausgesetzt sind Windows 11, eine unterstützte Radeon
und ein passender Treiber. Die GPU-Prüfung bestätigt die Funktion der Laufzeit. Die
Modellkompatibilität hängt auch von der Karte und den verwendeten Operationen ab.
Die Kompatibilitätsliste steht unter
https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/windows/windows_compatibility.html

## Ausgabe und Vorschau

„Unterordner im Eingabeordner verwenden“ ist voreingestellt. Das Ziel ist
der Ordner output neben dem gewählten Einzelbild oder im gewählten
Eingabeordner. Eine neue Eingabe ändert das Ziel entsprechend.
„Auswählen …“ wechselt zu einem eigenen Ausgabeordner. Die Ergebnisse
landen direkt dort. Der eigene Pfad und der Modus werden getrennt gespeichert.

„Zielgröße“ zeigt die berechneten Maße für das aktuelle Bild. 1080, 1440, 2160 und
4320 px bezeichnen die Bildhöhe (bei 16:9 ergeben 4320 px Höhe 7680 × 4320 px). „Lange Seite“ und „Kurze Seite“
verwenden eine eingegebene Seitenlänge. Die App hält das Seitenverhältnis.
„Ohne Nachskalierung“ speichert in Arbeitsauflösung. „Nur skalieren“
arbeitet mit dem Eingabebild. KI-Upscaling wird beim Vergrößern verwendet.
Real-ESRGAN 2×/4× Plus wählt das passende Modell für die Skalierung. Lanczos passt auf die exakte
Zielgröße an. Die GPU-Voreinstellung für Restaurierung ist Fibo 2.0 Edit Turbo
mit 2160 px Bildhöhe und 4× ClearRealityV1. „Nur skalieren“ verwendet
als eigene Vorgabe 2160 px Bildhöhe und 4× Nomos2 HQ MoSR.
Im Upscaler-Menü steht Lanczos zuerst. Die Modelle folgen nach Architektur, beginnend mit ESRGAN und DAT. Die Tooltips beschreiben geeignete Motive und typische Bildeffekte.
4× FaceUpDAT eignet sich für Porträts mit guter Ausgangsqualität, 4× NomosUni SPAN MultiJPG für JPEG-komprimiertes und bereits skaliertes Material. Die generativen Upscaler stehen am Ende der Liste und werden bei Bedarf geladen.
Real-ESRGAN 4× Plus Anime 6B und 4× AnimeSharp sind für Zeichnungen und Illustrationen
gedacht. Alle klassischen Upscaler sind unter `models/upscale_models` im Paket enthalten, einschließlich beider Real-ESRGAN-Größen. Ihre Gewichte werden beim ersten Prüfen lokal erkannt. Die Verarbeitungslaufzeit wird bei Bedarf eingerichtet.

Die Vorschau zeigt die gespeicherte Datei. Die Trennlinie mit der linken Maustaste ziehen, um Vorher und Nachher zu vergleichen.
Nach einem Klick ins Vorschaubild lässt sich die Trennlinie auch mit ← und → verschieben.
Ein Doppelklick auf den runden Griff setzt die Trennlinie auf 50 %. Ein Doppelklick ins übrige Bild passt die Ansicht ein.
Das Mausrad zoomt. Ziehen mit gedrückter Mitteltaste verschiebt die vergrößerte Ansicht.
„100 %“ oder Strg+1 zeigt das Ergebnis in Pixelgröße, vor dem ersten Ergebnis
die Eingabe. Esc und Strg+0 passen die Ansicht ein. Unter „Ergebnisse“ mit
„Zurück“, „Weiter“ oder Bild auf und Bild ab durch fertige Bilder und Varianten
blättern. Bei Varianten derselben Eingabe mit gleichem Beschnitt und gleicher Drehung bleiben
Zoom und Bildausschnitt erhalten. "Ergebnis weiterbearbeiten" übernimmt
das angezeigte Ergebnis als Eingabebild.
Der Status zeigt den Verarbeitungsschritt, das verwendete Gerät und die
verstrichene Zeit pro Ergebnis.

Beim ersten Start öffnet RestoRenate Harry Houdini aus dem Ordner `test`. Für Houdini ist der Prompt „Restaurieren und kolorieren 1“ vorausgewählt. Beim CPU-Start mit Microsoft-Restaurierung ist die Kolorierung mit DDColor-ModelScope aktiviert. Der Ordner enthält 30 historische Aufnahmen. Sortiere nach Dateinamen für die chronologische Reihenfolge. Bei gleichem Jahr folgt der Name. `CREDITS.md` enthält die Datierungen, Quellen und Rechteangaben in derselben Reihenfolge.
Die Bildauswahl startet dort und merkt sich danach deinen zuletzt gewählten Eingabeordner.
„Vergleich speichern“ über der Bildansicht speichert das ganze Bild mit der aktuellen
Position der Trennlinie in Ergebnisauflösung und im gewählten Ausgabeformat. Die Trennlinie und die Beschriftungen „Vorher“ und „Nachher“ werden mitgespeichert. Ein aktiver
Vorschau-Look wird rechts angewendet. Die Datei erhält den Zusatz `_Comparison`.

„Kopie exportieren …“ rechts über der Bildansicht speichert das ausgewählte Ergebnis in voller Auflösung. Im Speicherdialog lassen sich Dateiname, Zielordner und Format wählen. Für eine Kopie mit LUT zuerst die LUT-Variante speichern und auswählen. Die Formatwahl für weitere Bearbeitungen bleibt erhalten. Für die Kopie gelten dieselben Metadatenregeln wie für die reguläre Ausgabe.

PNG ist voreingestellt. JPEG 90, JPEG 95 und AVIF (Qualität 60, AOM-Speed 6)
verwenden 4:4:4. WebP Standard verwendet Qualität 75 und Methode 4, WebP
verlustfrei Methode 6. TIFF verwendet 8-Bit-RGB und LZW-Kompression. JPEG,
TIFF, AVIF und WebP übernehmen geeignete Original-EXIF-Daten und enthalten
das sRGB-Profil der Ausgabe, die aktualisierte Ausrichtung und Bildgröße
sowie die Bearbeitungseinstellungen in XMP-restorenate:Settings.
PNG enthält bei ComfyUI-Bearbeitung Prompt und Workflow. Beim erneuten
Ausführen in ComfyUI können Eingabeaufbereitung und Randbehandlung abweichen.
Bei Kolorierung mit KI-Upscaling beschreibt der Workflow das Upscaling mit
dem bereits kolorierten Bild als Eingabe.

Dateinamen enthalten Eingabename, fortlaufende Nummer und die verwendeten
Modelle. Die Nummer läuft pro Eingabename und Ausgabeordner über die
Ausgabeformate und Verfahren hinweg. Beispiel: Bild_01_Fibo-2.0_Nomos2-MoSR.png.
Die Basisvarianten heißen im Dateinamen `Qwen-2509`, `Qwen-2511` und
`FireRed-1.1`. Lightning ergänzt bei Qwen `-4step` und bei FireRed
`-8step`. Qwen 2509 mit Nunchaku verwendet `Qwen-2509-Nunchaku`.

## Downloads und Verlauf

Vor dem Start nennt die App die fehlenden Komponenten und fragt, ob sie diese vorbereiten soll.
„Modelle vorab laden …“ neben „Verfahren“ richtet mehrere Verfahren und Upscaler
in einem Durchgang ein. Vollständig vorhandene, mitgelieferte Upscaler sind angehakt und ausgegraut. Fehlende lassen sich auswählen. Die Lizenzangabe öffnet die Quelle zum Modell. Lightning-LoRAs stehen unter ihrem Basismodell.
Gemeinsame Dateien werden einmal geladen. Während des Downloads stehen
bereits einsatzbereite Verfahren zur Verfügung. Die Einrichtung einer Laufzeit
wartet auf die laufende Bearbeitung. Das Fenster „Modelldownloads“ zeigt den
Fortschritt und lässt sich ausblenden. Ein Abbruch erhält fortsetzbare
Downloads. Nach der Einrichtung läuft die Verarbeitung lokal und offline.

NVIDIA und CPU teilen sich das portable ComfyUI v0.44.0. AMD verwendet das
separate v0.45.0-Archiv. Die Modelldateien werden gemeinsam genutzt. Bei einem
fehlgeschlagenen Download kann das passende ComfyUI-Archiv manuell unter
downloads abgelegt werden. RestoRenate prüft es vor dem Entpacken. Quellen
und Lizenzen stehen in THIRD_PARTY_NOTICES.md.

logs/jobs.jsonl verknüpft die Ergebnisse, Beschnitte und Drehungen mit ihrer
Eingabe. Bei erneuter Auswahl eines Bilds oder Ordners lädt die App
dessen verfügbare Ergebnisse. „Verlauf löschen …“ entfernt diese Zuordnung
nach Bestätigung. Die exportierten Bilder bleiben auf der Festplatte.
Technische Logs werden ab 2 MiB rotiert und beim Start nach 24 Stunden ohne Änderung
bereinigt. logs/backend.log enthält auch die verwendete CPU-Threadzahl.
RESTORENATE_CPU_THREADS setzt für Vergleiche eine feste Threadzahl.

## Neu in 1.2

FLUX 3 Image Klein INT8 arbeitet in 16 Schritten mit einem lokalen
Prompt-Umschreiber. Das Modell ist in den GPU-Modi über „Modelle vorab laden …“
verfügbar. Quellen und Lizenz stehen in `THIRD_PARTY_NOTICES.md`.

## Neu in 1.1

Bild 2 kann unabhängig beschnitten und gedreht werden. Den Ausgabeausschnitt bestimmt Bild 1. Zwei Montage-Presets und zusätzliche Satzbausteine stehen im Prompt-Menü bereit.

50 StereoFine-LUTs stehen zur Auswahl. **C** zeigt den Look rechts an, **C** mit Links/Rechts wählt den Look und **C** mit Hoch/Runter ändert seine Stärke. Umschalt + Mausrad über Schiene oder Griff ändert die LUT-Stärke um 5 Prozentpunkte. Ein Doppelklick setzt den Bildbearbeitungsregler für die LUT-Stärke auf seinen Standardwert von 100 % zurück. **LUT anwenden** nimmt den Look in den nächsten Modelllauf auf. **Variante mit LUT speichern** speichert die gewählte Eingabe oder das Ergebnis als neue Datei mit Folgenummer. **F1** öffnet die Bedienhilfe.

JPEG, TIFF, AVIF und WebP übernehmen geeignete Original-EXIF-Daten und speichern die RestoRenate-Einstellungen in XMP. PNG verwendet die Prompt- und Workflow-Metadaten von ComfyUI. Die Quellen und Lizenzen sind unter assets/luts/CREDITS.md dokumentiert.
