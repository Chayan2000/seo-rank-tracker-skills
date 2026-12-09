---
name: geo-rank-tracker
description: "Use when checking Google ranks or AI Overview citations."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [seo, rank-check, serp, google, vpn, keywords, chrome, live-browser]
    related_skills: [live-browser-control, computer-use]
---

# Geo Rank Tracker (location-based Google rankings, visible cursor)

Checks where a client's domain ranks on Google for a keyword list, searching **one keyword at a time in the user's live Chrome window** with a visible purple cursor, from a chosen location (device location override, optionally plus a VPN). Never use search APIs or a separate/headless browser. Produces a CSV report with change vs. the previous run.

**Client-specific location:** derive the search country/city from the target market and ask when unclear; never carry a VPN country or location preference over from another client. For UK businesses, use UK search settings (and `gl='gb'`); do not require Ireland unless the user explicitly requests it. If the user pauses or explicitly deprioritizes a rank check, stop rank work and continue with other requested work; do not resume it merely because a browser tab is open or a teammate asks.

Load `live-browser-control` too. The default `browser_exec` session is a separate browser and does NOT meet this skill's requirement. Use session `mychrome` only after verifying it is attached to the user's live Chrome via CDP. If the user enables Chrome remote debugging or shares a screenshot showing it enabled, re-probe the named session's user agent and targets; the Chrome toggle/server status alone does not prove that Hermes is attached. Follow `live-browser-control` to refresh the CDP endpoint/configuration if needed, then verify again before proceeding.

**Hard requirement — no silent fallback:** never use `web_search`, `web_extract`, a search API, HTTP/fetch requests, or a separate default/headless browser to obtain or report ranks. These are not visible human-style checks. Before the first query, verify the session's `navigator.userAgent` is not `HeadlessChrome`, `Target.getTargets` contains the intended live Chrome search window, and the visible purple cursor overlay is present. If any check fails or the live-browser skill/script is unavailable, stop and report `BLOCKED — NOT CHECKED`, naming the missing prerequisite. Do not return API-derived positions as though they came from the visible workflow. This applies to retries and resumed runs too.

## ⚡ MANDATORY STARTUP SEQUENCE (run this FIRST in every new chat before any rank check)

**STOP. Do not proceed until ALL steps complete.**

1. **Verify skills loaded:** Call `skills_list()` and confirm `geo-rank-tracker` and `live-browser-control` both appear. If missing → install from repo (see Dependency preflight), then `skill_view` both.

2. **Attach to live Chrome (session `mychrome`) — with AUTO-RECONNECT:**
   - Run `browser_exec` (session=`mychrome`): `js("navigator.userAgent")` + `cdp('Target.getTargets')`
   - **If `HeadlessChrome` or only `about:blank` tabs → STALE CONNECTION.** Auto-reconnect:
     a. Read `%LOCALAPPDATA%/Google/Chrome/User Data/DevToolsActivePort` (line 1: port, line 2: `/devtools/browser/<uuid>`)
     b. `hermes config set browser.cdp_url ws://127.0.0.1:<port>/devtools/browser/<uuid>`
     c. Wait 2s, then re-run `cdp('Target.getTargets')` in a NEW `browser_exec` call (session=`mychrome`)
     d. If still `HeadlessChrome` → ask user: "Enable 'Allow remote debugging' at chrome://inspect/#remote-debugging, then say 'reconnect Chrome'"
   - If attached (real Chrome tabs listed) → show tab titles to user and confirm "Live Chrome attached."

3. **Verify visible cursor works:** In the attached session, run the cursor injection JS from `rank_check.py` (`_CURSOR_JS`). Confirm purple cursor appears in user's Chrome.

4. **Only after ALL 3 verified** → proceed to gather inputs (Step 1) and run `rc_setup`.

**If any step fails:** Report `BLOCKED — NOT CHECKED: <specific reason>` and stop. Do not use search APIs, headless browser, or any fallback.

