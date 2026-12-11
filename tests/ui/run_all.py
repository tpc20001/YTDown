"""跑全部畫面測試：python3 tests/ui/run_all.py [名稱…]。每一項印 PASS／FAIL。"""
import sys, os, subprocess, json, time, traceback
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(__file__))
from harness import Page, mock, http_reply, WWW

T = {}
def test(f): T[f.__name__] = f; return f

@test
def smoke(pw):   # 每個分頁都打得開、沒有錯誤
    p = Page(pw, mock())
    for pg in ['dl', 'hist', 'sites', 'upd', 'set']: p.ev(f"page('{pg}')"); p.wait(200)
    assert not p.errors, p.errors; p.close()

@test
def site_gap(pw):   # 同一個網站兩則之間要隔開（TikTok 12/10 起約 2 秒，不連續問）
    p = Page(pw, mock(job="s=>{const o=JSON.parse(s); __calls.push(Date.now()); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:true,files:[{name:'a.mp4',uri:'x',mime:'video/mp4'}]})),100)}"))
    p.ev("S.ttHd=false; ['1','2'].forEach(i=>enqueue('https://www.tiktok.com/@a/video/'+i,'best',null,{})); pump();"); p.wait(15000)
    t = p.ev("__calls.filter(x=>typeof x==='number')"); assert len(t) == 2 and 1900 <= t[1] - t[0] < 8000, t; p.close()

@test
def rate_pause(pw):   # 網站說太頻繁：只問一次，整個網站暫停
    p = Page(pw, mock(job="s=>{const o=JSON.parse(s); __calls.push('J'); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:false,msg:'ERROR: HTTP Error 429: Too Many Requests'})),100)}"))
    p.ev("S.ttHd=false; ['4','5'].forEach(i=>enqueue('https://www.tiktok.com/@a/video/'+i,'best',null,{})); pump();"); p.wait(12000)
    assert p.ev("__calls.filter(x=>x==='J').length") == 1
    assert p.ev("Q.every(j=>j.state==='wait')") and p.ev("!!gateMsg('TikTok')"); p.close()

@test
def login_last(pw):   # 先不登入；要登入的才用登入再試一次，而且也隔開
    p = Page(pw, mock(cookieInfo="()=>'{\"has\":true}'", job="s=>{const o=JSON.parse(s); __calls.push([Date.now(),o.cookies]); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:false,msg:'ERROR: This video is private. Use --cookies'})),100)}"))
    p.ev("enqueue('https://www.facebook.com/watch/?v=9','best',null,{}); pump();"); p.wait(16000)
    c = p.ev("__calls.filter(Array.isArray)"); assert len(c) == 2 and c[0][1] == '' and c[1][1] == 'facebook' and c[1][0] - c[0][0] >= 8000, c; p.close()

MEDIA = {"shortcode": "C1", "owner": {"username": "demo", "id": "9"}, "display_url": "https://cdn/x.jpg",
         "edge_sidecar_to_children": {"edges": [{"node": {"is_video": False, "display_url": "https://cdn/1.jpg"}}, {"node": {"is_video": True, "video_url": "https://cdn/2.mp4", "display_url": "https://cdn/2.jpg"}}]}}
EMBED = '<script>x({"contextJSON":' + json.dumps(json.dumps({"gql_data": {"shortcode_media": MEDIA}})) + '})</script>'

@test
def ig_no_login(pw):   # IG 公開貼文：不帶登入、照片影片都抓到
    p = Page(pw, mock(http=http_reply(EMBED), fetchJob="s=>{window.__fj=JSON.parse(s); setTimeout(()=>onDone(JSON.stringify({id:__fj.id,ok:true,files:[{name:'a',uri:'x',mime:'image/jpeg'}]})),50)}"))
    p.ev("enqueue('https://www.instagram.com/p/C1/','best',null,{}); pump();"); p.wait(3000)
    h = p.ev("__h"); assert len(h) == 1 and 'embed' in h[0][1] and h[0][2] == '', h
    assert p.ev("__fj.items.length") == 2 and not p.ev("LS('hist')[0].lg"); p.close()

