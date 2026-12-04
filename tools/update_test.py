"""Update-Test für simplewbs (Entwicklung, nicht Teil der App).

Aufruf aus dem Ablage-Ordner:  python3 tools/update_test.py
Kopiert die App in einen Temp-Ordner, startet sie, erhöht dort VERSION in
index.html und sw.js und prüft: kein Neuladen beim ersten Start, grüne Leiste
erscheint, Antippen lädt die neue Version, Daten bleiben erhalten, nur ein Cache.
"""
import asyncio, os, re, shutil, sys, tempfile, threading, http.server, functools
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8798

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

async def main():
    tmp = tempfile.mkdtemp()
    for f in os.listdir(ROOT):
        if os.path.isfile(os.path.join(ROOT, f)): shutil.copy(os.path.join(ROOT, f), tmp)
    h = functools.partial(QuietHandler, directory=tmp)
    threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', PORT), h).serve_forever, daemon=True).start()
    ok = True
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await (await b.new_context()).new_page()
        navs = []; pg.on('framenavigated', lambda f: f == pg.main_frame and navs.append(f.url))
        await pg.goto(f'http://127.0.0.1:{PORT}/'); await pg.wait_for_timeout(2500)
        old = await pg.evaluate('VERSION'); new = old + '.test'
        ok &= len(navs) == 1; print('kein Neuladen beim ersten Start:', len(navs) == 1)
        await pg.evaluate("() => mutate(() => firstTop().children.push(newNode('Bleibt erhalten')))"); await pg.wait_for_timeout(900)
        for f in ('index.html', 'sw.js'):
            path = os.path.join(tmp, f); s = open(path, encoding='utf-8').read()
            open(path, 'w', encoding='utf-8').write(re.sub(r"VERSION = '[^']*'", f"VERSION = '{new}'", s, count=1))
        await pg.evaluate('swReg.update()'); await pg.wait_for_timeout(2500)
        v = await pg.locator('#updBar').is_visible(); ok &= v; print('grüne Leiste erscheint:', v)
        await pg.locator('#updBar').click(); await pg.wait_for_timeout(2500)
        v = await pg.evaluate('VERSION') == new; ok &= v; print('neue Version geladen:', v)
        v = 'Bleibt erhalten' in await pg.evaluate('firstTop().children.map(c => c.title)'); ok &= v; print('Daten erhalten:', v)
        v = await pg.evaluate('caches.keys()') == ['simplewbs-' + new]; ok &= v; print('nur eigener, neuer Cache:', v)
        await b.close()
    shutil.rmtree(tmp, ignore_errors=True)
    print('ERGEBNIS:', 'OK' if ok else 'FEHLER'); sys.exit(0 if ok else 1)

asyncio.run(main())
