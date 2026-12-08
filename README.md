# Road trip 2026

A map of the drive from Markham to British Columbia and back, Sep 5 to Oct 8, 2026, drawn from the inReach track. One HTML page, Leaflet for the map, no framework and no bundler. The page lives at https://katsuma0.github.io/roadtrip-2026/ once Pages serves the docs folder from main.

## Rebuild

    python build.py

That reads data/inreach-sep-oct-2026.gpx, prints a table of days, the trip totals and the province visits, and writes docs/index.html with the stats and every point left after the trim embedded as JSON. Python 3.8 or newer, standard library only. The flags are `--trim-home-km` (default 1.5), `--odometer-km` (default 12613.7, 0 to skip), `--title`, `--gpx`, `--template`, `--out`, `--plot-out`, `--weather` and `--photos`. The page is template.html; build.py swaps in the title and the data. The same run writes docs/plot.html from the same template, with no trip in it (see below).

## Deploy

GitHub Pages serves the docs folder from main. In the repo settings under Pages, set the source to "Deploy from a branch", pick main and the /docs folder. Nothing runs on GitHub's side, so commit docs/index.html and docs/photos/ after every rebuild. The only files the page fetches are Leaflet 1.9.4 from cdnjs, the map tiles (OpenStreetMap by default, or OpenTopoMap or Esri imagery if you pick them from the layers button) and the photos in docs/photos/.

## How the numbers are made

Distance is haversine between consecutive fixes, scaled so the total matches the odometer at 12,613.7 km, since a fix every ten minutes cuts every bend into a chord. Any step under 20 m is ignored so a parked device does not add jitter. A step counts as moving when the implied speed is over 5 km/h and the two fixes are under 3 h apart; average moving speed is the day's distance over its moving time. Elevation goes through a rolling median over 5 points first, and gain and loss only move when the smoothed line gets more than 10 m from the last counted level. The highest and lowest points come from that smoothed line too, which is why the lowest point reads a few metres below sea level near the coast.

Any silence over 6 h is a gap. The line breaks there and the distance between the two fixes is not counted. There are four. build.py prints each one; the page only breaks the line there.

Time in each province adds up the time between fixes by which side of the border each fix sits on. The visits are the same hours split wherever the track crossed a border, so the page can show them in order: Ontario, Manitoba, Saskatchewan, Alberta, BC and back. The borders are drawn the simple way: the Ontario line west of Kenora, the Manitoba line stepping west as it goes north, the 110th meridian for Alberta, and for BC the 120th meridian in the Peace country and a line through the mountain passes south of it. A crossing can be off by a few kilometres, so the hours are good to about the hour.

A day's start and finish are when its driving began and ended, not its first and last fix, since a night at a campsite logs fixes past midnight. Moving steps with less than 6 h between them count as one drive, and a drive under half an hour is the fix jumping at a stop and does not count. A day starts with the first drive that starts on it and finishes at its last moving fix on that date, so a drive that runs past midnight Toronto time finishes its day before midnight and does not start the next one. The last day has no drive of its own, only the end of the drive home after midnight, so it runs from its first moving step to its last.

Days are America/Toronto dates. The trip crossed into Central, Mountain and Pacific time, so a day in the table is a Toronto calendar day even where the clock on the dash said something else. That is a deliberate simplification; one clock keeps the table honest about calendar days at home. An evening drive in BC and the drive home both ran past midnight Toronto time, and what they covered after midnight counts towards the next day.

After the 1.5 km trim the start and end are 2.8 km apart, not 1.5 km. The first surviving fix is already 6.9 km from home and the last one is 5.1 km out, because the device logged every 10 minutes and I was on the highway. The threshold stayed at 1.5 km.

## Privacy

The page is public. The first and last fixes are at home, so build.py drops every point within `--trim-home-km` of the first one before writing the page. That trim happens at build time only. The GPX in data/ still holds the untrimmed track, and the repo is public, so anyone can open it on GitHub and read the home coordinates from the first point.

Each point in the GPX carries lat, lon, ele and time and nothing else. The inReach KML export has the device IMEI and my name on every point, so the KML stays out of git and tools/kml_to_gpx.py strips those fields when it writes the GPX:

    python tools/kml_to_gpx.py feed.kml data/inreach-sep-oct-2026.gpx "inReach track, Sep to Oct 2026"

The GPX holds 1,557 points over 34 days, six of them repeats, and most of the rest are ten minutes apart.

## Plot your own trip

docs/plot.html, linked from the foot of the stats, lets anyone with a Garmin track draw it the way this page draws mine. It takes GPX (track or route points), KML (the inReach feed's timed points, or a gx:Track), TCX, FIT, and the zip that Garmin Connect's Export Original gives, which it unpacks with the browser's own DecompressionStream. Several files are joined in time order. The page lists how to get each one out of Explore, MapShare and Connect.

The numbers come from a port of build.py's compute to JavaScript inside the template, with the same constants and the same order of steps, so the plot page and this one cannot drift apart. On data/inreach-sep-oct-2026.gpx in America/Toronto with the 1.5 km trim and the odometer, it gives the same JSON as build.py, field for field. Three things in the working out differ for an upload. Days split at midnight in the visitor's own time zone, which the page names. A track with most fixes under 30 s apart keeps one fix a minute, since a fix every second would put every step under the 20 m jitter floor. And the provinces are only named when every fix sits inside a rough outline of the five provinces the borders know; anywhere else the province list, the chart's border marks and the playback labels are left out rather than wrong. There is no weather for an upload, so the temperature and the Temperature colour go. "Try it with my trip" loads this page's own data by fetching index.html next door, so it needs the site served over http, as GitHub Pages does.

The file never leaves the browser. It is read from the picker or the drop, worked out in memory and drawn; nothing is sent, nothing from it goes into storage, and the address never carries a position or a link to a view, so the copy link button is not there. "Plot another file" reloads the page, which is also what clears it. The trim defaults to 1.5 km like build.py, so a trip that starts at home does not show the house.

## Photos

Photos go in photos/ (see photos/README.md), then:

    python tools/photos.py
    python build.py

tools/photos.py needs Pillow, and pillow-heif for HEIC. It writes a 2048 px copy and a 400 px thumbnail of each photo to docs/photos/, with no EXIF in either, and the time and GPS it read to data/photos.json. build.py stays standard library only: it reads that file, the same way it reads the weather, and pins each photo to a fix on the track. A photo with GPS and a time takes the nearest fix within 6 h of it, so a place you passed on the way out and again on the way back lands on the right pass. A photo with only a time goes where the track was at that moment. A camera clock with no zone gets whichever Canadian zone puts the track closest to the photo. Anything within the home trim gets left out.

On the page you'll see each photo as a framed thumbnail on the route. Photos close together at the current zoom stack into one pin with a count, and the stacks split as you zoom in. Tap one and it grows out of its thumbnail into a full-screen viewer: swipe or use the arrow keys to page through the trip in order, swipe down or press Escape to drop it back where it came from, and tap the photo to hide everything but the photo. "Show on map" flies you to where it was taken. A picked day's card lists its photos, the panel has a strip of all of them, and playback lifts each pin as the marker drives past.

## Weather

Weather comes from Environment and Climate Change Canada's archived hourly station data, under the Open Government Licence - Canada. Each fix takes the reading from the nearest station within 80 km and an hour of it; 1,422 of the 1,544 fixes have one, from 97 stations. A station in a valley can read warmer than the road over the pass above it. The readings live in data/weather.json, so the build never goes online. To fetch them again:

    python tools/fetch_weather.py

It caches every response under tools/.weather-cache, so a second run is quick.