**Why this keeps happening:** Chrome's CDP UUID (in DevToolsActivePort) changes on EVERY restart. The saved `browser.cdp_url` becomes invalid. The auto-reconnect above fixes it automatically in most cases.

## Dependency and profile preflight

Before collecting inputs, confirm `live-browser-control` and this `geo-rank-tracker` skill both load with their full content, including the rank script and references. If either is missing, install the repository's `web/live-browser-control` and `seo/geo-rank-tracker` directories into the **active profile's** skills directory, preserving those category folders (for example, Windows default: `%LOCALAPPDATA%\\hermes\\skills\\web` and `...\\seo`; POSIX default: `~/.hermes/skills/web` and `.../seo`, or use the active `$HERMES_HOME/skills`). Follow the repository README for the source checkout. Do not create stub replacements or copy only `SKILL.md`: the tracker depends on its `scripts/rank_check.py` and browser references. After installing, verify both appear in `skills_list` and reload each with `skill_view` before continuing. If the source files or active profile path are unavailable, report blocked and name the setup needed; don't attempt a rank check.

## When to Use

- "Check rankings / rank check / where does <client> rank for these keywords".
- "Resume the rank check" (state is saved; go to step 4).
- Auto-batches large keyword lists: pass any number of keywords; `rc_run_all()` splits into ≤50 batches, handles CAPTCHA pauses, and resumes automatically. Unattended runs still need manual CAPTCHA solves after 3 retries.

## 1. Gather inputs (ask only for what's missing)

