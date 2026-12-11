# Änderungen

## Unveröffentlicht

* Beim Beenden von Home Assistant wird die MQTT-Verbindung jetzt getrennt. Bisher lief sie weiter und schrieb bis zum Ende des Prozesses für jede Nachricht „Event loop is closed“ ins Log (#12).

## 3.4.1

* README: Links zu den Übersetzungen (English, Français, Español) stehen jetzt direkt unter dem Titel. Am Code hat sich nichts geändert.

## 3.4.0

* Befehle, die nicht gesendet werden können (keine Verbindung zum Broker, Einstellungen der Wallbox noch nicht empfangen), melden jetzt einen Fehler in Home Assistant, statt stillschweigend zu verschwinden.
* Entitäten schreiben ihren Zustand nur noch, wenn er sich geändert hat. Die Wallbox sendet einige Werte jede Sekunde; das entlastet Home Assistant deutlich.
* „Lädt“ ist auch im IEC-Zustand D (Laden mit Belüftung) an.
* Modell und Firmware im Gerät werden nachgetragen, sobald die Wallbox sie meldet.
* MQTT-Broker: Passwort wird verdeckt eingegeben; Adresse, Port und Zugangsdaten lassen sich über „Neu konfigurieren“ ändern.
* Broker-Benutzername und erste MQTT-Nachrichten stehen nur noch im Debug-Log.
* Eigenes Icon (ab Home Assistant 2026.3), Dokumentation auch auf Englisch, Französisch und Spanisch (KI-generierte Übersetzungen), automatische Prüfungen (HACS, hassfest, Tests).
* Das Repository heißt jetzt `warp3-charger`.

## 3.3.0

Alle WARP3-Varianten:

* Wallboxen mit Zähler (WARP3 Pro): Leistung und Energie kommen aus der aktuellen Zähler-API; zusätzlich Leistung, Strom und Spannung je Phase. Die veraltete Zähler-API dient nur noch als Rückfall.
* Die Obergrenze der Strom-Regler richtet sich nach der Wallbox (16 A bei 11 kW) statt fest 32 A.

## 3.2.0

Abgleich mit der API-Dokumentation von Tinkerforge (Stand 8. November 2026):

* Schütz-Status der WARP3 wird als Bitmaske gelesen („Offen", „Geschlossen (1-phasig)", „Geschlossen (3-phasig)", „Fehler") statt „Unbekannt (27)".
* Die Binärsensoren „GPIO Eingang", „GPIO Ausgang", „Relais" und „Motorfehler" folgten der Belegung der WARP1 und zeigten auf der WARP3 andere Signale. Sie sind ersetzt durch „Schütz L1+N", „Schütz L2+L3", „DC-Fehler", „Abschalteingang" und „CP-Trennung".
* Der Schalter „Power Manager aktiv" ist entfernt: Das Feld ist laut Dokumentation veraltet und wird von der Wallbox selbst gesetzt. Der Binärsensor bleibt.

## 3.1.0

Abgleich mit den Daten einer WARP3 Charger Smart (Firmware 2.9):

* Lademodi richten sich nach dem, was die Wallbox anbietet (vorher fest „Aus, PV, Eco+PV, Schnell"); Modus 3 wird als „Min+PV" angezeigt, nicht mehr als „Eco+PV".
* Leistung und Energie werden aus `meter/values` richtig gelesen (vorher immer leer).
* Phasen, Netzanschlussleistung und PV-Überschuss kommen aus den Themen, die die Wallbox dafür wirklich sendet (vorher immer leer).
* Aktuelle Lade- und Energielimits werden aus `charge_limits/active_limits` gelesen; das Energielimit wird auf das richtige Thema geschrieben.
* „Externe Begrenzung aufheben" setzt 32 A statt eines ungültigen Werts.
* Strom-Limits zwischen 0 und 6 A werden auf 6 A angehoben.
* Standard-Ladedauer und Standard-Energielimit schreiben die vollständige Einstellung zurück.
* „Eco-Ladeplan aktiv" wählt einen Eco-Lademodus, den die Wallbox anbietet.
* Entitäten sind „nicht verfügbar", solange der MQTT-Broker nicht erreichbar ist.
* Ein fehlgeschlagener Verbindungsaufbau hinterlässt keinen weiterlaufenden MQTT-Client mehr.
* Unveränderte Meldungen der Wallbox lösen keine Aktualisierung aller Entitäten mehr aus.
* IEC-Status 1 heißt „Verbunden" (vorher „Bereit"), Status 3 „Lädt (mit Belüftung)".
* Diagnosewerte sind als solche markiert; „Laufzeit" und „Zeit seit Statuswechsel" sind ab Werk deaktiviert.
* Benötigt `paho-mqtt` ab Version 2.
* Automatische Tests; Beispiel-Dashboard korrigiert.

## 3.0.0

* Ausgangsstand.
