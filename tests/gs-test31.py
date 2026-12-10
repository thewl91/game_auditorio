import asyncio
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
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
        pg = await b.new_page(viewport={'width': 1280, 'height': 720})
        pg.on('pageerror', lambda e: errors.append(str(e)))
        await pg.add_init_script(FAKE)
        await pg.add_init_script(SEED)
        await pg.goto('http://127.0.0.1:8942/index.html', wait_until='domcontentloaded')
        await pg.wait_for_timeout(2500)
        await pg.evaluate("startAsHost()")
        await pg.wait_for_timeout(500)
        await pg.evaluate("startOrShowCurrentQuestion()")
        # da tela inicial, Mostrar Pergunta roda a contagem de 5 s antes da Q1
        await pg.wait_for_timeout(5600)
        st = await pg.evaluate("() => ({c: document.getElementById('stage-question-counter').textContent, p: document.getElementById('presenter-q-progress').textContent})")
        print('contador inicial:', st)
        assert st['c'] == 'Pergunta 1 de 3' and st['p'] == 'Pergunta 1 / 3', 'FALHOU: contador inicial'
        await pg.evaluate("appState.buzzedPlayer = 1; judgeAnswer(true);")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({s1: appState.players[1].score, judged: appState.questionJudged})")
        print('Q1 julgada:', st)
        assert st['s1'] == 100 and st['judged'] == True, 'FALHOU: Q1 nao julgou'
        await pg.evaluate("skipToNextQuestion()")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({idx: appState.currentQuestionIndex, c: document.getElementById('stage-question-counter').textContent})")
        print('depois de pular Q1 julgada:', st)
        assert st['idx'] == 1 and st['c'] == 'Pergunta 2 de 3', 'FALHOU: pular pergunta julgada contou como sem resposta'
        await pg.evaluate("skipToNextQuestion()")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({idx: appState.currentQuestionIndex, skipped: appState.skippedQuiz, c: document.getElementById('stage-question-counter').textContent, p: document.getElementById('presenter-q-progress').textContent})")
        print('Q2 pulada sem resposta:', st)
        assert st['skipped'] == [1] and st['idx'] == 2, 'FALHOU: Q2 nao marcada como pulada'
        assert st['c'] == 'Pergunta 2 de 2' and st['p'] == 'Pergunta 2 / 2 • 1 sem resposta', 'FALHOU: contador nao excluiu a pulada'
        await pg.evaluate("appState.buzzedPlayer = 1; judgeAnswer(true);")
        await pg.wait_for_timeout(3200)
        st = await pg.evaluate("() => ({mode: appState.mode, s1: appState.players[1].score})")
        print('podio apos Q3 (ultima que conta):', st)
        assert st['mode'] == 'victory' and st['s1'] == 200, 'FALHOU: podio nao veio apos a ultima pergunta que conta'
        await pg.evaluate("resetFullGame()")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({skipped: appState.skippedQuiz, skippedM: appState.skippedMusic})")
        print('reset limpa puladas:', st)
        assert st['skipped'] == [] and st['skippedM'] == [], 'FALHOU: reset nao limpou as puladas'
        await pg.evaluate("playMusicFromBank(0)")
        await pg.wait_for_timeout(400)
        await pg.evaluate("appState.buzzedPlayer = 2; judgeAnswer(true);")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({idx: appState.musicIndex, judged: appState.songJudged, revealed: appState.music.revealed})")
        print('musica 1 julgada:', st)
        assert st['idx'] == 0 and st['judged'] == True and st['revealed'] == True, 'FALHOU: musica 1 nao julgou'
        await pg.evaluate("nextMusic()")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({idx: appState.musicIndex})")
        assert st['idx'] == 1, 'FALHOU: proxima musica nao avancou'
        await pg.evaluate("nextMusic()")
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("() => ({idx: appState.musicIndex, skipped: appState.skippedMusic})")
        print('musica 2 pulada sem resposta:', st)
        assert st['skipped'] == [1] and st['idx'] == 2, 'FALHOU: musica 2 nao marcada como pulada'
        await pg.evaluate("appState.buzzedPlayer = 2; judgeAnswer(true);")
        await pg.wait_for_timeout(3600)
        st = await pg.evaluate("() => ({mode: appState.mode, s2: appState.players[2].score})")
        print('podio apos musica 3 (ultima que conta):', st)
        assert st['mode'] == 'victory' and st['s2'] == 200, 'FALHOU: podio musical nao veio apos a ultima musica que conta'
        await pg.evaluate("__fakeSet('gameshow/comando', {type:'EDITAR_PONTOS', jogador:2, delta:100, seq:'ed1', enviadoEm: Date.now()})")
        await pg.wait_for_timeout(400)
        st = await pg.evaluate("() => ({s2: appState.players[2].score, db: window.__fakeStore['gameshow/estado'].players[2].score})")
        print('comando EDITAR_PONTOS ao vivo:', st)
        assert st['s2'] == 300 and st['db'] == 300, 'FALHOU: comando EDITAR_PONTOS nao aplicou'
        await pg.close()
        pg2 = await b.new_page(viewport={'width': 390, 'height': 844})
        pg2.on('pageerror', lambda e: errors.append('PRES:' + str(e)))
        await pg2.add_init_script(FAKE)
        await pg2.add_init_script("window.__fakeStore['gameshow/estado'].players[1].score = 100; window.__fakeStore['gameshow/estado'].players[2].score = 250;")
        await pg2.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await pg2.wait_for_timeout(2500)
        await pg2.click("text=Jogadores")
        await pg2.wait_for_timeout(300)
        st = await pg2.evaluate("() => ({e1: document.getElementById('score-edit-p1').textContent, e2: document.getElementById('score-edit-p2').textContent})")
        print('placar na aba Jogadores:', st)
        assert st['e1'] == '100' and st['e2'] == '250', 'FALHOU: pontos nao aparecem na aba Jogadores'
        await pg2.evaluate("""() => {
          const card = document.getElementById('score-edit-p1').parentElement.parentElement.parentElement;
          [...card.querySelectorAll('button')].find(x => x.textContent.trim() === '+50').click();
        }""")
        await pg2.wait_for_timeout(300)
        st = await pg2.evaluate("() => ({s1: appState.players[1].score, e1: document.getElementById('score-edit-p1').textContent, cmd: window.__fakeStore['gameshow/comando']})")
        print('apresentador +50:', st)
        assert st['s1'] == 150 and st['e1'] == '150' and st['cmd']['type'] == 'EDITAR_PONTOS' and st['cmd']['delta'] == 50, 'FALHOU: +50 nao funcionou'
        await pg2.evaluate("""() => {
          const card = document.getElementById('score-edit-p1').parentElement.parentElement.parentElement;
          [...card.querySelectorAll('button')].find(x => x.textContent.trim() === '-100').click();
          [...card.querySelectorAll('button')].find(x => x.textContent.trim() === '-100').click();
        }""")
        await pg2.wait_for_timeout(300)
        st = await pg2.evaluate("() => ({s1: appState.players[1].score})")
        print('apresentador -100 -100 (placar pode negativar):', st)
        assert st['s1'] == -50, 'FALHOU: placar nao foi para -50'
        await pg2.fill('#input-p1-score', '200')
        await pg2.evaluate("""() => {
          const card = document.getElementById('score-edit-p1').parentElement.parentElement.parentElement;
          [...card.querySelectorAll('button')].find(x => x.textContent.trim() === 'Definir').click();
        }""")
        await pg2.wait_for_timeout(300)
        st = await pg2.evaluate("() => ({s1: appState.players[1].score, cmd: window.__fakeStore['gameshow/comando']})")
        print('apresentador definir 200:', st)
        assert st['s1'] == 200 and st['cmd']['type'] == 'EDITAR_PONTOS' and st['cmd']['pontos'] == 200, 'FALHOU: definir total exato nao funcionou'
        print('TODOS OS TESTES PASSARAM')
        print('erros JS:', [e for e in errors if 'ERR_TUNNEL' not in e and 'setVolume' not in e])
        await b.close()
asyncio.run(main())
