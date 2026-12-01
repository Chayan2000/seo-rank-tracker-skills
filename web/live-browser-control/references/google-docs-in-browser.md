# Reading Google Sheets from a logged-in tab

Run these inside the Sheets tab with `js(expr, target_id=<that tab>)` so the page's cookies apply.

- **Use** `fetch('https://docs.google.com/spreadsheets/d/<ID>/gviz/tq?tqx=out:csv&gid=<GID>', {credentials:'include'})`. It's same-origin and returns the CSV directly.
- **Avoid** `/export?format=csv`. It redirects to `*.googleusercontent.com`, so an in-page fetch fails with `TypeError: Failed to fetch` (CORS).
- Get the GIDs from open tab URLs (`#gid=...`). Tab names: `[...document.querySelectorAll('.docs-sheet-tab-name')].map(e=>e.textContent)`. Active tab: `.docs-sheet-active-tab .docs-sheet-tab-name`.
- Fetch every relevant gid in one `async` IIFE, return `JSON.stringify(out)`, and save it to the workspace before parsing.

## Typical SEO tracker layout

Client tracker sheets often have tabs like *Index, Keyword, Profile Creation, Classified Post, Image Submission, External Blog, Article Submission*, with columns `Date, Website, Gmail, Username, Password, Live Link`. "The blogspot post" means the `Live Link` on the **External Blog** tab (the Blogger row).
