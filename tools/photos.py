#!/usr/bin/env python3
"""Turn the originals in photos/ into the copies the page shows, and write
data/photos.json, which build.py reads to pin each one on the route.

    pip install Pillow pillow-heif rawpy
    python tools/photos.py

Each photo gets two JPEGs in docs/photos/: one 2048 px on its long edge for
the viewer and one 400 px for the map pins and the strips. Both are written
without EXIF, so the published copies carry no GPS, no camera serial and no
timestamp; only the manifest keeps the time and place, and build.py drops
any photo taken near home before the page sees it.

A photo is placed by its GPS tag if it has one and by its time against the
inReach track if it does not. photos/captions.json can add a caption, fix a
place or a time, or leave a photo out:

    {
      "IMG_0412.HEIC": "Peyto Lake, before the crowds",
      "IMG_0577.JPG": {"caption": "Lunch stop", "lat": 50.93, "lon": -118.4},
      "DSC_0101.JPG": {"time": "2026-09-14T17:05:00-06:00"},
      "IMG_0600.JPG": {"skip": true}
    }

Pillow is the only thing outside the standard library, and only this tool
needs it; build.py still runs on a bare Python. HEIC needs pillow-heif too,
and camera RAW files (CR2, NEF, ARW and the like) need rawpy, which uses
the full-size JPEG the camera tucks inside every RAW.

A camera without GPS gets pinned by its clock alone, read as Toronto time
unless captions.json gives a photo a time with its own zone.
Rerunning only encodes photos that are new or changed.
"""

import argparse
import io
import json
import os
import re
import sys
from datetime import datetime, timezone

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("tools/photos.py needs Pillow: pip install Pillow pillow-heif")

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIF = True
except ImportError:
    HEIF = False

try:
    import rawpy
except ImportError:
    rawpy = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FULL_PX = 2048
FULL_QUALITY = 82
THUMB_PX = 400
THUMB_QUALITY = 72

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
HEIF_EXT = {".heic", ".heif"}
RAW_EXT = {".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2", ".pef"}

# EXIF tags, by number so the tool does not lean on Pillow's name tables.
EXIF_IFD = 0x8769
GPS_IFD = 0x8825
DATETIME = 0x0132
DESCRIPTION = 0x010E
DATETIME_ORIGINAL = 0x9003
DATETIME_DIGITIZED = 0x9004
OFFSET_ORIGINAL = 0x9011
OFFSET = 0x9010

# Cameras fill ImageDescription with their own name when nobody typed one.
JUNK_DESCRIPTIONS = re.compile(r"^(|\s+|default|image|picture|olympus digital camera|"
                               r"samsung|sony dsc|digital camera|dcim.*)$", re.I)


def ratio(v):
    try:
        return float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        try:
            return v[0] / v[1]
        except Exception:
            return None


def dms(v):
    try:
        d, m, s = (ratio(x) for x in v)
        return d + m / 60.0 + s / 3600.0
    except Exception:
        return None


def read_gps(gps):
    if not gps:
        return None, None, None
    lat, lon = dms(gps.get(2)), dms(gps.get(4))
    if lat is None or lon is None or (lat == 0 and lon == 0):
        lat = lon = None
    else:
        if str(gps.get(1, "N")).upper().startswith("S"):
            lat = -lat
        if str(gps.get(3, "E")).upper().startswith("W"):
            lon = -lon
    utc = None
    stamp, day = gps.get(7), gps.get(29)
    if stamp and day:
        try:
            h, m, s = (ratio(x) for x in stamp)
            base = datetime.strptime(str(day).strip(), "%Y:%m:%d").replace(tzinfo=timezone.utc)
            utc = int(base.timestamp() + h * 3600 + m * 60 + s)
        except Exception:
            utc = None
    return lat, lon, utc


