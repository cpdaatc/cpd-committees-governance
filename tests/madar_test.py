"""Repeatable acceptance tests for MADAR (requirement MDR-04).

Run from the repository root:
    python3 tests/madar_test.py            # serves this folder on a local port
Needs: pip install playwright && playwright install chromium
       (or set CHROME=/path/to/chrome)
Each case prints PASS/FAIL; the exit code is the number of failures.
"""
import os, sys, json, threading, http.server, socketserver, functools
from playwright.sync_api import sync_playwright

ROOT = os.environ.get('SITE_ROOT', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAGES = json.loads(os.environ.get('MADAR_PAGES', 'null')) or {
    'nk-governai/index.html': {'record': 'R-01', 'missing': 'R-99', 'register': 'سجل المخاطر'},
    'executive-office-planner/index.html': {},
    'projects/accreditation-governance-v2/index.html': {'record': 'RK-01', 'missing': 'RK-99', 'register': 'سجل المخاطر'},
}
OFF_TOPIC = 'ما عاصمة فرنسا؟'
IDK = ['لم أجد', 'I couldn']

def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    h = functools.partial(Quiet, directory=ROOT)
    srv = socketserver.TCPServer(('127.0.0.1', 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

def last_answer(page):
    page.wait_for_timeout(700)
    return page.evaluate("""()=>{const b=[...document.querySelectorAll('#nkbLog .nkb-m:not(.nkb-u) .nkb-b')].pop();return b?{text:b.innerText,src:!!b.querySelector('.nkb-src'),lim:!!b.querySelector('.nkb-lim')}:null}""")

def ask(page, q):
    page.fill('#nkbQ', q); page.press('#nkbQ', 'Enter'); return last_answer(page)

def main():
    srv = serve(); base = f'http://127.0.0.1:{srv.server_address[1]}/'
    fails = 0; results = []
    def check(name, ok, info=''):
        nonlocal fails
        fails += 0 if ok else 1
        results.append((name, ok)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{info}]' if info and not ok else ''))
    with sync_playwright() as p:
        kw = {'executable_path': os.environ['CHROME']} if os.environ.get('CHROME') else {}
        b = p.chromium.launch(args=['--no-sandbox'], **kw)
        for path, c in PAGES.items():
            pg = b.new_page(viewport={'width': 1280, 'height': 900})
            outside = []
            pg.goto(base + path, wait_until='load'); pg.wait_for_timeout(1200)
            pg.on('request', lambda r: outside.append(r.url) if not r.url.startswith(base) and not r.url.startswith('data:') else None)
            pg.click('.nkb-fab'); pg.wait_for_timeout(400)
            chips = pg.eval_on_selector_all('.nkb-chip', 'e=>e.map(x=>x.dataset.k)')
            check(f'{path}: quick questions present', len(chips) >= 5, len(chips))
            for k in chips:
                pg.click(f'.nkb-chip[data-k="{k}"]'); a = last_answer(pg)
                bad = (not a) or ('حدث خطأ' in a['text']) or len(a['text']) < 10
                check(f'{path}: chip "{k}" answers without error', not bad, a and a['text'][:60])
                if k == 'help':
                    check(f'{path}: help states it is rule-based, not a language model', a['lim'])
                else:
                    check(f'{path}: chip "{k}" shows source and read time', a['src'] or any(t in a['text'] for t in IDK))
            a = ask(pg, OFF_TOPIC)
            check(f'{path}: off-topic question gets "not found", no invented answer', any(t in a['text'] for t in IDK) and not a['src'], a['text'][:60])
            if c.get('record'):
                a = ask(pg, c['record'])
                check(f'{path}: record {c["record"]} cites {c["register"]}', a['src'] and c['register'] in a['text'], a['text'][-80:])
                a = ask(pg, c['missing'])
                check(f'{path}: missing record {c["missing"]} reported, no source line', any(t in a['text'] for t in IDK) and not a['src'], a['text'][:60])
            check(f'{path}: no network request leaves the browser during chat', not outside, outside[:2])
            pg.close()
        b.close()
    srv.shutdown()
    print(f'\n{len(results) - fails}/{len(results)} passed')
    sys.exit(fails)

if __name__ == '__main__':
    main()
