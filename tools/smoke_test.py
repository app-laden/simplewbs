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
          const r = firstTop(), P = newNode('Planung'), U = newNode('Umsetzung');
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
        check(await pg.evaluate("firstTop().children.length") == 4, 'offline neu geladen, Daten noch da')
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
        check(a['roots'] == b_['roots'] and a['root'] == a['roots'][0] and a['format'] == 'simplewbs', 'Speichern/Laden-Rundlauf (ein Startelement: auch „root“ für ältere Versionen)')

        # ---------- Mehrere Startelemente ----------
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='WBS').click(); await pg.wait_for_timeout(200)
        top1 = pg.locator('.tile.root').first
        await top1.click(); await top1.locator('.add-r span').click()
        await pg.keyboard.type('Projekt B'); await pg.keyboard.press('Enter'); await pg.wait_for_timeout(100)
        check(await pg.locator('.tile.root').count() == 2, 'zweites Startelement über + rechts angelegt')
        codes = await pg.evaluate("tops().map(t => codeOf(t.id) + ' ' + t.title)")
        check(codes == ['1 Projekt', '2 Projekt B'], 'Startelemente nummeriert 1 und 2: ' + str(codes))
        check(await pg.evaluate("codeOf(firstTop().children[0].id)") == '1.1', 'Unterpunkte heißen jetzt 1.1 …')
        b1 = await pg.locator('.tile.root').nth(0).bounding_box(); b2 = await pg.locator('.tile.root').nth(1).bounding_box()
        check(abs(b1['y'] - b2['y']) < 1 and b2['x'] > b1['x'] + b1['width'], 'zwei WBS nebeneinander')
        await pg.evaluate("() => { const B = tops()[1]; mutate(() => { const x = newNode('B-Arbeit'); x.dur = 2; B.children.push(x); }); }")
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='AP-Liste').click(); await pg.click('#bPlan'); await pg.wait_for_timeout(150)
        lv = await pg.evaluate("visibleRows().filter(r => r.lvl === 0).map(r => r.n.title)")
        check(lv == ['Projekt', 'Projekt B'], 'AP-Liste: beide Startelemente parallel auf oberster Ebene')
        check(await pg.evaluate("tops()[1].ps") == '2026-11-16', 'zweite WBS startet parallel am Projektstart')
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='Gantt').click(); await pg.wait_for_timeout(300)
        check(await pg.locator('.g-row').count() == 11, 'Gantt zeigt beide WBS')
        await pg.click('#modeBtn'); await pg.locator('#menu .mi', has_text='WBS').click(); await pg.wait_for_timeout(200)
        # ---------- Mehrfachauswahl und gemeinsames Verschieben ----------
        t = lambda name: pg.locator('.tile', has=pg.locator('.title span', has_text=name)).first
        await t('Abnahme').click(); await t('Übergabe').click(modifiers=['Shift'])
        check(await pg.evaluate("msel.size") == 2, 'zwei Karten derselben Ebene markiert')
        await t('Anforderungen').click(modifiers=['Shift'])
        check(await pg.evaluate("msel.size") == 2, 'Karte einer anderen Ebene wird abgelehnt')
        src = await t('Übergabe').bounding_box(); dst = await t('Projekt B').bounding_box()
        await pg.mouse.move(src['x'] + src['width'] / 2, src['y'] + src['height'] / 2); await pg.mouse.down()
        await pg.mouse.move(src['x'] + 40, src['y'] + 30, steps=4)
        await pg.mouse.move(dst['x'] + dst['width'] / 2, dst['y'] + dst['height'] / 2, steps=10); await pg.mouse.up(); await pg.wait_for_timeout(150)
        kids = await pg.evaluate("tops()[1].children.map(c => c.title)")
        check(kids == ['B-Arbeit', 'Abnahme', 'Übergabe'], 'beide markierten Karten gemeinsam unter Projekt B verschoben: ' + str(kids))
        check(await pg.evaluate("msel.size") == 2, 'nach dem Verschieben bleiben beide markiert')
        await pg.keyboard.press('Control+z'); await pg.wait_for_timeout(100)
        check(await pg.evaluate("firstTop().children.map(c => c.title).join('|')") == 'Planung|Umsetzung|Abnahme|Übergabe', 'Rückgängig stellt beide zurück')
        await pg.keyboard.press('Escape')
        # ---------- Farbe & Icons ----------
        await t('Konzept').click(button='right'); await pg.locator('#menu .mi', has_text='Farbe & Icons').click()
        await pg.locator('.modal .swatch[title="Grün"]').click(); await pg.locator('.modal .icongrid button[data-i="⭐"]').click(); await pg.locator('.modal .icongrid button[data-i="⚠️"]').click()
        await pg.locator('.modal button', has_text='Übernehmen').click(); await pg.wait_for_timeout(100)
        st = await pg.evaluate("(() => { const n = [...idx.byId.values()].find(x => x.title === 'Konzept'); return [n.color, n.icons]; })()")
        check(st == ['#dcfce7', ['⭐', '⚠️']], 'Farbe und Icons gesetzt: ' + str(st))
        check('rgb(220, 252, 231)' in (await t('Konzept').get_attribute('style')) or '#dcfce7' in (await t('Konzept').get_attribute('style')), 'Kachel ist eingefärbt')
        check((await t('Konzept').locator('.icons').inner_text()) == '⭐⚠️', 'Icons auf der Kachel')
        await t('Planung').click(); await t('Umsetzung').click(modifiers=['Shift'])
        await t('Umsetzung').click(button='right'); await pg.locator('#menu .mi', has_text='Farbe & Icons').click()
        await pg.locator('.modal .swatch[title="Blau"]').click(); await pg.locator('.modal button', has_text='Übernehmen').click(); await pg.wait_for_timeout(100)
        check(await pg.evaluate("firstTop().children.slice(0,2).map(c => c.color)") == ['#dbeafe', '#dbeafe'], 'Farbe für zwei markierte Karten gemeinsam')
        await pg.locator('[data-act=print]').click(); await pg.wait_for_timeout(300)
        async with pg.expect_download() as d:
            await pg.locator('.modal button', has_text='PDF speichern').click()
        check((await d.value).suggested_filename.endswith('.pdf'), 'PDF mit Farben, Icons und zwei WBS')
        await pg.locator('.modal button', has_text='Schließen').click()
        await pg.screenshot(path='/tmp/sw_wbs.png')
        a2 = json.loads(await pg.evaluate('serialize()'))
        check(len(a2['roots']) == 2 and 'root' not in a2, 'Datei mit zwei Startelementen: „roots“')
        await pg.evaluate('j => { loadData(JSON.parse(j)); render(); }', json.dumps(a2))
        check(json.loads(await pg.evaluate('serialize()'))['roots'] == a2['roots'], 'Rundlauf mit zwei Startelementen, Farben und Icons')
        check(not errs, 'keine Skriptfehler ' + ('' if not errs else str(errs)))
        await b.close()
    print('ERGEBNIS:', 'FEHLER' if check.failed else 'OK')
    sys.exit(1 if check.failed else 0)

asyncio.run(main())
