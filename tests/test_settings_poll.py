"""Regression tests for settings polling and Home Assistant DeviceInfo."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.switchbot_enhanced import settings_poll as poll
from custom_components.switchbot_enhanced.switch import (
    SwitchBotMeterProButtonToggleUnitSwitch,
    SwitchBotMeterProButtonToggleDataSourceSwitch,
)


@pytest.fixture
def meter(mock_meter_pro_coordinator, monkeypatch):
    coordinator = mock_meter_pro_coordinator
    coordinator.hass = MagicMock()
    monkeypatch.setattr(poll.bluetooth, "async_ble_device_from_address", MagicMock())
    settings = poll.SettingsPoller(coordinator)
    for cls in (SwitchBotMeterProButtonToggleUnitSwitch, SwitchBotMeterProButtonToggleDataSourceSwitch):
        entity = cls(coordinator)
        entity.async_write_ha_state = MagicMock()
        settings.readers[entity] = None
    return settings


async def test_batch_reads_once_and_expires(meter):
    for entity in meter.readers:
        assert not entity.should_poll
    assert await meter.read()
    meter.coordinator.device.get_button_function.assert_awaited_once()
    for entity in meter.readers:
        entity.async_write_ha_state.assert_called_once()
    assert await meter.read()
    assert meter.coordinator.device.get_button_function.await_count == 2


async def test_hung_request_does_not_queue(meter, monkeypatch):
    started = asyncio.Event()
    async def hang():
        started.set()
        await asyncio.Event().wait()
    monkeypatch.setattr(poll, "READ_TIMEOUT", 0.1)
    meter.coordinator.device.get_button_function.side_effect = hang
    first = asyncio.create_task(meter.read())
    await asyncio.wait_for(started.wait(), 1)
    assert not await meter.read()
    assert not await first
    assert not meter.lock.locked()
    meter.coordinator.device.get_button_function.side_effect = None
    assert await meter.read()


async def test_no_connection_or_unloaded(meter, monkeypatch):
    monkeypatch.setattr(poll.bluetooth, "async_ble_device_from_address", lambda *a, **k: None)
    assert not await meter.read()
    meter.close()
    assert not await meter.read()
    meter.coordinator.device.get_button_function.assert_not_awaited()


def test_firmware_dataclass(mock_meter_pro_coordinator):
    device = mock_meter_pro_coordinator.device
    device.parsed_data = {}
    entity = SwitchBotMeterProButtonToggleUnitSwitch(mock_meter_pro_coordinator)
    before = entity.device_info
    device.parsed_data["firmware"] = 1.8
    entity._async_update_attrs()
    assert entity.device_info.sw_version == "1.8"
    assert entity.device_info.connections == before.connections
