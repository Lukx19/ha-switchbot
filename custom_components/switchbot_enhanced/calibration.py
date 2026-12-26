"""Guided CO₂ calibration. Only an explicit confirmation may send the BLE command."""

import asyncio
import logging
import math
import time
from pathlib import Path
from uuid import uuid4

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import (
    bluetooth,
    persistent_notification,
)
from homeassistant.components import websocket_api as ws
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
URL = "/switchbot_enhanced/calibration-2.2.0.js"
BUTTONS = "switchbot_enhanced.calibration_buttons"
CLIENTS = "switchbot_enhanced.calibration_clients"
CONNECT_TIMEOUT = 45
WAIT = 60
DURATION = 300
ACTIVE = ("sending", "running", "uncertain")


async def setup_wizard(hass):
    """Serve the local dialog and register authenticated commands once."""
    from homeassistant.components import frontend

    hass.data[BUTTONS] = {}
    hass.data[CLIENTS] = {}
    ws.async_register_command(hass, subscribe)
    ws.async_register_command(hass, advance)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL, str(Path(__file__).with_name("calibration.js")), False)]
    )
    frontend.add_extra_js_url(hass, URL)


@callback
@ws.websocket_command({vol.Required("type"): "switchbot_enhanced/subscribe"})
def subscribe(hass, connection, msg):
    clients = hass.data[CLIENTS]
    key = (connection, msg["id"])
    clients[key] = connection.user.id
    connection.subscriptions[msg["id"]] = lambda: clients.pop(key, None)
    connection.send_result(msg["id"])


def outdoor_sensor(hass, connection):
    """Resolve one unambiguous Outdoor Environment sensor, including renamed entities."""
    ids = []
    for entry in hass.config_entries.async_entries("outdoor_environment"):
        entity_id = er.async_get(hass).async_get_entity_id(
            "sensor", "outdoor_environment", f"{entry.entry_id}_carbon_dioxide"
        )
        if entity_id and connection.user.permissions.check_entity(entity_id, POLICY_READ):
            if (state := hass.states.get(entity_id)) and state.attributes.get("unit_of_measurement") == "ppm":
                ids.append(entity_id)
    return ids[0] if len(ids) == 1 else None


class ConnectionProblem(ValueError):
    """A recoverable error before any calibration write."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def readable_ppm(hass, connection, entity_id, after=None):
    if not entity_id or not connection.user.permissions.check_entity(entity_id, POLICY_READ):
        return None
    state = hass.states.get(entity_id)
    if not state or state.attributes.get("unit_of_measurement") != "ppm":
        return None
    # A repeated advertisement can contain a measurement from before calibration.
    if after is not None and state.last_changed.timestamp() <= after:
        return None
    try:
        value = float(state.state)
    except (ValueError, TypeError):
        return None
    return round(value) if math.isfinite(value) and value > 0 else None


def allowed(connection, entity_id):
    return all(
        connection.user.permissions.check_entity(entity_id, policy)
        for policy in (POLICY_READ, POLICY_CONTROL)
    )


@ws.websocket_command(
    {
        vol.Required("type"): "switchbot_enhanced/calibration",
        vol.Required("entity_id"): str,
        vol.Required("session"): str,
        vol.Required("action"): vol.In(
            ["prepare", "reposition", "already_outside", "start", "status", "cancel", "done", "signal"]
        ),
    }
)
@ws.async_response
async def advance(hass, connection, msg):
    wizard = hass.data[BUTTONS].get(msg["entity_id"])
    if not wizard or not allowed(connection, msg["entity_id"]):
        connection.send_error(
            msg["id"], "not_allowed", "Meter unavailable or access denied."
        )
        return
    if msg["action"] == "signal":
        connection.send_result(msg["id"], signal_info(wizard.button))
        return
    try:
        result = await wizard.step(connection.user.id, msg["session"], msg["action"])
    except ConnectionProblem as err:
        connection.send_error(msg["id"], err.code, str(err))
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_step", str(err))
    else:
        connection.send_result(msg["id"], wizard.summary(result, connection))


def signal_info(button):
    """Report the connectable scanner's last advertisement without opening a link."""
    info = bluetooth.async_last_service_info(
        button.hass, button.coordinator.ble_device.address, connectable=True
    )
    if info is None:
        return {}
    return {"rssi": info.rssi, "age": max(0, int(time.monotonic() - info.time))}


