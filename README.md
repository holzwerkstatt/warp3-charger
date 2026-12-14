# WARP3 Charger für Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

Inoffizielle Home-Assistant-Integration für die Wallbox **Tinkerforge WARP3
Charger**. Sie liest den Zustand der Wallbox über MQTT und kann sie bedienen:
Lademodus, Ladestrom, Ladelimits, Eco-Ladeplan, Start und Stopp.

*English: unofficial Home Assistant integration for the Tinkerforge WARP3
Charger wallbox, using the wallbox's MQTT interface (read and control). Not
affiliated with Tinkerforge. Use at your own risk, no warranty, no support.
Entity names follow the Home Assistant language (English, German, French,
Spanish), state texts are in German.*

Die englische, französische und spanische Fassung sind KI-generierte
Übersetzungen dieser Dokumentation.

## ⚠️ Nutzung auf eigene Gefahr

Dies ist ein privates Hobbyprojekt. Es steht in keiner Verbindung zur
Tinkerforge GmbH und wird von ihr weder unterstützt noch geprüft.

* **Keine Gewährleistung, keine Haftung.** Die Software wird ohne jede
  Zusicherung bereitgestellt. Für Schäden an Fahrzeug, Wallbox oder
  Hausinstallation, für Kosten, falsche Werte oder Folgen daraus haftet der
  Autor nicht.
* **Die Integration steuert Ladevorgänge mit bis zu 22 kW.** Sie ist keine
  Schutzeinrichtung. Absicherung, Leitungsschutz und Lastmanagement müssen
  unabhängig von Home Assistant korrekt ausgelegt sein.
* **Sie ändert Einstellungen der Wallbox dauerhaft.** Mehrere Schalter und
  Regler schreiben in die Konfiguration der Wallbox (Flash-Speicher), zum
  Beispiel „Globales Strom-Limit", „Power Manager aktiv" oder
  „Benutzerfreigabe". Eine Automation, die solche Werte laufend ändert, nutzt
  den Speicher ab.
* **Freigaben können das Laden für jeden freischalten oder sperren.**
  „Benutzerfreigabe", „Lastmanagement-Freigabe" und „Externe Freigabe"
  greifen in die Ladefreigabe der Wallbox ein. Wer nicht weiß, was sie tun,
  lässt sie unverändert.
* **Kaum erprobt.** Die Integration ist für alle WARP3-Varianten ausgelegt
  (Smart und Pro, 11 kW und 22 kW), betrieben wurde sie aber nur mit einer
  WARP3 Charger Smart 22 kW ohne Zähler. Die Unterstützung für Wallboxen mit
  Zähler und für 11-kW-Modelle ist nach der Dokumentation gebaut und nur mit
  nachgebildeten Daten getestet.
* **Zugangsdaten.** Benutzername und Passwort des MQTT-Brokers liegen
  unverschlüsselt in der Konfiguration von Home Assistant.

Wenn du damit nicht einverstanden bist, installiere die Integration nicht.

### Kein Support

Es gibt keinen Anspruch auf Hilfe, Fehlerbehebung oder Weiterentwicklung.
Fehlermeldungen und Fragen auf GitHub lese ich nur gelegentlich und
beantworte sie nicht zuverlässig. Wer etwas braucht, darf den Code gemäß
Lizenz selbst anpassen.

## Voraussetzungen

