# seo-rank-tracker-skills

Custom [Hermes Agent](https://hermes-agent.nousresearch.com) skills.

| Skill | What it does |
|---|---|
| [`seo/geo-rank-tracker`](seo/geo-rank-tracker/SKILL.md) | Checks where a client's domain ranks on Google for a keyword list. Before starting, it asks how deep to check (top 20, 50 or 100) and whether to use a VPN. It searches one keyword at a time in a visible Chrome window with an on-screen agent cursor, from a chosen location using a device-location override. A VPN is optional: Hermes asks first whether to use none, one you turn on yourself (desktop app or browser extension), or one it turns on for you. If a VPN is used, the required exit country must be confirmed and verified from the search window before searches; never substitute a default country or change a user-managed VPN. When asked (`aio=True`), it also checks the AI Overview on page 1: it expands the cited-source list and records how many sources there are, whether the client is cited, and at what position (Google Business cards matched by brand name). It writes a CSV report that shows each keyword's change since the last run. On CAPTCHA, the window stays open and the user solves it; the tracker does not bypass CAPTCHAs or change VPNs automatically. |
| [`web/live-browser-control`](web/live-browser-control/SKILL.md) | Connects Hermes to the user's live Chrome profile over CDP using the `chrome://inspect/#remote-debugging` toggle. It reads data from logged-in tabs such as Google Sheets and draws a visible agent cursor. `geo-rank-tracker` depends on it. |

## Install

Copy the skill folders into your Hermes skills directory, keeping the category folders:

```bash
# Windows (Git Bash)
cp -r seo web "$LOCALAPPDATA/hermes/skills/"
# macOS / Linux
cp -r seo web ~/.hermes/skills/
```

## Requirements

- Hermes Agent with the browser (`browser_exec`) tool
- Chrome 144 or later, with **Allow remote debugging for this browser instance** turned on at `chrome://inspect/#remote-debugging`
- A verified CDP attachment to the user's live Chrome in the named `mychrome` session. The default `browser_exec` browser is separate and does not satisfy the visible-browser requirement. The rank tracker must stop as `BLOCKED — NOT CHECKED` if live Chrome or the visible cursor cannot be verified; it must not silently substitute search APIs or headless browsing.
- Optional: a VPN. Hermes can turn on a desktop VPN app itself with the `computer_use` tool (tested with Surfshark on Windows), or you can turn on any VPN yourself. Browser VPN extensions must be allowed in Incognito, because searches run in a private window

## Usage

Ask Hermes something like:

> Run a rank check for example.com using the Keyword tab of the client sheet

Reports are saved as a CSV plus a markdown note to `<Obsidian vault>/Rank Reports/` when `OBSIDIAN_VAULT_PATH` is set in the Hermes `.env`, otherwise to `~/Documents/Rank Reports/`.
