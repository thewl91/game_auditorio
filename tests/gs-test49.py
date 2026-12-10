import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Pulo a prova de perda + anti-toque-duplo + teste de perguntas em tela propria.
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Quantos dias tem uma semana?', options:['5','6','7','8'], correctIndex:2},
  {question:'Qual é a capital do Brasil?', options:['São Paulo','Rio','Brasília','Salvador'], correctIndex:2},
  {question:'Quanto é 2+2?', options:['3','4','5','6'], correctIndex:1},
];
window.__fakeStore['gameshow/estado'].musicBank = [
  {title:'Música A', youtubeId:'AAA111'},
  {title:'Música B', youtubeId:'BBB222'},
  {title:'Música C', youtubeId:'CCC333'},
];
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
        await tv.evaluate("showCurrentQuestion()")
        await tv.wait_for_timeout(300)

        # 1 - pulo via PEDIDO apenas (comando perdido): a pergunta sai do total
        await tv.evaluate("() => window.__fakeSet('gameshow/pedidos/pular', {tipo:'quiz', index:0, seq:'s-pedido-1', enviadoEm: Date.now()})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({idx: appState.currentQuestionIndex, skipped: appState.skippedQuiz, c: document.getElementById('stage-question-counter').textContent, ped: window.__fakeStore['gameshow/pedidos/pular']})")
        print('1 pulo via pedido (comando perdido):', st)
        assert st['skipped'] == [0] and st['idx'] == 1, 'FALHOU: pedido de pular nao pulou'
        assert st['c'] == 'Pergunta 1 de 2', 'FALHOU: contador nao excluiu a pulada via pedido'
        assert st['ped'] in (None, ''), 'FALHOU: pedido nao foi limpo apos aplicar'

        # 2 - comando + pedido com o MESMO seq: 1 pulo so, nao 2
        await tv.evaluate("resetFullGame()")
        await tv.wait_for_timeout(300)
        await tv.evaluate("showCurrentQuestion()")
        await tv.wait_for_timeout(300)
        await tv.evaluate("() => { window.__fakeSet('gameshow/comando', {type:'SKIP_QUESTION', seq:'s-dup-1', enviadoEm: Date.now()}); window.__fakeSet('gameshow/pedidos/pular', {tipo:'quiz', index:0, seq:'s-dup-1', enviadoEm: Date.now()}); }")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({idx: appState.currentQuestionIndex, skipped: appState.skippedQuiz})")
        print('2 comando+pedido mesmo seq:', st)
        assert st['skipped'] == [0] and st['idx'] == 1, 'FALHOU: comando+pedido pularam 2 vezes'

        # 3 - pedido com indice errado: nao pula a pergunta errada
        await tv.evaluate("() => window.__fakeSet('gameshow/pedidos/pular', {tipo:'quiz', index:99, seq:'s-errado', enviadoEm: Date.now()})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({idx: appState.currentQuestionIndex, skipped: appState.skippedQuiz, ped: window.__fakeStore['gameshow/pedidos/pular']})")
        print('3 pedido com indice errado:', st)
        assert st['skipped'] == [0] and st['idx'] == 1, 'FALHOU: pedido errado pulou pergunta'
        assert st['ped'] in (None, ''), 'FALHOU: pedido errado nao foi descartado'

        # 4 - pedido velho (>10 min): ignorado
        await tv.evaluate("() => window.__fakeSet('gameshow/pedidos/pular', {tipo:'quiz', index:1, seq:'s-velho', enviadoEm: Date.now() - 20*60*1000})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({idx: appState.currentQuestionIndex, skipped: appState.skippedQuiz})")
        print('4 pedido velho:', st)
        assert st['skipped'] == [0] and st['idx'] == 1, 'FALHOU: pedido velho pulou pergunta'

        # 5 - pulo de musica via pedido + comando com mesmo seq: 1 pulo so
        await tv.evaluate("playMusicFromBank(0)")
        await tv.wait_for_timeout(400)
        await tv.evaluate("() => window.__fakeSet('gameshow/pedidos/pular', {tipo:'music', index:0, seq:'m-pedido-1', enviadoEm: Date.now()})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({idx: appState.musicIndex, skipped: appState.skippedMusic})")
        print('5 musica pulada via pedido:', st)
        assert st['skipped'] == [0] and st['idx'] == 1, 'FALHOU: pedido de pular musica nao pulou'
        await tv.evaluate("() => { window.__fakeSet('gameshow/comando', {type:'MUSIC_NEXT', seq:'m-dup-2', enviadoEm: Date.now()}); window.__fakeSet('gameshow/pedidos/pular', {tipo:'music', index:1, seq:'m-dup-2', enviadoEm: Date.now()}); }")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({idx: appState.musicIndex, skipped: appState.skippedMusic})")
        print('5b comando+pedido musica mesmo seq:', st)
        assert st['skipped'] == [0, 1] and st['idx'] == 2, 'FALHOU: comando+pedido de musica pularam 2 vezes'

        # 6 - toque duplo no Pular (celular do apresentador): 2o envio ignorado
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(SEED)
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)
        seq1 = await cel.evaluate("() => { sendActionToHost({type:'SKIP_QUESTION'}); return window.__fakeStore['gameshow/comando'].seq; }")
        seq2 = await cel.evaluate("() => { sendActionToHost({type:'SKIP_QUESTION'}); return window.__fakeStore['gameshow/comando'].seq; }")
        print('6 toque duplo no Pular:', seq1, '->', seq2)
        assert seq1 == seq2, 'FALHOU: 2o toque no Pular enviou outro comando'
        tipo = await cel.evaluate("() => { sendActionToHost({type:'SHOW_QUESTION'}); return window.__fakeStore['gameshow/comando'].type; }")
        assert tipo == 'SHOW_QUESTION', 'FALHOU: outro botao foi bloqueado pelo cooldown'
        await cel.wait_for_timeout(1100)
        seq3 = await cel.evaluate("() => { sendActionToHost({type:'SKIP_QUESTION'}); return window.__fakeStore['gameshow/comando'].seq; }")
        assert seq3 != seq1, 'FALHOU: cooldown nao expirou apos 1s'
        print('6 cooldown expirou e outro botao passa OK')

        # 7 - Testar Perguntas fora da pagina principal do apresentador
        no_tab = await cel.evaluate("() => document.getElementById('presenter-tab-quiz').contains(document.getElementById('test-quiz-question'))")
        overlay_hidden = await cel.evaluate("() => document.getElementById('quiz-test-overlay').classList.contains('hidden')")
        btn = await cel.evaluate("() => !!document.getElementById('btn-open-quiz-test')")
        print('7 teste fora da aba:', {'no_tab': no_tab, 'overlay_hidden': overlay_hidden, 'botao': btn})
        assert no_tab is False, 'FALHOU: teste ainda esta dentro da aba Quiz'
        assert overlay_hidden is True, 'FALHOU: overlay do teste ja nasce aberto'
        assert btn is True, 'FALHOU: botao Testar Perguntas nao existe'
        await cel.evaluate("switchPresenterTab('quiz')")
        await cel.wait_for_timeout(200)
        await cel.click('#btn-open-quiz-test')
        await cel.wait_for_timeout(300)
        st = await cel.evaluate("() => ({aberto: !document.getElementById('quiz-test-overlay').classList.contains('hidden'), q: document.getElementById('test-quiz-question').textContent, certa: document.getElementById('test-quiz-options').textContent.includes('CERTA (R)')})")
        print('7 overlay aberto:', st)
        assert st['aberto'] is True and 'Quantos dias' in st['q'], 'FALHOU: overlay nao abriu com a pergunta'
        assert st['certa'] is True, 'FALHOU: resposta certa nao destacada no teste'
        await cel.click('#quiz-test-overlay >> text=Próxima')
        await cel.wait_for_timeout(200)
        q2 = await cel.evaluate("() => document.getElementById('test-quiz-question').textContent")
        assert 'capital do Brasil' in q2, 'FALHOU: Proxima nao avancou no teste'
        await cel.click('#quiz-test-overlay >> text=Fechar')
        await cel.wait_for_timeout(200)
        fechado = await cel.evaluate("() => document.getElementById('quiz-test-overlay').classList.contains('hidden')")
        assert fechado is True, 'FALHOU: Fechar nao escondeu o overlay'
        cola = await cel.evaluate("() => document.getElementById('presenter-question-preview').textContent.length > 0")
        assert cola is True, 'FALHOU: cola do apresentador sumiu da pagina principal'
        print('7 overlay abre, navega, fecha; cola intacta OK')

        assert errors == [], f'erros JS: {errors}'
        print('GS-TEST49 OK — 7 fases passaram')
asyncio.run(main())
