# SwitchBot Meter Pro (Enhanced) for Home Assistant

## CO₂ calibration in 2.2.0

Refresh Home Assistant after updating. Open **Calibrate CO₂ sensor** to see a simpler wizard with a compact Bluetooth indicator, a separate connection screen and a final summary. You can still skip the outdoor minute if you already waited. Only **Start calibration** sends a command.

After five minutes, the summary shows whether the meter confirmed the start. The meter does not report a final result. If the CO₂ value has not changed since the timer ended, the summary says **No new reading**. This can happen even when a new measurement matches the previous one. Check the meter outdoors. The open summary checks Home Assistant for a changed value every five seconds for up to five minutes.

The optional regional estimate appears only in the summary. It is never used to adjust the sensor.

## Bluetooth range in 2.1.3

Before calibration, the wizard checks Home Assistant’s latest connectable Bluetooth advertisement every three seconds. A less negative signal is stronger. Green means good (−65 dBm or stronger), amber means fair (−66 through −74 dBm), and red means weak (−75 dBm or weaker). Gray means unavailable or more than 30 seconds old. See **Diagnostics → Bluetooth signal** on the device for the last measured strength in dBm. These are practical hints. Receiving a broadcast does not guarantee a two-way connection.

If the signal is weak, try a closer outdoor spot or open a window. Repeat the outdoor minute after moving the meter. Allow up to 45 seconds for connection and acknowledgement. The wizard never resends a calibration command if the reply is lost.

## Optional outdoor estimate in 2.1.2