@test
def ig_rate_stops(pw):   # IG 說請稍候：不登入那條馬上停，不再改用 yt-dlp 或小號
    p = Page(pw, mock(cookieInfo="()=>'{\"has\":true}'", http=http_reply(json.dumps({"message": "Please wait a few minutes before you try again.", "status": "fail"}), 401), job="s=>__calls.push('J')"))
    p.ev("['A1','A2','A3'].forEach(c=>enqueue('https://www.instagram.com/p/'+c+'/','best',null,{})); pump();"); p.wait(25000)
    assert len(p.ev("__h")) == 1 and p.ev("__calls") == [], (p.ev("__h"), p.ev("__calls")); assert p.ev("(LS('igPubBlock')||0)>Date.now()"); p.close()

@test
def ig_burner_last(pw):   # 12/11 起：有貼小號就先用小號（一次）；被說太頻繁就整個 IG 停，不再改用不登入或 yt-dlp 去問
    p = Page(pw, mock(cookieInfo="()=>'{\"has\":true}'", http="(id,spec)=>{const o=JSON.parse(spec); __h.push([Date.now(),o.url,o.cookies||'']); const b=o.cookies?JSON.stringify({message:'Please wait a few minutes before you try again.',status:'fail'}):'<html>nothing</html>'; setTimeout(()=>onHttp(JSON.stringify({id,ok:true,status:o.cookies?401:200,body:b})),30)}",
                      job="s=>__calls.push('J')"))
    p.ev("['A1','A2'].forEach(c=>enqueue('https://www.instagram.com/p/'+c+'/','best',null,{})); pump();"); p.wait(20000)
    h = p.ev("__h"); assert len(h) == 1 and h[0][2] == 'instagram' and p.ev("__calls") == [], (h, p.ev("__calls"))
    assert p.ev("igBlockAt()>Date.now() && (LS('igPubBlock')||0)>Date.now()"); p.close()

@test
def ig_who_shows_name(pw):   # 貼好小號：問一次是哪個帳號，平台頁顯示 @名稱
    p = Page(pw, mock(saveCookies="()=>true", cookieInfo="()=>'{\"has\":true,\"time\":1}'", http=http_reply(json.dumps({"user": {"username": "burner01"}, "status": "ok"}))))
    p.ev("saveCode(SITES.find(x=>x.ck==='instagram'), 'sessionid=AAA; csrftoken=c; ds_user_id=42')"); p.wait(12000)
    assert p.ev("LS('igMe')") == 'burner01' and '/users/42/info/' in p.ev("__h[0][1]"), p.ev("__h")
    p.ev("page('sites')"); p.wait(300); assert '@burner01' in p.ev("$('#sites').textContent"); p.close()

@test
def ig_story_needs_login(pw):   # 限時動態沒登入：不去問，直接說要登入
    p = Page(pw, mock(http=http_reply('')))
    p.ev("enqueue('https://www.instagram.com/stories/x/3123456789012345678/','best',null,{}); pump();"); p.wait(2000)
    assert p.ev("__h.length") == 0 and '限時動態' in p.ev("Q[0].msg"); p.close()

@test
def list_url_not_auto(pw):   # 分享帳號／頻道網址：不自動下載
    p = Page(pw, mock())
    p.ev("onShareBg('https://www.tiktok.com/@someone')"); p.wait(500)
    assert p.ev("Q.length") == 0 and 'tiktok' in p.ev("urlBox.value"); p.close()

@test
def share_dup(pw):   # 同一則分享兩次（追蹤碼不同）：第二次略過
    p = Page(pw, mock())
    p.ev("S.conc=0; onShareBg('https://youtu.be/AAA?si=1'); onShareBg('https://youtu.be/AAA?si=2')"); p.wait(800)
    assert p.ev("Q.length") == 1 and any('略過' in m for m in p.ev("__toastTop")), p.ev("__toastTop"); p.close()