| Input | Default / where to find it |
|---|---|
| Keywords | Pasted list, or a sheet tab (read via the gviz CSV endpoint, see the `live-browser-control` skill's google-docs reference) |
| Client domain | Sheet "Index" tab, or ask. Bare domain, e.g. `example-law.com` |
| Location | Derive from keywords (e.g. "New Jersey" -> Newark NJ). Coordinates table below. Set Google's country parameter `gl` explicitly for the target country (`gb` for the UK); it is separate from city geolocation and the script default is `us`. |
| Depth | **Always ask** (step 2): pages to check -> `pages=`. Top 20 = 2, top 50 = 5, top 100 = 10 |
| VPN | Always ask first (step 2). Never assume one |
| Speed preset | **Always ask** (step 2): `speed_preset=` — `fast` | `balanced` | `slow` | `stealth` (default: `balanced`) |
| AI Overview check | Off. Pass `aio=True` only when the user asks for AI Overview mentions/citations in this request |
| Brand name | Only needed with `aio=True`: business name as Google shows it (e.g. "Example Law LLC"), passed as `brand=`. It's needed to match Google Business cards, which carry no domain. Ask for it if it's unknown; defaults to the domain stem |

Locations: Newark NJ `40.7357,-74.1724` · New York NY `40.7128,-74.0060` · Los Angeles `34.0522,-118.2437` · Chicago `41.8781,-87.6298` · Houston `29.7604,-95.3698` · Miami `25.7617,-80.1918`. Others: look up lat/lon.

## 2. Ask about depth, VPN, and speed (always, before setup)

Ask all in ONE `clarify` form, together with any missing inputs. Don't add an AI Overview question; that check runs only when the user's request already asks for it.

**Depth: how many SERP pages to check.** Choices: top 20 (`pages=2`), top 50 (`pages=5`), top 100 (`pages=10`); accept any other number. Tell the user the time cost: ~6-10 s per page per keyword (varies by speed preset). For example, 14 keywords at top 100 is ~15-25 min at `balanced`, versus ~8-12 min at `fast`. Google often stops early: one query ended at page 8 with 72 results and an "omitted some entries" note. The report then says `not in top 72 (Google ended at page 8)`; that's Google's limit, not a failed check. The script doesn't click "repeat the search with the omitted results included", so positions reflect what a normal searcher sees.

Deep checks mean many more Google requests, so CAPTCHAs are more likely: a 10-page check from a home IP with no VPN hit one partway through. At top 50/100 for many keywords, mention that a VPN (which allows IP rotation) helps.

**VPN.** A VPN is optional. Offer:

- **No VPN**: the device-location override alone pins the search city. Tested from an Indian IP: Google's footer showed "Newark, NJ - From your device" and results were local. Pass `vpn='none'`.
- **I'll turn it on myself** (desktop app or browser extension): wait for the user to say it's on, then pass `vpn='user'`.
- **Hermes turns it on**: only for a desktop VPN app; steps below. Pass `vpn='agent'`.

For a VPN, confirm the required exit country and pass it explicitly as `vpn_country`. Do not assume the United States or substitute another country for the user's requested exit.

**Browser VPN extensions:** the default private window is a fresh incognito-style context, and extensions don't run there. `rc_setup` checks the public IP *from inside the search window* and returns `VPN_NOT_ACTIVE` if the country is wrong. If that happens with an extension, ask the user to enable **Allow in Incognito** for it (`chrome://extensions` -> Details) and re-run `rc_setup` (untested whether that covers this window). The fallback, `window='normal'`, opens the search window in the user's normal profile, where the extension runs. In testing, the normal profile got Google CAPTCHAs on every search while the private window from the same IP didn't, and the flag then follows the user's own Google searches for hours. Use it only as a last resort, warn the user first, and never run test searches in it.

**Speed preset (CAPTCHA vs. speed trade-off).** Offer four presets; default is `balanced`. Each controls settle time, typing speed, scroll steps, inter-keyword delay, and window raise speed:

- `fast` — lowest delays (~6-8 s/page/kw). Use only on clean residential IPs with low CAPTCHA history.
- `balanced` — default (~8-12 s/page/kw). Good for most cases.
- `slow` — higher delays (~12-18 s/page/kw). Use when CAPTCHAs appear frequently.
- `stealth` — maximum human-like delays (~18-30 s/page/kw). Use on datacenter/VPN IPs with high CAPTCHA rates.

Also ask about **proxy**: residential proxies (via `HERMES_RANK_PROXY` env var or `proxy=` arg) drastically reduce CAPTCHAs vs. datacenter VPNs. If the user has a residential proxy, pass it; otherwise the script checks `HTTP_PROXY`/`HTTPS_PROXY` env vars. On setup, `rc_setup` runs an IP reputation check via ipinfo and warns if a datacenter/hosting IP is detected.

### Hermes turns on the VPN (Surfshark desktop app, via computer_use)

1. `curl -s https://ipinfo.io/json`: if already in the right country, skip.
2. Launch: `powershell.exe -NoProfile -Command "Start-Process -FilePath 'C:\Program Files\Surfshark\Surfshark.exe'"`, wait ~8s.
Select a server in the user's explicitly required exit country; never choose the United States or any other country as a generic default. Verify the search-window/public IP resolves to that required country before continuing. Tell the user the whole PC now routes via the VPN.

Other desktop VPN apps work the same way with computer_use (capture, find the connect/location control), but only Surfshark has been tested.

## 3. Set up the private search window

In browser_exec (session `mychrome`, timeout_s 300), after following the live-browser-control attachment procedure and verifying the live target/cursor:

```python
import os; exec(open(os.path.expandvars(r'%LOCALAPPDATA%\hermes\skills\seo\geo-rank-tracker\scripts\rank_check.py'), encoding='utf-8').read(), globals())
print(rc_setup(client='example-law.com', keywords=[...], lat=40.7357, lon=-74.1724, place='Newark', label='ExampleLaw', pages=5,
               vpn='none', speed_preset='balanced', proxy=None,
               competitors=['competitor1.com', 'competitor2.com'],
               locations=[{'lat': 40.7357, 'lon': -74.1724, 'place': 'Newark', 'gl': 'us'},
                          {'lat': 51.8969, 'lon': -8.4863, 'place': 'Cork', 'gl': 'ie'}],
               device='desktop', proxy_pool=['http://proxy1', 'http://proxy2'], alert_drop=5))
# AI Overview citations requested: add  brand='Example Law LLC', aio=True
# Google Sheet write-back: add sheet_id='1abc...', sheet_tab='Rankings'
```

`rc_setup` opens a separate incognito-style window in the user's Chrome (no logins -> unpersonalised results), brings it to the front, grants + overrides geolocation, checks the public IP seen from that window, and saves state to the workspace. Read the `window IP` line and stop on `VPN_NOT_ACTIVE`. It replaces any previous run's state, so only call it for a NEW run. The output now also includes an **IP REPUTATION** warning if a datacenter/hosting IP is detected (higher CAPTCHA risk), the selected `speed` preset, and any competitors/locations/device/proxy pool configured.

## 4. Run in batches

**Option A — Auto-run everything (recommended):**

```python
exec(open(...rank_check.py...).read(), globals())
print(rc_run_all(batch_size=50))   # auto-splits into ≤50 batches, handles CAPTCHA pauses, resumes automatically
```

**Option B — Manual batch control:**

```python
exec(open(...rank_check.py...).read(), globals())
print(rc_run(4))   # 4 keywords per call; time varies by speed_preset
```

- Use timeout_s 600. Give the user a one-line progress update between batches. Before reporting totals or finalizing a partial run, use the `rc_finish()` report/CSV row count as the source of truth: a batch may complete a keyword before returning a CAPTCHA on the next one. The actual per-page-per-keyword time depends on the `speed_preset` chosen at setup.
- `rc_run_all()` caps batches at 50 keywords, pauses 10-20s between batches, and stops on CAPTCHA (window left open for manual solve). After solving, call `rc_run_all()` again to resume.
- First keyword also clicks Google's footer **Update location** so the footer reads "<place> - From your device"; `rc_run` reports the footer location, so confirm it shows the intended place.
- The purple cursor overlay is attached to the page DOM and disappears on navigation. Re-inject it after Google navigations when the tracker does not maintain it; an overlay on the initial blank/search page alone does not verify visible cursor movement during result inspection. When a user says they will clear a CAPTCHA, first open the Google search in their verified live Chrome and show them that tab; only ask them to solve it if an actual challenge is displayed.
- Handle CAPTCHA according to the exact return message; the script may leave the search window open and ask the user to solve it, or close it and require a new window. Never solve or bypass it programmatically. Before asking the user to intervene, inspect the actual live Google tab/screenshot; do not infer a CAPTCHA from an earlier report or transient state. If the user says no CAPTCHA is present, verify the page and resume the pending query rather than asking them to solve one.
  - If the message says the window is **left open** and asks the user to solve the challenge, wait for the user to confirm they solved it, then resume with `rc_run(4)`; earlier results are retained and the pending keyword is retried.
  - If the script closes the window and asks for a VPN/IP change: `vpn='agent'`: note the current IP, wait ~10 s. Then computer_use: Surfshark -> **Disconnect** (or **Pause**), wait ~5 s, click the country under Recent locations (**Continue** if asked). Poll ipinfo until it shows the right country **and a different IP**. If the IP is unchanged, pick another city from the search box (for example "Chicago" or "Dallas"). `vpn='user'`: ask the user to reconnect or switch servers and wait for confirmation. `vpn='none'`: wait ~60 s.
  - After the requested recovery, call `rc_new_window()` if the search window was closed, then resume with `rc_run(4)`. `rc_new_window` re-checks the window IP and flags `SAME IP` if a reconnect didn't change it.
  - After 3 consecutive CAPTCHAs (`MAX_ROTATIONS`), `rc_run` returns `CAPTCHA_GIVE_UP` and leaves the window open; only then ask the user to solve it there or pause. Once they say done, call `rc_run` again.
- `NO_WINDOW` means a CAPTCHA closed the window and the rotation steps above haven't been done yet.
- If it returns `HIDDEN`: the window lost visibility (covered/minimised; Chrome throttles it and CDP calls time out). Ask the user to leave the Chrome window visible, then retry.

## AI Overview check (ONLY when the user asks)

Off by default: a normal rank check only records whether an AI Overview is present (yes/no). Turn it on only when the user explicitly asks to check AI Overview mentions or citations, by passing `aio=True` to `rc_setup`. When it's on and page 1 has an AI Overview, `_aio_check` (called inside `rc_run`) records whether the client is cited and where:

1. Waits for the overview to stream in, clicks **Show more AI Overview**, then **Show all related results** (visible cursor).
2. Reads the cited sources in display order. Two layouts exist:
   - **panel**: a side list of source cards (site name, title, favicon); read the expanded list.
   - **cards**: source cards under the text (`role=list`), plus 🔗 chips (`button[aria-label="Related results"]`) whose pop-ups can cite extra sources; it clicks each chip, adds new sources, presses Escape.
3. Each source's site comes from the favicon URL (`faviconV2?url=`) or a non-Google URL in the card; cards with a Google favicon are **Google Business** cards and are matched by brand name.
   The list is read from the DOM after **Show all**, so off-screen entries in a scrollable panel are included; no scroll pass is needed (the user confirmed it's optional). A long list could still lazy-load more on scroll, which hasn't been tested, so if a count looks short, scroll the panel and re-read.
4. Position = the client's place in that list (first match). The client card is outlined in purple and the cursor rests on it. It also records whether the brand is named in the overview text (`aio_text_mention`).

With the check off, progress lines show `AIO present` / `no AIO`, and the CSV has no `aio_*` columns. With it on, progress lines read `AIO #4 of 8`, `AIO: not listed (9 sources)` (plus `, named in text` when applicable), or `no AIO`.

## 5. Finish

```python
print(rc_finish())                    # writes CSV, returns markdown table + path, closes the private window
print(rc_finish(write_sheet=True))    # also prepares Google Sheets append (requires sheet_id/sheet_tab in rc_setup)
```

Report saved to `<vault>/Rank Reports/<label>_<YYYY-MM-DD>.csv` plus a `.md` note with the same table, where `<vault>` is `OBSIDIAN_VAULT_PATH` (process env or the Hermes `.env`); without a vault it falls back to `~/Documents/Rank Reports`.

**CSV columns:** keyword, position, page, ranking_url, change_vs_last, also_appears, ai_overview, aio_sources_total, aio_position, aio_change_vs_last, aio_listed_as, aio_text_mention, aio_source_list, location, checked_depth, serp_end, checked_at, **serp_features (JSON)**, **competitor_positions (JSON)**, **alert_drop_flag**.

**Markdown table adds:** SERP Features column (local_pack, featured_snippet, paa, ads_top, shopping, video, images, ai_overview), Competitors column (comp=#pos), Alert column (DROP_ALERT if rank fell >= threshold).

Show the markdown table and deliver the CSV with `MEDIA:<path>`. If a vault is configured, also update the client's note there (latest results, notable changes, drop alerts) and the findings note with any new lessons. If `write_sheet=True` and `sheet_id`/`sheet_tab` configured, results are also prepared for Google Sheets append (use `live-browser-control` to push).

If Hermes turned the VPN on (`vpn='agent'`), disconnect it (computer_use: Surfshark -> **Disconnect**, verify ipinfo shows the home country) unless the user wants it kept on. If the user turned it on, leave it alone.

## Rules

- Never solve or bypass a CAPTCHA programmatically. Retry per step 4 and hand it to the user only after 3 failed attempts.
- Never connect a VPN without the user choosing that in step 2, and never touch a VPN the user runs themselves.
- Position counts organic results only (ads, local pack, PAA, AI Overview excluded). `also_appears` lists other links to the client domain on the page (e.g. local-pack Website button).
- Leave the source workbook unchanged by default and deliver the CSV report for the user to add. If the user explicitly requests a workbook update, only write the agreed scope; when the user says they will add/import the CSV themselves, stop workbook edits and deliver the CSV. For a paused/partial run, include only completed checks and clearly state how many keywords remain unchecked.
- Don't repeat passwords seen in client sheets.
- After changing the skill, give the user a short plain-language report: what changed, what was tested (with real numbers), and what's left. Mention side effects on their machine (VPN state, Google flags on their normal Chrome).

## Pitfalls

- VPN exit IPs geolocate loosely (a NY Surfshark IP showed as Miami FL). The geolocation override + "Update location" is what pins the city; don't skip it.
- Google result links are `google.com/goto?url=...`; the script reads the host from the `cite` text.
- An occluded or minimized window stalls CDP. `rc_setup` and `rc_run` raise it first. The general mechanics (window raising, scrollBy instead of wheel events, the geolocation override) are in the `live-browser-control` skill's cdp-techniques reference.
- AI Overview answers change between searches of the same keyword (source counts of 8 vs 9 seconds apart, different sites cited). Report them as a snapshot, and don't over-read small changes between runs.
- The overview streams in after the page loads; an empty source list on the first read is usually timing. The script retries up to 4 times before accepting 0.
- `aria-label$="related results"` is case-sensitive: it matches the panel's "Show all related results" but not the chips' "Related results". Keep the two selectors separate.
- Duplicate cards (same site and title) are counted once; the same site with different pages counts per entry, as Google lists it.
- To test AI Overview matching without the real client, run with a competitor that's cited (e.g. `client='<competitor-domain>', brand='<Competitor Name>'` on a keyword whose overview cites it).
- To sanity-check the parser, run one branded query (e.g. "<brand> <main service>"): the client should come back #1 and be outlined in purple.

## Publishing to GitHub

This skill and `live-browser-control` are mirrored in the user's **public** repo (see memory for the repo and clone path). The mirror isn't auto-synced. After editing either skill:

1. Copy both skill folders into the clone (delete the old folder first, then `cp -r` it in, so you don't end up with nested folders), and remove `__pycache__`.
2. Before committing, grep the clone for client names and domains, sheet IDs, emails and passwords. Examples must stay generic (`example-law.com`, "Example Law LLC", `<competitor-domain>`) because the repo is public. Write examples in the local skill the same way, so syncing never reintroduces client data.
3. Commit and push **without** `-q ... | tail`, which hides a push that didn't happen. Then confirm the push landed: `git rev-parse HEAD` must equal `gh api repos/<owner>/<repo>/commits/main --jq .sha`. Compare SHAs, not commit messages.
4. Also update the repo README when a change affects what users need or are asked (requirements, pre-run questions, report columns).
5. Making the repo public, purging client data from history, or renaming it: follow the repo-management reference in the `github` skill (scrub -> orphan-commit squash -> visibility flip -> logged-out check; rename -> remote URL, README title, clone folder, memory entry).

## Maintaining the script

- Edit `scripts/rank_check.py` with a plain Python read/replace/write, not `skill_manage` patch. The embedded JS regexes and `\n` escapes trigger the patch tool's escape-drift refusal.
- After every edit, `ast.parse` the file and list its top-level `def`s. Slicing out one function can silently delete its neighbor (for example `rc_setup`), which only surfaces as a NameError at run time.
- When a report mode drops CSV columns, keep `csv.DictWriter(..., extrasaction='ignore')`; row dicts always carry every key, and the default `raise` aborts the report.
- Test the CAPTCHA paths without Google by temporarily replacing `_check` with `lambda st, kw: {'captcha': True}`, then restoring it.
- Test report formatting without Google: `_load()` the state, set `label='TEST_SIM'`, `ctx=tid=None`, write hand-made `results` dicts (include edge fields like `serp_end`, `position=None`), `_save`, then `rc_finish(close_window=False)` and read the CSV back. Use empty `url` values in fake records; the browser tool can refuse a cell containing a URL it can't vet.
- Delete `TEST_*` reports after any test so they don't become the baseline for `change_vs_last`.
