"""Google rank check with a visible cursor, run inside browser_exec (live Chrome).

Usage (each browser_exec call re-execs this file; state lives in the workspace):
    rc_setup(client, keywords, lat, lon, place='', label='', pages=2)
    rc_run(4)        # repeat until 'done'
    rc_finish()      # CSV + markdown table, closes private window
"""
import csv, datetime, glob, json, os, random, re, time

_WS = os.environ.get('BH_AGENT_WORKSPACE', '.')
_STATE = os.path.join(_WS, 'rankcheck_state.json')
MAX_ROTATIONS = 3
def _vault():
    """Obsidian vault from OBSIDIAN_VAULT_PATH (process env, or the Hermes .env file)."""
    v = os.environ.get('OBSIDIAN_VAULT_PATH', '')
    if not v:
        for envf in (os.path.expandvars(r'%LOCALAPPDATA%\hermes\.env'), os.path.expanduser('~/.hermes/.env')):
            try:
                for line in open(envf, encoding='utf-8'):
                    if line.strip().startswith('OBSIDIAN_VAULT_PATH='):
                        v = line.split('=', 1)[1].strip().strip('"').strip("'")
            except OSError:
                pass
            if v:
                break
    return v if v and os.path.isdir(v) else ''


# Reports go to <vault>/Rank Reports when an Obsidian vault is configured, else ~/Documents/Rank Reports
_REPORT_DIR = os.path.join(_vault() or os.path.join(os.path.expanduser('~'), 'Documents'), 'Rank Reports')

_CURSOR_JS = r"""(()=>{if(window.__hc)return;const c=document.createElement('div');
c.innerHTML='<svg width="30" height="30" viewBox="0 0 24 24"><path d="M3 2l7 19 2.5-7.5L20 11z" fill="#7c3aed" stroke="white" stroke-width="1.5"/></svg>';
Object.assign(c.style,{position:'fixed',left:(window.__hcx||60)+'px',top:(window.__hcy||60)+'px',zIndex:2147483647,pointerEvents:'none',transition:'left .6s ease,top .6s ease',filter:'drop-shadow(0 2px 3px rgba(0,0,0,.4))'});
document.documentElement.appendChild(c);window.__hc=c;
window.__hcMove=(x,y)=>{window.__hcx=x;window.__hcy=y;c.style.left=x+'px';c.style.top=y+'px'};
window.__hcClick=()=>{const r=document.createElement('div');Object.assign(r.style,{position:'fixed',left:(parseFloat(c.style.left)-12)+'px',top:(parseFloat(c.style.top)-12)+'px',width:'24px',height:'24px',borderRadius:'50%',border:'3px solid #7c3aed',zIndex:2147483646,pointerEvents:'none',transition:'transform .5s,opacity .5s'});document.documentElement.appendChild(r);setTimeout(()=>{r.style.transform='scale(2.5)';r.style.opacity='0'},20);setTimeout(()=>r.remove(),650)};})()"""

_PARSE_JS = r"""(()=>{const D='__DOMAIN__';const seen=new Set();const out=[];
for(const h of document.querySelectorAll('#rso h3')){const a=h.closest('a');if(!a||!a.href||!a.href.startsWith('http'))continue;
 if(h.closest('[data-initq],[jsname="yEVEwb"],g-scrolling-carousel,g-section-with-header'))continue;
 const block=a.closest('.MjjYud')||a.closest('[data-hveid]')||a.parentElement;
 const cite=((block.querySelector('cite')||{}).innerText||'').trim();
 const shown=cite.split(/\s*›/)[0].trim();
 let u=null;try{u=new URL(a.href)}catch(e){}
 const direct=u&&!/(^|\.)google\./.test(u.hostname);
 let host='';if(direct)host=u.hostname;else if(shown){try{host=new URL(shown.startsWith('http')?shown:'https://'+shown).hostname}catch(e){host=shown}}
 if(!host||/(^|\.)google\./.test(host))continue;
 host=host.replace(/^www\./,'');
 const key=host+'|'+h.innerText;if(seen.has(key))continue;seen.add(key);
 out.push({url:direct?a.href:cite,host,title:h.innerText.slice(0,90),client:host.endsWith(D)||block.innerHTML.includes(D)});}
const other=[...document.querySelectorAll('a[href*="'+D+'"]')].filter(a=>!a.querySelector('h3')&&!a.closest('#rso h3')).map(a=>{const b=a.closest('[data-hveid]');return (a.innerText||'link').trim().slice(0,30)+' -> '+a.href.slice(0,80)});
const body=document.body.innerText;
return JSON.stringify({results:out,other:[...new Set(other)].slice(0,4),
 captcha:location.pathname.startsWith('/sorry')||/unusual traffic from your computer/i.test(body),
 hasNext:!!document.querySelector('a#pnnext'),aio:/AI Overview/.test(body)});})()"""