class Calibration:
    def __init__(self, button):
        self.button = button
        self.phase = "idle"
        self.until = 0
        self.finished_at = None
        self.session = ""
        self.owner = None
        self.cancel_timer = None

    @property
    def notice(self):
        return f"switchbot_calibration_{self.button.unique_id}"

    def notify(self, message):
        persistent_notification.async_create(
            self.button.hass,
            message,
            "CO₂ calibration",
            self.notice,
        )

    def snapshot(self):
        return {
            "entity_id": self.button.entity_id,
            "session": self.session,
            "name": self.button.coordinator.device_name,
            "phase": self.phase,
            "remaining": max(0, self.until - time.time()),
        }

    def open(self, user_id):
        """A press opens or resumes the dialog, even if the command is in flight."""
        hass = self.button.hass
        source = ws.current_connection.get()
        clients = [
            (conn, key)
            for (conn, key), uid in hass.data[CLIENTS].items()
            if uid == user_id and allowed(conn, self.button.entity_id)
        ]
        if source is not None:
            clients = [(conn, key) for conn, key in clients if conn is source]
        if not clients:
            if self.phase not in ACTIVE:
                self.notify(
                    "Refresh Home Assistant and press Calibrate CO₂ sensor again to open the wizard."
                    if user_id
                    else "Open the meter in Home Assistant to calibrate it manually. No command was sent."
                )
            return
        if self.phase == "idle" or (
            self.phase in ("place", "waiting") and self.owner != user_id
        ):
            self.phase, self.until = "place", 0
            self.session = uuid4().hex
            self.owner = user_id
        for conn, key in clients:
            conn.send_event(key, self.summary(self.snapshot(), conn))

    def summary(self, payload, connection):
        """Read optional comparisons only after the timer, for this viewer."""
        if payload["phase"] not in ("finished", "unconfirmed"):
            return payload
        hass = self.button.hass
        try:
            sensor = er.async_get(hass).async_get_entity_id(
                "sensor", DOMAIN, f"{self.button.coordinator.base_unique_id}-co2"
            )
            if self.finished_at is not None:
                payload["meter_ppm"] = readable_ppm(hass, connection, sensor, self.finished_at)
        except Exception:
            _LOGGER.debug("Meter reading unavailable", exc_info=True)
        try:
            payload["outdoor_ppm"] = readable_ppm(hass, connection, outdoor_sensor(hass, connection))
        except Exception:
            _LOGGER.debug("Outdoor estimate unavailable", exc_info=True)
        return payload

    async def step(self, user_id, session, action):
        if not self.session or session != self.session:
            raise ValueError("This wizard expired. Open it again from the meter.")
        if action == "status":
            return self.snapshot()
        if self.phase in ACTIVE:
            raise ValueError(
                "A calibration may already be running. Reopen the wizard to check it."
            )
        if self.owner != user_id and self.phase not in ("finished", "unconfirmed"):
            raise ValueError("Open the wizard again to continue.")
        if action == "reposition" and self.phase == "waiting":
            self.phase, self.until = "place", 0
        elif action == "prepare" and self.phase == "place":
            self.phase, self.until = "waiting", time.time() + WAIT
        elif action == "already_outside" and self.phase == "waiting" and time.time() <= self.until + 2:
            # Acknowledge preparation only. Starting still requires a separate action.
            self.until = min(self.until, time.time())
        elif action == "cancel" or (
            action == "done" and self.phase in ("finished", "unconfirmed")
        ):
            self.phase, self.until, self.session = "idle", 0, ""
            persistent_notification.async_dismiss(self.button.hass, self.notice)
        elif action == "start" and self.phase == "waiting":
            if time.time() < self.until:
                raise ValueError("Wait for the full minute outdoors.")
            if time.time() > self.until + 600:
                self.phase, self.until = "place", 0
            else:
                await self.start()
        else:
            raise ValueError("Reopen the wizard to check the current step.")
        self.button.async_write_ha_state()
        return self.snapshot()

    async def start(self):
        button = self.button
        settings = button.coordinator.settings
        device = bluetooth.async_ble_device_from_address(
            button.hass, button.coordinator.ble_device.address, connectable=True
        )
        if device is None:
            raise ConnectionProblem(
                "out_of_range", "No Bluetooth connection. Check the adapter range. If you move the meter, cancel and repeat the outdoor minute."
            )
        if settings.lock.locked():
            raise ConnectionProblem(
                "meter_busy", "The meter is reading settings. Wait a few seconds and try again."
            )
        # Set the guard before the first await. Never retry a lost acknowledgement.
        prepared_at = self.until
        self.phase = "sending"
        self.until = time.time() + DURATION + CONNECT_TIMEOUT
        meter = button.coordinator.device
        meter.calibration_write_attempted = False
        meter.calibration_active = settings.calibration_active = True
        button.async_write_ha_state()
        try:
            async with settings.lock, asyncio.timeout(CONNECT_TIMEOUT):
                button.coordinator.device._device = device
                await button.coordinator.device.calibrate_co2_sensor()
        except (Exception, asyncio.CancelledError) as err:
            if not meter.calibration_write_attempted:
                meter.calibration_active = settings.calibration_active = False
                self.phase, self.until = "waiting", prepared_at
                button.async_write_ha_state()
                if isinstance(err, asyncio.CancelledError):
                    raise
                _LOGGER.debug("Calibration connection failed before write", exc_info=True)
                raise ConnectionProblem(
                    "connect_failed", "Could not connect. No command sent. Close the SwitchBot app. "
                    "If you move the meter closer outdoors, cancel and repeat the outdoor minute."
                ) from err
            self.phase = "uncertain"
            _LOGGER.warning(
                "Calibration acknowledgement unavailable (%s)", type(err).__name__
            )
            if isinstance(err, asyncio.CancelledError):
                raise
        else:
            self.phase = "running"
        finally:
            if self.phase in ("running", "uncertain"):
                self.until = time.time() + DURATION
                self.schedule()
                self.notify(
                    (
                        "The meter accepted the calibration command."
                        if self.phase == "running"
                        else "No acknowledgement. The meter may have started calibration."
                    )
                    + " Leave it still outdoors for five minutes. Press Calibrate again to see the countdown."
                )

    def schedule(self):
        self.button.coordinator.device.calibration_active = True
        self.button.coordinator.settings.calibration_active = True
        self.cancel_timer = async_call_later(
            self.button.hass, max(0, self.until - time.time()), self.finish
        )

    @callback
    def finish(self, _now):
        self.cancel_timer = None
        self.button.coordinator.device.calibration_active = False
        self.button.coordinator.settings.calibration_active = False
        self.finished_at = time.time()
        self.phase = "finished" if self.phase == "running" else "unconfirmed"
        self.until = 0
        self.button.async_write_ha_state()
        self.notify(
            (
                "Five minutes elapsed. The meter does not report completion."
                if self.phase == "finished"
                else "Five minutes elapsed. The meter did not confirm the start."
            )
            + " Check a fresh outdoor reading before returning the meter indoors."
        )

    def restore(self, attributes):
        phase = attributes.get("calibration_phase")
        if phase in ACTIVE:
            self.phase = "running" if phase == "running" else "uncertain"
            self.until = attributes["calibration_until"]
            self.session = uuid4().hex
            self.schedule()

    def close(self):
        if self.cancel_timer:
            self.cancel_timer()
        self.button.coordinator.device.calibration_active = False
        self.button.coordinator.settings.calibration_active = False
