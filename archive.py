"""Radar archive for the Ramat Gan dog-park page. Run from inside the checked-out `radar-data` branch folder.

1. RainViewer: each frame is the two zoom-7 tiles that cover the parks (x=76, y=51 and 52) stacked into one
   256x512 PNG named <unix time>.png, listed in index.json. 24 hours are kept.
2. Israel Meteorological Service radar (a frame every 5 minutes): the site does not let other web pages read
   its images, so they are copied here unchanged as ims/<unix time>.png, listed in ims/index.json.
"""
import io
import json
import os
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image

KEEP_SECONDS = 24 * 3600 + 1800
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) dog-park-rain radar archive (github.com/nimradma/dog-park-rain)"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30).read()


def load_index(path):
    try:
        return json.load(open(path))
    except Exception:
        return []


def prune(index, folder):
    now = time.time()
    index = sorted((f for f in index if f["time"] > now - KEEP_SECONDS), key=lambda f: f["time"])
    keep = {f"{f['time']}.png" for f in index}
    for name in os.listdir(folder):
        if name.endswith(".png") and name not in keep:
            os.remove(os.path.join(folder, name))
    return index


def rainviewer():
    maps = json.loads(get("https://api.rainviewer.com/public/weather-maps.json"))
    index = load_index("index.json")
    have = {f["time"] for f in index}
    added = 0
    for frame in maps["radar"]["past"]:
        if frame["time"] in have:
            continue
        out = Image.new("RGBA", (256, 512))
        for row, y in enumerate((51, 52)):
            tile = get(f"{maps['host']}{frame['path']}/256/7/76/{y}/2/0_0.png")
            out.paste(Image.open(io.BytesIO(tile)).convert("RGBA"), (0, row * 256))
        out.save(f"{frame['time']}.png", optimize=True)
        index.append({"time": frame["time"]})
        added += 1
    index = prune(index, ".")
    json.dump(index, open("index.json", "w"))
    print(f"RainViewer: added {added}, keeping {len(index)} frames")


def ims():
    os.makedirs("ims", exist_ok=True)
    index = load_index("ims/index.json")
    have = {f["time"] for f in index}
    listing = json.loads(get("https://ims.gov.il/he/radar_satellite"))
    added = 0
    for item in listing["data"]["types"]["IMSRadar"]:
        local = datetime.strptime(item["forecast_time"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=ZoneInfo("Asia/Jerusalem"))
        stamp = int(local.timestamp())
        if stamp in have:
            continue
        png = get("https://ims.gov.il" + item["file_name"])
        Image.open(io.BytesIO(png)).verify()
        open(f"ims/{stamp}.png", "wb").write(png)
        index.append({"time": stamp})
        added += 1
    index = prune(index, "ims")
    json.dump(index, open("ims/index.json", "w"))
    print(f"IMS: added {added}, keeping {len(index)} frames")


for job in (rainviewer, ims):
    try:
        job()
    except Exception as error:  # one source failing must not stop the other
        print(f"{job.__name__} failed: {error!r}")
