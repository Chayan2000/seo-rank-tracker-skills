# CDP techniques for the user's live Chrome

Recipes for working in the user's attached Chrome through `browser_exec` beyond reading tabs. Task-specific flows (for example rank checks) live in their own skills; this file covers the reusable mechanics.

## Signed-out private window inside the user's Chrome

```python
ctx = cdp('Target.createBrowserContext')['browserContextId']
tid = cdp('Target.createTarget', url=URL, browserContextId=ctx, newWindow=True)['targetId']
switch_tab(tid, activate=True)
# ... work ...
cdp('Target.disposeBrowserContext', browserContextId=ctx)   # closes the window and its cookies
```

This gives an incognito-style context with no logins, so search results aren't personalized, and the user can watch it. Save `ctx` and `tid` to a workspace JSON file, because Python variables don't survive between browser_exec calls.

## Pinning a device location (geolocation override)

1. `cdp('Browser.grantPermissions', permissions=['geolocation'], origin='https://www.google.com', browserContextId=ctx)`.
2. With the tab attached: `cdp('Emulation.setGeolocationOverride', latitude=LAT, longitude=LON, accuracy=50)`. It's per attached session, so re-apply it at the start of every browser_exec call.
3. Verify: `cdp('Runtime.evaluate', _response_timeout=15, awaitPromise=True, returnByValue=True, expression="new Promise(r=>navigator.geolocation.getCurrentPosition(p=>r(p.coords.latitude+','+p.coords.longitude),e=>r('ERR '+e.message),{timeout:8000}))")`. Use raw `cdp` with a longer `_response_timeout` for promise-returning JS, because the `js()` helper times out at 5 s.
4. On Google, reload and click the footer **Update location**. The footer should then read `<place> - From your device`. Match that text with `/From your/`, because the dash has non-ASCII spacing around it.

VPN exit IPs geolocate loosely, so pin the city with the override rather than trusting the VPN server's city.

## Keep the working window visible

Chrome throttles a window that is minimized or fully covered (`document.visibilityState == 'hidden'`). `Input.dispatchMouseEvent` and even `Runtime.evaluate` then time out after 5 s. Before each batch, raise the window and check the state:

```python
wid = cdp('Browser.getWindowForTarget', targetId=tid)['windowId']
for s in ('minimized', 'normal', 'maximized'):   # minimized -> maximized directly is rejected
    cdp('Browser.setWindowBounds', windowId=wid, bounds={'windowState': s}); time.sleep(0.3)
cdp('Target.activateTarget', targetId=tid)
```

If it is still `hidden`, ask the user to leave the Chrome window uncovered. Scroll with `js("window.scrollBy({top:500,behavior:'smooth'})")` rather than mouse-wheel events, because wheel events hang on throttled windows.

## Tab ids go stale

The user keeps using their browser: tabs get closed and URLs change between calls. Re-list `Target.getTargets` and match on URL or title before each action instead of reusing a stored targetId. Never act on a tab the user has since navigated elsewhere.
