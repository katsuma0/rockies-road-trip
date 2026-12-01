# Trip photos

Drop your originals in here, straight off your phone or camera. HEIC, JPEG, PNG, WebP and camera RAW (CR2, NEF, ARW, DNG) all work.

The one thing that matters is the location data. On an iPhone, AirDrop or export with "Include location" turned on (it's under Options in the share sheet, or the export dialog in Photos on a Mac). A photo without GPS still gets pinned if its clock is right, since the build matches its time against the inReach track. A camera clock with no time zone is read as Toronto time, and the viewer shows it in local time, borrowed from the nearest phone photo.

Then run:

    pip install Pillow pillow-heif rawpy
    python tools/photos.py
    python build.py

`tools/photos.py` writes web-sized copies to `docs/photos/` with every bit of EXIF stripped, plus `data/photos.json`. `build.py` pins each photo to the route and leaves out anything taken within 1.5 km of home.

## Captions and fixes

Add a `captions.json` next to the photos if you want captions, need to move a photo, or want to leave one out:

    {
      "IMG_0412.HEIC": "Peyto Lake, before the crowds",
      "IMG_0577.JPG": {"caption": "Lunch stop", "lat": 50.93, "lon": -118.4},
      "DSC_0101.JPG": {"time": "2026-09-14T17:05:00-06:00"},
      "IMG_0600.JPG": {"skip": true}
    }

## Heads up

These originals are public once you push them, GPS and all. If that bugs you, keep them out of git and only commit what `tools/photos.py` writes. GitHub also refuses any single file over 100 MB, and the repo starts dragging past about 1 GB, so pick favourites if you shot thousands.