@test
def player(pw):   # 真的影片：下載完自動播放、紀錄打開播放器
    mp4 = '/tmp/ytd_test.mp4'
    if not os.path.exists(mp4):
        if subprocess.call(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc=size=320x568:rate=30', '-t', '5', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', mp4]) != 0: print('  (沒有 ffmpeg，略過)'); return
    p = Page(pw, mock())
    p.ev(f"enqueue('https://youtu.be/V1','best',null,{{}}); const j=Q[0]; runInit(j,''); onDone(JSON.stringify({{id:j.pid,ok:true,files:[{{name:'v.mp4',uri:'file://{mp4}',mime:'video/mp4'}}]}}))"); p.wait(3200)
    assert p.ev("!stageVid().paused"), 'autoplay'
    p.ev("page('hist')"); p.wait(300); p.g.click('.tbtn'); p.wait(800)
    assert p.ev("!pEl.hidden && !pv.paused"), 'player'; assert not p.errors, p.errors; p.close()

@test
def clipboard(pw):   # 剪貼簿：影片網址直接下載；文章不理；同一則換追蹤碼不再處理
    p = Page(pw, mock())
    p.ev("S.conc=0; S.clip=true; __clip='看這篇 https://news.example.com/a'; onFocusWin()"); p.wait(800)
    assert p.ev("Q.length") == 0, 'article'
    p.ev("__clip='https://www.instagram.com/reel/XYZ/?igsh=aaa'; onFocusWin()"); p.wait(800)
    assert p.ev("Q.length") == 1, 'video'
    p.ev("__clip='https://www.instagram.com/reel/XYZ/?igsh=bbb'; onFocusWin()"); p.wait(800)
    assert p.ev("Q.length") == 1, 'dup'; p.close()

@test
def ig_share_short(pw):   # IG /share/ 短網址：問一次轉址（不帶登入）再抓
    img = json.dumps('<img class="EmbeddedMediaImage" src="https://cdn/p.jpg">')
    p = Page(pw, mock(http="(id,spec)=>{const u=JSON.parse(spec).url; __h.push(u); const sh=u.includes('/share/'); setTimeout(()=>onHttp(JSON.stringify({id,ok:true,status:sh?302:200,body:sh?'REDIRECT https://www.instagram.com/reel/REAL1/':%s})),30)}" % img,
                      fetchJob="s=>{window.__fj=JSON.parse(s); setTimeout(()=>onDone(JSON.stringify({id:__fj.id,ok:true,files:[{name:'a',uri:'x',mime:'image/jpeg'}]})),50)}"))
    p.ev("enqueue('https://www.instagram.com/share/reel/BAabc','best',null,{}); pump();"); p.wait(20000)
    h = p.ev("__h"); assert len(h) == 2 and 'REAL1/embed' in h[1], h; assert p.ev("Q[0].state") == 'ok'
    p.ev("onShareBg('https://www.instagram.com/share/reel/BAxyz', true)"); p.wait(16000)   # 同一則換了分享碼再分享：轉址後發現下載過，略過
    assert p.ev("Q[0].state") == 'cancel', p.ev("Q.map(j=>j.state)"); p.close()

@test
def ig_profile_no_login(pw):   # IG 帳號頁不登入：用公開資料看最新 12 則
    nodes = [{"node": {"shortcode": "S%d" % i, "display_url": "https://cdn/a.jpg", "is_video": False}} for i in range(12)]
    body = json.dumps({"data": {"user": {"id": "77", "is_private": False, "edge_owner_to_timeline_media": {"count": 99, "edges": nodes}}}})
    p = Page(pw, mock(http=http_reply(body)))
    p.ev("openIg('demo')"); p.wait(3000)
    assert p.ev("IGP.posts.length") == 12 and p.ev("__h[0][2]") == '' and 'web_profile_info' in p.ev("__h[0][1]")
    p.ev("igClose(); openIg('demo')"); p.wait(1500); assert len(p.ev("__h")) == 1 and p.ev("IGP.posts.length") == 12, p.ev("__h"); p.close()   # 再打開同一個：不再問

