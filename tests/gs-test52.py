import asyncio, json, os, subprocess, sys, urllib.request
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Celular aberto como palco (TV): a pagina tem que rolar e o cabecalho
# nao pode cortar o "650 perguntas carregadas"; na TV a trava continua.
STAGING = '/home/hatch/workspace/game-auditorio'
SEED = """
window.__fakeStore['gameshow/estado'].questions = Array.from({length: 650}, (_, i) => ({question:'Pergunta ' + (i+1) + '?', options:['A','B','C','D'], correctIndex: i % 4}));
"""
PHONE_JS = """() => {
  const box = document.getElementById('lobby-qr-box');
  const r = box.getBoundingClientRect();
  const counter = document.getElementById('stage-question-counter');
  const cr = counter.getBoundingClientRect();
  const de = document.documentElement;
  return {
    canScroll: de.scrollHeight > window.innerHeight + 10,
    hOverflowPx: Math.max(0, de.scrollWidth - window.innerWidth),
    counterText: counter.textContent,
    counterVisible: cr.right <= window.innerWidth,
    qrCanvas: !!document.getElementById('lobby-qrcode').querySelector('canvas,img,table'),
    qrVisibleNow: Math.round(Math.max(0, Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0)) / r.height * 100),
  };
}"""
PHONE_SCROLL_JS = """async () => {
  document.getElementById('lobby-qr-box').scrollIntoView({block: 'center'});
  await new Promise(r => setTimeout(r, 400));
  const box = document.getElementById('lobby-qr-box');
  const r = box.getBoundingClientRect();
  return { visible: Math.round(Math.max(0, Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0)) / r.height * 100) };
}"""
TV_JS = """() => {
  const box = document.getElementById('lobby-qr-box');
  const r = box.getBoundingClientRect();
  const stage = document.getElementById('stage-tv-view');
  return {
    tvFit: document.body.classList.contains('tv-fit'),
    bodyOverflow: getComputedStyle(document.body).overflow,
    canScroll: document.documentElement.scrollHeight > window.innerHeight + 10,
    qrVisible: Math.round(Math.max(0, Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0)) / r.height * 100),
    stageOverflow: stage.scrollHeight - stage.clientHeight,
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
    await pg.evaluate("startAsHost()")
    await pg.wait_for_timeout(800)
    return pg

async def main():
    build_test_page()
    server = subprocess.Popen([sys.executable, '-m', 'http.server', '8942'],
                              cwd=STAGING, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch()
            errors = []
            # 1 - celular 390x700 (viewport com a barra do navegador, como no print):
            # rola, contador inteiro, QR alcancavel rolando
            pg = await open_host(b, 390, 700)
            pg.on('pageerror', lambda e: errors.append('cel700:' + str(e)))
            st = await pg.evaluate(PHONE_JS)
            print('1 celular 390x700:', st)
            assert st['canScroll'], 'FALHOU: celular como palco nao rola'
            assert st['hOverflowPx'] == 0, 'FALHOU: rolagem horizontal no celular'
            assert st['counterText'] == '650 perguntas carregadas' and st['counterVisible'], 'FALHOU: contador cortado no celular'
            assert st['qrCanvas'], 'FALHOU: QR nao gerou no celular'
            st = await pg.evaluate(PHONE_SCROLL_JS)
            print('1 QR apos rolar:', st)
            assert st['visible'] == 100, 'FALHOU: QR nao fica visivel rolando'
            await pg.close()
            # 2 - celular 390x844: tambem rola
            pg = await open_host(b, 390, 844)
            pg.on('pageerror', lambda e: errors.append('cel844:' + str(e)))
            st = await pg.evaluate(PHONE_JS)
            print('2 celular 390x844:', st)
            assert st['canScroll'] and st['counterVisible'] and st['qrCanvas'], 'FALHOU: celular 844 nao rola ou contador cortado'
            st = await pg.evaluate(PHONE_SCROLL_JS)
            assert st['visible'] == 100, 'FALHOU: QR nao fica visivel rolando em 844'
            await pg.close()
            # 3 - TV 1280x720: a trava continua (sem rolagem) e o QR cabe inteiro
            pg = await open_host(b, 1280, 720)
            pg.on('pageerror', lambda e: errors.append('tv:' + str(e)))
            st = await pg.evaluate(TV_JS)
            print('3 TV 1280x720:', st)
            assert st['tvFit'] and st['bodyOverflow'] == 'hidden' and not st['canScroll'], 'FALHOU: trava da TV sumiu'
            assert st['qrVisible'] == 100 and st['stageOverflow'] == 0, 'FALHOU: QR cortado na TV'
            await pg.close()
            print('ERROS JS:', errors)
            assert not errors, f'FALHOU: erros JS: {errors}'
            print('gs-test52 OK 3/3')
            await b.close()
    finally:
        server.terminate()
        for f in ('index-test.html', 'tailwind-built.css', 'qrcode.min.js'):
            try:
                os.remove(os.path.join(STAGING, f))
            except FileNotFoundError:
                pass

asyncio.run(main())