_LOC_JS = r"""(()=>{const t=document.body.innerText;const i=t.lastIndexOf('Update location');if(i<0)return '';const s=t.slice(Math.max(0,i-160),i).split('\n').map(x=>x.trim()).filter(x=>/From your/.test(x));return s.length?s[s.length-1]:''})()"""

_AIO_LIB = r"""const norm=s=>(s||'').toLowerCase().replace(/[^a-z0-9]/g,'');
const vis=e=>!!e&&e.getBoundingClientRect().height>0;
const itemsOf=l=>[...l.children].filter(x=>(x.tagName==='LI'||x.getAttribute('role')==='listitem')&&(x.innerText||'').trim());
const lines=li=>(li.innerText||'').split('\n').map(x=>x.trim()).filter(Boolean);
const isCard=li=>{const p=lines(li);return p.length>=2&&p[0].length<=60&&!!li.querySelector('img')};
const readItem=li=>{const p=lines(li);const h=li.outerHTML;const cand=[];const fm=h.match(/faviconV2\?url=([^&"]+)/);if(fm)cand.push(decodeURIComponent(fm[1]));
 (h.match(/https?:\/\/[^"'\s<>&]+/g)||[]).forEach(u=>{if(!/google\.|gstatic|googleusercontent|ggpht|schema\.org|w3\.org/.test(u))cand.push(u)});
 let host='';for(const u of cand){try{host=new URL(u).hostname.replace(/^www\./,'');break}catch(e){}}
 const gbp=!host||/(^|\.)google\./.test(host);return {name:(p[0]||'').slice(0,60),title:(p[1]||'').slice(0,90),host:gbp?'':host,type:gbp?'google_business':'web'}};
const aioBox=()=>{const h=[...document.querySelectorAll('h1,h2,div,span')].find(e=>e.childElementCount<3&&(e.innerText||'').trim()==='AI Overview'&&vis(e));if(!h)return null;
 let b=h;for(let i=0;i<16&&b.parentElement;i++){b=b.parentElement;if(b.querySelector('[aria-label$="AI Overview"],[aria-label$="related results"]')&&(b.innerText||'').length>200)return b;}
 b=h;for(let i=0;i<10&&b.parentElement;i++){b=b.parentElement;if([...b.querySelectorAll('ul,[role=list]')].some(l=>itemsOf(l).length&&itemsOf(l).every(isCard)))return b;}return h.parentElement;};"""

_AIO_JS = r"""(()=>{__LIB__
const box=aioBox();if(!box)return JSON.stringify({present:false});
let layout='none',lists=[];
const btn=[...box.querySelectorAll('[aria-label$="related results"]')].find(vis);
if(btn){let q=btn;for(let i=0;i<8&&q;i++){q=q.parentElement;const u=q&&[...q.querySelectorAll('ul,[role=list]')].filter(l=>vis(l)&&itemsOf(l).length);if(u&&u.length){lists=[u.sort((x,y)=>itemsOf(y).length-itemsOf(x).length)[0]];layout='panel';break;}}}
if(!lists.length){lists=[...box.querySelectorAll('ul,[role=list]')].filter(l=>vis(l)&&!l.closest('[role=dialog]')&&itemsOf(l).length&&itemsOf(l).every(isCard));
 lists=lists.filter(l=>!lists.some(o=>o!==l&&o.contains(l)));if(lists.length)layout='cards';}
const items=[];const seen=new Set();let k=0;
for(const l of lists)for(const li of itemsOf(l)){const it=readItem(li);const key=it.host+'|'+norm(it.title);if(seen.has(key))continue;seen.add(key);li.setAttribute('data-hc-i',String(k));it.idx=k++;items.push(it);}
let body=box.innerText||'';for(const l of lists)body=body.replace(l.innerText,'');
const chips=[...box.querySelectorAll('button[aria-label="Related results"]')].filter(vis).length;
return JSON.stringify({present:true,layout,items,chips,body:norm(body).slice(0,30000)});})()""".replace('__LIB__', _AIO_LIB)