* Home Assistant 2025.3 oder neuer; das Icon der Integration erscheint ab 2026.3
* Ein MQTT-Broker im Netzwerk (zum Beispiel das Add-on „Mosquitto broker")
* WARP3 Charger mit aktivierter MQTT-Schnittstelle

Die Integration bringt einen eigenen MQTT-Client mit. Die MQTT-Integration
von Home Assistant wird nicht benötigt und nicht verwendet.

### Wallbox einrichten

In der Weboberfläche der Wallbox unter **Schnittstellen → MQTT**:

1. MQTT aktivieren und Adresse, Port und Zugangsdaten des Brokers eintragen.
2. Das **Topic-Präfix** muss die Form `<Präfix>/<UID>` haben. Die Vorgabe der
   Wallbox ist `warp3/<UID>`, zum Beispiel `warp3/X1y`. Die UID steht in der
   Weboberfläche der Wallbox und auf dem Typenschild.
3. Soll Home Assistant die Wallbox bedienen, darf „Nur lesen" nicht aktiv
   sein.
4. Speichern und die Wallbox neu starten.

## Installation

Mit der Installation bestätigst du, den Abschnitt „Nutzung auf eigene Gefahr"
gelesen zu haben.

1. In HACS nach „WARP3 Charger" suchen und herunterladen.

   Findet HACS die Integration nicht: dieses Repository als
   benutzerdefiniertes Repository vom Typ „Integration" hinzufügen und dann
   herunterladen. Ohne HACS: den Ordner `custom_components/warp3_charger` aus
   diesem Repository nach `<config>/custom_components/warp3_charger` kopieren.
   `<config>` ist der Ordner, in dem `configuration.yaml` liegt.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen →
   „WARP3 Charger".

| Feld | Bedeutung |
|---|---|
| Name | Name des Geräts in Home Assistant. Daraus entstehen die Entitäts-IDs; mit der Vorgabe „WARP3 Charger" passen die Beispiel-Dashboards ohne Änderung. |
| UID | UID der Wallbox, der zweite Teil des Topic-Präfixes |
| MQTT Topic Prefix | erster Teil des Topic-Präfixes, Vorgabe `warp3` |
| MQTT Broker Host/IP, Port | Adresse des Brokers |
| MQTT Benutzername, Passwort | nur wenn der Broker eine Anmeldung verlangt |

Erscheinen nach 30 Sekunden keine Werte, steht im Log von Home Assistant ein
Hinweis mit dem erwarteten Topic.

**Broker-Daten später ändern:** Einstellungen → Geräte & Dienste → WARP3
Charger → ⋮ → **Neu konfigurieren**. Bleibt das Passwort leer, gilt das
gespeicherte weiter.

## Was die Integration bietet

| Art | Entitäten |
|---|---|
| Auswahl | Lademodus, Standard-Lademodus, Standard-Ladedauer, aktuelle Ladedauer, Abfahrt des Eco-Ladeplans |
| Schalter | Externe Freigabe, Autostart, Lastmanagement-Freigabe, Benutzerfreigabe, PV-Überschuss-Laden, Eco-Modus, 3-phasig laden, Eco-Ladeplan, Ladezeitlimit |
| Zahlen | externes und globales Strom-Limit, Ziel-Netzbezug, garantierte Eco-Leistung, Energielimits, Ladedauern, Ladedauer des Eco-Ladeplans |
| Tasten | Laden starten, Laden stoppen, externe Begrenzung aufheben, Ladeplan und Energielimit deaktivieren |
| Zeit | Abfahrtszeit des Eco-Ladeplans |
| Sensoren | Status (IEC, Laderegler, Schütz, Fehler), Lademodus, Leistung und Energie sowie Leistung, Strom und Spannung je Phase (nur mit Zähler), Stromgrenzen, Phasen, Netzanschlussleistung, PV-Überschuss, Ladelimits, Ladevorgänge, Diagnosewerte |

Solange der MQTT-Broker nicht erreichbar ist, sind alle Entitäten „nicht
verfügbar".

### Lademodi

Welche Lademodi eine Wallbox anbietet, hängt von ihrer Einstellung ab (PV-
Überschussladen, Eco). Die Auswahl in Home Assistant zeigt genau die Modi,
die die Wallbox meldet:

| auf der Wallbox aktiv | angebotene Modi |
|---|---|
| weder PV-Überschuss noch Eco | Aus, Schnell |
| PV-Überschuss | Aus, PV, Min+PV, Schnell |
| Eco | Aus, Eco, Eco+Min, Schnell |
| PV-Überschuss und Eco | Aus, PV, Eco+PV, Schnell |

### Hinweise zur Bedienung

* **Laden stoppen** wirkt nur, solange ein Fahrzeug angeschlossen ist. Als
  dauerhafter Hauptschalter eignet sich der Lademodus „Aus".
* **Strom-Limits:** 0 A sperrt das Laden, sonst sind mindestens 6 A nötig;
  Werte dazwischen werden auf 6 A angehoben. Die Obergrenze der Regler ist
  der Strom, auf den die Wallbox eingestellt ist (16 A bei 11 kW, bis 32 A
  bei 22 kW). Das globale Limit wird in der
  Wallbox gespeichert, das externe nicht. Für Automationen ist das externe
  Limit gedacht; es wirkt nur, wenn „Externe Freigabe" eingeschaltet ist.
* **Einstellungen der Wallbox:** „PV-Überschuss-Laden aktiv", „Eco-Modus
  aktiv", „Ziel Netzbezug", „Garantierte Eco-Leistung" und
  „Standard-Lademodus" schreiben in die Konfiguration der Wallbox. Ob die
  Wallbox sie sofort oder erst nach einem Neustart übernimmt, sagt die
  Dokumentation nicht; im Zweifel die Wallbox neu starten.
* **3-phasig laden** wirkt nur, wenn die Phasenumschaltung der Wallbox auf
  „externe Steuerung" steht.
* **Eco-Ladeplan aktiv** schaltet nur den Ladeplan ein oder aus. Er wirkt in
  einem Eco-Lademodus. Den Lademodus wählst du selbst unter „Lademodus".
* **Geschrieben wird nur, was du änderst.** Hat die Wallbox eine Einstellung
  (z. B. den Eco-Ladeplan) noch nicht gemeldet, meldet Home Assistant einen
  Fehler, statt Standardwerte zu schreiben.
* **Leistung und Energie** liefert nur eine Wallbox mit Zähler (WARP3 Pro
  oder nachgerüstet). Dann erscheinen zusätzlich Sensoren für Leistung, Strom
  und Spannung je Phase. Bei der WARP3 Smart bleiben Leistung und Energie
  „unbekannt", und die Phasen-Sensoren werden nicht angelegt.
* **Schütz, DC-Fehler, Abschalteingang, CP-Trennung** lesen die Signale des
  Ladecontrollers nach der Belegung von WARP3 und WARP4. Auf älterer
  Hardware bleiben sie „unbekannt".

## Dashboards

Im Ordner [`dashboards`](dashboards) liegen zwei Beispiele für Lovelace:

* `warp3_dashboard.yaml`: eigenes Dashboard mit vollständiger Ansicht
* `warp3_ansicht.yaml`: eine einzelne Ansicht zum Einfügen in ein vorhandenes
  Dashboard

Beide verwenden die Entitäts-IDs, die mit dem Gerätenamen „WARP3 Charger"
entstehen (`sensor.warp3_charger_…`), und zwar die deutschen. Bei einem anderen
Namen den Präfix per Suchen und Ersetzen anpassen. Ist Home Assistant beim
Einrichten auf eine andere Sprache gestellt, heißen neue Entitäten in dieser
Sprache, dann die IDs im Dashboard entsprechend anpassen.

## Fehlersuche

| Symptom | Ursache / Abhilfe |
|---|---|
| Einrichtung meldet „Verbindung zum MQTT Broker fehlgeschlagen" | Adresse, Port oder Zugangsdaten des Brokers stimmen nicht |
| Integration lädt, aber alle Werte bleiben „unbekannt" | Topic-Präfix oder UID stimmen nicht mit der Wallbox überein; MQTT an der Wallbox nicht aktiv |
| Schalten hat keine Wirkung | MQTT an der Wallbox steht auf „Nur lesen"; oder die Einstellung braucht einen Neustart der Wallbox |
| Meldung „Keine Verbindung zum MQTT-Broker" beim Schalten | Der Broker ist nicht erreichbar; der Befehl wurde nicht gesendet |
| Meldung „Die Wallbox hat ihre Einstellungen … noch nicht gesendet" | Kurz nach dem Start von Home Assistant; einen Moment warten und erneut versuchen |
| Lademodus lässt sich nicht wählen | Die Wallbox bietet ihn nicht an (PV-Überschuss oder Eco nicht aktiv) |
| Alle Entitäten „nicht verfügbar" | Der MQTT-Broker ist nicht erreichbar |

Ausführliches Log in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.warp3_charger: debug
```

## Bekannte Einschränkungen

* Die Namen der Entitäten folgen der Sprache von Home Assistant (Deutsch,
  Englisch, Französisch, Spanisch). Zustandstexte und Auswahl-Optionen sind
  deutsch.
* Die Integration erkennt nicht, ob die Wallbox selbst noch am Broker hängt.
  Fällt die Wallbox aus, bleiben die letzten Werte stehen.
* Zwei Zähler, die sich jede Sekunde ändern („Laufzeit", „Zeit seit
  Statuswechsel"), sind ab Werk deaktiviert.
* Einige Funktionen nutzen Themen, die in der API-Dokumentation von
  Tinkerforge nicht beschrieben sind und sich mit einer neuen Firmware
  ändern können: der Eco-Ladeplan (`eco/charge_plan`), die Liste der
  angebotenen Lademodi (`charge_manager/supported_charge_modes`) sowie
  Netzanschlussleistung und PV-Überschuss
  (`power_manager/low_level_state`).
* Die Tests laufen gegen einen nachgebildeten Broker mit den Daten einer
  WARP3 Charger Smart (Firmware 2.9).

## Tests

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

Die Tests starten eine Home-Assistant-Testinstanz und ersetzen den
MQTT-Client durch eine Attrappe. Sie ersetzen keinen Test an echter Hardware.

## Herkunft und Lizenz

Eigene Umsetzung auf Grundlage der öffentlichen API-Dokumentation der
WARP Charger (<https://docs.warp-charger.com>), abgeglichen mit deren Stand
vom 8. November 2026.

Lizenz: MIT, siehe [LICENSE](LICENSE). WARP und Tinkerforge sind Marken der
Tinkerforge GmbH.
