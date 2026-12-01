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

# Geo Rank Tracker (location-based Google rankings, VPN + visible cursor)

Checks where a client's domain ranks on Google for a keyword list, searching **one keyword at a time in a visible Chrome window** with a purple cursor, from a US location (VPN + device location override). Produces a CSV report with change vs. the previous run.

Load `live-browser-control` too; this skill assumes browser_exec is attached to the user's live Chrome (session `mychrome`).

## When to Use

- "Check rankings / rank check / where does <client> rank for these keywords".
- "Resume the rank check" (state is saved; go to step 4).
- Not for bulk (>50 keywords) or unattended runs: Google shows CAPTCHAs to VPN IPs, and if VPN rotation doesn't clear them, someone has to solve them.

## 1. Gather inputs (ask only for what's missing)

| Input | Default / where to find it |
|---|---|
| Keywords | Pasted list, or a sheet tab (read via the gviz CSV endpoint, see the `live-browser-control` skill's google-docs reference) |
| Client domain | Sheet "Index" tab, or ask. Bare domain, e.g. `example-law.com` |
| Location | Derive from keywords (e.g. "New Jersey" -> Newark NJ). Coordinates table below |
| Depth | 2 pages (~top 20) |
| VPN country | US (Surfshark) |
| Brand name | Business name as Google shows it (e.g. "Example Law LLC"), passed as `brand=`. Needed to match Google Business cards in AI Overviews, which carry no domain. Defaults to the domain stem |

Locations: Newark NJ `40.7357,-74.1724` · New York NY `40.7128,-74.0060` · Los Angeles `34.0522,-118.2437` · Chicago `41.8781,-87.6298` · Houston `29.7604,-95.3698` · Miami `25.7617,-80.1918`. Others: look up lat/lon.

## 2. Connect the VPN (computer_use)

1. `curl -s https://ipinfo.io/json`: if already `country: US`, skip.
2. Launch: `powershell.exe -NoProfile -Command "Start-Process -FilePath 'C:\Program Files\Surfshark\Surfshark.exe'"`, wait ~8s.
3. `computer_use capture app=Surfshark mode=som` -> click the **United States** button under Recent locations (or search box -> "United States"). A "switch location?" dialog may appear -> click **Continue**.
4. Re-check ipinfo until `country: US`. Tell the user the whole PC now routes via the VPN.

## 3. Set up the private search window

In browser_exec (session `mychrome`, timeout_s 300):

```python
import os; exec(open(os.path.expandvars(r'%LOCALAPPDATA%\hermes\skills\seo\geo-rank-tracker\scripts\rank_check.py'), encoding='utf-8').read(), globals())
print(rc_setup(client='example-law.com', keywords=[...], lat=40.7357, lon=-74.1724, place='Newark', label='ExampleLaw', pages=2, brand='Example Law LLC'))
```

`rc_setup` opens a separate incognito-style window in the user's Chrome (no logins -> unpersonalised results), brings it to the front, grants + overrides geolocation, and saves state to the workspace. It replaces any previous run's state, so only call it for a NEW run.

## 4. Run in batches

Repeat until it reports `done` (each call re-loads the script; state persists):

```python
exec(open(...rank_check.py...).read(), globals())
print(rc_run(4))   # 4 keywords per call, ~30-45 s each
```

- Use timeout_s 600. Give the user a one-line progress update between batches.
- First keyword also clicks Google's footer **Update location** so the footer reads "<place> - From your device"; `rc_run` reports the footer location, so confirm it shows the intended place.
- If it returns `CAPTCHA` (the script has already closed the private window), rotate the VPN and retry. This is the user's preferred method; don't hand the CAPTCHA to the user first:
  1. Note the current IP (`curl -s https://ipinfo.io/json`), then wait ~10 s.
  2. computer_use: Surfshark -> **Disconnect** (or **Pause**), wait ~5 s, click **United States** under Recent locations (click **Continue** if a dialog appears).
  3. Poll ipinfo until `country: US` **and a different IP** from step 1. If the IP is unchanged, disconnect and pick another US city from the search box (for example "Chicago" or "Dallas"). The geolocation override still pins the search location.
  4. `print(rc_new_window())` then `print(rc_run(4))`. The same keyword is retried, and earlier results are kept.
  5. After 3 consecutive CAPTCHAs (`MAX_ROTATIONS`), `rc_run` returns `CAPTCHA_GIVE_UP` and **leaves the window open**. Only then ask the user to solve it in that window, or to pause. Once they say done, call `rc_run` again; the streak resets on the next successful keyword.
- `NO_WINDOW` means a CAPTCHA closed the window and the rotation steps above haven't been done yet.
- If it returns `HIDDEN`: the window lost visibility (covered/minimised; Chrome throttles it and CDP calls time out). Ask the user to leave the Chrome window visible, then retry.

## AI Overview check (ONLY when the user asks)

Off by default: a normal rank check only records whether an AI Overview is present (yes/no). Turn it on only when the user explicitly asks to check AI Overview mentions or citations, by passing `aio=True` to `rc_setup`. When it's on and page 1 has an AI Overview, `_aio_check` (called inside `rc_run`) records whether the client is cited and where:

1. Waits for the overview to stream in, clicks **Show more AI Overview**, then **Show all related results** (visible cursor).
2. Reads the cited sources in display order. Two layouts exist:
   - **panel**: a side list of source cards (site name, title, favicon); read the expanded list.
   - **cards**: source cards under the text (`role=list`), plus 🔗 chips (`button[aria-label="Related results"]`) whose pop-ups can cite extra sources; it clicks each chip, adds new sources, presses Escape.
3. Each source's site comes from the favicon URL (`faviconV2?url=`) or a non-Google URL in the card; cards with a Google favicon are **Google Business** cards and are matched by brand name.
4. Position = the client's place in that list (first match). The client card is outlined in purple and the cursor rests on it. It also records whether the brand is named in the overview text (`aio_text_mention`).

With the check off, progress lines show `AIO present` / `no AIO`, and the CSV has no `aio_*` columns. With it on, progress lines read `AIO #4 of 8`, `AIO: not listed (9 sources)` (plus `, named in text` when applicable), or `no AIO`.

## 5. Finish

```python
print(rc_finish())   # writes CSV, returns markdown table + path, closes the private window
```

Report saved to `~/Documents/Rank Reports/<label>_<YYYY-MM-DD>.csv` (columns: keyword, position, page, ranking_url, change_vs_last, also_appears, ai_overview, aio_sources_total, aio_position, aio_change_vs_last, aio_listed_as, aio_text_mention, aio_source_list, location, checked_depth, checked_at). Show the markdown table and deliver the CSV with `MEDIA:<path>`.

Then disconnect the VPN (computer_use: Surfshark -> **Disconnect**, verify ipinfo shows the home country) unless the user wants it kept on.

## Rules

- Never solve or bypass a CAPTCHA programmatically. Rotate the VPN and use a fresh window (step 4), and hand it to the user only after 3 failed rotations.
- Position counts organic results only (ads, local pack, PAA, AI Overview excluded). `also_appears` lists other links to the client domain on the page (e.g. local-pack Website button).
- Don't edit the client's Google Sheet unless asked; offer to paste the results in.
- Don't repeat passwords seen in client sheets.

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

## Maintaining the script

- Edit `scripts/rank_check.py` with a plain Python read/replace/write, not `skill_manage` patch. The embedded JS regexes and `\n` escapes trigger the patch tool's escape-drift refusal.
- After every edit, `ast.parse` the file and list its top-level `def`s. Slicing out one function can silently delete its neighbor (for example `rc_setup`), which only surfaces as a NameError at run time.
- Test the CAPTCHA paths without Google by temporarily replacing `_check` with `lambda st, kw: {'captcha': True}`, then restoring it. Delete `TEST_*` reports afterwards so they don't become the baseline for `change_vs_last`.