_AIO_DIALOG_JS = r"""(()=>{__LIB__
const d=[...document.querySelectorAll('[role=dialog]')].filter(vis);const out=[];
for(const dl of d)for(const l of dl.querySelectorAll('ul,[role=list]'))for(const li of itemsOf(l))if(isCard(li))out.push(readItem(li));
return JSON.stringify(out);})()""".replace('__LIB__', _AIO_LIB)


# ---------- state ----------
def _load():
    return json.load(open(_STATE, encoding='utf-8'))


def _save(st):
    json.dump(st, open(_STATE, 'w', encoding='utf-8'), indent=1)


# ---------- window / cursor ----------
def _raise_window(tid):
    try:
        wid = cdp('Browser.getWindowForTarget', targetId=tid)['windowId']
        cdp('Browser.setWindowBounds', windowId=wid, bounds={'windowState': 'minimized'})
        time.sleep(0.4)
        cdp('Browser.setWindowBounds', windowId=wid, bounds={'windowState': 'normal'})
        time.sleep(0.2)
        cdp('Browser.setWindowBounds', windowId=wid, bounds={'windowState': 'maximized'})
    except Exception as e:
        print('raise window:', e)
    cdp('Target.activateTarget', targetId=tid)
    time.sleep(0.6)


def _attach(st):
    switch_tab(st['tid'], activate=True)
    _raise_window(st['tid'])
    cdp('Emulation.setGeolocationOverride', latitude=st['lat'], longitude=st['lon'], accuracy=50)
    try:
        cdp('Emulation.setFocusEmulationEnabled', enabled=True)
    except Exception:
        pass
    r = cdp('Runtime.evaluate', _response_timeout=15, expression='document.visibilityState', returnByValue=True)
    return r.get('result', {}).get('value')


def _cursor():
    js(_CURSOR_JS)


def _move(x, y, pause=0.7):
    _cursor()
    js(f'window.__hcMove({int(x)},{int(y)})')
    time.sleep(pause)


def _vclick(x, y):
    _move(x, y)
    js('window.__hcClick()')
    click_at_xy(int(x), int(y))


def _center(sel=None, text=None):
    if text:
        expr = "[...document.querySelectorAll('a,span,div[role=button]')].find(e=>e.innerText&&e.innerText.trim()===%s)" % json.dumps(text)
    else:
        expr = 'document.querySelector(%s)' % json.dumps(sel)
    return js("(()=>{const e=%s;if(!e)return null;e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return [Math.round(b.left+Math.min(b.width/2,200)),Math.round(b.top+b.height/2)]})()" % expr)


def _vscroll(steps=4):
    w = js('window.innerWidth'); h = js('window.innerHeight')
    _move(int(min(w * 0.35, 650)), int(h * 0.6), 0.4)
    for _ in range(steps):
        js("window.scrollBy({top:%d,behavior:'smooth'})" % random.randint(450, 650))
        time.sleep(random.uniform(0.6, 1.0))


def _settle():
    time.sleep(1.0); wait_for_load(); time.sleep(random.uniform(1.5, 2.5))


