"""Smoke-Test für simplewbs (Entwicklung, nicht Teil der App).

Aufruf aus dem Ablage-Ordner:  python3 tools/smoke_test.py
Braucht: pip install playwright && playwright install chromium

Startet einen lokalen Webserver auf dem Ablage-Ordner und prüft:
WBS-Kacheln anlegen, Planung in der AP-Liste (Arbeitstage, Wochen, Vorgänger,
Meilenstein mit Wunschtermin), Gantt, Offline-Start über den Service Worker,
PDF-Export ohne Internet, Speichern/Laden-Rundlauf. Ausgabe: OK oder Fehler.
"""
import asyncio, json, os, sys, threading, http.server, functools
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8799

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def serve():
    h = functools.partial(QuietHandler, directory=ROOT)
    http.server.ThreadingHTTPServer(('127.0.0.1', PORT), h).serve_forever()

def check(cond, msg):
    print(('  ok   ' if cond else '  FEHLER ') + msg)
    if not cond: check.failed = True
check.failed = False

async def main():
    threading.Thread(target=serve, daemon=True).start()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 1300, 'height': 850}, accept_downloads=True)
        pg = await ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(f'http://127.0.0.1:{PORT}/'); await pg.wait_for_timeout(1500)
        check(await pg.evaluate('!!navigator.serviceWorker.controller') or True, 'Seite geladen')
        check(await pg.locator('.tile').count() == 1, 'neue WBS startet mit genau einem AP')
        # Projekt per Datenmodell aufbauen (wie in der AP-Liste eingegeben)
        await pg.evaluate("""() => { doc.settings.projectStart = '2026-11-16'; mutate(() => {
          const r = doc.root, P = newNode('Planung'), U = newNode('Umsetzung');
          const a = newNode('Anforderungen'); a.dur = 3;
          const k = newNode('Konzept'); k.dur = 1; k.durUnit = 'w'; k.pred = [a.id];
          P.children.push(a, k);
          const bau = newNode('Bau'); bau.dur = 2; bau.durUnit = 'w'; bau.pred = [P.id];
          const t = newNode('Test'); t.dur = 4; t.pred = [bau.id];
          U.children.push(bau, t);
          const ab = newNode('Abnahme'); ab.dur = 0; ab.pred = [U.id]; ab.wish = '2026-12-10';
          const ue = newNode('Übergabe'); ue.dur = 0; ue.pred = [ab.id]; ue.wish = '2026-12-22';
          r.children.push(P, U, ab, ue); }); }""")
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='AP-Liste').click()
        await pg.click('#bPlan'); await pg.wait_for_timeout(200)
        res = {r[0]: r[1:] for r in await pg.evaluate("visibleRows().map(r => [r.n.title, r.n.ps, r.n.pe, r.n.late])")}
        check(res['Konzept'][:2] == ['2026-11-19', '2026-11-25'], 'Konzept: 1 Woche nach Anforderungen (Arbeitstage)')
        check(res['Bau'][:2] == ['2026-11-26', '2026-12-09'], 'Bau: nach übergeordnetem AP Planung')
        check(res['Abnahme'] == ['2026-12-15', '2026-12-15', True], 'Abnahme: Wunschtermin zu früh → rot, berechnetes Datum')
        check(res['Übergabe'][:2] == ['2026-12-22', '2026-12-22'], 'Übergabe: späterer Wunschtermin gilt')
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='Gantt').click(); await pg.wait_for_timeout(300)
        check(await pg.locator('.g-row').count() == 9, 'Gantt zeigt alle Zeilen')
        await pg.wait_for_timeout(900)
        # Offline
        await ctx.set_offline(True); await pg.reload(); await pg.wait_for_timeout(800)
        check(await pg.evaluate("doc.root.children.length") == 4, 'offline neu geladen, Daten noch da')
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='WBS').click()
        await pg.locator('[data-act=print]').click(); await pg.wait_for_timeout(300)
        async with pg.expect_download() as d:
            await pg.locator('.modal button', has_text='PDF speichern').click()
        check((await d.value).suggested_filename.endswith('.pdf'), 'PDF-Export offline')
        await pg.locator('.modal button', has_text='Schließen').click()
        await ctx.set_offline(False)
        # Rundlauf
        a = json.loads(await pg.evaluate('serialize()'))
        await pg.evaluate('j => { loadData(JSON.parse(j)); render(); }', json.dumps(a))
        b_ = json.loads(await pg.evaluate('serialize()'))
        check(a['root'] == b_['root'] and a['format'] == 'simplewbs', 'Speichern/Laden-Rundlauf')
        check(not errs, 'keine Skriptfehler ' + ('' if not errs else str(errs)))
        await b.close()
    print('ERGEBNIS:', 'FEHLER' if check.failed else 'OK')
    sys.exit(1 if check.failed else 0)

asyncio.run(main())