@test
def tiktok_hd_fallback(pw):   # TikTok 高畫質來源找不到：隔開再改用一般方式
    p = Page(pw, mock(http=http_reply(json.dumps({"code": -1})), job="s=>__calls.push(Date.now())"))
    p.ev("S.ttHd=true; enqueue('https://www.tiktok.com/@u/video/7','best',null,{}); pump();"); p.wait(16000)
    h = p.ev("__h"); j = p.ev("__calls.filter(x=>typeof x==='number')")
    assert len(h) == 1 and len(j) == 1 and j[0] - h[0][0] >= 1500, (h, j); p.close()

@test
def keep_alive_while_waiting(pw):   # 排隊等間隔時告訴外殼保持背景服務，全部完成後歸零
    p = Page(pw, mock(setWaiting="n=>__calls.push('W'+n)", job="s=>{const o=JSON.parse(s); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:true,files:[{name:'a.mp4',uri:'x',mime:'video/mp4'}]})),100)}"))
    p.ev("S.ttHd=false; ['1','2'].forEach(i=>enqueue('https://www.tiktok.com/@a/video/'+i,'best',null,{})); pump();"); p.wait(15000)
    w = p.ev("__calls.filter(x=>/^W/.test(x))"); assert 'W1' in w and w[-1] == 'W0', w; p.close()

@test
def ig_embed_parse(pw):   # 嵌入頁各種寫法都讀得懂；影片貼文只有封面時不要當成照片
    p = Page(pw, mock())
    cases = {EMBED: 2, '<img class="EmbeddedMediaImage" src="https://cdn/p.jpg">': 1, '<video src="https://cdn/r.mp4"></video>': 1,
             '{\\"video_url\\":\\"https:\\/\\/cdn\\/w.mp4\\"}': 1, '{\\"display_url\\":\\"https:\\/\\/cdn\\/d.jpg\\"}': 1,
             '{\\"is_video\\":true,\\"display_url\\":\\"https:\\/\\/cdn\\/d.jpg\\"}': 0, '<html>login</html>': 0}
    for h, n in cases.items():
        got = p.g.evaluate("h => { const d = igEmbedParse(h, 'C1'); return d ? d.items.length : 0; }", h)
        assert got == n, (h[:60], got, n)
    p.close()

@test
def ig_profile_burner_anon_first(pw):   # 有小號：帳號頁第一頁還是先用不登入；按繼續載入才用小號
    nodes = [{"node": {"shortcode": "S%d" % i, "display_url": "https://cdn/a.jpg", "is_video": False}} for i in range(12)]
    prof = json.dumps({"data": {"user": {"id": "77", "is_private": False, "edge_owner_to_timeline_media": {"count": 99, "edges": nodes}}}})
    feed = json.dumps({"items": [{"code": "F%d" % i, "user": {"username": "demo", "pk": "77"}, "image_versions2": {"candidates": [{"url": "https://cdn/f.jpg", "width": 640, "height": 640}]}} for i in range(12)], "more_available": True, "next_max_id": "n1"})
    p = Page(pw, mock(cookieInfo="()=>'{\"has\":true}'", http="(id,spec)=>{const o=JSON.parse(spec); __h.push([o.url,o.cookies||'']); const b=o.url.includes('web_profile_info')?%s:%s; setTimeout(()=>onHttp(JSON.stringify({id,ok:true,status:200,body:b})),30)}" % (json.dumps(prof), json.dumps(feed))))
    p.ev("openIg('demo')"); p.wait(3000)
    h = p.ev("__h"); assert len(h) == 1 and h[0][1] == '' and p.ev("IGP.posts.length") == 12 and p.ev("IGP.more"), h
    p.ev("igMore()"); p.wait(25000)
    h = p.ev("__h"); assert len(h) >= 2 and all(x[1] == 'instagram' for x in h[1:]) and p.ev("IGP.posts.length") == 24, (h, p.ev("IGP.posts.length")); p.close()

