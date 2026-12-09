import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Presenter nao trava na contagem + timer com 5s e 8s.
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Pergunta 1?', options:['A1','B1','C1','D1'], correctIndex:0},
  {question:'Pergunta 2?', options:['A2','B2','C2','D2'], correctIndex:1},
];
window.__fakeStore['gameshow/estado'].mode = 'lobby';
window.__fakeStore['gameshow/estado'].timerDuration = 10;
window.__fakeStore['gameshow/estado'].timeLeft = 10;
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
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(f"window.__fakeStore['gameshow/estado'] = {estado};")
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)

        # 1) Opcoes 5s e 8s no seletor de tempo
        st = await cel.evaluate("() => [...document.getElementById('timer-duration-select').options].map(o => o.value)")
        print('1 opcoes de tempo:', st)
        assert '5' in st and '8' in st and '10' in st, 'FALHOU: faltam 5s/8s no seletor'

        # 2) Apresentador escolhe 5s -> TV aplica e o seletor acompanha
        await cel.evaluate("() => { const s = document.getElementById('timer-duration-select'); s.value = '5'; s.dispatchEvent(new Event('change')); }")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'UPDATE_TIMER_DURATION' and cmd['duration'] == 5, 'FALHOU: 5s nao enviou o comando certo'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({dur: appState.timerDuration, left: appState.timeLeft})")
        print('2 TV aplicou 5s:', st)
        assert st['dur'] == 5 and st['left'] == 5, 'FALHOU: TV nao aplicou 5s'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("() => document.getElementById('timer-duration-select').value")
        print('2 seletor no celular mostra 5:', st)
        assert st == '5', 'FALHOU: seletor nao acompanhou o valor'
        # 8s tambem funciona
        await cel.evaluate("() => { const s = document.getElementById('timer-duration-select'); s.value = '8'; s.dispatchEvent(new Event('change')); }")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => appState.timerDuration")
        print('2 TV aplicou 8s:', st)
        assert st == 8, 'FALHOU: TV nao aplicou 8s'

        # 3) Contagem nao bloqueia o celular: sem overlay, so o aviso pequeno
        await tv.evaluate("() => { appState.countdown = 5; appState.mode = 'lobby'; broadcastState(); renderAllUI(); }")
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("""() => ({
          overlay: document.getElementById('stage-countdown-overlay').classList.contains('hidden'),
          chip: !document.getElementById('presenter-countdown-chip').classList.contains('hidden'),
          chipNum: document.getElementById('presenter-countdown-number').textContent,
          card: !document.getElementById('presenter-home-card').classList.contains('hidden'),
        })""")
        print('3 celular na contagem (sem travar):', st)
        assert st['overlay'] is True and st['chip'] is True and st['chipNum'] == '5' and st['card'] is True, 'FALHOU: celular ainda bloqueado pela contagem'
        st = await tv.evaluate("() => !document.getElementById('stage-countdown-overlay').classList.contains('hidden')")
        print('3 TV continua com a contagem em tela cheia:', st)
        assert st is True, 'FALHOU: TV perdeu a contagem em tela cheia'

        # 4) Aba da TV dormiu e acordou atrasada -> contagem termina na hora
        await tv.evaluate("() => { appState.mode = 'lobby'; appState.countdown = null; broadcastState(); renderAllUI(); startGameCountdown(); }")
        await tv.wait_for_timeout(300)
        await tv.evaluate("() => { countdownDeadline = Date.now() - 1000; }")  # simula a aba dormindo
        await tv.wait_for_timeout(700)
        st = await tv.evaluate("() => ({mode: appState.mode, cd: appState.countdown, overlay: document.getElementById('stage-countdown-overlay').classList.contains('hidden'), quiz: !document.getElementById('stage-quiz-panel').classList.contains('hidden')})")
        print('4 contagem atrasada termina na hora:', st)
        assert st['mode'] == 'quiz' and st['cd'] is None and st['overlay'] is True and st['quiz'] is True, 'FALHOU: contagem atrasada nao terminou'

        print('erros JS:', [e for e in errors if 'ERR_TUNNEL' not in e and 'setVolume' not in e])
        print('PRESENTER SEM TRAVAR + TIMER 5s/8s OK')
        await b.close()
asyncio.run(main())
