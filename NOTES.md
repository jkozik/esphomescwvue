# NOTES: esphomescwvue log

## 2026-12-19: project prepared from Naperville (Claude Code on .174, over SSH). PAUSED until Florida

What exists:
- Files in this repo: compose (esphome, radar-fetch, radar-web), `config/tab5-sancap.yaml`,
  radar fetcher (site, login and home-dot calibration from env), README, these notes.
- `config/secrets.yaml` (user, chmod 600): WiFi, ota_password, api_encryption_key filled in.
  `mqtt_username` / `mqtt_password` NOT yet (need the broker login, step 2 below).
- The YAML was test-compiled on .174 with dummy secrets: OK, firmware.factory.bin 1,642,256 bytes
  (ESPHome 2026.11.2; one fix: JsonVariantConst for the read-only JSON). Nothing has
  been compiled or started on osprey. No containers, no images, no broker changes.

Checked while preparing:
- weather/scw/loop (on mosquitto-scw, bridged here) carries, as strings: dateTime, outTemp,
  outHumidity, dewpoint, heatindex, windchill, windSpeed, windGust, windDir, barometer,
  rainRate, dayRain, inTemp, inHumidity, **UV, radiation** (merged in by weewx-scw's ambientuv
  plugin). No barometer trend: the Tab5 computes a 3 h trend itself.
- KTBW standard image = lat/lon grid centered on the radar, 138.6 px/deg lon, 128 px/deg lat
  (same scale as KLOT). Overlay test: Anclote Key, Egmont Key, Boca Grande, Sanibel all land on
  the islands. Station dot at about (334, 433) of 600x550.
- Ports free on osprey: 6052 (ESPHome dashboard), 8097 (radar-web, bound to 192.168.0.28).
- This Tab5: ESP32-P4 rev v1.3 (engineering_sample: true, as Naperville), MAC 30:ed:a0:ea:b7:d0,
  factory flash backed up in ~/projects/tessera/factory-backup/. Display chip unknown:
  YAML assumes ST7121 (substitution `display_model`).

Why paused: osprey has 2.9 GB RAM (~1 GB free, swap in use). One ESP-IDF source file needs
~1.4 GB to compile; Tessera's build died of OOM here on 2026-11-19. Resizing the VM needs a
reboot of osprey (Home Assistant, ring-mqtt, the bridge), so it waits until the user is in
Florida (arrives ~2026-12-29).

## Resume in Florida (one step at a time; each has a back-out)

1. **Resize osprey in Proxmox** (user). Write down current Memory (~3072 MiB) and Cores (2).
   Set Memory 6144 MiB (also Minimum, if shown); optionally Cores 4. Shut down + start the VM.
   Check: `free -h` shows ~5.8 Gi; `docker ps` shows homeassistant, mosquitto, ring-mqtt up.
   Back out: set the old values, restart.
2. **Broker logins on osprey-mqtt** (changes the broker: ask the user first).
   In ~/projects/osprey-mqtt:
   - passwords.env (+ .example): `TAB5_PASSWORD=...`, `RADARFETCH_PASSWORD=...` (openssl rand -hex 12)
   - make-passwd.sh: check + `add tab5 "$TAB5_PASSWORD"`, `add radarfetch "$RADARFETCH_PASSWORD"`
   - mosquitto/config/acl:
     ```
     # Tab5 weather display (~/projects/esphomescwvue)
     user tab5
     topic read weather/scw/#
     topic read radar/#
     topic readwrite tab5-sancap/#

     # radar-fetch (~/projects/esphomescwvue): KTBW frames announced on radar/#
     user radarfetch
     topic readwrite radar/#
     ```
   - back up passwd/acl/passwords.env as *.pre-tab5, run ./make-passwd.sh, `docker compose restart mosquitto`
     (bridge reconnects by itself; check `docker logs mosquitto` and HA sensors).
   - Put the passwords in esphomescwvue: `config/secrets.yaml` (mqtt_username: tab5, mqtt_password)
     and `.env` (from .env.example, chmod 600).
3. **Radar**: `docker compose up -d --build radar-fetch radar-web`. Check the log says
   "new loop: 10 frames" and http://192.168.0.28:8097/frame9.jpg shows KTBW with the red dot on Sanibel.
4. **Compile** (watch `free -h` / `docker stats esphome`):
   `docker compose run --rm esphome compile /project/config/tab5-sancap.yaml`
   First build downloads ~4 GB of toolchain into the esphome-cache volume; then minutes.
5. **Free disk if needed**: Tessera's caches (~5.3 GB in ~/projects/tessera/data/{build,esphome,idf})
   and image (1.16 GB) can go once the user agrees Tessera is abandoned. Keep factory-backup/.
   Stop Tessera first: `cd ~/projects/tessera && docker compose down`.
6. **First flash** (user, laptop): firmware.factory.bin at 0x0 with esptool-js (see README).
7. **Check**: screen shows data (green dot), radar loops, UV/solar tiles, battery charging
   (tab5-sancap/sensor/battery_current/state negative on a wall charger).
   Black screen but touch works -> display_model M5STACK-TAB5-ST7123, recompile, reflash.
8. Later updates: OTA from osprey (`docker compose run --rm esphome run --no-logs --device <ip> ...`).
   Give the Tab5 a DHCP reservation.
