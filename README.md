# esphomescwvue

ESPHome dashboard and compiler plus an NWS radar fetcher, running in Docker on
**osprey** (Debian VM on the Florida LAN, 192.168.0.28). It builds the firmware
for an **M5Stack Tab5** weather dashboard that shows live sancapweather.com
data from [weewxscwvue](https://github.com/jkozik/weewxscwvue), with a looping
NWS KTBW (Tampa Bay) radar.

It is the Sanibel twin of [jkozik/esphome](https://github.com/jkozik/esphome)
(Naperville). The two are kept separate on purpose: one setup per site, so
either can change (Home Assistant integration, a different firmware tool)
without touching the other.

## Data path

```
 Sanibel Vantage Vue ─► WiFiLogger ─► weewx-scw (Naperville VM .174)
 Ambient WS2000 ─► Ambient cloud ─► ambient2mqtt-scw ─┘   │ weather/scw/loop (JSON, 10 s, retained)
                                                          ▼
                                    mosquitto-scw .174:1884 ──Tailscale bridge──►
 osprey (192.168.0.28)
 ┌──────────────────────────────────────────────────────────────────────────┐
 │ mosquitto (~/projects/osprey-mqtt) :1883 LAN, login + ACL                 │
 │   weather/scw/loop ──────────────────────────────────────────┐            │
 │ esphomescwvue (this repo)                                    │            │
 │   radar-fetch: KTBW loop GIF ─► frame0..9.jpg, radar/* MQTT ─┤            │
 │   radar-web  : nginx 192.168.0.28:8097 (frames)              │            │
 │   esphome    : dashboard :6052, compiles, OTA                │            │
 └──────────────────────────────────────────────────────────────┼────────────┘
                                                                ▼
                         M5Stack Tab5 "tab5-sancap" (WiFi, landscape 1280x720)
```

## Screen

Same layout as Naperville: radar on the left, big temperature and rain today on
the right, then 3 x 2 tiles. Differences:

| Naperville | Sanibel |
|---|---|
| KLOT radar | KTBW radar, red dot on the station |
| row 2: INDOOR, SUNRISE, SUNSET | row 2: UV INDEX (EPA colors), SOLAR (W/m²), INDOOR |
| — | footer left: sunrise / sunset |
| barometer trend from weewxrtlsdr's tab5mqtt | trend computed on the Tab5 (arrow appears after 3 h) |
| one MQTT topic per value, no login | one JSON message `weather/scw/loop`, broker login |
| Central time | Eastern time |

## Layout

```
esphomescwvue/
├── docker-compose.yml          esphome (pinned), radar-fetch, radar-web
├── .env.example                radar-fetch MQTT login (copy to .env, gitignored)
├── config/
│   ├── tab5-sancap.yaml        Tab5 firmware definition (the dashboard)
│   ├── secrets.yaml            WiFi/OTA/API/MQTT secrets (gitignored, chmod 600)
│   └── secrets.yaml.example    template
├── radar/
│   ├── Dockerfile              python + pillow + paho-mqtt
│   ├── fetch_radar.py          NWS loop GIF -> frame0..9.jpg, MQTT radar/*
│   └── www/                    the frames (gitignored), served by radar-web :8097
├── NOTES.md                    log + "Resume in Florida" steps
└── README.md
```

## Running

```bash
cd ~/projects/esphomescwvue
docker compose up -d radar-fetch radar-web     # radar only (light)
docker compose up -d esphome                   # dashboard http://192.168.0.28:6052
docker compose run --rm esphome compile /project/config/tab5-sancap.yaml
docker compose run --rm esphome run --no-logs --device <tab5-ip> /project/config/tab5-sancap.yaml   # OTA
```

The esphome container needs about 2 GB of free RAM while compiling (osprey
must have ~6 GB; see NOTES.md). It's capped at 1.5 CPUs and 3 GB.

## First flash (USB, once)

As in Naperville: compile, then copy
`config/.esphome/build/tab5-sancap/build/firmware.factory.bin` to the laptop, put the Tab5 in download mode (hold the power/reset button ~2 s until
the green LED blinks fast), and flash at offset **0x0** with esptool-js
(espressif.github.io/esptool-js) in Chrome/Edge. After that, updates go over
WiFi (OTA).

Before overwriting, the factory flash is already backed up:
`~/projects/tessera/factory-backup/tab5-factory-2026-11-18.bin` (and on the NAS).

## Back out

- Radar: `docker compose stop radar-fetch radar-web`
- Everything: `docker compose down` (the cache volume can go with `docker volume rm esphomescwvue_esphome-cache`)
- Tab5: flash the factory backup with esptool at 0x0.

## Credits

Radar: NOAA / National Weather Service, radar.weather.gov (public domain).
The fetcher identifies itself with https://sancapweather.com in its User-Agent,
as NWS asks of automated clients.
