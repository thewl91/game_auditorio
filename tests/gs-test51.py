import asyncio, json, os, subprocess, sys, urllib.request
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# QR Code do lobby da TV: tem que caber inteiro na tela (720p e 600p),
# com fallback em texto quando a biblioteca do QR nao carrega.
STAGING = '/home/hatch/workspace/game-auditorio'
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Quantos dias tem uma semana?', options:['5','6','7','8'], correctIndex:2},
  {question:'Qual é a capital do Brasil?', options:['São Paulo','Rio','Brasília','Salvador'], correctIndex:2},
  {question:'Quanto é 2+2?', options:['3','4','5','6'], correctIndex:1},
];
"""
MEASURE_JS = """() => {
  const box = document.getElementById('lobby-qr-box');
  const qr = document.getElementById('lobby-qrcode');
  const r = box.getBoundingClientRect();
  const stage = document.getElementById('stage-tv-view');
  return {
    qrHasCanvas: !!qr.querySelector('canvas,img,table'),
    qrBoxBottom: Math.round(r.bottom),
    viewportH: window.innerHeight,
    cutOffPx: Math.max(0, Math.round(r.bottom - window.innerHeight)),
    visibleRatio: Math.round(Math.max(0, Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0)) / r.height * 100),
    overflow: stage.scrollHeight - stage.clientHeight,
  };
}"""

def build_test_page():
    qr_js = os.path.join(STAGING, 'qrcode.min.js')
    if not os.path.exists(qr_js):
        urllib.request.urlretrieve('https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js', qr_js)
    cli = '/tmp/tailwindcss'
    if not os.path.exists(cli):
        urllib.request.urlretrieve('https://github.com/tailwindlabs/tailwindcss/releases/download/v3.4.17/tailwindcss-linux-x64', cli)
        os.chmod(cli, 0o755)
    css_in = '/tmp/tw-input.css'
    if not os.path.exists(css_in):
        open(css_in, 'w').write('@tailwind base;\n@tailwind components;\n@tailwind utilities;\n')
    subprocess.run([cli, '-i', css_in, '-o', os.path.join(STAGING, 'tailwind-built.css'),
                    '--content', os.path.join(STAGING, 'index.html'), '--minify'],
                   check=True, capture_output=True)
    h = open(os.path.join(STAGING, 'index.html')).read()
    h = h.replace('<script src="https://cdn.tailwindcss.com"></script>',
                  '<link rel="stylesheet" href="tailwind-built.css">')
    h = h.replace('<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>',
                  '<script src="qrcode.min.js"></script>')
    assert 'tailwind-built.css' in h and 'qrcode.min.js' in h, 'FALHOU: nao gerou index-test.html'
    open(os.path.join(STAGING, 'index-test.html'), 'w').write(h)

async def open_host(b, w, h):
    pg = await b.new_page(viewport={'width': w, 'height': h})
    await pg.add_init_script(FAKE)
    await pg.add_init_script(SEED)
    await pg.goto('http://127.0.0.1:8942/index-test.html', wait_until='domcontentloaded')
    await pg.wait_for_timeout(2000)
    return pg

async def main():
    build_test_page()
    server = subprocess.Popen([sys.executable, '-m', 'http.server', '8942'],
                              cwd=STAGING, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch()
            errors = []
            # 1 - 1280x720: QR inteiro, sem corte nem rolagem no palco
            pg = await open_host(b, 1280, 720)
            pg.on('pageerror', lambda e: errors.append('720p:' + str(e)))
            await pg.evaluate("startAsHost()")
            await pg.wait_for_timeout(800)
            st = await pg.evaluate(MEASURE_JS)
            print('1 QR em 1280x720:', st)
            assert st['qrHasCanvas'] and st['cutOffPx'] == 0 and st['visibleRatio'] == 100 and st['overflow'] == 0, 'FALHOU: QR cortado em 720p'
            await pg.close()
            # 2 - 1024x600: o pior caso (antes so 25% do QR aparecia)
            pg = await open_host(b, 1024, 600)
            pg.on('pageerror', lambda e: errors.append('600p:' + str(e)))
            await pg.evaluate("startAsHost()")
            await pg.wait_for_timeout(800)
            st = await pg.evaluate(MEASURE_JS)
            print('2 QR em 1024x600:', st)
            assert st['qrHasCanvas'] and st['cutOffPx'] == 0 and st['visibleRatio'] == 100 and st['overflow'] == 0, 'FALHOU: QR cortado em 600p'
            await pg.close()
            # 3 - 1366x768: tambem inteiro, com folga
            pg = await open_host(b, 1366, 768)
            pg.on('pageerror', lambda e: errors.append('768p:' + str(e)))
            await pg.evaluate("startAsHost()")
            await pg.wait_for_timeout(800)
            st = await pg.evaluate(MEASURE_JS)
            print('3 QR em 1366x768:', st)
            assert st['qrHasCanvas'] and st['cutOffPx'] == 0 and st['visibleRatio'] == 100, 'FALHOU: QR cortado em 768p'
            # 4 - COMECAR continua funcionando no lobby novo
            await pg.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
            await pg.wait_for_timeout(6000)
            st = await pg.evaluate("() => ({mode: appState.mode, lobbyHidden: document.getElementById('stage-lobby-panel').classList.contains('hidden')})")
            print('4 COMECAR no lobby novo:', st)
            assert st['mode'] == 'quiz', 'FALHOU: COMECAR nao comecou o jogo'
            await pg.close()
            # 5 - sem a biblioteca do QR: mostra o link do apresentador em texto
            pg = await open_host(b, 1280, 720)
            pg.on('pageerror', lambda e: errors.append('fallback:' + str(e)))
            await pg.evaluate("() => { window.QRCode = undefined; }")
            await pg.evaluate("startAsHost()")
            await pg.wait_for_timeout(800)
            st = await pg.evaluate("() => ({txt: document.getElementById('lobby-qrcode').textContent, box: document.getElementById('lobby-qr-box').getBoundingClientRect().bottom <= window.innerHeight})")
            print('5 fallback sem QRCode.js:', st)
            assert 'papel=apresentador' in st['txt'] and st['box'], 'FALHOU: sem QRCode.js nao mostrou o link'
            await pg.close()
            print('ERROS JS:', errors)
            assert not errors, f'FALHOU: erros JS: {errors}'
            print('gs-test51 OK 5/5')
            await b.close()
    finally:
        server.terminate()
        for f in ('index-test.html', 'tailwind-built.css', 'qrcode.min.js'):
            try:
                os.remove(os.path.join(STAGING, f))
            except FileNotFoundError:
                pass

asyncio.run(main())
