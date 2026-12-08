# Hinweise für Claude

Home-Assistant-Integration für die WARP3-Wallbox (HACS). Öffentliches Repo: nichts aus privaten Repos übernehmen.

## Prüfen statt raten

- Aussagen wie „geht“, „behoben“, „gilt überall“ nur mit Beleg: Befehl und Ergebnis, Test oder Datei:Zeile.
  Was nicht geprüft ist, ausdrücklich „nicht geprüft“ nennen.
- Fehlendes nachschlagen (Code, Git-Historie, API-Doku der Wallbox) oder fragen, nie erfinden: keine geratenen
  Ersatzwerte, keine erfundenen Texte, keine Behauptungen in Commit-Nachrichten oder PRs, die der Diff nicht belegt.
- **Auf die Wallbox wird nur geschrieben, was der Nutzer geändert hat**, auf einer Kopie dessen, was die Wallbox
  gemeldet hat. Fehlt der gemeldete Zustand, wird mit `config_missing(...)` abgebrochen – nie mit Standardwerten
  aufgefüllt.
- Ein Fehlermuster überall beheben: alle Fundstellen suchen (z. B. `grep -n async_publish`), nicht nur die
  offensichtliche, und die Regel mit einem Test festhalten.
- Vor jedem Commit laufen die Tests (Git-Hook `.githooks/pre-commit`). Einmal je Klon einrichten:
  `git config core.hooksPath .githooks` und
  `python3.13 -m venv .venv && .venv/bin/pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"`.
  Kein `--no-verify`.
- Vor jedem Merge `/code-review` anbieten und nur mit grünen Prüfungen mergen. Releases und Antworten an HACS
  nur nach Freigabe durch den Nutzer.
- PRs füllen „Geprüft“ und „Nicht geprüft“ aus (`.github/pull_request_template.md`). `main` ist geschützt: Mergen nur mit grünen Prüfungen.
