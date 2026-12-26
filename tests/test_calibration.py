"""Simulate the complete workflow without sending hardware commands."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.switchbot_enhanced import calibration as cal


@pytest.fixture
def wizard(monkeypatch):
    button = MagicMock()
    button.entity_id = "button.meter"
    button.coordinator.device_name = "Meter Pro"
    button.coordinator.settings.lock = asyncio.Lock()
    button.coordinator.device.calibrate_co2_sensor = AsyncMock()
    client = MagicMock()
    client.user.id = "user"
    button.hass.data = {cal.CLIENTS: {(client, 10): "user"}}
    monkeypatch.setattr(cal.bluetooth, "async_ble_device_from_address", MagicMock())
    monkeypatch.setattr(cal, "async_call_later", MagicMock())
    monkeypatch.setattr(cal.persistent_notification, "async_create", MagicMock())
    monkeypatch.setattr(cal.persistent_notification, "async_dismiss", MagicMock())
    w = cal.Calibration(button)
    w.open("user")
    client.send_event.assert_called_once_with(10, w.snapshot())
    return w


async def test_confirm_wait_and_resume(wizard):
    w = wizard
    send = w.button.coordinator.device.calibrate_co2_sensor
    session = w.session
    with pytest.raises(ValueError):
        await w.step("user", session, "start")
    await w.step("user", session, "prepare")
    with pytest.raises(ValueError, match="minute"):
        await w.step("user", session, "start")
    send.assert_not_awaited()
    w.until -= 61
    with pytest.raises(ValueError):
        await w.step("other", session, "start")
    result = await w.step("user", session, "start")
    assert result["phase"] == "running" and 299 < result["remaining"] <= 300
    w.open("user")
    assert w.session == session
    for action in ("start", "prepare", "cancel"):
        with pytest.raises(ValueError):
            await w.step("user", session, action)
    send.assert_awaited_once()
    w.finish(None)
    assert w.phase == "finished"
    assert not w.button.coordinator.settings.calibration_active
    await w.step("user", session, "done")
    assert w.phase == "idle"


async def test_cancel_and_expired_confirmation(wizard):
    w = wizard
    old = w.session
    await w.step("user", old, "prepare")
    w.until -= 700
    await w.step("user", old, "start")
    assert w.phase == "place"
    await w.step("user", old, "cancel")
    w.open("user")
    with pytest.raises(ValueError):
        await w.step("user", old, "prepare")
    w.button.coordinator.device.calibrate_co2_sensor.assert_not_awaited()


async def test_lost_ack_and_restart(wizard):
    w = wizard
    send = w.button.coordinator.device.calibrate_co2_sensor

    async def lost_ack():
        w.button.coordinator.device.calibration_write_attempted = True
        raise TimeoutError

    send.side_effect = lost_ack
    await w.step("user", w.session, "prepare")
    w.until -= 61
    await w.step("user", w.session, "start")
    assert w.phase == "uncertain"
    resumed = cal.Calibration(w.button)
    resumed.restore({"calibration_phase": "uncertain", "calibration_until": w.until})
    assert resumed.phase == "uncertain" and resumed.until == w.until
    resumed.finish(None)
    assert resumed.phase == "unconfirmed"
    send.assert_awaited_once()


async def test_unreachable_or_busy(wizard):
    w = wizard
    await w.step("user", w.session, "prepare")
    w.until -= 61
    async with w.button.coordinator.settings.lock:
        with pytest.raises(ValueError, match="reading settings"):
            await w.step("user", w.session, "start")
    cal.bluetooth.async_ble_device_from_address.return_value = None
    with pytest.raises(ValueError, match="Bluetooth"):
        await w.step("user", w.session, "start")
    w.button.coordinator.device.calibrate_co2_sensor.assert_not_awaited()


async def test_real_ha_websocket_press_and_permissions(mock_meter_pro_co2_coordinator):
    """Use HA's real message schemas, dispatch and button press action."""
    import json

    from homeassistant.core import Context

    from custom_components.switchbot_enhanced.button import (
        SwitchBotMeterProCO2CalibrateButton,
    )

    btn = SwitchBotMeterProCO2CalibrateButton(mock_meter_pro_co2_coordinator)
    btn.entity_id = "button.test_meter"
    btn.hass = hass = MagicMock()
    hass.data = {cal.CLIENTS: {}, cal.BUTTONS: {btn.entity_id: btn.wizard}}
    hass.async_create_background_task.side_effect = lambda coro, *a, **k: (
        asyncio.create_task(coro)
    )
    cal.ws.async_register_command(hass, cal.subscribe)
    cal.ws.async_register_command(hass, cal.advance)
    user = MagicMock()
    user.id = "test"
    user.permissions.check_entity.return_value = True
    messages = []
    conn = cal.ws.ActiveConnection(MagicMock(), hass, messages.append, user, None, None)
    conn.async_handle({"type": "switchbot_enhanced/subscribe", "id": 1})
    assert json.loads(messages[-1])["success"]
    btn.async_write_ha_state = MagicMock()
    btn.async_set_context(Context(user_id=user.id))
    await btn._async_press_action()
    event = json.loads(messages[-1])["event"]
    assert event["phase"] == "place"
    payload = {
        "type": "switchbot_enhanced/calibration",
        "session": event["session"],
        "entity_id": btn.entity_id,
        "action": "prepare",
    }
    conn.async_handle({**payload, "id": 2})
    await asyncio.sleep(0)
    assert json.loads(messages[-1])["result"]["phase"] == "waiting"
    from unittest.mock import patch
    with patch.object(cal.bluetooth, "async_last_service_info", return_value=MagicMock(
        rssi=-77, time=cal.time.monotonic() - 3
    )):
        conn.async_handle({**payload, "id": 3, "action": "signal"})
        await asyncio.sleep(0)
        assert json.loads(messages[-1])["result"] == {"rssi": -77, "age": 3}
    user.permissions.check_entity.return_value = False
    conn.async_handle({**payload, "id": 4, "action": "start"})
    await asyncio.sleep(0)
    assert json.loads(messages[-1])["error"]["code"] == "not_allowed"
    btn.coordinator.device.calibrate_co2_sensor.assert_not_awaited()
    conn.subscriptions[1]()
    assert not hass.data[cal.CLIENTS]