@test
def ig_repaste_same_keeps_block(pw):   # IG 小號被擋：重貼同一個帳號不解除；換帳號才解除
    p = Page(pw, mock(saveCookies="()=>true"))
    s = "SITES.find(x=>x.ck==='instagram')"
    p.ev(f"saveCode({s}, 'sessionid=AAA; ds_user_id=1; csrftoken=c'); LS('igBlock', Date.now()+3600e3);")
    p.ev(f"saveCode({s}, 'sessionid=AAA; ds_user_id=1; csrftoken=c')"); assert p.ev("LS('igBlock') > Date.now()")
    p.ev(f"saveCode({s}, 'sessionid=BBB; ds_user_id=2; csrftoken=c')"); assert p.ev("LS('igBlock')") == 0
    p.ev(f"LS('igBlock', Date.now()+3650*86400e3); saveCode({s}, 'sessionid=BBB; ds_user_id=2; csrftoken=c')"); assert p.ev("LS('igBlock')") == 0   # 驗證完重貼同一帳號：解除
    assert 'AAA' not in p.ev("JSON.stringify(localStorage)"); p.close()

@test
def ig_ytdlp_fallback_counts(pw):   # IG 不登入抓不到改用 yt-dlp：也算次數；被說太頻繁就整條 IG 暫停
    p = Page(pw, mock(http=http_reply('<html>nothing</html>'), job="s=>{const o=JSON.parse(s); __calls.push('J'+o.cookies); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:false,msg:'HTTP Error 429: Too Many Requests'})),50)}"))
    p.ev("enqueue('https://www.instagram.com/p/ABC123/','best',null,{}); pump();"); p.wait(28000)
    assert p.ev("__calls.filter(x=>/^J/.test(x))") == ['J'], p.ev("__calls")
    assert p.ev("LS('igPubBlock') > Date.now()") and p.ev("igPubHits().length") >= 3; p.close()

@test
def gate_backoff_and_daycap(pw):   # 6 小時內第二次被說太頻繁：暫停加倍；一天上限＝一小時上限 6 倍
    p = Page(pw, mock())
    p.ev("LS('safeLog',[]); gateCool('X')"); a = p.ev("gGet('gBlock').X - Date.now()")
    p.ev("gateCool('X')"); b = p.ev("gGet('gBlock').X - Date.now()")
    assert 29*60e3 < a < 31*60e3 and 59*60e3 < b < 61*60e3, (a, b)
    p.ev("const t=Date.now()-2*3600e3; LS('gBlock',{}); LS('gNext',{}); LS('gHits',{X:Array.from({length:240},(_, i)=>t+i)})")
    assert p.ev("gateAt('X') > Date.now() + 20*3600e3") and p.ev("gHits('X').length") == 0
    p.ev("LS('gHits',{X:Array.from({length:12},(_, i)=>Date.now()-60e3+i)}); LS('gNext',{}); gateHit('X')")   # 一小時超過 10 則：間隔拉長（TikTok 不放慢）
    assert p.ev("gGet('gNext').X - Date.now()") > 60e3; p.close()

@test
def slow_mode(pw):   # 更慢模式：間隔加倍、上限減半、一次一個；IG 不登入一小時 30 次
    p = Page(pw, mock())
    assert p.ev("S.slow=false; gcfg('YouTube')") == [4, 90, 30, 2]
    assert p.ev("S.slow=true; gcfg('YouTube')") == [8, 45, 30, 1]
    p.ev("LS('igPubHits', Array.from({length:30},(_, i)=>Date.now()-1000*i).reverse())")
    assert p.ev("igPubReadyAt() > Date.now() + 3000e3"); p.close()

