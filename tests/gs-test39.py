import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# TESTE COMPLETO do GAME SHOW: entrada, quiz, timer, buzzer, julgamento,
# puladas, podio, edicao de placar (celular->TV->celular), desempate,
# musica, teste de botoes, modo teste de perguntas e reset.
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Pergunta 1?', options:['A1','B1','C1','D1'], correctIndex:0},
  {question:'Pergunta 2?', options:['A2','B2','C2','D2'], correctIndex:1},
  {question:'Pergunta 3?', options:['A3','B3','C3','D3'], correctIndex:2},
  {question:'Pergunta 4?', options:['A4','B4','C4','D4'], correctIndex:3},
  {question:'Pergunta 5?', options:['A5','B5','C5','D5'], correctIndex:0},
  {question:'Pergunta 6?', options:['A6','B6','C6','D6'], correctIndex:1},
];
window.__fakeStore['gameshow/estado'].musicBank = [
  {title:'Musica A', youtubeId:'AAA111'},
  {title:'Musica B', youtubeId:'BBB222'},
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

        # 1) Entrada: nome e versao
        st = await tv.evaluate("() => ({titulo: document.title, versao: document.body.textContent.includes('v10/12 23:59'), entrada: document.body.textContent.includes('GAME SHOW')})")
        print('1 entrada:', st)
        assert st['versao'] and st['entrada'], 'FALHOU: versao/titulo'

        # 2) Sorteio de 4 em banco de 6
        await tv.evaluate("drawQuizRound(4)")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({n: appState.roundQuestions.length, size: appState.quizRoundSize})")
        print('2 sorteio 4 de 6:', st)
        assert st['n'] == 4, 'FALHOU: sorteio'

        # 3) Q1: timer de 3s, buzzer ignorado durante a contagem, APERTEM, ACERTOU +100
        await tv.evaluate("startOrShowCurrentQuestion()")
        # da tela inicial, Mostrar Pergunta roda a contagem de 5 s antes da Q1
        await tv.wait_for_timeout(5600)
        await tv.evaluate("updateTimerDuration(3)")
        await tv.evaluate("startTimerRound()")
        await tv.wait_for_timeout(500)
        await tv.evaluate("triggerBuzzer(1)")
        st = await tv.evaluate("() => ({buzzed: appState.buzzedPlayer, running: appState.timerRunning, left: appState.timeLeft})")
        print('3 buzzer durante o timer (deve ignorar):', st)
        assert st['buzzed'] is None and st['running'] is True, 'FALHOU: buzzer valeu durante o timer'
        await tv.wait_for_timeout(3200)
        st = await tv.evaluate("() => ({left: appState.timeLeft, banner: !document.getElementById('stage-timeup-banner').classList.contains('hidden')})")
        print('3 timer zerou, banner APERTEM:', st)
        assert st['left'] == 0 and st['banner'] is True, 'FALHOU: banner APERTEM nao apareceu'
        await tv.evaluate("triggerBuzzer(1)")
        await tv.evaluate("judgeAnswer(true)")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({s1: appState.players[1].score, flash: document.getElementById('stage-judge-action').textContent})")
        print('3 ACERTOU Q1:', st)
        assert st['s1'] == 100 and st['flash'] == 'ACERTOU! +100', 'FALHOU: julgamento Q1'

        # 4) Q2 pulada sem resposta: nao conta no total
        await tv.evaluate("skipToNextQuestion()")
        await tv.wait_for_timeout(300)
        await tv.evaluate("skipToNextQuestion()")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({idx: appState.currentQuestionIndex, skipped: appState.skippedQuiz, contador: document.getElementById('stage-question-counter').textContent})")
        print('4 Q2 pulada:', st)
        assert st['skipped'] == [1] and st['contador'] == 'Pergunta 2 de 3', 'FALHOU: pulada nao excluida'

        # 5) Q3: timer ate o fim, ERROU -50 e revela a certa
        await tv.evaluate("startTimerRound()")
        await tv.wait_for_timeout(3200)
        await tv.evaluate("triggerBuzzer(2)")
        await tv.evaluate("judgeAnswer(false)")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({s1: appState.players[1].score, s2: appState.players[2].score, revealed: appState.questionRevealed, flash: document.getElementById('stage-judge-action').textContent})")
        print('5 ERROU Q3 (J2 apertou, -50 dele):', st)
        assert st['s1'] == 100 and st['s2'] == -50 and st['revealed'] is True and st['flash'] == 'ERROU! -50', 'FALHOU: ERROU Q3'

        # 6) Q4 (ultima que conta): timer ate o fim, ACERTOU -> podio automatico
        await tv.evaluate("skipToNextQuestion()")
        await tv.wait_for_timeout(300)
        await tv.evaluate("startTimerRound()")
        await tv.wait_for_timeout(3200)
        await tv.evaluate("triggerBuzzer(1)")
        await tv.evaluate("judgeAnswer(true)")
        await tv.wait_for_timeout(3200)
        st = await tv.evaluate("() => ({mode: appState.mode, s1: appState.players[1].score, titulo: document.getElementById('victory-winner-title').textContent})")
        print('6 podio apos ultima:', st)
        assert st['mode'] == 'victory' and st['s1'] == 200 and 'CAMPEÃO' in st['titulo'], 'FALHOU: podio'

        # 7) Celular do apresentador: edicao de placar -100 (ida e volta de verdade)
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(f"window.__fakeStore['gameshow/estado'] = {estado};")
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)
        await cel.click("text=Jogadores")
        await cel.wait_for_timeout(300)
        await cel.evaluate("""() => {
          const card = document.getElementById('score-edit-p1').parentElement.parentElement.parentElement;
          [...card.querySelectorAll('button')].find(x => x.textContent.trim() === '-100').click();
        }""")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({s1: appState.players[1].score, flash: document.getElementById('stage-judge-action').textContent})")
        print('7 TV apos -100 do celular:', st)
        assert st['s1'] == 100 and st['flash'] == 'AJUSTE! -100', 'FALHOU: edicao de placar na TV'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("() => document.getElementById('p1-score-display').textContent")
        print('7 celular apos receber estado:', st)
        assert st == '100', 'FALHOU: celular nao aplicou o estado'

        # 8) Desempate: empata 100x100, podio mostra DEU EMPATE, pergunta sorteada, ERROU perde
        await tv.evaluate("() => { appState.players[2].score = 100; broadcastState(); renderAllUI(); }")
        await tv.evaluate("finishGameShowVictory()")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => !document.getElementById('victory-tiebreak-box').classList.contains('hidden')")
        print('8 caixa DEU EMPATE na TV:', st)
        assert st is True, 'FALHOU: caixa de empate na TV'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("() => !document.getElementById('presenter-tiebreak-box').classList.contains('hidden')")
        print('8 caixa DEU EMPATE no celular:', st)
        assert st is True, 'FALHOU: caixa de empate no celular'
        await cel.evaluate("() => document.querySelector('#presenter-tiebreak-box button').click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({tie: appState.isTiebreak, q: appState.roundQuestions.length})")
        print('8 pergunta de desempate sorteada:', st)
        assert st['tie'] is True and st['q'] == 1, 'FALHOU: desempate nao sorteou'
        await tv.evaluate("() => { appState.timeLeft = 0; renderAllUI(); }")
        await tv.evaluate("triggerBuzzer(2)")
        await tv.evaluate("judgeAnswer(false)")
        await tv.wait_for_timeout(3200)
        st = await tv.evaluate("() => ({mode: appState.mode, winner: appState.tiebreakWinner, titulo: document.getElementById('victory-winner-title').textContent})")
        print('8 ERROU no desempate -> J1 campeao:', st)
        assert st['mode'] == 'victory' and st['winner'] == 1 and 'JOGADOR 1' in st['titulo'], 'FALHOU: desempate'

        # 9) Musica: comeca distorcida, julgar revela a original; ultima musica -> podio
        await tv.evaluate("playMusicFromBank(0)")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({titulo: appState.music.title, dist: appState.music.isDistorted, rev: appState.music.revealed})")
        print('9 musica 1 tocando distorcida:', st)
        assert st['titulo'] == 'Musica A' and st['dist'] is True and st['rev'] is False, 'FALHOU: musica 1'
        await tv.evaluate("triggerBuzzer(1)")
        await tv.evaluate("judgeAnswer(true)")
        await tv.wait_for_timeout(300)
        st = await tv.evaluate("() => ({rev: appState.music.revealed, dist: appState.music.isDistorted})")
        print('9 julgou musica 1 (revela original):', st)
        assert st['rev'] is True and st['dist'] is False, 'FALHOU: revelar musica'
        await tv.evaluate("nextMusic()")
        await tv.wait_for_timeout(400)
        await tv.evaluate("triggerBuzzer(2)")
        await tv.evaluate("judgeAnswer(true)")
        await tv.wait_for_timeout(3500)
        st = await tv.evaluate("() => ({mode: appState.mode})")
        print('9 podio apos ultima musica:', st)
        assert st['mode'] == 'victory', 'FALHOU: podio da musica'

        # 10) Teste de botoes: aperto fisico na TV conta local e espelha no celular
        await tv.evaluate("toggleButtonTest(true)")
        await tv.wait_for_timeout(200)
        await tv.evaluate("handleTestPress(1)")
        await tv.wait_for_timeout(200)
        st = await tv.evaluate("() => ({c1: buttonTestCounts[1], s1: appState.players[1].score, s2: appState.players[2].score, mode: appState.mode})")
        print('10 aperto na TV (nao vale no jogo):', st)
        assert st['c1'] == 1 and st['s1'] == 200 and st['s2'] == 150 and st['mode'] == 'victory', 'FALHOU: aperto na TV'
        teste = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/teste'])")
        await cel.evaluate(f"__fakeSet('gameshow/teste', {teste})")
        await cel.wait_for_timeout(300)
        st = await cel.evaluate("() => !document.getElementById('button-test-overlay').classList.contains('hidden')")
        print('10 teste abriu no celular junto:', st)
        assert st is True, 'FALHOU: teste nao abriu no celular'
        await tv.evaluate("handleTestPress(2)")
        await tv.wait_for_timeout(200)
        teste = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/teste'])")
        await cel.evaluate(f"__fakeSet('gameshow/teste', {teste})")
        await cel.wait_for_timeout(300)
        st = await cel.evaluate("() => ({c1: document.getElementById('test-count-1').textContent, c2: document.getElementById('test-count-2').textContent})")
        print('10 celular espelhou os apertos:', st)
        assert st['c1'] == '1' and st['c2'] == '1', 'FALHOU: celular nao espelhou'
        await tv.evaluate("toggleButtonTest(false)")
        await tv.wait_for_timeout(200)

        # 11) Reset: zera tudo e volta ao lobby
        await tv.evaluate("resetFullGame()")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({s1: appState.players[1].score, s2: appState.players[2].score, mode: appState.mode, round: appState.roundQuestions})")
        print('11 reset:', st)
        assert st['s1'] == 0 and st['s2'] == 0 and st['mode'] == 'lobby' and st['round'] is None, 'FALHOU: reset'

        # 12) Modo teste de perguntas no celular: navega sem mexer no jogo
        await tv.evaluate("drawQuizRound(4)")
        await tv.wait_for_timeout(300)
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        await cel.click("text=Quiz (P&R)")
        await cel.wait_for_timeout(300)
        before = await cel.evaluate("() => ({idx: appState.currentQuestionIndex, s1: appState.players[1].score, mode: appState.mode})")
        await cel.evaluate("testQuizNext()")
        await cel.wait_for_timeout(200)
        st = await cel.evaluate("() => ({prog: document.getElementById('test-quiz-progress').textContent, certa: document.getElementById('test-quiz-options').textContent.includes('CERTA (R)')})")
        after = await cel.evaluate("() => ({idx: appState.currentQuestionIndex, s1: appState.players[1].score, mode: appState.mode})")
        print('12 modo teste de perguntas:', st, 'estado igual:', before == after)
        assert st['prog'].startswith('Teste 2 de 4') and st['certa'] and before == after, 'FALHOU: modo teste'

        print('erros JS:', [e for e in errors if 'ERR_TUNNEL' not in e and 'setVolume' not in e])
        print('TESTE COMPLETO: TUDO OK')
        await b.close()
asyncio.run(main())