def parse_exif_time(text):
    try:
        return datetime.strptime(str(text).strip().rstrip("\x00")[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def parse_offset(text):
    m = re.match(r"^\s*([+-])(\d{1,2}):?(\d{2})", str(text or ""))
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    return sign * (int(m.group(2)) * 60 + int(m.group(3)))


def read_meta(im):
    """Time and place from the EXIF. The time comes back as UTC seconds when
    the photo says which zone it was in, and as wall time otherwise, which
    build.py places against the track."""
    exif = im.getexif()
    sub = exif.get_ifd(EXIF_IFD)
    lat, lon, gps_utc = read_gps(exif.get_ifd(GPS_IFD))
    wall = parse_exif_time(sub.get(DATETIME_ORIGINAL) or sub.get(DATETIME_DIGITIZED) or exif.get(DATETIME) or "")
    offset = parse_offset(sub.get(OFFSET_ORIGINAL) or sub.get(OFFSET))
    t = None
    if wall is not None and offset is not None:
        t = int(wall.replace(tzinfo=timezone.utc).timestamp()) - offset * 60
    elif gps_utc is not None:
        t = gps_utc
    desc = exif.get(DESCRIPTION)
    if isinstance(desc, bytes):
        desc = desc.decode("utf-8", "ignore")
    desc = (desc or "").strip().rstrip("\x00")
    if JUNK_DESCRIPTIONS.match(desc):
        desc = ""
    return {
        "t": t,
        "local": wall.strftime("%Y-%m-%dT%H:%M:%S") if wall else None,
        "lat": round(lat, 6) if lat is not None else None,
        "lon": round(lon, 6) if lon is not None else None,
        "caption": desc or None,
    }


def apply_override(meta, extra):
    if isinstance(extra, str):
        meta["caption"] = extra.strip() or None
        return meta
    if not isinstance(extra, dict):
        return meta
    if "caption" in extra:
        meta["caption"] = (extra["caption"] or "").strip() or None
    if extra.get("lat") is not None and extra.get("lon") is not None:
        meta["lat"], meta["lon"] = float(extra["lat"]), float(extra["lon"])
    if extra.get("time"):
        when = datetime.fromisoformat(str(extra["time"]).replace("Z", "+00:00"))
        meta["local"] = when.replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%S")
        meta["t"] = int(when.timestamp()) if when.tzinfo else None
    return meta


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(name)[0].lower()).strip("-")
    return s or "photo"


def mean_colour(im):
    """One colour that stands in for the photo while it loads."""
    r, g, b = im.convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))
    return "#%02x%02x%02x" % (r, g, b)


def save(im, path, px, quality, icc):
    copy = im.copy()
    copy.thumbnail((px, px), Image.LANCZOS)
    # No exif= here, so nothing from the original's EXIF is written. The
    # colour profile stays: a phone shoots in Display P3, and without it
    # the copy would look washed out.
    opts = {"quality": quality, "optimize": True, "progressive": True}
    if icc:
        opts["icc_profile"] = icc
    copy.save(path, "JPEG", **opts)
    return copy.size


# EXIF orientation to the turn that puts the pixels upright.
ORIENT = {2: [Image.FLIP_LEFT_RIGHT], 3: [Image.ROTATE_180], 4: [Image.FLIP_TOP_BOTTOM],
          5: [Image.TRANSPOSE], 6: [Image.ROTATE_270], 7: [Image.TRANSVERSE], 8: [Image.ROTATE_90]}


def open_raw(src):
    """The picture inside a RAW file, upright, and the RAW's own EXIF. The
    embedded preview is what the camera showed on its screen, full size
    on most bodies; a RAW without one is developed from the sensor data."""
    with rawpy.imread(src) as raw:
        try:
            thumb = raw.extract_thumb()
        except Exception:
            thumb = None
        if thumb is not None and thumb.format == rawpy.ThumbFormat.JPEG:
            pic = Image.open(io.BytesIO(thumb.data))
            pic.load()
        elif thumb is not None and thumb.format == rawpy.ThumbFormat.BITMAP:
            pic = Image.fromarray(thumb.data)
        else:
            pic = Image.fromarray(raw.postprocess(use_camera_wb=True))
    meta = {"t": None, "local": None, "lat": None, "lon": None, "caption": None}
    orientation = 1
    try:
        # CR2, NEF, ARW and DNG are TIFF underneath, so Pillow reads their tags.
        with Image.open(src) as tiff:
            meta = read_meta(tiff)
            orientation = tiff.getexif().get(0x0112, 1)
    except Exception:
        pass
    if pic.size[0] < 1200 and thumb is not None:
        # A preview too small to show full screen: develop the RAW instead.
        with rawpy.imread(src) as raw:
            pic = Image.fromarray(raw.postprocess(use_camera_wb=True))
            orientation = 1
    for op in ORIENT.get(orientation, []):
        pic = pic.transpose(op)
    return pic.convert("RGB"), meta


