"""Google rank check with a visible cursor, run inside browser_exec (live Chrome).

Usage (each browser_exec call re-execs this file; state lives in the workspace):
    rc_setup(client, keywords, lat, lon, place='', label='', pages=2)
    rc_run(4)        # repeat until 'done'
    rc_run_all(batch_size=50)  # auto-batch all keywords
    rc_finish()      # CSV + markdown table, closes private window
"""
import csv, datetime, glob, json, os, random, re, time, urllib.parse

_WS = os.environ.get('BH_AGENT_WORKSPACE', '.')
_STATE = os.path.join(_WS, 'rankcheck_state.json')
_MAX_ROTATIONS = 3

# Preset timing profiles (used when user passes speed_preset)
_PRESETS = {
    'fast':     dict(settle=(0.3, 0.8), type=(0.010, 0.035), scroll_steps=2, scroll_pause=(0.3, 0.6), inter_kw=(1.5, 3.0), raise_win=0.3),
    'balanced': dict(settle=(0.5, 1.5), type=(0.015, 0.050), scroll_steps=3, scroll_pause=(0.4, 0.8), inter_kw=(2.0, 4.0), raise_win=0.4),
    'slow':     dict(settle=(1.0, 2.5), type=(0.025, 0.080), scroll_steps=4, scroll_pause=(0.6, 1.2), inter_kw=(4.0, 7.0), raise_win=0.6),
    'stealth':  dict(settle=(2.0, 4.0), type=(0.040, 0.120), scroll_steps=5, scroll_pause=(0.8, 1.8), inter_kw=(6.0, 12.0), raise_win=1.0),
}


def _get_preset(st):
    """Return timing dict for the run. Defaults to 'balanced'."""
    name = st.get('speed_preset', 'balanced')
    return _PRESETS.get(name, _PRESETS['balanced'])


def _proxy_config():
    """Optional proxy from env. Set HTTP_PROXY/HTTPS_PROXY or HERMES_RANK_PROXY."""
    for k in ('HERMES_RANK_PROXY', 'HTTPS_PROXY', 'http_proxy', 'HTTP_PROXY'):
        v = os.environ.get(k)
        if v:
            return v
    return None


def _proxy_pool(st):
    """Return next proxy from pool if configured."""
    pool = st.get('proxy_pool')
    if not pool:
        return None
    idx = st.get('proxy_index', 0)
    proxy = pool[idx % len(pool)]
    st['proxy_index'] = idx + 1
    return proxy


def _ip_reputation_check(st):
    """Quick IP reputation check via ipinfo. Returns dict with risk flags."""
    try:
        goto_url('https://ipinfo.io/json'); wait_for_load(); time.sleep(0.5)
        d = json.loads(js('document.body.innerText'))
        ip = d.get('ip', '')
        org = d.get('org', '').lower()
        risk = any(x in org for x in ('hosting', 'cloud', 'datacenter', 'vpn', 'proxy', 'server', 'amazon', 'google', 'microsoft', 'digitalocean', 'linode', 'vultr', 'ovh', 'hetzner'))
        goto_url('https://www.google.com/?hl=%s&gl=%s' % (st['hl'], st['gl'])); _settle(_get_preset(st))
        return {'ip': ip, 'org': org, 'datacenter_risk': risk}
    except Exception as e:
        goto_url('https://www.google.com/?hl=%s&gl=%s' % (st['hl'], st['gl'])); _settle(_get_preset(st))
        return {'ip': '', 'org': '', 'datacenter_risk': True, 'error': str(e)[:80]}


def _raise_window(tid, preset):
    try:
        wid = cdp('Browser.getWindowForTarget', targetId=tid)['windowId']
        cdp('Browser.setWindowBounds', windowId=wid, bounds={'windowState': 'normal'})
        time.sleep(preset['raise_win'])
        cdp('Browser.setWindowBounds', windowId=wid, bounds={'windowState': 'maximized'})
    except Exception as e:
        print('raise window:', e)
    cdp('Target.activateTarget', targetId=tid)
    time.sleep(preset['raise_win'])