@test
def net_error_waits(pw):   # 網路斷了：不換方式，等 30 秒同一方式再試
    p = Page(pw, mock(job="s=>{const o=JSON.parse(s); __calls.push([Date.now(), o.args.length]); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:false,msg:'<urlopen error [Errno 101] Network is unreachable>'})),50)}"))
    p.ev("enqueue('https://vimeo.com/123456','best',null,{}); pump();"); p.wait(3000)
    c = p.ev("__calls"); assert len(c) == 1 and p.ev("Q[0].state") == 'wait' and p.ev("Q[0].k") == 0 and p.ev("gateAt('Vimeo') - Date.now()") > 25e3, c; p.close()

@test
def retry_cap(pw):   # 一則最多自動重試 4 次（YouTube 有 5 種方式也一樣）
    p = Page(pw, mock(job="s=>{const o=JSON.parse(s); __calls.push(Date.now()); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:false,msg:'HTTP Error 403: Forbidden'})),30)}"))
    p.ev("S.ytFast=false; enqueue('https://www.youtube.com/watch?v=dQw4w9WgXcQ','best',null,{}); pump();"); p.wait(40000)
    c = p.ev("__calls"); assert len(c) == 5 and p.ev("Q[0].state") == 'bad', (len(c), p.ev("Q[0].state")); p.close()

@test
def ig_profile_dl_no_extra(pw):   # IG 帳號頁（不登入）下載單張照片：不用每則再問 IG；多張的才再讀
    nodes = [{"node": {"shortcode": "S%d" % i, "display_url": "https://cdn/a.jpg", "is_video": False, "__typename": "GraphImage"}} for i in range(2)]
    nodes.append({"node": {"shortcode": "CAR", "display_url": "https://cdn/c.jpg", "is_video": False, "__typename": "GraphSidecar"}})
    body = json.dumps({"data": {"user": {"id": "77", "is_private": False, "edge_owner_to_timeline_media": {"count": 3, "edges": nodes}}}})
    p = Page(pw, mock(http=http_reply(body), fetchJob="s=>{const o=JSON.parse(s); __calls.push('F'+o.items.length); setTimeout(()=>onDone(JSON.stringify({id:o.id,ok:true,files:[{name:'a.jpg',uri:'x',mime:'image/jpeg'}]})),30)}"))
    p.ev("openIg('demo')"); p.wait(2500)
    p.ev("IGP.sel = new Set(['S0','S1','CAR']); $('#igDl').click()"); p.wait(25000)
    f = p.ev("__calls.filter(x=>/^F/.test(x))"); urls = [x[1] for x in p.ev("__h")]
    assert f[:2] == ['F1', 'F1'], (f, urls)
    assert sum('web_profile_info' in u for u in urls) == 1 and sum('/p/S' in u for u in urls) == 0 and any('/p/CAR' in u for u in urls), urls; p.close()

@test
def strict_no_preview_probe(pw):   # 手動貼 X 單則：不先解析；按下載才問一次，標題等下載時再補
    p = Page(pw, mock(probe="()=>__calls.push('probe')", job="s=>__calls.push('job:'+JSON.parse(s).title)"))
    p.ev("S.ttHd=false; urlBox.value='https://x.com/abc/status/1834567890123'; onInput()"); p.wait(1200)
    p.ev("$('#bGo').click()"); p.wait(800)
    assert p.ev("__calls") == ['job:'], p.ev("__calls"); p.close()

@test
def relax_tiktok_telegram(pw):   # 12/10：TikTok、Telegram 不受更慢模式和放慢規則影響；IG／X 照舊
    p = Page(pw, mock())
    assert p.ev("S.slow=true; [gcfg('TikTok'), gcfg('Telegram'), gcfg('X')]") == [[2, 600, 15, 2], [0, 0, 0, 3], [12, 20, 30, 1]]
    assert p.ev("[gapAt('TikTok', 50), gapAt('X', 50) > 100]") == [2, True]; p.close()