async def test_failed_connection_allows_retry(wizard):
    w = wizard
    await w.step("user", w.session, "prepare")
    w.until -= 61
    w.button.coordinator.device.calibrate_co2_sensor.side_effect = TimeoutError
    with pytest.raises(ValueError, match="No command sent"):
        await w.step("user", w.session, "start")
    assert w.phase == "waiting"
    assert not w.button.coordinator.device.calibration_active
    assert not w.button.coordinator.settings.calibration_active
    assert w.cancel_timer is None


def test_optional_outdoor_sensor(monkeypatch):
    hass, conn, registry = MagicMock(), MagicMock(), MagicMock()
    monkeypatch.setattr(cal.er, "async_get", lambda h: registry)
    hass.config_entries.async_entries.return_value = [MagicMock(entry_id="area")]
    registry.async_get_entity_id.return_value = "sensor.renamed"
    hass.states.get.return_value.attributes = {"unit_of_measurement": "ppm"}
    assert cal.outdoor_sensor(hass, conn) == "sensor.renamed"
    registry.async_get_entity_id.assert_called_once_with(
        "sensor", "outdoor_environment", "area_carbon_dioxide"
    )
    conn.user.permissions.check_entity.return_value = False
    assert cal.outdoor_sensor(hass, conn) is None
    conn.user.permissions.check_entity.return_value = True
    hass.config_entries.async_entries.return_value.append(MagicMock(entry_id="away"))
    assert cal.outdoor_sensor(hass, conn) is None


def test_signal_is_passive_and_reports_age(monkeypatch):
    button = MagicMock()
    lookup = MagicMock(return_value=None)
    monkeypatch.setattr(cal.bluetooth, "async_last_service_info", lookup)
    assert cal.signal_info(button) == {}
    lookup.return_value = MagicMock(rssi=-77, time=cal.time.monotonic() - 13)
    assert cal.signal_info(button) == {"rssi": -77, "age": 13}
    button.coordinator.device.calibrate_co2_sensor.assert_not_called()


async def test_already_outside_requires_separate_start(wizard):
    w = wizard
    with pytest.raises(ValueError):
        await w.step("user", w.session, "already_outside")
    await w.step("user", w.session, "prepare")
    with pytest.raises(ValueError):
        await w.step("other", w.session, "already_outside")
    result = await w.step("user", w.session, "already_outside")
    assert result["phase"] == "waiting" and result["remaining"] == 0
    send = w.button.coordinator.device.calibrate_co2_sensor
    send.assert_not_awaited()
    await w.step("user", w.session, "start")
    with pytest.raises(ValueError):
        await w.step("user", w.session, "already_outside")
    assert w.phase == "running"
    send.assert_awaited_once()


def test_summary_permissions_and_freshness(wizard, monkeypatch):
    hass = wizard.button.hass
    conn = MagicMock()
    conn.user.permissions.check_entity.return_value = True
    registry = MagicMock()
    monkeypatch.setattr(cal.er, "async_get", lambda h: registry)
    registry.async_get_entity_id.return_value = "sensor.renamed"
    outdoor = MagicMock(return_value="sensor.outside")
    monkeypatch.setattr(cal, "outdoor_sensor", outdoor)
    state = MagicMock(state="548", attributes={"unit_of_measurement": "ppm"})
    estimate = MagicMock(state="556.2", attributes={"unit_of_measurement": "ppm"})
    hass.states.get.side_effect = {"sensor.renamed": state, "sensor.outside": estimate}.get
    for phase in ("place", "waiting", "sending", "running", "uncertain"):
        assert wizard.summary({"phase": phase}, conn) == {"phase": phase}
    outdoor.assert_not_called()
    wizard.finished_at = 100
    state.last_changed.timestamp.return_value = 95
    result = wizard.summary({"phase": "finished"}, conn)
    assert result["meter_ppm"] is None and result["outdoor_ppm"] == 556
    state.last_changed.timestamp.return_value = 102
    estimate.state = "unavailable"
    result = wizard.summary({"phase": "unconfirmed"}, conn)
    assert result["meter_ppm"] == 548 and result["outdoor_ppm"] is None
    conn.user.permissions.check_entity.return_value = False
    estimate.state = "556"
    result = wizard.summary({"phase": "finished"}, conn)
    assert result["meter_ppm"] is None and result["outdoor_ppm"] is None
