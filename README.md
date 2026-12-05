# Tree Adventure Club league site

This folder is a website that updates itself from ESPN. Past seasons (2019–2025) are saved in `history.json`. Each time the site is rebuilt, `update.py` pulls the current season from ESPN and recalculates standings, odds, power rankings, matchup previews, records and so on. Leaguemates just open one link.

Setup takes about 15 minutes and is done once.

## 1. Make a GitHub account and a repository
1. Create a free account at github.com.
2. Click **New repository**. Name it something like `tree-adventure`. Choose **Public** (free GitHub Pages needs a public repository). Create it.

## 2. Upload the files
In the new repository click **Add file → Upload files** and drag in: `index.html`, `update.py`, `history.json`, `trades_manual.json`, `requirements.txt`, `data.json`. Click **Commit changes**.

## 3. Add the schedule file
1. Click **Add file → Create new file**.
2. In the name box type exactly `.github/workflows/update.yml` (typing the slashes makes the folders).
3. Open `github-workflow-update.yml` from this folder, copy everything, paste it into the big box, and click **Commit changes**.

## 4. Turn on Pages
Repository **Settings → Pages → Build and deployment → Source: GitHub Actions**.

## 5. Give it ESPN access (only if your league is private)
Test first: open this link in a private/incognito window where you are not logged into ESPN:
`https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026/segments/0/leagues/53513435?view=mTeam`
If you see data, skip this step. If you see an error, it is private:
1. Log into ESPN in Chrome and open your league page.
2. Press F12 → **Application** tab → **Cookies** → the espn.com entry.
3. Copy the values of `espn_s2` and `SWID` (SWID includes the curly braces).
4. In the repository: **Settings → Secrets and variables → Actions → New repository secret**. Create `ESPN_S2` and `SWID`, pasting each value.
These stay private and never appear on the site. They can expire after many months; if updates start failing, repeat this step.

## 6. Run it
**Actions** tab → **Update league site** → **Run workflow**. After 2–3 minutes you should see a green check. The site address is under **Settings → Pages** (it looks like `https://YOURNAME.github.io/tree-adventure/`). Send that to your leaguemates.

From then on it rebuilds by itself every morning (about 5–6 am Eastern) and after Thursday, Sunday and Monday night games. You can also press **Run workflow** any time.

## If something goes wrong
Open the failed run in the Actions tab, copy the last ~20 lines of the red step's log, and send them to Claude.

## Good to know
- The repository and site are public. The site shows team names and owners' first names.
- **Trades:** if ESPN's data includes trades, they appear automatically. If not, the site shows what is in `trades_manual.json`. To add one, edit that file on GitHub, following the existing entries (date, week, teams and players on each side).
- **Playoffs:** the page is built around the regular season. After Week 14 the matchup preview and playoff odds are no longer meaningful. Ask Claude to adapt it for the playoffs.
- Past seasons never change. To change how the site looks or add sections, ask Claude for an updated `index.html` and `update.py`, then upload them over the old ones.