# ---------- search ----------
def _search(st, kw):
    if 'google.' not in js('location.hostname'):
        goto_url('https://www.google.com/?hl=%s&gl=%s' % (st['hl'], st['gl'])); _settle()
    js('window.scrollTo(0,0)'); time.sleep(0.3)
    c = _center('textarea[name=q],input[name=q]')
    _vclick(*c); time.sleep(0.3)
    press_key('a', modifiers=2); press_key('Backspace')
    for ch in kw:
        type_text(ch); time.sleep(random.uniform(0.03, 0.09))
    time.sleep(0.4); press_key('Enter'); _settle()


def _ensure_location(st):
    loc = js(_LOC_JS) or ''
    if 'From your device' in loc and (not st.get('place') or st['place'].lower() in loc.lower()):
        return loc
    c = _center(text='Update location')
    if c:
        _vclick(*c); time.sleep(5); wait_for_load(); time.sleep(1)
    return js(_LOC_JS) or loc


def _norm(x):
    return re.sub(r'[^a-z0-9]', '', (x or '').lower())


def _brands(st):
    b = st.get('brands')
    if b is None:
        b = [t for t in [_norm(st['client'].split('.')[0])] if len(t) >= 4]
    return b


def _aio_check(st):
    """Expand the AI Overview, collect every cited source in display order, find the client."""
    btn = "[...document.querySelectorAll('[aria-label=\"%s\"]')].find(e=>e.getBoundingClientRect().height>0)"
    def center_of(expr):
        return js("(()=>{const e=%s;if(!e)return null;e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return [Math.round(b.left+b.width/2),Math.round(b.top+b.height/2)]})()" % expr)
    for _ in range(8):  # the AI Overview streams in; wait for its controls
        if js("!!(%s||%s)" % (btn % 'Show more AI Overview', btn % 'Show all related results')):
            break
        time.sleep(0.8)
    c = center_of(btn % 'Show more AI Overview')
    if c:
        _vclick(*c); time.sleep(2.0)
    c = center_of(btn % 'Show all related results')
    if c:
        _vclick(*c); time.sleep(2.0)
    for _ in range(4):  # cards can render after the text; retry briefly before trusting an empty list
        a = json.loads(js(_AIO_JS))
        if not a.get('present') or a.get('items'):
            break
        time.sleep(1.5)
    if not a.get('present'):
        return {'aio': False}
    items = a['items']
    if a['layout'] != 'panel':
        # cards layout: each link chip opens a pop-up that can cite extra sources
        seen = {i['host'] + '|' + _norm(i['title']) for i in items}
        for n in range(min(a.get('chips', 0), 8)):
            c = center_of("[...document.querySelectorAll('button[aria-label=\"Related results\"]')].filter(e=>e.getBoundingClientRect().height>0)[%d]" % n)
            if not c:
                break
            _vclick(*c); time.sleep(1.6)
            for it in json.loads(js(_AIO_DIALOG_JS)):
                key = it['host'] + '|' + _norm(it['title'])
                if key not in seen:
                    seen.add(key); it['idx'] = None; items.append(it)
            press_key('Escape'); time.sleep(0.6)
    brands = _brands(st); D = st['client']
    pos, hit = None, None
    for n, it in enumerate(items, 1):
        it['pos'] = n
        if (it['host'] and (it['host'] == D or it['host'].endswith('.' + D))) or any(b in _norm(it['name'] + ' ' + it['title']) for b in brands):
            pos, hit = n, it
            break
    for n, it in enumerate(items, 1):
        it['pos'] = n
    if hit is not None and hit.get('idx') is not None:
        c = js("(()=>{const e=document.querySelector('[data-hc-i=\"%d\"]');if(!e)return null;e.style.outline='3px solid #7c3aed';e.style.outlineOffset='-3px';e.style.borderRadius='10px';e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return [Math.round(b.left+40),Math.round(b.top+b.height/2)]})()" % hit['idx'])
        time.sleep(0.6)
        if c: _move(*c, pause=1.5)
    mention = any(b in a.get('body', '') for b in brands + [_norm(D)])
    return {'aio': True, 'aio_total': len(items), 'aio_pos': pos, 'aio_layout': a['layout'],
            'aio_listed_as': (hit['host'] or 'Google Business card: ' + hit['title']) if hit else '',
            'aio_mention': mention,
            'aio_sources': ['%d. %s' % (i['pos'], i['host'] or ('[GBP] ' + i['title'])) for i in items]}

