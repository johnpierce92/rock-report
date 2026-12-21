# The Rock Report

An unofficial New Jersey Devils fan app: next game, live scores, results, player stats and standings.
Not affiliated with the New Jersey Devils or the NHL. All data comes from the NHL's public stats feed.

## Install it

**iPhone (or any phone browser):** open https://johnpierce92.github.io/rock-report/ in Safari, tap the
Share button, then **Add to Home Screen**. It opens full screen with its own icon, like an app.

**Android:** install the app file (`RockReport.apk`), or use the web link above the same way in Chrome
(menu, then **Add to Home screen**).

## How it works

| Part | What it does |
| --- | --- |
| `www/` | The app itself: `index.html` (screens), `nhl.js` (data), icons, fonts, offline support. |
| `android/` | The Android wrapper (Capacitor). In the Android app, data comes straight from the NHL, live every 15 seconds. |
| `.github/workflows/pages.yml` | Publishes `www/` to GitHub Pages: the web link above. |
| `.github/workflows/daily.yml` | Every morning, rebuilds `data.json` (schedule, results, stats, standings) on the `data` branch. |
| `.github/workflows/gameday.yml` | Before the usual puck drops, follows a Devils game and saves `live.json` on the `data` branch as it changes. |
| `tools/` | The Python scripts those workflows run, and the scripts that build the page and icons. |

The web version reads `data.json` and `live.json` from the `data` branch through GitHub's API, so scores
show up within about a minute. These workflows are free on a public repository and need no setup.

## Building the Android app

Needs Node 20+, JDK 21 and the Android SDK.

```
npm install
python3 tools/build_page.py      # makes www/index.html from tools/page-source.html
npx cap sync android
cd android && ./gradlew assembleRelease
```

Release builds are signed with a key kept outside this repository (`keys/`, ignored by git).

The Android app's icon, a slanted RR in red on black, is `tools/rr-icon.svg` (`tools/rr-mark.svg` is the RR alone).
`node tools/make_android_icons.js` redraws the Android icons and launch screens from them; it needs Playwright.
The web app keeps its own icon, drawn by `tools/make_icons.py`.

Fonts: Barlow and Barlow Condensed, SIL Open Font License.
