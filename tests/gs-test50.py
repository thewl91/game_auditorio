import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Configuracoes do apresentador (rodada + timer) em tela propria, fora da pagina principal.
QS = ",\n".join(
    "{question:'Pergunta %d?', options:['A','B','C','D'], correctIndex:%d}" % (i, i % 4)
    for i in range(1, 13)
)
SEED = f"""
window.__fakeStore['gameshow/estado'].questions = [{QS}];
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

        # 1 - aba Quiz limpa: sem rodada nem timer na pagina principal; cola e acoes intactas
        st = await cel.evaluate("""() => {
          const tab = document.getElementById('presenter-tab-quiz');
          return {
            roundLabel: tab.textContent.includes('Perguntas por rodada'),
            timerLabel: tab.textContent.includes('Tempo do Timer'),
            select: !!tab.querySelector('#timer-duration-select'),
            input: !!tab.querySelector('#quiz-round-size'),
            testBtn: !!tab.querySelector('#btn-open-quiz-test'),
            actions: ['Mostrar Pergunta','Iniciar Tempo','Revelar Resposta','Pular Pergunta','Encerrar'].every(t => tab.textContent.includes(t)),
            cola: !!document.getElementById('presenter-question-preview'),
            headerBtn: !!document.querySelector('button[onclick="togglePresenterSettings(true)"]'),
          };
        }""")
        print('1 aba Quiz limpa:', st)
        assert not st['roundLabel'] and not st['timerLabel'] and not st['select'] and not st['input'], 'FALHOU: rodada/timer ainda na pagina principal'
        assert st['testBtn'] and st['actions'] and st['cola'] and st['headerBtn'], 'FALHOU: faltou botao de acao, teste, cola ou Configuracoes'

        # 2 - overlay comeca fechado; botao do cabecalho abre; conteudo completo dentro
        st = await cel.evaluate("""() => {
          const ov = document.getElementById('presenter-settings-overlay');
          return { hidden: ov.classList.contains('hidden'),
                   presets: ov.querySelectorAll('[data-quiz-round]').length,
                   input: !!ov.querySelector('#quiz-round-size'),
                   options: [...ov.querySelector('#timer-duration-select').options].map(o => o.value),
                   bankCount: !!ov.querySelector('#quiz-bank-count'),
                   closeBtn: !!ov.querySelector('button[onclick="togglePresenterSettings(false)"]') };
        }""")
        print('2 overlay fechado no inicio:', st)
        assert st['hidden'] and st['presets'] == 5 and st['input'] and st['bankCount'] and st['closeBtn'], 'FALHOU: overlay nao comeca fechado ou incompleto'
        assert st['options'] == ['5','8','10','15','20','30','45'], 'FALHOU: opcoes do timer incompletas'
        await cel.evaluate("togglePresenterSettings(true)")
        await cel.wait_for_timeout(300)
        st = await cel.evaluate("() => !document.getElementById('presenter-settings-overlay').classList.contains('hidden')")
        print('2 overlay abriu:', st)
        assert st, 'FALHOU: overlay nao abriu'

        # 3 - sortear 5 perguntas de dentro do overlay: TV sorteia e o preset acende
        await cel.evaluate("() => document.querySelector('#presenter-settings-overlay [data-quiz-round=\"5\"]').click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        print('3 comando do sorteio:', cmd)
        assert cmd['type'] == 'DRAW_QUIZ_ROUND' and cmd['size'] == 5, 'FALHOU: preset 5 nao enviou o sorteio'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => ({n: (appState.roundQuestions||[]).length, size: appState.quizRoundSize})")
        print('3 TV sorteou 5:', st)
        assert st['n'] == 5 and st['size'] == 5, 'FALHOU: TV nao sorteou 5 perguntas'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("""() => ({
          active: document.querySelector('#presenter-settings-overlay [data-quiz-round="5"]').dataset.active,
          inputVal: document.getElementById('quiz-round-size').value,
          bankCount: document.getElementById('quiz-bank-count').textContent })""")
        print('3 preset aceso + input sincronizado:', st)
        assert st['active'] == 'true' and st['inputVal'] == '5', 'FALHOU: preset 5 nao acendeu ou input nao sincronizou'

        # 4 - mudar o timer para 8s de dentro do overlay: TV aplica
        await cel.evaluate("() => { const s = document.getElementById('timer-duration-select'); s.value = '8'; s.dispatchEvent(new Event('change')); }")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'UPDATE_TIMER_DURATION' and cmd['duration'] == 8, 'FALHOU: 8s nao enviou o comando certo'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(400)
        st = await tv.evaluate("() => appState.timerDuration")
        print('4 TV aplicou 8s:', st)
        assert st == 8, 'FALHOU: TV nao aplicou 8s'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(400)
        st = await cel.evaluate("() => document.getElementById('timer-duration-select').value")
        assert st == '8', 'FALHOU: seletor nao acompanhou o valor'

        # 5 - fechar o overlay: some e a pagina principal continua intacta
        await cel.evaluate("togglePresenterSettings(false)")
        await cel.wait_for_timeout(300)
        st = await cel.evaluate("""() => ({
          hidden: document.getElementById('presenter-settings-overlay').classList.contains('hidden'),
          cola: !!document.getElementById('presenter-question-preview'),
          actions: document.getElementById('presenter-tab-quiz').textContent.includes('Mostrar Pergunta') })""")
        print('5 overlay fechou, principal intacta:', st)
        assert st['hidden'] and st['cola'] and st['actions'], 'FALHOU: overlay nao fechou ou principal quebrou'

        # 6 - na aba Musica o botao de Configuracoes tambem abre o overlay
        await cel.evaluate("switchPresenterTab('music')")
        await cel.wait_for_timeout(300)
        await cel.evaluate("togglePresenterSettings(true)")
        await cel.wait_for_timeout(300)
        st = await cel.evaluate("() => !document.getElementById('presenter-settings-overlay').classList.contains('hidden')")
        print('6 overlay abre na aba Musica:', st)
        assert st, 'FALHOU: overlay nao abriu na aba Musica'

        print('ERROS JS:', errors)
        assert not errors, f'FALHOU: erros JS: {errors}'
        print('gs-test50 OK 6/6')
        await b.close()

asyncio.run(main())
