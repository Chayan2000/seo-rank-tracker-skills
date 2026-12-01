# seo-rank-tracker-skills

Custom [Hermes Agent](https://hermes-agent.nousresearch.com) skills.

| Skill | What it does |
|---|---|
| [`seo/geo-rank-tracker`](seo/geo-rank-tracker/SKILL.md) | Checks where a client's domain ranks on Google for a keyword list. It searches one keyword at a time in a visible Chrome window with an on-screen agent cursor, from a US location (Surfshark VPN plus a device-location override). When asked (`aio=True`), it also checks the AI Overview on page 1: it expands the cited-source list and records how many sources there are, whether the client is cited, and at what position (Google Business cards matched by brand name). It writes a CSV report that shows each keyword's change since the last run. On a CAPTCHA it closes the window, reconnects the VPN to a new IP, and retries; it asks the user only after 3 failed attempts. |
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

- Hermes Agent with the browser (`browser_exec`) and `computer_use` tools
- Chrome 144 or later, with **Allow remote debugging for this browser instance** turned on at `chrome://inspect/#remote-debugging`
- Surfshark VPN (Windows app) for US searches

## Usage

Ask Hermes something like:

> Run a rank check for example.com using the Keyword tab of the client sheet

Reports are saved to `~/Documents/Rank Reports/<label>_<date>.csv`.
