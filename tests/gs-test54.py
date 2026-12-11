import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Perguntas sempre sorteadas: COMECAR sem rodada sorteia na hora
# (0 = banco inteiro embaralhado) e "Todas" tambem embaralha.
SEED = """
window.__fakeStore['gameshow/estado'].questions = Array.from({length: 10}, (_, i) => ({question:'Pergunta ' + (i+1) + '?', options:['A','B','C','D'], correctIndex: i % 4}));
window.__fakeStore['gameshow/estado'].mode = 'lobby';
window.__fakeStore['gameshow/estado'].quizRoundSize = 0;
window.__fakeStore['gameshow/estado'].roundQuestions = null;
"""
ORDER_JS = "() => ({round: (appState.roundQuestions || []).map(q => q.question), first: (activeQuestions()[appState.currentQuestionIndex] || {}).question, mode: appState.mode, idx: appState.currentQuestionIndex})"
BANK = ['Pergunta %d?' % (i + 1) for i in range(10)]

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

        # 1 - COMECAR sem rodada: sorteia o banco inteiro embaralhado
        await tv.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
        await tv.wait_for_timeout(5800)
        st = await tv.evaluate(ORDER_JS)
        print('1 apos COMECAR:', st)
        assert st['mode'] == 'quiz' and st['idx'] == 0, 'FALHOU: jogo nao comecou'
        assert sorted(st['round']) == sorted(BANK), 'FALHOU: rodada nao tem as 10 perguntas'
        assert st['round'] != BANK, 'FALHOU: ordem continua a do banco'
        assert st['first'] != 'Pergunta 1?', 'FALHOU: primeira pergunta continua sendo a 1'
        ordem1 = st['round']

        # 2 - segundo jogo: sorteia de novo, ordem diferente
        await tv.evaluate("() => resetFullGame()")
        await tv.wait_for_timeout(500)
        await tv.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
        await tv.wait_for_timeout(5800)
        st = await tv.evaluate(ORDER_JS)
        print('2 segundo jogo:', st)
        assert sorted(st['round']) == sorted(BANK) and st['round'] != BANK, 'FALHOU: segundo jogo nao embaralhou'
        assert st['round'] != ordem1, 'FALHOU: segundo jogo repetiu a mesma ordem'

        # 3 - "Todas" explicito tambem embaralha
        await tv.evaluate("() => { resetFullGame(); drawQuizRound(0); }")
        await tv.wait_for_timeout(5800)
        st = await tv.evaluate(ORDER_JS)
        print('3 Todas:', st)
        assert sorted(st['round']) == sorted(BANK) and st['round'] != BANK, 'FALHOU: Todas nao embaralhou'

        # 4 - COMECAR no celular tambem sorteia (na TV)
        await tv.evaluate("() => resetFullGame()")
        await tv.wait_for_timeout(400)
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(f"window.__fakeStore['gameshow/estado'] = {estado};")
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)
        await cel.evaluate("() => document.querySelector('#presenter-home-card button').click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'SHOW_QUESTION', 'FALHOU: COMECAR no celular nao enviou SHOW_QUESTION'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(5800)
        st = await tv.evaluate(ORDER_JS)
        print('4 TV apos COMECAR do celular:', st)
        assert st['mode'] == 'quiz' and sorted(st['round']) == sorted(BANK) and st['round'] != BANK, 'FALHOU: TV nao sorteou pelo celular'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(500)
        stc = await cel.evaluate(ORDER_JS)
        print('4 celular ve a mesma ordem:', stc)
        assert stc['round'] == st['round'] and stc['first'] == st['first'], 'FALHOU: celular nao sincronizou a ordem sorteada'

        print('ERROS JS:', errors)
        assert not errors, f'FALHOU: erros JS: {errors}'
        print('gs-test54 OK 4/4')
        await b.close()

asyncio.run(main())
