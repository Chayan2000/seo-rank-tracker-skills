---
name: live-browser-control
description: "Use when driving the user's own Chrome. Attach via CDP."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [browser, chrome, cdp, browser_exec, logged-in, google-sheets, live-session]
    related_skills: [hermes-agent, computer-use, google-workspace]
---

# Live Browser Control (user's real Chrome)

For tasks the user wants done in *their* Chrome, using their tabs, profiles, and logins, the way the Claude Chrome extension works. Hermes' default `browser_exec` session is a separate headless Chromium with no logins, so attach to the live browser first. For Google rank checks, the user's standing requirement is live Chrome with a visible cursor only—never use search APIs or a separate/headless browser; if live Chrome is not attached and verified, stop and report the missing connection instead of falling back.

## When to Use

- The user asks you to access, read from, or act in their Chrome, their open tabs, or sites they're logged into.
- A task points at an open tab ("from the sheet", "in my Gmail") or needs their session cookies.
- Don't use this for public pages that need no login. Use web_extract or the default browser instead.

## 1. Check what browser_exec is attached to

In `browser_exec`, run `js("navigator.userAgent")` and `cdp('Target.getTargets')`.
- `HeadlessChrome` with only `about:blank` means Hermes' own throwaway browser. Attach (step 2).
- `Chrome/<ver>` listing the user's real tabs means you're already attached. Go to step 3.

Use a named session (for example `session="mychrome"`) for every live-Chrome call so it stays separate from scratch browsing.

## 2. Attach to the live profile

The options differ, so ask which one the user wants unless they already said. If they say "my real profile I'm working in now", use **A**.

| Option | What the user gets | Setup |
|---|---|---|
| **A. Live session (chrome://inspect toggle)** | Their actual running Chrome, every profile, every open tab | Chrome toggle, then set `cdp_url` |
| B. `browser.use_real_profile: true` | A snapshot copy of the last-used profile, with logins | On Windows, Chrome must be fully quit for the first copy |
| C. Dedicated debug profile (`--remote-debugging-port=9222 --user-data-dir=...`) | A separate window that starts signed out | Launch the flag yourself |

Recipe for **A** (Chrome 144+; tested on Windows):
1. Open the toggle page in the user's Chrome. On Windows: `powershell.exe -NoProfile -Command "Start-Process -FilePath 'C:\Program Files\Google\Chrome\Application\chrome.exe' -ArgumentList 'chrome://inspect/#remote-debugging'"`. This works from bash. `cmd //c start` with quoted args opens a cmd prompt instead.
2. The user ticks **Allow remote debugging for this browser instance**. The page then shows `Server running at: 127.0.0.1:9222`. You can't tick it for them.
3. Read the endpoint from `%LOCALAPPDATA%/Google/Chrome/User Data/DevToolsActivePort` (line 1: port, line 2: `/devtools/browser/<uuid>`). `curl /json/version` returns **empty** in this mode, so an `http://127.0.0.1:9222` cdp_url won't resolve.
4. `hermes config set browser.cdp_url ws://127.0.0.1:<port>/devtools/browser/<uuid>`. A new named browser_exec session picks this up without restarting Hermes.
5. Verify by listing `Target.getTargets` page titles and showing them to the user.

The `<uuid>` changes on **every Chrome restart**. If attaching fails after a restart, re-read DevToolsActivePort and set cdp_url again. Tell the user once that "reconnect Chrome" is all they need to say.

`browser.cdp_url` is global: once it's set, every browser_exec session in every chat drives the user's live Chrome, not a throwaway browser. Tell the user this when you set it. "Disconnect Chrome" means `hermes config set browser.cdp_url ''`.

Before they enable it, warn them once: the agent acts as them across all their profiles' logins, and turning the toggle off (or restarting Chrome without it) revokes access. Chrome 136+ ignores `--remote-debugging-port` on the default user-data-dir, so don't suggest that flag for the live profile.

## 3. Operate in the user's tabs

- Find the tab by listing `Target.getTargets` (filter `type=='page'`, match on URL or title). Read it in place with `js(expr, target_id=<targetId>)`, which uses the page's own cookies and origin.
- To open a link, use `new_tab(url)` then `wait_for_load()`. The opened tab's title gets a 🐴 prefix as Hermes' marker of a controlled tab, so tell the user it isn't part of the page.
- Only touch the tabs and sites the user pointed to. Don't navigate away from their existing tabs. Open new tabs instead. For signed-out or location-specific work, use a private window (`references/cdp-techniques.md`).
- If the user wants to see a cursor while you work, inject the overlay in `references/agent-cursor-overlay.md` and use its `visible_click` helper. Re-inject after each navigation.
- Google Sheets renders to canvas, so DOM scraping gets little. Use the same-origin CSV endpoint in `references/google-docs-in-browser.md`.

## Safety (always)

- Never repeat credentials found in pages or sheets (for example plaintext passwords in an SEO tracking sheet). Mention once that they exist, and suggest moving them to a password manager.
- Logins and payment go through `browser_vault`. Never type secrets with browser_exec.

## References

- `references/cdp-techniques.md`: a signed-out private window inside the user's Chrome, a geolocation override, keeping the window visible so CDP doesn't stall, and stale tab ids.
- Keyword rank checks have their own skill: `geo-rank-tracker`.
- `references/agent-cursor-overlay.md`: a visible purple agent cursor with a click ripple for live-Chrome work.
- `references/google-docs-in-browser.md`: how to read Sheets data from a logged-in tab, plus the user's SEO tracker layout.
