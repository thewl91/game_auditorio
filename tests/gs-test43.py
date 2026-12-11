import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Contagem de 5s ao comecar + logo da tela inicial se mexendo.
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Pergunta 1?', options:['A1','B1','C1','D1'], correctIndex:0},
  {question:'Pergunta 2?', options:['A2','B2','C2','D2'], correctIndex:1},
];
window.__fakeStore['gameshow/estado'].mode = 'lobby';
"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        errors = []
        tv = await b.new_page(viewport={'width': 1280, 'height': 720})
        tv.on('pageerror', lambda e: errors.append('TV:' + str(e)))
        await tv.add_init_script(FAKE)
        await tv.add_init_script(SEED)
        await tv.goto('http://127.0.0.1:8942/index.html', wait_until='domcontentloaded')
        await tv.wait_for_timeout(2500)
        await tv.evaluate("startAsHost()")
        await tv.wait_for_timeout(500)

        # 1) Logo da tela inicial se mexendo (TV)
        st = await tv.evaluate("""() => {
          const logo = document.querySelector('#stage-lobby-panel .wl-logo-bg');
          return {float: logo.classList.contains('wl-logo-float'), anim: getComputedStyle(logo).animationName};
        }""")
        print('1 logo da TV flutuando:', st)
        assert st['float'] and st['anim'] == 'logoFloat', 'FALHOU: logo da TV nao esta animada'

        # 2) COMECAR na TV -> contagem 5, depois 4, depois a pergunta
        await tv.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({cd: appState.countdown, overlay: !document.getElementById('stage-countdown-overlay').classList.contains('hidden'), num: document.getElementById('stage-countdown-number').textContent, mode: appState.mode})")
        print('2 contagem comecou em 5:', st)
        assert st['cd'] == 5 and st['overlay'] is True and st['num'] == '5' and st['mode'] == 'lobby', 'FALHOU: contagem nao comecou'
        await tv.wait_for_timeout(1300)
        st = await tv.evaluate("() => ({cd: appState.countdown, num: document.getElementById('stage-countdown-number').textContent})")
        print('2 contagem caiu para 4:', st)
        assert st['cd'] == 4 and st['num'] == '4', 'FALHOU: contagem nao diminuiu'
        await tv.wait_for_timeout(4500)
        st = await tv.evaluate("() => ({mode: appState.mode, cd: appState.countdown, overlay: document.getElementById('stage-countdown-overlay').classList.contains('hidden'), quiz: !document.getElementById('stage-quiz-panel').classList.contains('hidden')})")
        print('2 contagem acabou -> pergunta na tela:', st)
        assert st['mode'] == 'quiz' and st['cd'] is None and st['overlay'] is True and st['quiz'] is True, 'FALHOU: pergunta nao apareceu apos a contagem'

        # 3) Celular: logo flutua + COMECAR do celular faz a contagem na TV e no celular
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await tv.evaluate("() => resetFullGame()")
        await tv.wait_for_timeout(400)
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(f"window.__fakeStore['gameshow/estado'] = {estado};")
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)
        st = await cel.evaluate("""() => {
          const logo = document.querySelector('#presenter-home-card .wl-logo-bg');
          return {float: logo.classList.contains('wl-logo-float'), anim: getComputedStyle(logo).animationName};
        }""")
        print('3 logo do celular flutuando:', st)
        assert st['float'] and st['anim'] == 'logoFloat', 'FALHOU: logo do celular nao esta animada'
        await cel.evaluate("() => document.querySelector('#presenter-home-card button').click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'SHOW_QUESTION', 'FALHOU: COMECAR no celular nao enviou SHOW_QUESTION'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({cd: appState.countdown, overlay: !document.getElementById('stage-countdown-overlay').classList.contains('hidden')})")
        print('3 contagem na TV pelo celular:', st)
        assert st['cd'] == 5 and st['overlay'] is True, 'FALHOU: contagem nao comecou na TV'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        # No celular a contagem aparece só no aviso pequeno (chip): a tela
        # cheia é só da TV, por desenho — o overlay fica escondido no celular.
        st = await cel.evaluate("() => ({cd: appState.countdown, chip: !document.getElementById('presenter-countdown-chip').classList.contains('hidden'), num: document.getElementById('presenter-countdown-number').textContent, overlayHidden: document.getElementById('stage-countdown-overlay').classList.contains('hidden')})")
        print('3 contagem aparece no celular:', st)
        assert st['cd'] in (4, 5) and st['chip'] is True and st['num'] == str(st['cd']) and st['overlayHidden'] is True, 'FALHOU: contagem nao apareceu no celular'

        # 4) Dois toques seguidos em COMECAR nao duplicam a contagem
        await tv.evaluate("() => { stopCountdown(); appState.mode = 'lobby'; broadcastState(); renderAllUI(); }")
        await tv.wait_for_timeout(300)
        await tv.evaluate("() => { startOrShowCurrentQuestion(); startOrShowCurrentQuestion(); }")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => appState.countdown")
        print('4 toque duplo -> contagem unica em 5:', st)
        assert st == 5, 'FALHOU: toque duplo baguncou a contagem'

        # 5) Voltar para a Tela Inicial no meio da contagem cancela tudo
        await tv.evaluate("() => resetFullGame()")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({mode: appState.mode, cd: appState.countdown, overlay: document.getElementById('stage-countdown-overlay').classList.contains('hidden'), lobby: !document.getElementById('stage-lobby-panel').classList.contains('hidden')})")
        print('5 reset no meio da contagem:', st)
        assert st['mode'] == 'lobby' and st['cd'] is None and st['overlay'] is True and st['lobby'] is True, 'FALHOU: reset nao cancelou a contagem'

        print('erros JS:', [e for e in errors if 'ERR_TUNNEL' not in e and 'setVolume' not in e])
        print('CONTAGEM 5s + LOGO ANIMADA OK')
        await b.close()
asyncio.run(main())
