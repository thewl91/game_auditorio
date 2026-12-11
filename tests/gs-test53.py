import asyncio, json
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Audio de comecar (voz do Willian): toca 1 vez ao clicar em COMECAR,
# na TV e no celular, e respeita o mudo.
SEED = """
window.__fakeStore['gameshow/estado'].questions = [
  {question:'Pergunta 1?', options:['A1','B1','C1','D1'], correctIndex:0},
  {question:'Pergunta 2?', options:['A2','B2','C2','D2'], correctIndex:1},
];
window.__fakeStore['gameshow/estado'].mode = 'lobby';
"""
SPY = """
window.__playedSounds = [];
const _play = HTMLAudioElement.prototype.play;
HTMLAudioElement.prototype.play = function() {
  try { window.__playedSounds.push(this.src ? this.src.length : 0); } catch (e) {}
  return _play.call(this);
};
"""
async def count_comecar(pg):
    return await pg.evaluate("() => { const n = GAME_SOUND_DATA.comecar.length; return window.__playedSounds.filter(l => l === n).length; }")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        errors = []
        tv = await b.new_page(viewport={'width': 1280, 'height': 720})
        tv.on('pageerror', lambda e: errors.append('TV:' + str(e)))
        await tv.add_init_script(FAKE)
        await tv.add_init_script(SEED)
        await tv.add_init_script(SPY)
        await tv.goto('http://127.0.0.1:8942/index.html', wait_until='domcontentloaded')
        await tv.wait_for_timeout(2500)
        await tv.evaluate("startAsHost()")
        await tv.wait_for_timeout(500)
        n = await tv.evaluate("() => GAME_SOUND_DATA.comecar.length")
        print('1 som comecar embutido, tamanho:', n)
        assert n > 100000, 'FALHOU: som comecar nao embutido'

        # 2 - COMECAR na TV: toca 1 vez, e so 1 vez mesmo quando a contagem cai para 4
        await tv.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
        await tv.wait_for_timeout(500)
        c = await count_comecar(tv)
        print('2 tocou ao comecar:', c)
        assert c == 1, 'FALHOU: som nao tocou 1 vez ao comecar'
        await tv.wait_for_timeout(1500)
        c = await count_comecar(tv)
        print('2 ainda 1 vez com a contagem em 4:', c)
        assert c == 1, 'FALHOU: som repetiu quando a contagem andou'

        # 3 - segundo jogo: volta a tocar 1 vez (a trava reseta)
        await tv.evaluate("() => resetFullGame()")
        await tv.wait_for_timeout(500)
        await tv.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
        await tv.wait_for_timeout(500)
        c = await count_comecar(tv)
        print('3 segundo jogo tocou de novo:', c)
        assert c == 2, 'FALHOU: som nao tocou no segundo jogo'

        # 4 - mudo ligado: nao toca
        await tv.evaluate("() => { appState.gameSoundsMuted = true; }")
        await tv.evaluate("() => resetFullGame()")
        await tv.wait_for_timeout(400)
        await tv.evaluate("() => [...document.querySelectorAll('#stage-lobby-panel button')].find(x => x.textContent.includes('COMEÇAR O JOGO')).click()")
        await tv.wait_for_timeout(500)
        c = await count_comecar(tv)
        print('4 mudo: nao tocou:', c)
        assert c == 2, 'FALHOU: som tocou mesmo mutado'
        await tv.evaluate("() => { appState.gameSoundsMuted = false; resetFullGame(); }")
        await tv.wait_for_timeout(400)

        # 5 - COMECAR no celular: toca na TV e no celular
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        cel = await b.new_page(viewport={'width': 390, 'height': 844})
        cel.on('pageerror', lambda e: errors.append('CEL:' + str(e)))
        await cel.add_init_script(FAKE)
        await cel.add_init_script(f"window.__fakeStore['gameshow/estado'] = {estado};")
        await cel.add_init_script(SPY)
        await cel.goto('http://127.0.0.1:8942/index.html?papel=apresentador', wait_until='domcontentloaded')
        await cel.wait_for_timeout(2500)
        await cel.evaluate("() => document.querySelector('#presenter-home-card button').click()")
        await cel.wait_for_timeout(300)
        cmd = await cel.evaluate("() => window.__fakeStore['gameshow/comando']")
        assert cmd['type'] == 'SHOW_QUESTION', 'FALHOU: COMECAR no celular nao enviou SHOW_QUESTION'
        await tv.evaluate(f"__fakeSet('gameshow/comando', {json.dumps(cmd)})")
        await tv.wait_for_timeout(500)
        c = await count_comecar(tv)
        print('5 tocou na TV pelo celular:', c)
        assert c == 3, 'FALHOU: som nao tocou na TV quando o celular comecou'
        estado = await tv.evaluate("() => JSON.stringify(window.__fakeStore['gameshow/estado'])")
        await cel.evaluate(f"__fakeSet('gameshow/estado', {estado})")
        await cel.wait_for_timeout(500)
        c = await count_comecar(cel)
        print('5 tocou no celular:', c)
        assert c == 1, 'FALHOU: som nao tocou no celular'

        print('ERROS JS:', errors)
        assert not errors, f'FALHOU: erros JS: {errors}'
        print('gs-test53 OK 5/5')
        await b.close()

asyncio.run(main())
