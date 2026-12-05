"""畫面（app/src/main/assets/www）的自動測試小工具：用無頭 Chrome 開 index.html，外殼（window.YTD）用假的代替。
用法：pip install playwright；python3 tests/ui/run_all.py（要有 Chrome，路徑可用環境變數 CHROME 指定）"""
import os, json
from playwright.sync_api import sync_playwright

WWW = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'app', 'src', 'main', 'assets', 'www'))
CHROME = os.environ.get('CHROME', '/usr/bin/google-chrome')
BASE = """window.__clip='';window.__calls=[];window.__toastTop=[];window.__h=[];
window.YTD=new Proxy({paste:()=>window.__clip, shellVer:()=>'YTD_V0.1.28', uiVer:()=>'', env:()=>'{}', netInfo:()=>'{"online":true,"wifi":true}', jobsState:()=>'[]', coreState:()=>'{"ready":true}',
 toastTop:m=>__toastTop.push(m), job:s=>__calls.push('job:'+JSON.parse(s).url+'|ck='+JSON.parse(s).cookies), fetchJob:s=>__calls.push('fetch'), cancel:id=>__calls.push('cancel:'+id), probe:()=>__calls.push('probe'),
 http:()=>{}, webGet:(id)=>setTimeout(()=>onWebGet(JSON.stringify({id,ok:false,msg:'TIMEOUT'})),20), bgDone:()=>__calls.push('bgDone'), sweep:()=>0, storage:()=>'{"all":1e8,"tmp":0,"cache":0}', fileExists:()=>true, cookieInfo:()=>'{"has":false}'
 /*OVERRIDES*/},{get:(t,k)=>t[k]||(()=>'')});"""

def mock(**over):
    """over：外殼函式名稱 → JS 原始碼（蓋過預設）"""
    return BASE.replace('/*OVERRIDES*/', ''.join(f', {k}:{v}' for k, v in over.items()))

def http_reply(body, status=200):
    """假的 http：記下網址和帶的登入，回固定內容"""
    return "(id,spec)=>{const o=JSON.parse(spec); __h.push([Date.now(),o.url,o.cookies||'']); setTimeout(()=>onHttp(JSON.stringify({id,ok:true,status:%d,body:%s})),30)}" % (status, json.dumps(body))

class Page:
    def __init__(self, pw, init, w=420, h=900, dark=True):
        self.b = pw.chromium.launch(executable_path=CHROME, args=['--autoplay-policy=no-user-gesture-required'])
        c = self.b.new_context(viewport={'width': w, 'height': h}, color_scheme='dark' if dark else 'light')
        c.add_init_script(init)
        self.g = c.new_page(); self.errors = []
        self.g.on('pageerror', lambda e: self.errors.append(str(e)))
        self.g.goto('file://' + WWW + '/index.html'); self.g.wait_for_timeout(600)
        self.g.evaluate("for (const k of Object.keys(localStorage)) if (/^ytd_(g|ig)/.test(k)) localStorage.removeItem(k); for (const k in LSC) if (/^(g|ig)/.test(k)) delete LSC[k]; Q.length=0; LS('hist',[]); LS('doneKeys',[]);")
    def ev(self, js): return self.g.evaluate(js)
    def wait(self, ms): self.g.wait_for_timeout(ms)
    def close(self): self.b.close()
