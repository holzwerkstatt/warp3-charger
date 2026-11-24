# Änderungen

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