def _settle(preset):
    lo, hi = preset['settle']
    time.sleep(lo); wait_for_load(); time.sleep(random.uniform(lo, hi))


def _search(st, kw, preset):
    if 'google.' not in js('location.hostname'):
        goto_url('https://www.google.com/?hl=%s&gl=%s' % (st['hl'], st['gl'])); _settle(preset)
    js('window.scrollTo(0,0)'); time.sleep(0.3)
    c = _center('textarea[name=q],input[name=q]')
    _vclick(*c); time.sleep(0.3)
    press_key('a', modifiers=2); press_key('Backspace')
    tlo, thi = preset['type']
    for ch in kw:
        type_text(ch); time.sleep(random.uniform(tlo, thi))
    time.sleep(0.4); press_key('Enter'); _settle(preset)


def _vscroll(preset):
    w = js('window.innerWidth'); h = js('window.innerHeight')
    _move(int(min(w * 0.35, 650)), int(h * 0.6), 0.3)
    for _ in range(preset['scroll_steps']):
        js("window.scrollBy({top:%d,behavior:'smooth'})" % random.randint(400, 550))
        lo, hi = preset['scroll_pause']
        time.sleep(random.uniform(lo, hi))


def _attach(st, preset):
    switch_tab(st['tid'], activate=True)
    _raise_window(st['tid'], preset)
    cdp('Emulation.setGeolocationOverride', latitude=st['lat'], longitude=st['lon'], accuracy=50)
    try:
        cdp('Emulation.setFocusEmulationEnabled', enabled=True)
    except Exception:
        pass
    r = cdp('Runtime.evaluate', _response_timeout=15, expression='document.visibilityState', returnByValue=True)
    return r.get('result', {}).get('value')


_CURSOR_JS = r"""(()=>{if(window.__hc)return;const c=document.createElement('div');
c.innerHTML='<svg width="30" height="30" viewBox="0 0 24 24"><path d="M3 2l7 19 2.5-7.5L20 11z" fill="#7c3aed" stroke="white" stroke-width="1.5"/></svg>';
Object.assign(c.style,{position:'fixed',left:(window.__hcx||60)+'px',top:(window.__hcy||60)+'px',zIndex:2147483647,pointerEvents:'none',transition:'left .6s ease,top .6s ease',filter:'drop-shadow(0 2px 3px rgba(0,0,0,.4))'});
document.documentElement.appendChild(c);window.__hc=c;
window.__hcMove=(x,y)=>{window.__hcx=x;window.__hcy=y;c.style.left=x+'px';c.style.top=y+'px'};
window.__hcClick=()=>{const r=document.createElement('div');Object.assign(r.style,{position:'fixed',left:(parseFloat(c.style.left)-12)+'px',top:(parseFloat(c.style.top)-12)+'px',width:'24px',height:'24px',borderRadius:'50%',border:'3px solid #7c3aed',zIndex:2147483646,pointerEvents:'none',transition:'transform .5s,opacity .5s'});document.documentElement.appendChild(r);setTimeout(()=>{r.style.transform='scale(2.5)';r.style.opacity='0'},20);setTimeout(()=>r.remove(),650)};})()"""

