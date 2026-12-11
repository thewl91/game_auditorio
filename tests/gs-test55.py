import asyncio
from playwright.async_api import async_playwright
exec(open('/home/hatch/workspace/gs-test-fake.py').read())
# Propaganda do YouTube: o pre-roll/mid-roll toca em som normal e pode
# entregar a musica. O app deve mutar a propaganda, avisar na TV e no
# celular, e desmutar + reaplicar a distorcao quando a musica voltar.
FAKE_YT = """
window.__fakeYt = {
  adMode: true, videoId: 'SONG1234567', adId: 'AD000000001',
  muted: false, volume: 100, rate: 1, state: -1
};
window.YT = { Player: function (id, opts) {
  const ev = (opts && opts.events) || {};
  const self = {
    loadVideoById: (vid) => { window.__fakeYt.videoId = vid; window.__fakeYt.state = 1; if (ev.onStateChange) ev.onStateChange({ data: 1 }); },
    getVideoUrl: () => 'https://www.youtube.com/watch?v=' + (window.__fakeYt.adMode ? window.__fakeYt.adId : window.__fakeYt.videoId),
    getVideoData: () => ({ video_id: window.__fakeYt.adMode ? window.__fakeYt.adId : window.__fakeYt.videoId, title: 'x', author: 'y' }),
    getPlayerState: () => window.__fakeYt.state,
    setPlaybackRate: (r) => { window.__fakeYt.rate = r; },
    mute: () => { window.__fakeYt.muted = true; },
    unMute: () => { window.__fakeYt.muted = false; },
    setVolume: (v) => { window.__fakeYt.volume = v; },
    playVideo: () => { window.__fakeYt.state = 1; if (ev.onStateChange) ev.onStateChange({ data: 1 }); },
    pauseVideo: () => { window.__fakeYt.state = 2; if (ev.onStateChange) ev.onStateChange({ data: 2 }); },
    stopVideo: () => { window.__fakeYt.state = 2; }
  };
  window.__fakeYt.player = self;
  setTimeout(() => { if (ev.onReady) ev.onReady({}); }, 0);
  return self;
}};
"""
SEED = """
window.__fakeStore['gameshow/estado'].musicBank = [
  {title:'Música Teste', youtubeId:'SONG1234567'},
];
"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        errors = []
        pg = await b.new_page(viewport={'width': 1280, 'height': 720})
        pg.on('pageerror', lambda e: errors.append(str(e)))
        await pg.add_init_script(FAKE)
        await pg.add_init_script(FAKE_YT)
        await pg.add_init_script(SEED)
        await pg.goto('http://127.0.0.1:8942/index.html', wait_until='domcontentloaded')
        await pg.wait_for_timeout(2500)
        await pg.evaluate("startAsHost()")
        await pg.wait_for_timeout(500)

        async def yt_state():
            return await pg.evaluate("() => ({ad: appState.music.adPlaying, muted: window.__fakeYt.muted, rate: window.__fakeYt.rate, banner: !document.getElementById('tv-ad-banner').classList.contains('hidden'), pill: document.getElementById('music-status-presenter').textContent})")

        # 1) Musica comeca com propaganda: muta + avisa na TV e no celular
        await pg.evaluate("playMusicFromBank(0)")
        await pg.wait_for_timeout(1300)
        st = await yt_state()
        print('1 propaganda no ar:', st)
        assert st['ad'] is True and st['muted'] is True, 'FALHOU: propaganda nao foi mutada'
        assert st['banner'] is True, 'FALHOU: aviso de propaganda nao apareceu na TV'
        assert 'Propaganda' in st['pill'], 'FALHOU: celular nao avisou da propaganda'

        # 2) Propaganda acaba, musica volta: desmuta + distorcao de volta (0.65x)
        await pg.evaluate("() => { window.__fakeYt.adMode = false; }")
        await pg.wait_for_timeout(1300)
        st = await yt_state()
        print('2 musica de volta:', st)
        assert st['ad'] is False and st['muted'] is False, 'FALHOU: musica nao desmutou apos a propaganda'
        assert st['rate'] == 0.65 and st['banner'] is False, 'FALHOU: distorcao nao voltou apos a propaganda'
        assert 'Tocando' in st['pill'], 'FALHOU: celular nao voltou a mostrar Tocando'

        # 3) Mid-roll: propaganda no meio da musica tambem muta, e volta
        await pg.evaluate("() => { window.__fakeYt.adMode = true; }")
        await pg.wait_for_timeout(1300)
        st = await yt_state()
        print('3 mid-roll:', st)
        assert st['ad'] is True and st['muted'] is True, 'FALHOU: mid-roll nao foi mutado'
        await pg.evaluate("() => { window.__fakeYt.adMode = false; }")
        await pg.wait_for_timeout(1300)
        st = await yt_state()
        assert st['ad'] is False and st['muted'] is False and st['rate'] == 0.65, 'FALHOU: musica nao voltou apos o mid-roll'

        # 4) Revelar durante a propaganda nao desmuta o anuncio; ao acabar, toca a original (1.0x)
        await pg.evaluate("() => { window.__fakeYt.adMode = true; }")
        await pg.wait_for_timeout(1300)
        await pg.evaluate("revealMusicOnTv()")
        await pg.wait_for_timeout(300)
        st = await yt_state()
        print('4 revelar durante a propaganda:', st)
        assert st['ad'] is True and st['muted'] is True, 'FALHOU: revelar desmutou a propaganda'
        await pg.evaluate("() => { window.__fakeYt.adMode = false; }")
        await pg.wait_for_timeout(1300)
        st = await yt_state()
        print('4 original apos a propaganda:', st)
        assert st['ad'] is False and st['muted'] is False and st['rate'] == 1.0, 'FALHOU: original nao tocou apos a propaganda'

        print('ERROS JS:', errors)
        assert not errors, f'FALHOU: erros JS: {errors}'
        print('gs-test55 OK 4/4')
        await b.close()

asyncio.run(main())