@test
def player_native_fallback(pw):   # H.264 照樣用網頁播放器；網頁播放器播放出錯 → 記住這個檔，改用手機解碼
    p = Page(pw, mock(mediaInfo="u=>JSON.stringify({v:'video/avc',a:'audio/mp4a-latm'})", natLoad="(u)=>__calls.push('L:'+u)"))
    assert p.ev("needNative('content://x/avc1')") is False and p.ev("LS('mInfo')['content://x/avc1']") == 0
    p.ev("playF([{name:'b.mp4',uri:'content://x/avc1',mime:'video/mp4'}], 'B', 0)"); p.wait(1500)   # 假網址播不了 → error
    assert p.ev("__calls") == ['L:content://x/avc1'] and p.ev("LS('mInfo')['content://x/avc1']") == 1, p.ev("__calls"); p.close()

@test
def player_native_inline(pw):   # 外殼 0.1.31：HEVC 等改用手機解碼，但還是同一個播放器（時間、拖曳、上下換一則都照舊）
    mk = "(...a)=>__calls.push(%s)"
    p = Page(pw, mock(mediaInfo="u=>JSON.stringify({v:'video/hevc',a:'audio/mp4a-latm'})", natLoad=mk % "'L:'+a[0]", natSeek=mk % "'S:'+a[0]", natPlay=mk % "'P'", natPause=mk % "'Z'", natStop=mk % "'X'", natRate=mk % "'R'", natLoop=mk % "'O'", natFill=mk % "'F'", playNative=mk % "'ACT'"))
    p.ev("playF([{name:'a.mov',uri:'content://x/h1',mime:'video/quicktime'},{name:'b.mov',uri:'content://x/h2',mime:'video/quicktime'}], 'A', 0)"); p.wait(400)
    assert 'L:content://x/h1' in p.ev("__calls") and 'ACT' not in p.ev("__calls") and p.ev("$('#pErr').hidden") and p.ev("document.documentElement.classList.contains('natv')")
    p.ev("onNat(JSON.stringify({ev:'meta',d:120000,t:0})); onNat(JSON.stringify({ev:'play'})); onNat(JSON.stringify({ev:'time',t:30000,d:120000}))"); p.wait(200)
    assert p.ev("$('#pDur').textContent") == '2:00' and p.ev("$('#pCur').textContent") == '0:30' and p.ev("pv.paused") is False
    p.ev("pJump(10)"); assert any(str(x).startswith('S:4') for x in p.ev("__calls")), p.ev("__calls")
    p.ev("onNat(JSON.stringify({ev:'ended'}))"); p.wait(400)   # 播完自動換下一則（一樣用手機解碼）
    assert 'L:content://x/h2' in p.ev("__calls") and p.ev("P.i") == 1
    p.ev("pClose()"); assert 'X' in p.ev("__calls") and not p.ev("document.documentElement.classList.contains('natv')") and p.ev("typeof Object.getOwnPropertyDescriptor(pv,'currentTime')") == 'undefined'; p.close()

if __name__ == '__main__':
    args = sys.argv[1:]
    if args[:1] == ['-j']:   # python3 run_all.py -j：分兩半同時跑，快一倍
        import subprocess; names = list(T); h = len(names) // 2
        ps = [subprocess.Popen([sys.executable, __file__, *part], stdout=subprocess.PIPE, text=True) for part in (names[:h], names[h:])]
        outs = [x.communicate()[0] for x in ps]; print(''.join(o.replace('全部通過\n', '') for o in outs).strip())
        ok = all(x.returncode == 0 for x in ps); print('全部通過' if ok else '有失敗'); sys.exit(0 if ok else 1)
    names = args or list(T); bad = 0
    with sync_playwright() as pw:
        for n in names:
            t0 = time.time()
            try: T[n](pw); print(f'PASS {n} ({time.time()-t0:.0f}s)')
            except Exception as e: bad += 1; print(f'FAIL {n}: {e}'); traceback.print_exc(limit=1)
    print('全部通過' if not bad else f'{bad} 項失敗'); sys.exit(1 if bad else 0)
