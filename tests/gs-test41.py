import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Tela inicial: abrir cai na espera (logo), COMECAR comeca o jogo,
# pódio tem "Voltar para a Tela Inicial".
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Pergunta 1?', options:['A1','B1','C1','D1'], correctIndex:0},
  {question:'Pergunta 2?', options:['A2','B2','C2','D2'], correctIndex:1},
  {question:'Pergunta 3?', options:['A3','B3','C3','D3'], correctIndex:2},
];
window.__fakeStore['gameshow/estado'].mode = 'quiz';
window.__fakeStore['gameshow/estado'].currentQuestionIndex = 1;
window.__fakeStore['gameshow/estado'].players[1].score = 200;
window.__fakeStore['gameshow/estado'].players[2].score = 100;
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
        # 1) TV abre com jogo salvo em quiz -> ao abrir o palco, cai na espera
        await tv.evaluate("startAsHost()")
        await tv.wait_for_timeout(500)
        st = await tv.evaluate("() => ({mode: appState.mode, lobby: !document.getElementById('stage-lobby-panel').classList.contains('hidden'), quiz: !document.getElementById('stage-quiz-panel').classList.contains('hidden'), logo: !!document.querySelector('#stage-lobby-panel .wl-logo-bg'), titulo: document.querySelector('#stage-lobby-panel h1').textContent, comecar: [...document.querySelectorAll('#stage-lobby-panel button')].some(x => x.textContent.includes('COMEÇAR O JOGO')), s1: appState.players[1].score})")
        print('1 TV abre na espera (logo + GAME SHOW + COMECAR):', st)
        assert st['mode'] == 'lobby' and st['lobby'] is True and st['quiz'] is False, 'FALHOU: TV nao abriu na espera'
        assert st['logo'] and st['titulo'] == 'GAME SHOW' and st['comecar'], 'FALHOU: logo/nome/botao na espera'
        assert st['s1'] == 200, 'FALHOU: abrir na espera nao devia mexer no placar'

        # 2) Celular do apresentador: cartao inicial visivel na espera
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(f"window.__fakeStore['gameshow/estado'] = {estado};")
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)
        st = await cel.evaluate("() => ({card: !document.getElementById('presenter-home-card').classList.contains('hidden'), btn: [...document.querySelectorAll('#presenter-home-card button')].some(x => x.textContent.includes('COMEÇAR O JOGO'))})")
        print('2 cartao inicial no celular:', st)
        assert st['card'] is True and st['btn'] is True, 'FALHOU: cartao inicial no celular'

        # 3) Apresentador toca em COMECAR -> TV sai da espera e mostra a pergunta
        await cel.evaluate("() => document.querySelector('#presenter-home-card button').click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'SHOW_QUESTION', 'FALHOU: COMECAR nao enviou SHOW_QUESTION'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        # A TV roda a contagem de 5s antes de mostrar a pergunta: esperar ela terminar
        await tv.wait_for_timeout(6000)
        st = await tv.evaluate("() => ({mode: appState.mode, quiz: !document.getElementById('stage-quiz-panel').classList.contains('hidden'), lobby: !document.getElementById('stage-lobby-panel').classList.contains('hidden')})")
        print('3 COMECAR -> jogo comecou na TV:', st)
        assert st['mode'] == 'quiz' and st['quiz'] is True and st['lobby'] is False, 'FALHOU: COMECAR nao comecou o jogo'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("() => document.getElementById('presenter-home-card').classList.contains('hidden')")
        print('3 cartao inicial some quando o jogo comeca:', st)
        assert st is True, 'FALHOU: cartao inicial nao sumiu'

        # 4) Podio: botao "Voltar para a Tela Inicial" na TV zera e volta a espera
        await tv.evaluate("() => { appState.mode = 'victory'; renderAllUI(); }")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({podio: !document.getElementById('stage-victory-panel').classList.contains('hidden'), btn: [...document.querySelectorAll('#stage-victory-panel button')].some(x => x.textContent.includes('Voltar para a Tela Inicial'))})")
        print('4 botao voltar no podio da TV:', st)
        assert st['podio'] is True and st['btn'] is True, 'FALHOU: botao voltar no podio'
        await tv.evaluate("() => [...document.querySelectorAll('#stage-victory-panel button')].find(x => x.textContent.includes('Voltar para a Tela Inicial')).click()")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({mode: appState.mode, s1: appState.players[1].score, s2: appState.players[2].score, round: appState.roundQuestions, lobby: !document.getElementById('stage-lobby-panel').classList.contains('hidden')})")
        print('4 voltar -> espera, placar zerado:', st)
        assert st['mode'] == 'lobby' and st['s1'] == 0 and st['s2'] == 0 and st['round'] is None and st['lobby'] is True, 'FALHOU: voltar nao voltou a espera'

        # 5) Botao "Tela Inicial" no celular (aba Quiz) -> RESET_GAME -> TV volta a espera
        await tv.evaluate("() => { appState.mode = 'quiz'; appState.players[1].score = 100; broadcastState(); renderAllUI(); }")
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        await cel.click("text=Quiz (P&R)")
        await cel.wait_for_timeout(300)
        await cel.evaluate("() => [...document.querySelectorAll('#presenter-tab-quiz button')].find(x => x.textContent.includes('Tela Inicial')).click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'RESET_GAME', 'FALHOU: Tela Inicial no celular nao enviou RESET_GAME'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({mode: appState.mode, s1: appState.players[1].score})")
        print('5 Tela Inicial no celular -> TV na espera:', st)
        assert st['mode'] == 'lobby' and st['s1'] == 0, 'FALHOU: Tela Inicial no celular'

        print('erros JS:', [e for e in errors if 'ERR_TUNNEL' not in e and 'setVolume' not in e])
        print('TELA INICIAL OK')
        await b.close()
asyncio.run(main())