Enable air quality in [Outdoor Environment](https://github.com/nuggetz/ha-outdoor-environment) to show a regional CO₂ estimate in the wizard. The wizard reads an existing Home Assistant sensor, even if renamed. It hides the estimate if the sensor is missing, unavailable, unreadable or ambiguous. Calibration works without this integration.

[Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) models CO₂ about 10 metres above ground on an approximately 11 km grid. Local conditions can differ. The estimate is for comparison only and is never sent to the meter.

## Bluetooth settings in 2.1.1

Scheduled settings reads wait for a recent Bluetooth broadcast. The integration allows up to 20 seconds per read and 40 seconds per batch, then releases the connection when idle. Temperature, humidity and CO₂ continue to come from broadcasts. The meter controls how often it measures CO₂.

## Guided CO₂ calibration in 2.1.0

Refresh the Home Assistant page after updating. Open your Meter Pro CO₂ device and press **Calibrate CO2 sensor**. The first press only opens the wizard. Automations that previously pressed this button will no longer start a calibration.

1. Place the meter outdoors in fresh air within Bluetooth range of the Home Assistant adapter or proxy. Use a stable, dry spot in the shade, keep the vents clear and step away from the sensor. Avoid exhaust and air outlets. SwitchBot specifies no exact height, angle or direction.
2. Select **It’s outside** to start a one-minute countdown while the meter cools down and settles in fresh air. If it has already been outside at this spot for at least a minute, select **Skip** to go straight to confirmation. Calibration has not started yet.
3. Select **Start calibration** to send the Bluetooth command once. Keep the meter still for five minutes. Closing the window does not stop the meter. Press the same button to reopen the countdown.
4. Check a fresh reading outdoors. The timer estimates when calibration should finish. The device does not report a final success flag. If the start response was lost, wait for the full timer before considering a retry.

The wizard uses a local Home Assistant frontend module and authenticated WebSocket messages. No additional dashboard card is required. The button exposes `calibration_phase` and `calibration_until` (Unix seconds). Home Assistant notifications mark the start and end of the waiting period.

See [SwitchBot’s calibration procedure](https://support.switch-bot.com/hc/en-us/articles/46064879612567-How-to-Manually-Calibrate-the-CO2-Level-of-SwitchBot-Meter-Pro-CO2-Monitor) and [outdoor reading checks](https://support.switch-bot.com/hc/en-us/articles/28322226696983-What-to-Do-If-SwitchBot-Meter-Pro-CO2-Monitor-Reads-Differently-from-Other-CO2-Sensors).

## Compatibility fork

Settings are read in one batch per meter after startup and every 15 minutes. A batch has a 40-second budget and retries after two minutes if the radio is busy. Measurements still arrive via Bluetooth advertisements. This does not change sampling intervals on the device.

Built from mathismueller/ha-switchbot at `3853284d03efa33f7ec422aa731a5ab231fdf1db`.
The private `_ble` package comes from [mathismueller/pySwitchbot](https://github.com/mathismueller/pySwitchbot/tree/87e9d5157a4c7b097cbf465aae81ed8fe490dc55) at that linked revision.
Its blind tilt import is relative so it stays inside the package.
The MIT license is included in `_ble/LICENSE`. The same revision supplies the protocol tests.

Enhanced imports this private library. Home Assistant keeps its own PySwitchbot dependency.
Run `uv run python -m pytest -q` with Python 3.14 to check both import orders, entity behavior and mocked Bluetooth commands.
This does not validate radio connectivity or calibration accuracy.

<!-- ha-marketplace:exclude-start -->

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=switchbot_enhanced)

<!-- ha-marketplace:exclude-end -->

## Disclaimer

This project was implemented in large parts with the use of coding agents and has not been fully reviewed. 

SwitchBot, Inc. is not affiliated with this project and does not provide support for it. Use at your own risk.

## Features

An enhanced custom component for the **SwitchBot Meter Pro** (`WoTHP`) and **SwitchBot Meter Pro CO2** (`WoTHPc`), featuring complete reverse-engineered control and entity support. Limited testing was performed on the `WoTHPc` variant.

Runs side-by-side with the core Home Assistant `switchbot` integration under its own domain `switchbot_enhanced` — it only handles Meter Pro / Meter Pro CO2. All other SwitchBot devices stay on the core integration. Add Meter Pro devices here at your own pace. Works natively through **ESPHome Active Bluetooth Proxies** and local Bluetooth adapters.

---

## Full List of Enhancements for Meter Pro & Meter Pro CO2

### 1. Switches (`switch`)
* **Battery Indicator Glyph (`switch.battery_indicator`)**: Toggle whether the physical battery gauge icon appears on the physical LCD display.
* **Outdoor Sensor Display (`switch.display_data_source`)**: Toggle between Indoor ("IN") and Outdoor ("OUT") sensor display modes on the LCD screen.
* **Toggle ℃ / ℉ on Button (`switch.button_toggle_unit`)**: Enable or disable switching temperature unit when pressing the top physical button.
* **Toggle Data Source on Button (`switch.button_toggle_data_source`)**: Enable or disable switching indoor/outdoor data source when pressing the top physical button.
* **Buzzer Alarm Sound (`switch.buzzer_sound`)**: Toggle between audible buzzer alarm and silent screen flashing when environmental thresholds are breached.

### 2. Selects (`select`)
* **Time Display Format (`select.time_format`)**: Switch between `12h` (AM/PM) and `24h` clock modes.
* **Date Display Format (`select.date_format`)**: Switch between Month/Day (`MM/DD`) and Day/Month (`DD/MM`).
* **Weather Condition Icon (`select.weather_condition`)**: Select the weather forecast icon displayed on the LCD screen (`sunny`, `partly_cloudy`, `cloudy`, `rainy`, `pouring`, `snowy`, `heavy_snow`, `none`; disabled by default).
* **Buzzer Volume (`select.buzzer_volume`)**: Set alarm volume (`Low`, `Medium`, `High`).
* **CO2 Measurement Interval (`select.co2_update_interval`)**: Configure background sampling interval (`5m`, `10m`, `30m`).

### 3. Numbers (`number`)
* **Comfort Temperature Thresholds**:
  * `number.comfort_cold`: Lower temperature threshold for `COMFORT` status (°C, 0.5°C step).
  * `number.comfort_hot`: Upper temperature threshold for `COMFORT` status (°C, 0.5°C step).
* **Comfort Humidity Thresholds**:
  * `number.comfort_dry`: Lower humidity threshold before display segments show `DRY` (%).
  * `number.comfort_wet`: Upper humidity threshold before display segments show `WET` (%).
* **CO2 Air Quality Thresholds**:
  * `number.co2_threshold_good`: Boundary between Good (Green) and Moderate (Orange) air quality (ppm).
  * `number.co2_threshold_moderate`: Boundary between Moderate (Orange) and Poor (Red) air quality (ppm).
* **Sensor Calibration Offsets**:
  * `number.temperature_offset`: Hardware temperature calibration offset (-10.0 to +10.0 °C).
  * `number.humidity_offset`: Hardware relative humidity calibration offset (-30 to +30 %).
* **Time Display Offset (`number.display_time_offset`)**: Adjust local time display offset.

### 4. Buttons (`button`)
* **Sync Date and Time (`button.sync_datetime`)**: Immediately synchronize the hardware real-time clock to Home Assistant UTC time.
* **Refresh Temperature & Humidity (`button.refresh_measurements`)**: Immediately trigger an environmental sensor (temperature and humidity) measurement refresh on the hardware (simulates top button press; does not perform CO2 sampling).
* **Force CO2 Measurement (`button.force_co2_measurement`)**: Trigger an immediate, fresh NDIR CO2 sensor measurement regardless of the sleep interval, polling the result and updating Home Assistant sensor state.
* **Silence Alarm (`button.silence_alarm`)**: Mute the active alarm buzzer sound and stop screen flashing.
* **Calibrate CO2 Sensor (`button.calibrate_co2`)**: Open the guided outdoor calibration wizard.

### 5. Diagnostic Sensors (`sensor` & `binary_sensor`)
* **Firmware Version (`sensor.firmware`)**: Diagnostic sensor displaying the device firmware version (e.g. `1.5`), polled and cached from device basic info.
* **USB-C Power Status (`binary_sensor.usb_c_status`)**: Diagnostic binary sensor indicating whether the Meter Pro CO2 is connected to USB-C constant power (`Connected` / `Disconnected`), updated in real time via broadcast advertisements and GATT connection.

### 6. Actions / Services (`service`)
* **`switchbot_enhanced.meter_pro_set_weather`**: Push current local weather forecast condition icon to the Meter Pro LCD header.
  ```yaml
  action: switchbot_enhanced.meter_pro_set_weather
  data:
    device_id: YOUR_METER_PRO_DEVICE_ID
    icon: rainy # Options: sunny, partly_cloudy, cloudy, rainy, pouring, heavy_rain, snowy, light_snow, heavy_snow, none
  ```
* **`switchbot_enhanced.meter_pro_set_external_sensor_mac`**: Pair an external sensor MAC address (e.g. SwitchBot Outdoor Meter or emulated ESP32 beacon) to the Meter Pro hardware display. See the [ESPHome External Sensor Emulation](#external--outdoor-sensor-emulation-via-esphome) section below for details.
  ```yaml
  action: switchbot_enhanced.meter_pro_set_external_sensor_mac
  data:
    device_id: YOUR_METER_PRO_DEVICE_ID
    mac_address: "AA:BB:CC:DD:EE:FF" # Or "00:00:00:00:00:00" to clear
    slot: 1 # Optional: 1 (primary display) or 2 (secondary)
    switch_display: true # Optional (default: true): automatically switches screen to OUT on pair, or IN on clear
  ```

---

## Installation

This fork targets Home Assistant 2026.12.3. Installing the upstream Marketplace release would overwrite the fix.

1. Back up any previous `custom_components/switchbot_enhanced` folder outside the Home Assistant configuration directory.
2. Extract the release ZIP into the Home Assistant configuration directory. Check for `custom_components/switchbot_enhanced/manifest.json`.
3. Restart Home Assistant and add **SwitchBot Meter Pro (Enhanced)** in Devices & services.
4. Keep existing core entities until you verify readings and automations. Adding the same meter twice may create duplicate sensors. Test an on-demand measurement before attempting any calibration.

For rollback, remove only the Enhanced entry and its directory, restore any previous copy and restart Home Assistant. The built-in SwitchBot integration stays installed.

## External / Outdoor Sensor Emulation via ESPHome

The SwitchBot Meter Pro (and CO2) can display outdoor temperature and humidity readings received directly from an external SwitchBot Outdoor Meter via local BLE broadcasts (`0x0969` / `WoSensorTH`).

If you do not own a physical SwitchBot Outdoor Meter, **you can emulate one using any ESP32 running ESPHome** (alongside an ESPHome BLE Proxy on the same device). This allows you to broadcast any Home Assistant temperature and humidity entities as SwitchBot Outdoor Meter advertisement beacons.:

1. **Flash ESPHome**: Use the provided [ESPHome SwitchBot Beacon Template](examples/esphome_switchbot_outdoor_meter.yaml). It subscribes to any Home Assistant temperature and humidity entities and broadcasts them as SwitchBot Outdoor Meter advertisement beacons using your ESP32's BLE MAC address.
2. **Pair the MAC Address**: Call the `switchbot_enhanced.meter_pro_set_external_sensor_mac` action in Home Assistant with your ESP32's Bluetooth MAC address (Slot 1). The display will automatically switch from `IN` to `OUT` as instant visual confirmation!
3. **Control Display Source**: You can toggle between internal sensor readings (`IN`) and external readings (`OUT`) programmatically via the `switch.display_data_source` entity, or physically by pressing the top hardware button (configurable via `switch.button_toggle_data_source`).

> [!NOTE]
> When `switch.button_toggle_data_source` is enabled, pressing the physical top button changes the live display in RAM. However, the hardware firmware enforces its persistent profile (`070103`) whenever button settings are written. To permanently switch the screen back to internal readings, turn off `switch.display_data_source` or clear the MAC pairing.

## Acknowledgments & Credits

This project builds directly upon the foundational work of the Home Assistant and SwitchBot open-source communities:

* **[Home Assistant Core](https://github.com/home-assistant/core)**:
  This custom component is derived from the official `switchbot` core integration. Huge credit to the original integration authors and code owners:
  * Daniel Hjelseth Høyer ([@danielhiversen](https://github.com/danielhiversen))
  * [@RenierM26](https://github.com/RenierM26)
  * [@murtas](https://github.com/murtas)
  * [@Eloston](https://github.com/Eloston)
  * [@dsypniewski](https://github.com/dsypniewski)
  * [@zerzhang](https://github.com/zerzhang)
  * And all Home Assistant contributors.

* **[pySwitchbot](https://github.com/sblibs/pySwitchbot)**:
  All low-level BLE communication, packet parsing, and GATT command execution rely on `pySwitchbot`, originally authored by Daniel Hjelseth Høyer. Our Meter Pro and Meter Pro CO2 protocol implementations extend this library directly. 

  The extension is based on the following community pull requests that were not yet merged into the main `pySwitchbot` repository: 
  * [Issue #581](https://github.com/sblibs/pySwitchbot/issues/581) by [@meuxx](https://github.com/meuxx) implementing the weather icon functionality.
  
  * [Issue #559](https://github.com/sblibs/pySwitchbot/pull/559) and [Issue #430](https://github.com/sblibs/pySwitchbot/pull/430) by [@ahrmn](https://github.com/ahrmn) implementing most of the Meter Pro and Meter Pro CO2 functionality, including the calibration, the buzzer, comfort thresholds, and more. 

---

## 📄 License

This project is licensed under the **Apache License 2.0** — in continuity with Home Assistant Core. See the [LICENSE](LICENSE) file for complete details.
