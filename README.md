# iRacing Season Grid

The full 12-week iRacing schedule in one table, with series as rows and weeks as columns. Each cell is coloured by whether you own that track, so you can see at a glance what you can race all season without paging through weeks one at a time.

- **Owned / free / not owned** colouring per track, and dimmed rows for series where you own none of the cars.
- **"9/12" per series**: the number of weeks you can actually race.
- **Click a track cell** to mark that track as owned. **Hover** to outline every other week at that track.
- **☆ Star a series** to pin it to a Favourites group at the top of the grid.
- **My content** dialog: tick your cars and tracks, sort by **best value to buy** (how many race-weeks a purchase would unlock), export/import your list (favourites included).
- Filters for type, licence, search (series, track or car), "favourites only", "only series with a car I own" and "hide past weeks".

Your owned content is stored in your browser (`localStorage`) only. There is no backend and no login.

### Filling in your content from your iRacing install

Instead of ticking everything by hand, you can generate an import file from your iRacing install. The updater only downloads content you own, so the installed car and track folders tell the script what you have:

```powershell
python tools/scan_iracing_install.py
```

This writes `my-content.json` (gitignored). Load it with **My content → Import**. Use `--install` if iRacing isn't in `C:\Program Files (x86)\iRacing`. The script lists any installed folders it doesn't recognise, so its folder map can be extended.

`data/schedule.json` currently holds the **2026 Season 4** schedule, generated from iRacing's official schedule PDF.

## Running locally

The page loads `data/schedule.json` with `fetch`, so it must be served over HTTP (opening `index.html` directly from disk won't work):

```powershell
python -m http.server 8000
```

Then open http://localhost:8000.

## Publishing on GitHub Pages

1. Create a **public** GitHub repository and push this folder to it.
2. In the repository, go to **Settings → Pages**.
3. Under *Build and deployment*, choose **Deploy from a branch**, pick `main` and `/ (root)`, and save.
4. After a minute the site is live at `https://<your-username>.github.io/<repo-name>/`.

There's no build step: GitHub Pages serves the files as they are. The empty `.nojekyll` file tells Pages to skip Jekyll processing.

## Data format (`data/schedule.json`)

```jsonc
{
  "season": {
    "name": "2027 Season 1",
    "start": "2026-12-16T00:00:00Z", // Week 1 start (iRacing weeks roll over Tuesday 00:00 UTC)
    "weeks": 12,
    "sample": false                   // true shows the "sample data" banner
  },
  "tracks": {
    "spa": { "name": "Circuit de Spa-Francorchamps", "short": "Spa" },
    "lime-rock": { "name": "Lime Rock Park", "short": "Lime Rock", "free": true }
  },
  "cars": {
    "mx5-2016": { "name": "Global Mazda MX-5 Cup", "free": true }
  },
  "series": [
    {
      "id": "mx5-cup",
      "name": "Global Mazda MX-5 Cup",
      "category": "sports",          // oval | sports | formula | dirt-oval | dirt-road
      "license": "R",                // R | D | C | B | A
      "fixed": true,
      "cars": ["mx5-2016"],
      "weeks": [                     // index 0 = week 1; null = no round that week
        { "track": "lime-rock", "config": "Full Course" },
        { "track": "spa", "config": "Grand Prix", "cars": ["mx5-2016"] },  // optional per-week cars
        null
      ]
    }
  ]
}
```

`fixed` is only `true` when the series name in the PDF says "Fixed"; the PDF doesn't state the setup type otherwise.

Series whose car changes each week (e.g. Ring Meister, Draft Master) list the cars per week; a week is raceable only if you own one of that week's cars.

**Keep track and car ids stable between seasons.** Owned content is saved by id, so if `spa` stays `spa` next season, everyone's ticked tracks carry over.

A track is owned per *track*, not per configuration: owning Spa covers every Spa layout, which matches how iRacing sells content.

## Updating the schedule

iRacing publishes the current season's schedule as a PDF at a fixed URL, refreshed at each weekly rollover:
https://members-assets.iracing.com/public/schedulepdf/SeasonSchedule.pdf

Once a new season's schedule is out, download it and run the converter. It needs Python 3 and `pdftotext` (part of Poppler; Git for Windows includes it), and no Python packages:

```powershell
curl.exe -L -o data/source/2027s1.pdf https://members-assets.iracing.com/public/schedulepdf/SeasonSchedule.pdf
```

```powershell
python tools/pdf_to_schedule.py data/source/2027s1.pdf --season "2027 Season 1"
```

The script prints counts per category and a `problems:` list. **`problems: 0` is what you want.** Anything else usually means the PDF layout changed and the parser needs a look. Week 1's date is read from the PDF, so the current-week highlight needs no manual setting.

How the parser reads the PDF, and why it pairs week labels with track cells instead of reading line by line, is explained at the top of [`tools/pdf_to_schedule.py`](tools/pdf_to_schedule.py).

The PDF itself is kept out of git (`.gitignore`); only the generated JSON is published.

### Free content and short names

The PDF doesn't say which content is free. The converter treats every car and track used by a ranked **Rookie** series as free, since rookie series only use base content. Corrections go in [`data/overrides.json`](data/overrides.json):

- `free_tracks` / `free_cars`: ids to mark free that no rookie series used this season (e.g. `toyota-gr86`).
- `not_free_tracks` / `not_free_cars`: ids to un-mark.
- `track_short`: short display names (`"circuit-de-spa-francorchamps": "Spa"`). Without one, trailing generic words are dropped ("Charlotte Motor Speedway" → "Charlotte").

Once iRacing reopens Data API client registration, a scheduled GitHub Actions job could fetch the schedule automatically instead.

## Disclaimer

Fan-made tool, not affiliated with or endorsed by iRacing.com Motorsport Simulations.
