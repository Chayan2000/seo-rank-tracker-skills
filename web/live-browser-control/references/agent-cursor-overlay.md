# Visible agent cursor in the user's Chrome

CDP clicks (`click_at_xy`) move no pointer, so the user can't see where the agent acts. When they want a visible cursor (like Claude/ChatGPT agents), inject this overlay into the tab first. It's cosmetic only: `pointer-events:none`, so it never blocks the real click. It lives in the page DOM, so it disappears on navigation; re-inject after every `goto_url`/`new_tab`.

```python
CURSOR_JS = """(()=>{if(window.__hc)return;const c=document.createElement('div');
c.innerHTML='<svg width="30" height="30" viewBox="0 0 24 24"><path d="M3 2l7 19 2.5-7.5L20 11z" fill="#7c3aed" stroke="white" stroke-width="1.5"/></svg>';
Object.assign(c.style,{position:'fixed',left:'40px',top:'40px',zIndex:2147483647,pointerEvents:'none',transition:'left .6s ease,top .6s ease',filter:'drop-shadow(0 2px 3px rgba(0,0,0,.4))'});
document.documentElement.appendChild(c);window.__hc=c;
window.__hcMove=(x,y)=>{c.style.left=x+'px';c.style.top=y+'px'};
window.__hcClick=()=>{const r=document.createElement('div');Object.assign(r.style,{position:'fixed',left:(parseFloat(c.style.left)-12)+'px',top:(parseFloat(c.style.top)-12)+'px',width:'24px',height:'24px',borderRadius:'50%',border:'3px solid #7c3aed',zIndex:2147483646,pointerEvents:'none',transition:'transform .5s,opacity .5s'});document.documentElement.appendChild(r);requestAnimationFrame(()=>{r.style.transform='scale(2.5)';r.style.opacity='0'});setTimeout(()=>r.remove(),600)};})()"""

def visible_click(x, y, tid):
    js(CURSOR_JS, target_id=tid)
    js(f"window.__hcMove({x},{y})", target_id=tid); time.sleep(0.7)
    js("window.__hcClick()", target_id=tid)
    click_at_xy(x, y)
```

Call `cdp('Target.activateTarget', targetId=tid)` first so the user is looking at the tab. Coordinates are viewport CSS pixels (use `getBoundingClientRect()` centers). Verified on Windows Chrome 158 via screenshot.

Alternative: the `computer_use` tool draws a real overlay cursor on the Windows desktop (cua-driver; `computer_use.no_overlay` toggles it), but it's slower and works from screenshots.