def _check(st, kw):
    D = st['client']
    _search(st, kw)
    rec = {'keyword': kw, 'position': None, 'page': None, 'url': '', 'also': [], 'aio': False,
           'captcha': False, 'checked': 0, 'location': '', 'top3': [],
           'aio_total': 0, 'aio_pos': None, 'aio_listed_as': '', 'aio_mention': False, 'aio_sources': [],
           'at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}
    offset = 0
    for p in range(1, st['pages'] + 1):
        d = json.loads(js(_PARSE_JS.replace('__DOMAIN__', D)))
        if d['captcha']:
            rec['captcha'] = True; return rec
        if p == 1:
            if not st.get('loc_ok'):
                loc = _ensure_location(st)
                st['loc_ok'] = 'From your device' in loc
                if st['loc_ok']:
                    _search(st, kw); d = json.loads(js(_PARSE_JS.replace('__DOMAIN__', D)))
            rec['location'] = js(_LOC_JS) or ''
            rec['top3'] = [r['host'] for r in d['results'][:3]]
            rec['aio'] = bool(d['aio'])
            if d['aio'] and st.get('aio'):  # only when the user asked for the AI Overview check
                rec.update(_aio_check(st))
        rec['also'] += d['other']
        hit = next(((i, r) for i, r in enumerate(d['results']) if r['client']), None)
        _cursor(); _vscroll(4)
        if hit:
            rec.update(position=offset + hit[0] + 1, page=p, url=hit[1]['url'])
            c = js(r"""(()=>{const D='%s';for(const h of document.querySelectorAll('#rso h3')){const a=h.closest('a');const bl=a&&(a.closest('.MjjYud')||a.closest('[data-hveid]'));if(a&&bl&&bl.innerHTML.includes(D)){bl.style.outline='3px solid #7c3aed';bl.style.outlineOffset='6px';bl.style.borderRadius='8px';h.scrollIntoView({block:'center'});const b=h.getBoundingClientRect();return [Math.round(b.left+40),Math.round(b.top+b.height/2)]}}})()""" % D)
            time.sleep(0.6)
            if c: _move(*c, pause=1.5)
            offset += len(d['results'])
            break
        offset += len(d['results'])
        if p < st['pages'] and d['hasNext']:
            c = _center('a#pnnext'); time.sleep(0.4)
            _vclick(*c); _settle()
        else:
            if p < st['pages']:
                rec['serp_end'] = p  # Google ran out of pages before the requested depth
            break
    rec['checked'] = offset
    rec['also'] = list(dict.fromkeys(rec['also']))
    return rec


# ---------- public API ----------

def _open_window(hl, gl, private=True):
    """private=True: isolated incognito-style context (no logins, no extensions).
    private=False: new window in the user's normal profile, so a browser VPN extension applies."""
    url = 'https://www.google.com/?hl=%s&gl=%s' % (hl, gl)
    if private:
        ctx = cdp('Target.createBrowserContext')['browserContextId']
        tid = cdp('Target.createTarget', url=url, browserContextId=ctx, newWindow=True)['targetId']
        cdp('Browser.grantPermissions', permissions=['geolocation'], origin='https://www.google.com', browserContextId=ctx)
    else:
        ctx = None
        tid = cdp('Target.createTarget', url=url, newWindow=True)['targetId']
        cdp('Browser.grantPermissions', permissions=['geolocation'], origin='https://www.google.com')
    return ctx, tid


def _close_window(st):
    try:
        if st.get('ctx'):
            cdp('Target.disposeBrowserContext', browserContextId=st['ctx'])
        elif st.get('tid'):
            cdp('Target.closeTarget', targetId=st['tid'])
    except Exception:
        pass
    st['ctx'] = st['tid'] = None


def _window_ip(st):
    """Public IP as seen FROM the search window (catches a browser VPN that doesn't apply there)."""
    try:
        goto_url('https://ipinfo.io/json'); wait_for_load(); time.sleep(0.5)
        d = json.loads(js('document.body.innerText'))
        info = {'ip': d.get('ip', ''), 'city': d.get('city', ''), 'country': d.get('country', '')}
    except Exception as e:
        info = {'ip': '', 'city': '', 'country': '', 'error': str(e)[:80]}
    goto_url('https://www.google.com/?hl=%s&gl=%s' % (st['hl'], st['gl'])); _settle()
    st['ip'] = info
    return info


def _ip_line(st):
    ip = st.get('ip') or {}
    line = 'window IP %s (%s, %s)' % (ip.get('ip') or '?', ip.get('city') or '?', ip.get('country') or '?')
    want = st.get('vpn_country', st['gl']).upper()
    if st.get('vpn') in ('agent', 'user') and ip.get('country', '').upper() != want:
        line += ('\nVPN_NOT_ACTIVE: the search window is not on a %s IP. Stop and tell the user. '
                 'If they use a browser VPN extension: it does not run in the private window; '
                 'either allow it in Incognito (chrome://extensions -> Details) or re-run rc_setup with window=\'normal\'.' % want)
    return line


def rc_setup(client, keywords, lat, lon, place='', label='', pages=2, hl='en', gl='us', brand=None, aio=False,
             vpn='none', window='private', vpn_country=None):
    """Start a NEW run: private window in the user's Chrome, location override, fresh state."""
    if os.path.exists(_STATE):
        try:
            old = _load(); _close_window(old)
        except Exception:
            pass
    client = client.lower().replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
    ctx, tid = _open_window(hl, gl, private=(window != 'normal'))
    st = dict(client=client, keywords=[k.strip() for k in keywords if k.strip()], lat=lat, lon=lon,
              place=place, label=label or client.split('.')[0], pages=pages, hl=hl, gl=gl,
              ctx=ctx, tid=tid, next=0, results=[], loc_ok=False, rotations=0, captcha_streak=0, aio=bool(aio),
              vpn=vpn, window=window, vpn_country=(vpn_country or gl).upper(),
              started=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
    brands = [client.split('.')[0]] + ([brand] if isinstance(brand, str) else list(brand or []))
    st['brands'] = list(dict.fromkeys(t for t in map(_norm, brands) if len(t) >= 4))
    _save(st)
    vis = _attach(st); wait_for_load()
    _window_ip(st); _save(st)
    geo = cdp('Runtime.evaluate', _response_timeout=15, awaitPromise=True, returnByValue=True,
              expression="new Promise(r=>navigator.geolocation.getCurrentPosition(p=>r(p.coords.latitude.toFixed(4)+','+p.coords.longitude.toFixed(4)),e=>r('ERR '+e.message),{timeout:8000}))")
    return 'setup ok: %d keywords, client=%s, brands=%s, depth=%d pages (top ~%d), AI Overview check=%s, vpn=%s, window=%s/%s, device geo=%s\n%s' % (
        len(st['keywords']), client, st['brands'], pages, pages * 10, 'ON' if st['aio'] else 'off', vpn, window, vis, geo.get('result', {}).get('value'), _ip_line(st))


def rc_new_window():
    """After a CAPTCHA + VPN reconnect: open a fresh private window, keep progress."""
    st = _load()
    _close_window(st)
    st['ctx'], st['tid'] = _open_window(st['hl'], st['gl'], private=(st.get('window') != 'normal'))
    st['loc_ok'] = False
    _save(st)
    vis = _attach(st); wait_for_load()
    old_ip = (st.get('ip') or {}).get('ip')
    _window_ip(st); _save(st)
    same = ' (SAME IP as before: the reconnect did not change it)' if old_ip and old_ip == st['ip'].get('ip') and st.get('vpn') != 'none' else ''
    return 'new window ok (%s); resume at keyword %d/%d; rotations so far: %d; %s%s' % (
        vis, st['next'] + 1, len(st['keywords']), st.get('rotations', 0), _ip_line(st), same)


def rc_run(n=4):
    """Check the next n keywords. Returns a progress string."""
    st = _load()
    if st['next'] >= len(st['keywords']):
        return 'done: all %d keywords checked; call rc_finish()' % len(st['keywords'])
    if not st.get('tid'):
        return 'NO_WINDOW: call rc_new_window() first (after the VPN reconnect)'
    vis = _attach(st)
    if vis != 'visible':
        return 'HIDDEN: Chrome private window is %s; ask the user to keep it visible, then retry' % vis
    lines = []
    for _ in range(n):
        if st['next'] >= len(st['keywords']):
            break
        kw = st['keywords'][st['next']]
        rec = _check(st, kw)
        if rec['captcha']:
            st['captcha_streak'] = st.get('captcha_streak', 0) + 1
            if st['captcha_streak'] > MAX_ROTATIONS:
                _save(st)  # keep the window open so the user can solve it in place
                return '\n'.join(lines + ['CAPTCHA_GIVE_UP on "%s" after %d retries: window left open; ask the user to solve it there (or pause), then call rc_run again' % (kw, MAX_ROTATIONS)])
            _close_window(st)
            st['rotations'] = st.get('rotations', 0) + 1
            _save(st)
            todo = {'agent': 'wait ~10s, reconnect the VPN app to a new %s server yourself (computer_use)' % st.get('vpn_country', 'US'),
                    'user': 'ask the USER to reconnect/switch their VPN to a new %s server and wait for them to confirm' % st.get('vpn_country', 'US'),
                    }.get(st.get('vpn'), 'no VPN in use: wait ~60s')
            return '\n'.join(lines + ['CAPTCHA on "%s" (attempt %d/%d): window closed. Next: %s, then call rc_new_window() and rc_run again' % (kw, st['captcha_streak'], MAX_ROTATIONS, todo)])
        st['captcha_streak'] = 0
        st['results'].append(rec); st['next'] += 1; _save(st)
        pos = '#%d (p%d)' % (rec['position'], rec['page']) if rec['position'] else 'not in top %d%s' % (
            rec['checked'], ' (Google ended at page %d)' % rec['serp_end'] if rec.get('serp_end') else '')
        aio = ('AIO present' if rec['aio'] else 'no AIO') if not st.get('aio') else 'no AIO' if not rec['aio'] else ('AIO #%d of %d' % (rec['aio_pos'], rec['aio_total']) if rec.get('aio_pos') else 'AIO: not listed (%d sources)%s' % (rec.get('aio_total', 0), ', named in text' if rec.get('aio_mention') else ''))
        lines.append('%d/%d %s -> %s | %s %s| %s' % (st['next'], len(st['keywords']), kw, pos, aio,
                     ('| also: %s ' % rec['also'][0]) if rec['also'] else '', rec['location']))
        time.sleep(random.uniform(4, 8))
    if st['next'] >= len(st['keywords']):
        lines.append('done: all %d keywords checked; call rc_finish()' % len(st['keywords']))
    return '\n'.join(lines)


def _previous(label, today_path):
    files = sorted(f for f in glob.glob(os.path.join(_REPORT_DIR, label + '_*.csv')) if os.path.abspath(f) != os.path.abspath(today_path))
    if not files:
        return {}
    prev = {}
    for row in csv.DictReader(open(files[-1], encoding='utf-8-sig')):
        prev[row['keyword'].strip().lower()] = row
    return prev


def rc_finish(close_window=True):
    """Write the CSV report (with change vs. last report) and return a markdown table."""
    st = _load()
    os.makedirs(_REPORT_DIR, exist_ok=True)
    path = os.path.join(_REPORT_DIR, '%s_%s.csv' % (st['label'], datetime.date.today().isoformat()))
    prev = _previous(st['label'], path)
    cols = ['keyword', 'position', 'page', 'ranking_url', 'change_vs_last', 'also_appears', 'ai_overview',
            'aio_sources_total', 'aio_position', 'aio_change_vs_last', 'aio_listed_as', 'aio_text_mention',
            'aio_source_list', 'location', 'checked_depth', 'serp_end', 'checked_at']
    if not st.get('aio'):  # AI Overview check not requested: keep only the yes/no presence column
        cols = [c for c in cols if not c.startswith('aio_')]

    def change(old_v, new_v):
        old_v = str(old_v or '')
        if old_v.isdigit() and new_v:
            diff = int(old_v) - new_v
            return ('+%d' % diff) if diff > 0 else (str(diff) if diff < 0 else '0')
        if old_v != '' and not old_v.isdigit() and new_v:
            return 'new'
        if old_v.isdigit() and not new_v:
            return 'lost'
        return ''
    rows = []
    for r in st['results']:
        pos = r['position']
        old = prev.get(r['keyword'].lower())
        rows.append({'keyword': r['keyword'], 'position': pos or '', 'page': r['page'] or '',
                     'ranking_url': r['url'], 'change_vs_last': change(old.get('position'), pos) if old else '',
                     'also_appears': ' | '.join(r['also']),
                     'ai_overview': 'yes' if r['aio'] else 'no',
                     'aio_sources_total': r.get('aio_total', '') if r['aio'] else '',
                     'aio_position': r.get('aio_pos') or ('not listed' if r['aio'] else ''),
                     'aio_change_vs_last': change((old.get('aio_position') if old else ''), r.get('aio_pos')) if old and r['aio'] else '',
                     'aio_listed_as': r.get('aio_listed_as', ''),
                     'aio_text_mention': ('yes' if r.get('aio_mention') else 'no') if r['aio'] else '',
                     'aio_source_list': ' | '.join(r.get('aio_sources', [])),
                     'location': r['location'], 'checked_depth': r['checked'],
                     'serp_end': ('page %d' % r['serp_end']) if r.get('serp_end') else '', 'checked_at': r['at']})
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    md = ['| Keyword | Position | Change | AI Overview | Ranking URL |', '|---|---|---|---|---|']
    for r in rows:
        if not st.get('aio'):
            aio = 'present' if r['ai_overview'] == 'yes' else 'no AIO'
        elif r['ai_overview'] == 'no':
            aio = 'no AIO'
        elif str(r['aio_position']).isdigit():
            aio = '#%s of %s' % (r['aio_position'], r['aio_sources_total'])
        else:
            aio = 'not listed (%s sources)%s' % (r['aio_sources_total'], '; named in text' if r['aio_text_mention'] == 'yes' else '')
        md.append('| %s | %s | %s | %s | %s |' % (r['keyword'], r['position'] or '— (not in top %s%s)' % (r['checked_depth'], '; Google ended at %s' % r['serp_end'] if r.get('serp_end') else ''),
                                                r['change_vs_last'] or '', aio, r['ranking_url'] or ''))
    if close_window and (st.get('ctx') or st.get('tid')):
        _close_window(st); _save(st)
    found = sum(1 for r in rows if r['position'])
    # Markdown note next to the CSV, readable in Obsidian
    note = path[:-4] + '.md'
    ip = st.get('ip') or {}
    head = ['---', 'type: rank-report', 'client: %s' % st['client'], 'date: %s' % datetime.date.today().isoformat(),
            'location: %s' % (st.get('place') or ''), 'depth_pages: %s' % st['pages'], 'vpn: %s' % st.get('vpn', ''),
            'ai_overview_check: %s' % bool(st.get('aio')), 'tags: [rank-report, seo]', '---', '',
            '# Rank report: %s (%s)' % (st['client'], datetime.date.today().isoformat()), '',
            '- Location: %s (device-location override); window IP %s %s' % (st.get('place') or '', ip.get('city', ''), ip.get('country', '')),
            '- Depth: %s pages (top ~%s); VPN: %s; AI Overview check: %s' % (st['pages'], st['pages'] * 10, st.get('vpn', ''), 'on' if st.get('aio') else 'off'),
            '- %d/%d keywords ranking within the checked depth' % (found, len(rows)),
            '- Data: [[%s]]' % os.path.basename(path), '']
    with open(note, 'w', encoding='utf-8') as f:
        f.write('\n'.join(head + md) + '\n')
    return 'REPORT %s\nNOTE %s\n%d/%d keywords ranking within checked depth\n\n%s' % (path, note, found, len(rows), '\n'.join(md))