def fresh(out, src):
    return os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--src", default=os.path.join(ROOT, "photos"))
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "photos"))
    ap.add_argument("--manifest", default=os.path.join(ROOT, "data", "photos.json"))
    ap.add_argument("--force", action="store_true", help="encode every photo again")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.src):
        sys.exit("no %s folder" % args.src)
    captions_path = os.path.join(args.src, "captions.json")
    extras = {}
    if os.path.exists(captions_path):
        with open(captions_path, encoding="utf-8") as f:
            extras = json.load(f)

    names = sorted(n for n in os.listdir(args.src) if not n.startswith("."))
    os.makedirs(args.out, exist_ok=True)
    used = set()
    photos = []
    skipped_heif = 0
    skipped_raw = 0
    for name in names:
        ext = os.path.splitext(name)[1].lower()
        if ext in HEIF_EXT and not HEIF:
            skipped_heif += 1
            continue
        if ext in RAW_EXT and rawpy is None:
            skipped_raw += 1
            continue
        if ext not in PHOTO_EXT and ext not in HEIF_EXT and ext not in RAW_EXT:
            continue
        extra = extras.get(name)
        if isinstance(extra, dict) and extra.get("skip"):
            print("  skip  %s (captions.json)" % name)
            continue
        src = os.path.join(args.src, name)
        base = slug(name)
        k = 2
        while base in used:
            base = "%s-%d" % (slug(name), k)
            k += 1
        used.add(base)
        full_name, thumb_name = base + ".jpg", base + "-t.jpg"
        full_path = os.path.join(args.out, full_name)
        thumb_path = os.path.join(args.out, thumb_name)
        try:
            if ext in RAW_EXT:
                if args.force or not (fresh(full_path, src) and fresh(thumb_path, src)):
                    upright, meta = open_raw(src)
                    save(upright, full_path, FULL_PX, FULL_QUALITY, None)
                    save(upright, thumb_path, THUMB_PX, THUMB_QUALITY, None)
                    status = "wrote"
                else:
                    with Image.open(src) as tiff:
                        meta = read_meta(tiff)
                    status = "kept "
                meta = apply_override(meta, extra)
            else:
                with Image.open(src) as im:
                    meta = apply_override(read_meta(im), extra)
                    if args.force or not (fresh(full_path, src) and fresh(thumb_path, src)):
                        icc = im.info.get("icc_profile")
                        # The pixels come out the way the camera was held, so
                        # the copy needs no orientation tag.
                        upright = ImageOps.exif_transpose(im).convert("RGB")
                        save(upright, full_path, FULL_PX, FULL_QUALITY, icc)
                        save(upright, thumb_path, THUMB_PX, THUMB_QUALITY, icc)
                        status = "wrote"
                    else:
                        status = "kept "
        except Exception as e:  # a bad file should not stop the rest
            print("  fail  %s: %s" % (name, e))
            used.discard(base)
            continue
        with Image.open(full_path) as full:
            w, h = full.size
            bg = mean_colour(full)
        where = "%.4f, %.4f" % (meta["lat"], meta["lon"]) if meta["lat"] is not None else "no GPS"
        print("  %s %s  %s  %s" % (status, name, meta["local"] or "no time", where))
        photos.append(dict(meta, file=full_name, thumb=thumb_name, w=w, h=h, bg=bg, source=name))

    # Copies of photos that are gone from photos/ go too.
    keep = {p["file"] for p in photos} | {p["thumb"] for p in photos}
    for n in os.listdir(args.out):
        if n.endswith(".jpg") and n not in keep:
            os.remove(os.path.join(args.out, n))
            print("  gone  %s" % n)

    os.makedirs(os.path.dirname(args.manifest), exist_ok=True)
    with open(args.manifest, "w", encoding="utf-8") as f:
        json.dump({"photos": photos}, f, indent=1)
        f.write("\n")
    print("\n%d photos in %s, manifest %s" % (len(photos), os.path.relpath(args.out, ROOT),
                                            os.path.relpath(args.manifest, ROOT)))
    if skipped_heif:
        print("skipped %d HEIC files: pip install pillow-heif, then run this again" % skipped_heif)
    if skipped_raw:
        print("skipped %d RAW files: pip install rawpy, then run this again" % skipped_raw)
    print("now run python build.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
