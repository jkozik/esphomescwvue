"""
fetch_radar.py -- keep an NWS radar loop split into JPEG frames for the
M5Stack Tab5 dashboard (Sanibel: KTBW, Tampa Bay).

Started as a copy of jkozik/esphome radar/fetch_radar.py (Naperville, KLOT).
Differences: the radar site, MQTT login and home-dot calibration come from
environment variables, so nothing site-specific is in this file.

Every CHECK_SECONDS it asks radar.weather.gov for the loop GIF with a
conditional GET (ETag), so nothing is downloaded unless NWS has a new loop.
On a new loop it writes frame0.jpg (oldest) .. frameN-1.jpg (newest) into
OUT_DIR, each atomically (temp file + rename) so the web server never serves a
half-written frame, then publishes retained MQTT messages:

    radar/updated   epoch seconds of the loop (its Last-Modified header)
    radar/frames    number of frames written
    radar/status    online / offline (last will)

The Tab5 re-downloads the frames when radar/updated changes.

Home dot: if MARKER_LAT and MARKER_LON are set, a small red dot (white rim) is
drawn there on every frame. NWS "standard" images (600x550) are plain lat/lon
grids centered on the radar: x = 300 + (lon - RADAR_LON) * 138.6,
y = 275 - (lat - RADAR_LAT) * 128.0. Checked 2026-12-19 on KTBW against
Anclote Key, Egmont Key, Boca Grande and Sanibel (within ~1-2 px).
Leave MARKER_LAT or MARKER_LON unset to skip the dot.
"""

import email.utils
import io
import logging
import os
import time
import urllib.error
import urllib.request

import paho.mqtt.client as mqtt
from PIL import Image, ImageDraw

SITE = os.environ.get("RADAR_SITE", "KTBW")
URL = os.environ.get("RADAR_URL", f"https://radar.weather.gov/ridge/standard/{SITE}_loop.gif")
OUT_DIR = os.environ.get("OUT_DIR", "/www")
CHECK_SECONDS = int(os.environ.get("CHECK_SECONDS", "120"))
MAX_FRAMES = int(os.environ.get("MAX_FRAMES", "10"))
MQTT_HOST = os.environ.get("MQTT_HOST", "192.168.0.28")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER")
MQTT_PASSWORD = os.environ.get("MQTT_PASSWORD")
USER_AGENT = os.environ.get(
    "USER_AGENT", "tab5-radar-fetch/1.0 (home weather display; https://sancapweather.com)")
RADAR_LAT = float(os.environ.get("RADAR_LAT", "27.7055"))    # KTBW (Ruskin, FL)
RADAR_LON = float(os.environ.get("RADAR_LON", "-82.4017"))
MARKER_LAT = os.environ.get("MARKER_LAT")
MARKER_LON = os.environ.get("MARKER_LON")
MARKER_RADIUS = int(os.environ.get("MARKER_RADIUS", "4"))

PX_PER_DEG_LON = 138.6
PX_PER_DEG_LAT = 128.0
CENTER_X, CENTER_Y = 300, 275


def marker_xy():
    """Pixel position of MARKER_LAT/LON on the standard image, or None."""
    if not (MARKER_LAT and MARKER_LON):
        return None
    lat, lon = float(MARKER_LAT), float(MARKER_LON)
    x = CENTER_X + (lon - RADAR_LON) * PX_PER_DEG_LON
    y = CENTER_Y - (lat - RADAR_LAT) * PX_PER_DEG_LAT
    return round(x), round(y)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("radar")


def mqtt_client():
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tab5-radar-fetch-scw")
    if MQTT_USER:
        c.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    c.will_set("radar/status", "offline", retain=True)

    def on_connect(cl, userdata, flags, rc, props):
        if rc == 0:
            cl.publish("radar/status", "online", retain=True)
        else:
            log.warning("MQTT connect refused: %s", rc)
    c.on_connect = on_connect
    c.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
    c.loop_start()   # reconnects by itself
    return c


def fetch(etag):
    """Return (gif_bytes, etag, last_modified_epoch), or None if unchanged."""
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    if etag:
        req.add_header("If-None-Match", etag)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
            lm = r.headers.get("Last-Modified")
            ts = int(email.utils.parsedate_to_datetime(lm).timestamp()) if lm else int(time.time())
            return data, r.headers.get("ETag"), ts
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None
        raise


def write_frames(gif_bytes, marker=None):
    im = Image.open(io.BytesIO(gif_bytes))
    n = min(im.n_frames, MAX_FRAMES)
    first = im.n_frames - n          # keep the newest n frames
    for out_i, src_i in enumerate(range(first, im.n_frames)):
        im.seek(src_i)
        frame = im.convert("RGB")
        if marker:
            x, y, r = marker[0], marker[1], MARKER_RADIUS
            ImageDraw.Draw(frame).ellipse((x - r, y - r, x + r, y + r),
                                          fill=(255, 0, 0), outline=(255, 255, 255), width=2)
        tmp = os.path.join(OUT_DIR, f".frame{out_i}.tmp")
        # baseline (not progressive) JPEG: ESPHome decodes it while downloading
        frame.save(tmp, "JPEG", quality=85, optimize=True, progressive=False)
        os.replace(tmp, os.path.join(OUT_DIR, f"frame{out_i}.jpg"))
    return n


def main():
    client = mqtt_client()
    etag = None
    last_ts = None
    marker = marker_xy()
    log.info("watching %s every %ss -> %s; marker at %s", URL, CHECK_SECONDS, OUT_DIR, marker)
    while True:
        try:
            got = fetch(etag)
            if got is None:
                log.debug("unchanged")
            else:
                data, etag, ts = got
                if ts == last_ts:
                    # NWS's servers don't all share one ETag: same loop, new ETag
                    log.debug("same loop (%s), different ETag; skipped", ts)
                    time.sleep(CHECK_SECONDS)
                    continue
                last_ts = ts
                n = write_frames(data, marker)
                client.publish("radar/frames", str(n), retain=True)
                client.publish("radar/updated", str(ts), retain=True)
                log.info("new loop: %d frames, %d bytes, loop time %s", n, len(data),
                         time.strftime("%H:%M:%S", time.localtime(ts)))
        except Exception as e:      # network/NWS hiccup: try again next cycle
            log.warning("fetch failed: %s", e)
        time.sleep(CHECK_SECONDS)


if __name__ == "__main__":
    main()
