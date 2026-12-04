# simplewbs

Projektstrukturplan (WBS), AP-Liste mit Terminplanung und Gantt-Diagramm – als offline-fähige Browser-App.

**App öffnen:** https://app-laden.github.io/simplewbs/

- Läuft auf iPad/iPhone, Android, Mac und Windows; installierbar als Web-App.
- Alle Eingaben bleiben auf dem eigenen Gerät. Speichern als offene JSON-Datei (`.wbs.json`).
- Bedienung, Installation, Datenschutz und Haftungsausschluss stehen in der App unter **?**.

Private, kostenlose App ohne Werbung. Kontakt und Rückmeldungen: https://github.com/app-laden

## Aufbau

| Datei | Zweck |
|---|---|
| `index.html` | die komplette App (HTML, CSS, JavaScript) |
| `sw.js` | Service Worker für Offline-Betrieb und Updates |
| `manifest.webmanifest`, `icon-*.png` | Installation als Web-App |
| `jspdf.umd.min.js` | PDF-Export (jsPDF, MIT-Lizenz, siehe `THIRD-PARTY-LICENSES.txt`) |
| `tools/` | Testskripte für die Entwicklung (nicht Teil der App) |

Neue Version: `VERSION` in `index.html` **und** `sw.js` gleich erhöhen.