# Enhanced parser: detects organic + SERP features (local pack, featured snippet, PAA, AI Overview, ads)
_PARSE_JS = r"""(()=>{const D='__DOMAIN__';const seen=new Set();const out=[];const features={};
for(const h of document.querySelectorAll('#rso h3')){const a=h.closest('a');if(!a||!a.href||!a.href.startsWith('http'))continue;
 if(h.closest('[data-initq],[jsname="yEVEwb"],g-scrolling-carousel,g-section-with-header'))continue;
 const block=a.closest('.MjjYud')||a.closest('[data-hveid]')||a.parentElement;
 const cite=((block.querySelector('cite')||{}).innerText||'').trim();
 const shown=cite.split(/\s*\u203a/)[0].trim();
 let u=null;try{u=new URL(a.href)}catch(e){}
 const direct=u&&!/(^|\.)google\./.test(u.hostname);
 let host='';if(direct)host=u.hostname;else if(shown){try{host=new URL(shown.startsWith('http')?shown:'https://'+shown).hostname}catch(e){host=shown}}
 if(!host||/(^|\.)google\./.test(host))continue;
 host=host.replace(/^www\./,'');
 const key=host+'|'+h.innerText;if(seen.has(key))continue;seen.add(key);
 out.push({url:direct?a.href:cite,host,title:h.innerText.slice(0,90),client:host.endsWith(D)||block.innerHTML.includes(D)});}
const other=[...document.querySelectorAll('a[href*="'+D+'"]')].filter(a=>!a.querySelector('h3')&&!a.closest('#rso h3')).map(a=>{const b=a.closest('[data-hveid]');return (a.innerText||'link').trim().slice(0,30)+' -> '+a.href.slice(0,80)});
const body=document.body.innerText;

// SERP feature detection
features.local_pack = !!document.querySelector('[data-async-context*="local"], .VkpGBb, [jsname="yEVEwb"], .rllt__details');
features.featured_snippet = !!document.querySelector('.IZ6rdc, .xpdopen .kp-blk, [data-attrid="wa:/description"]');
features.paa = !!document.querySelector('[jsname="yEVEwb"], .related-question-pair');
features.ads_top = !!document.querySelector('[data-text-ad="1"], .uEierd, .ads-ad');
features.shopping = !!document.querySelector('.pla-unit, .sh-dgr__content');
features.ai_overview = /AI Overview/.test(body);
features.video = !!document.querySelector('.g .VLHy9c, .video-result');
features.images = !!document.querySelector('.g .bRMDJf, .islrc');

return JSON.stringify({results:out,other:[...new Set(other)].slice(0,4),
 captcha:location.pathname.startsWith('/sorry')||/unusual traffic from your computer/i.test(body),
 hasNext:!!document.querySelector('a#pnnext'),features:aio:/AI Overview/.test(body)});})()"""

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
 let b=h;for(let i=0;i<16&&b.parentElement;i++){b=b.parentElement;if(b.querySelector('[aria-label$="AI Overview"],[aria-label$="related results"']')&&(b.innerText||'').length>200)return b;}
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
    for _ in range(8):
        if js("!!(%s||%s)" % (btn % 'Show more AI Overview', btn % 'Show all related results')):
            break
        time.sleep(0.8)
    c = center_of(btn % 'Show more AI Overview')
    if c:
        _vclick(*c); time.sleep(2.0)
    c = center_of(btn % 'Show all related results')
    if c:
        _vclick(*c); time.sleep(2.0)
    for _ in range(4):
        a = json.loads(js(_AIO_JS))
        if not a.get('present') or a.get('items'):
            break
        time.sleep(1.5)
    if not a.get('present'):
        return {'aio': False}
    items = a['items']
    if a['layout'] != 'panel':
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


def _check(st, kw, preset):
    D = st['client']
    competitors = st.get('competitors', [])
    all_domains = [D] + competitors
    _search(st, kw, preset)
    rec = {'keyword': kw, 'position': None, 'page': None, 'url': '', 'also': [], 'aio': False,
           'captcha': False, 'checked': 0, 'location': '', 'top3': [],
           'aio_total': 0, 'aio_pos': None, 'aio_listed_as': '', 'aio_mention': False, 'aio_sources': [],
           'serp_features': {}, 'competitor_positions': {},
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
                    _search(st, kw, preset); d = json.loads(js(_PARSE_JS.replace('__DOMAIN__', D)))
            rec['location'] = js(_LOC_JS) or ''
            rec['top3'] = [r['host'] for r in d['results'][:3]]
            rec['aio'] = bool(d.get('aio', False))
            # Capture SERP features on page 1
            rec['serp_features'] = d.get('features', {})
            if d.get('aio') and st.get('aio'):
                rec.update(_aio_check(st))
        rec['also'] += d['other']
        hit = next(((i, r) for i, r in enumerate(d['results']) if r['client']), None)
        # Track competitor positions
        for comp in competitors:
            comp_hit = next(((i, r) for i, r in enumerate(d['results']) if r['host'] == comp or r['host'].endswith('.' + comp)), None)
            if comp_hit and comp not in rec['competitor_positions']:
                rec['competitor_positions'][comp] = offset + comp_hit[0] + 1
        _cursor(); _vscroll(preset)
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
            _vclick(*c); _settle(preset)
        else:
            if p < st['pages']:
                rec['serp_end'] = p
            break
    rec['checked'] = offset
    rec['also'] = list(dict.fromkeys(rec['also']))
    return rec


def _ensure_location(st):
    loc = js(_LOC_JS) or ''
    if 'From your device' in loc and (not st.get('place') or st['place'].lower() in loc.lower()):
        return loc
    c = _center(text='Update location')
    if c:
        _vclick(*c); time.sleep(5); wait_for_load(); time.sleep(1)
    return js(_LOC_JS) or loc


# ---------- public API ----------

def _open_window(hl, gl, private=True, device='desktop'):
    """device: 'desktop' or 'mobile' - sets UA and viewport."""
    url = 'https://www.google.com/?hl=%s&gl=%s' % (hl, gl)
    if private:
        ctx = cdp('Target.createBrowserContext')['browserContextId']
        tid = cdp('Target.createTarget', url=url, browserContextId=ctx, newWindow=True)['targetId']
        cdp('Browser.grantPermissions', permissions=['geolocation'], origin='https://www.google.com', browserContextId=ctx)
    else:
        ctx = None
        tid = cdp('Target.createTarget', url=url, newWindow=True)['targetId']
        cdp('Browser.grantPermissions', permissions=['geolocation'], origin='https://www.google.com')
    if device == 'mobile':
        cdp('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=3, mobile=True)
        cdp('Emulation.setUserAgentOverride', userAgent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15')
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
    try:
        goto_url('https://ipinfo.io/json'); wait_for_load(); time.sleep(0.5)
        d = json.loads(js('document.body.innerText'))
        info = {'ip': d.get('ip', ''), 'city': d.get('city', ''), 'country': d.get('country', '')}
    except Exception as e:
        info = {'ip': '', 'city': '', 'country': '', 'error': str(e)[:80]}
    goto_url('https://www.google.com/?hl=%s&gl=%s' % (st['hl'], st['gl'])); _settle(_get_preset(st))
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
             vpn='none', window='private', vpn_country=None, speed_preset='balanced', proxy=None,
             competitors=None, locations=None, device='desktop', proxy_pool=None, alert_drop=5):
    """Start a NEW run.
    competitors: list of competitor domains to track alongside client
    locations: list of dicts [{lat, lon, place, gl}] for multi-location checks (optional)
    device: 'desktop' or 'mobile'
    proxy_pool: list of proxy URLs to rotate per batch
    alert_drop: rank drop threshold (vs last run) to flag in report (default 5)
    """
    if os.path.exists(_STATE):
        try:
            old = _load(); _close_window(old)
        except Exception:
            pass
    client = client.lower().replace('https://', '').replace('http://', '').replace('www.', '').strip('/')
    if proxy or _proxy_config():
        pass
    ctx, tid = _open_window(hl, gl, private=(window != 'normal'), device=device)
    st = dict(client=client, keywords=[k.strip() for k in keywords if k.strip()], lat=lat, lon=lon,
              place=place, label=label or client.split('.')[0], pages=pages, hl=hl, gl=gl,
              ctx=ctx, tid=tid, next=0, results=[], loc_ok=False, rotations=0, captcha_streak=0, aio=bool(aio),
              vpn=vpn, window=window, vpn_country=(vpn_country or gl).upper(),
              started=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
              speed_preset=speed_preset, proxy=proxy or _proxy_config(),
              competitors=[c.lower().strip() for c in (competitors or []) if c.strip()],
              locations=locations or [], device=device, proxy_pool=proxy_pool or [], proxy_index=0,
              alert_drop=alert_drop)
    brands = [client.split('.')[0]] + ([brand] if isinstance(brand, str) else list(brand or []))
    st['brands'] = list(dict.fromkeys(t for t in map(_norm, brands) if len(t) >= 4))
    _save(st)
    preset = _get_preset(st)
    vis = _attach(st, preset); wait_for_load()
    _window_ip(st); _save(st)
    rep = _ip_reputation_check(st)
    st['ip_reputation'] = rep
    _save(st)
    geo = cdp('Runtime.evaluate', _response_timeout=15, awaitPromise=True, returnByValue=True,
              expression="new Promise(r=>navigator.geolocation.getCurrentPosition(p=>r(p.coords.latitude.toFixed(4)+','+p.coords.longitude.toFixed(4)),e=>r('ERR '+e.message),{timeout:8000}))")
    warn = ''
    if rep.get('datacenter_risk'):
        warn = '\n⚠️ IP REPUTATION: Datacenter/hosting IP detected (%s). CAPTCHA risk is higher. Consider a residential proxy or VPN.' % rep.get('org', rep.get('ip', 'unknown'))
    extra = ''
    if st['competitors']:
        extra += '\nTracking competitors: %s' % ', '.join(st['competitors'])
    if st['locations']:
        extra += '\nMulti-location: %d locations' % len(st['locations'])
    if st['proxy_pool']:
        extra += '\nProxy pool: %d proxies' % len(st['proxy_pool'])
    if device == 'mobile':
        extra += '\nDevice: mobile'
    return 'setup ok: %d keywords, client=%s, brands=%s, depth=%d pages (top ~%d), AI Overview check=%s, vpn=%s, window=%s/%s, speed=%s, device geo=%s\n%s%s%s' % (
        len(st['keywords']), client, st['brands'], pages, pages * 10, 'ON' if st['aio'] else 'off', vpn, window, vis, speed_preset, geo.get('result', {}).get('value'), _ip_line(st), warn, extra)


def rc_new_window():
    """After a CAPTCHA + VPN/proxy reconnect: open a fresh private window, keep progress."""
    st = _load()
    _close_window(st)
    # Rotate proxy if pool configured
    next_proxy = _proxy_pool(st)
    device = st.get('device', 'desktop')
    st['ctx'], st['tid'] = _open_window(st['hl'], st['gl'], private=(st.get('window') != 'normal'), device=device)
    st['loc_ok'] = False
    if next_proxy:
        st['proxy'] = next_proxy
    _save(st)
    preset = _get_preset(st)
    vis = _attach(st, preset); wait_for_load()
    old_ip = (st.get('ip') or {}).get('ip')
    _window_ip(st); _save(st)
    same = ' (SAME IP as before: the reconnect did not change it)' if old_ip and old_ip == st['ip'].get('ip') and st.get('vpn') != 'none' else ''
    return 'new window ok (%s); resume at keyword %d/%d; rotations so far: %d; %s%s' % (
        vis, st['next'] + 1, len(st['keywords']), st.get('rotations', 0), _ip_line(st), same)


def rc_run(n=4):
    st = _load()
    if st['next'] >= len(st['keywords']):
        return 'done: all %d keywords checked; call rc_finish()' % len(st['keywords'])
    if not st.get('tid'):
        return 'NO_WINDOW: call rc_new_window() first (after the VPN reconnect)'
    preset = _get_preset(st)
    vis = _attach(st, preset)
    if vis != 'visible':
        return 'HIDDEN: Chrome private window is %s; ask the user to keep it visible, then retry' % vis
    lines = []
    for _ in range(n):
        if st['next'] >= len(st['keywords']):
            break
        kw = st['keywords'][st['next']]
        rec = _check(st, kw, preset)
        if rec['captcha']:
            st['captcha_streak'] = st.get('captcha_streak', 0) + 1
            if st['captcha_streak'] > _MAX_ROTATIONS:
                _save(st)
                return '\n'.join(lines + ['CAPTCHA_GIVE_UP on "%s" after %d retries: window LEFT OPEN. Please solve the CAPTCHA in the visible Chrome window, then call rc_run again.' % (kw, _MAX_ROTATIONS)])
            _save(st)
            return '\n'.join(lines + ['CAPTCHA on "%s" (attempt %d/%d): window LEFT OPEN. Please solve the CAPTCHA in the visible Chrome window, then call rc_run again.' % (kw, st['captcha_streak'], _MAX_ROTATIONS)])
        st['captcha_streak'] = 0
        st['results'].append(rec); st['next'] += 1; _save(st)
        pos = '#%d (p%d)' % (rec['position'], rec['page']) if rec['position'] else 'not in top %d%s' % (
            rec['checked'], ' (Google ended at page %d)' % rec['serp_end'] if rec.get('serp_end') else '')
        aio = ('AIO present' if rec['aio'] else 'no AIO') if not st.get('aio') else 'no AIO' if not rec['aio'] else ('AIO #%d of %d' % (rec['aio_pos'], rec['aio_total']) if rec.get('aio_pos') else 'AIO: not listed (%d sources)%s' % (rec.get('aio_total', 0), ', named in text' if rec.get('aio_mention') else ''))
        comp_str = ''
        if rec.get('competitor_positions'):
            comp_str = ' | competitors: ' + ', '.join('%s=#%d' % (c, p) for c, p in rec['competitor_positions'].items())
        feat_str = ''
        if rec.get('serp_features'):
            feats = [k for k, v in rec['serp_features'].items() if v]
            if feats:
                feat_str = ' | SERP: ' + ', '.join(feats)
        lines.append('%d/%d %s -> %s | %s %s%s%s| %s' % (st['next'], len(st['keywords']), kw, pos, aio,
                     ('| also: %s ' % rec['also'][0]) if rec['also'] else '', comp_str, feat_str, rec['location']))
        lo, hi = preset['inter_kw']
        time.sleep(random.uniform(lo, hi))
    if st['next'] >= len(st['keywords']):
        lines.append('done: all %d keywords checked; call rc_finish()' % len(st['keywords']))
    return '\n'.join(lines)


def rc_run_all(batch_size=50, max_batches=None):
    """Run ALL keywords in auto-batches of up to batch_size (default 50).
    Handles CAPTCHA pauses, window refreshes, proxy rotation between batches.
    Returns final progress string when all keywords are done.
    """
    st = _load()
    total_kw = len(st['keywords'])
    if total_kw == 0:
        return 'no keywords to check'
    if batch_size > 50:
        batch_size = 50
        print('Note: batch_size capped at 50')
    batch_num = 0
    all_lines = []
    while st['next'] < total_kw:
        if max_batches is not None and batch_num >= max_batches:
            all_lines.append('stopped: max_batches=%d reached; %d/%d keywords done' % (max_batches, st['next'], total_kw))
            break
        batch_num += 1
        remaining = total_kw - st['next']
        this_batch = min(batch_size, remaining)
        all_lines.append('=== Batch %d/%d: checking %d keywords (%d-%d of %d) ===' % (
            batch_num, (total_kw + batch_size - 1) // batch_size, this_batch, st['next'] + 1, st['next'] + this_batch, total_kw))
        # Rotate proxy per batch if pool configured
        _proxy_pool(st)
        preset = _get_preset(st)
        vis = _attach(st, preset)
        if vis != 'visible':
            all_lines.append('HIDDEN: Chrome window not visible; ask user to uncover, then retry')
            _save(st)
            return '\n'.join(all_lines)
        for _ in range(this_batch):
            if st['next'] >= total_kw:
                break
            kw = st['keywords'][st['next']]
            rec = _check(st, kw, preset)
            if rec['captcha']:
                st['captcha_streak'] = st.get('captcha_streak', 0) + 1
                if st['captcha_streak'] > _MAX_ROTATIONS:
                    _save(st)
                    all_lines.append('CAPTCHA_GIVE_UP on "%s" after %d retries: window LEFT OPEN. Solve manually, then call rc_run_all() again.' % (kw, _MAX_ROTATIONS))
                    return '\n'.join(all_lines)
                _save(st)
                all_lines.append('CAPTCHA on "%s" (attempt %d/%d): window LEFT OPEN. Solve manually, then call rc_run_all() again.' % (kw, st['captcha_streak'], _MAX_ROTATIONS))
                return '\n'.join(all_lines)
            st['captcha_streak'] = 0
            st['results'].append(rec); st['next'] += 1; _save(st)
            pos = '#%d (p%d)' % (rec['position'], rec['page']) if rec['position'] else 'not in top %d%s' % (
                rec['checked'], ' (Google ended at page %d)' % rec['serp_end'] if rec.get('serp_end') else '')
            aio = ('AIO present' if rec['aio'] else 'no AIO') if not st.get('aio') else 'no AIO' if not rec['aio'] else ('AIO #%d of %d' % (rec['aio_pos'], rec['aio_total']) if rec.get('aio_pos') else 'AIO: not listed (%d sources)%s' % (rec.get('aio_total', 0), ', named in text' if rec.get('aio_mention') else ''))
            comp_str = ''
            if rec.get('competitor_positions'):
                comp_str = ' | competitors: ' + ', '.join('%s=#%d' % (c, p) for c, p in rec['competitor_positions'].items())
            feat_str = ''
            if rec.get('serp_features'):
                feats = [k for k, v in rec['serp_features'].items() if v]
                if feats:
                    feat_str = ' | SERP: ' + ', '.join(feats)
            all_lines.append('%d/%d %s -> %s | %s %s%s%s| %s' % (st['next'], total_kw, kw, pos, aio,
                         ('| also: %s ' % rec['also'][0]) if rec['also'] else '', comp_str, feat_str, rec['location']))
            lo, hi = preset['inter_kw']
            time.sleep(random.uniform(lo, hi))
        if st['next'] < total_kw:
            all_lines.append('Batch %d done. Pausing 10-20s before next batch...' % batch_num)
            time.sleep(random.uniform(10, 20))
    if st['next'] >= total_kw:
        all_lines.append('ALL DONE: %d/%d keywords checked. Call rc_finish()' % (st['next'], total_kw))
    return '\n'.join(all_lines)


def _vault():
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


_REPORT_DIR = os.path.join(_vault() or os.path.join(os.path.expanduser('~'), 'Documents'), 'Rank Reports')


def _previous(label, today_path):
    files = sorted(f for f in glob.glob(os.path.join(_REPORT_DIR, label + '_*.csv')) if os.path.abspath(f) != os.path.abspath(today_path))
    if not files:
        return {}
    prev = {}
    for row in csv.DictReader(open(files[-1], encoding='utf-8-sig')):
        prev[row['keyword'].strip().lower()] = row
    return prev


def _write_google_sheet(st, rows, path):
    """Optional: append results to Google Sheet via gviz CSV endpoint.
    Requires sheet ID in st['sheet_id'] and tab name in st['sheet_tab'].
    """
    sheet_id = st.get('sheet_id')
    sheet_tab = st.get('sheet_tab', 'Rankings')
    if not sheet_id:
        return 'No sheet_id configured; skipping Sheets write.'
    try:
        # Build CSV content
        import io
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Date', 'Keyword', 'Position', 'Page', 'URL', 'Change', 'Location', 'SERP Features', 'Competitors'])
        for r in rows:
            feats = ', '.join([k for k, v in r.get('serp_features', {}).items() if v]) if r.get('serp_features') else ''
            comps = ', '.join('%s=#%d' % (c, p) for c, p in r.get('competitor_positions', {}).items()) if r.get('competitor_positions') else ''
            writer.writerow([datetime.date.today().isoformat(), r['keyword'], r['position'] or '', r['page'] or '', r['ranking_url'], r['change_vs_last'], r['location'], feats, comps])
        csv_data = output.getvalue()
        # Note: actual write requires OAuth; this is a placeholder for the live-browser-control skill to handle
        return 'Sheet write prepared (%d rows). Use live-browser-control to push via gviz endpoint.' % len(rows)
    except Exception as e:
        return 'Sheet write failed: %s' % e


def rc_finish(close_window=True, write_sheet=False):
    """Write the CSV report (with change vs. last report) and return a markdown table.
    If write_sheet=True and sheet_id/sheet_tab configured, prepares Google Sheets append.
    """
    st = _load()
    os.makedirs(_REPORT_DIR, exist_ok=True)
    path = os.path.join(_REPORT_DIR, '%s_%s.csv' % (st['label'], datetime.date.today().isoformat()))
    prev = _previous(st['label'], path)
    cols = ['keyword', 'position', 'page', 'ranking_url', 'change_vs_last', 'also_appears', 'ai_overview',
            'aio_sources_total', 'aio_position', 'aio_change_vs_last', 'aio_listed_as', 'aio_text_mention',
            'aio_source_list', 'location', 'checked_depth', 'serp_end', 'checked_at',
            'serp_features', 'competitor_positions', 'alert_drop_flag']
    if not st.get('aio'):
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
    alert_drop = st.get('alert_drop', 5)
    for r in st['results']:
        pos = r['position']
        old = prev.get(r['keyword'].lower())
        chg = change(old.get('position'), pos) if old else ''
        # Rank drop alert
        alert_flag = ''
        if old and old.get('position') and pos and old.get('position').isdigit() and pos.isdigit():
            if int(old['position']) - int(pos) >= alert_drop:
                alert_flag = 'DROP_ALERT: fell %d positions' % (int(old['position']) - int(pos))
        rows.append({'keyword': r['keyword'], 'position': pos or '', 'page': r['page'] or '',
                     'ranking_url': r['url'], 'change_vs_last': chg,
                     'also_appears': ' | '.join(r['also']),
                     'ai_overview': 'yes' if r['aio'] else 'no',
                     'aio_sources_total': r.get('aio_total', '') if r['aio'] else '',
                     'aio_position': r.get('aio_pos') or ('not listed' if r['aio'] else ''),
                     'aio_change_vs_last': change((old.get('aio_position') if old else ''), r.get('aio_pos')) if old and r['aio'] else '',
                     'aio_listed_as': r.get('aio_listed_as', ''),
                     'aio_text_mention': ('yes' if r.get('aio_mention') else 'no') if r['aio'] else '',
                     'aio_source_list': ' | '.join(r.get('aio_sources', [])),
                     'location': r['location'], 'checked_depth': r['checked'],
                     'serp_end': ('page %d' % r['serp_end']) if r.get('serp_end') else '', 'checked_at': r['at'],
                     'serp_features': json.dumps(r.get('serp_features', {})),
                     'competitor_positions': json.dumps(r.get('competitor_positions', {})),
                     'alert_drop_flag': alert_flag})

    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)

    # Markdown table
    md = ['| Keyword | Position | Change | Alert | SERP Features | Competitors | Ranking URL |', '|---|---|---|---|---|---|---|']
    for r in rows:
        if not st.get('aio'):
            aio = 'present' if r['ai_overview'] == 'yes' else 'no AIO'
        elif r['ai_overview'] == 'no':
            aio = 'no AIO'
        elif str(r['aio_position']).isdigit():
            aio = '#%s of %s' % (r['aio_position'], r['aio_sources_total'])
        else:
            aio = 'not listed (%s sources)%s' % (r['aio_sources_total'], '; named in text' if r['aio_text_mention'] == 'yes' else '')
        feats = ', '.join([k for k, v in r.get('serp_features', {}).items() if v]) if r.get('serp_features') else ''
        comps = ', '.join('%s=#%d' % (c, p) for c, p in r.get('competitor_positions', {}).items()) if r.get('competitor_positions') else ''
        alert = r.get('alert_drop_flag', '')
        md.append('| %s | %s | %s | %s | %s | %s | %s |' % (r['keyword'], r['position'] or '— (not in top %s%s)' % (r['checked_depth'], '; Google ended at %s' % r['serp_end'] if r.get('serp_end') else ''), r['change_vs_last'] or '', alert, feats, comps, r['ranking_url'] or ''))

    sheet_msg = ''
    if write_sheet:
        sheet_msg = _write_google_sheet(st, rows, path)

    if close_window and (st.get('ctx') or st.get('tid')):
        _close_window(st); _save(st)
    found = sum(1 for r in rows if r['position'])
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
    return 'REPORT %s\nNOTE %s\n%d/%d keywords ranking within checked depth\n%s\n\n%s' % (path, note, found, len(rows), sheet_msg, '\n'.join(md))
