"""Simulate paired Meter Pro CO₂ pages and Recorder imports."""

from unittest.mock import AsyncMock, MagicMock, call

import pytest
from homeassistant.components.recorder import statistics

from custom_components.switchbot_enhanced import history as hist, services

START = 1800000000
PAIR = bytes.fromhex("963c13963c01f40258")


def window(n, offset=0):
    return dict(
        start_time=START + offset,
        end_time=START + offset + (n - 1) * 120,
        total_records=n,
        step_seconds=120,
    )


@pytest.fixture
def meter(monkeypatch):
    monkeypatch.setattr(hist, "time", lambda: START + 20000)
    hass, entry, device = MagicMock(), MagicMock(), AsyncMock()
    hass.config.components = {"recorder"}
    entry.entry_id = "DEMO"
    store = AsyncMock()
    store.async_load.return_value = None
    monkeypatch.setattr(hist, "history_store", lambda *_: store)
    device.get_history_page.side_effect = lambda i, n: PAIR * (n // 2)
    return hist.MeterHistory(hass, entry), device


async def test_backlog_and_clock_drift(meter, monkeypatch):
    history, device = meter
    recorder = MagicMock()
    submit = recorder.async_import_statistics
    monkeypatch.setattr(statistics, "get_instance", lambda hass: recorder)
    device.get_history_range.return_value = window(82)
    await history.sync(device)
    assert history.pending and len(history.records()) == 32
    assert submit.call_count == 3
    metadata, stats, _ = submit.call_args_list[0].args
    assert metadata["statistic_id"] == "switchbot_enhanced:meter_demo_co2"
    assert len(stats) == 1 and stats[0]["start"].timestamp() == START
    assert stats[0]["mean"] == 550 and stats[0]["mean_weight"] == 30
    assert stats[0]["min"] == 500 and stats[0]["max"] == 600
    for _ in range(2):
        await history.sync(device)
    assert not history.pending
    history.store.async_load.return_value = history.store.async_save.call_args.args[0]
    restored = hist.MeterHistory(history.hass, history.entry)
    await restored.load()
    device.get_history_page.reset_mock()
    device.get_history_range.return_value = window(84, -87)
    await restored.sync(device)
    await restored.sync(device)
    device.get_history_page.assert_awaited_once_with(82, 2)
    assert [r["timestamp"] for r in restored.records()] == [
        START + 120 * i for i in range(84)
    ]
    device.get_history_range.return_value = window(84, 240)
    await restored.sync(device)
    assert len(restored.records()) == 86


async def test_interrupt_resume_and_odd_tail(meter, monkeypatch):
    history, device = meter
    history.hass.config.components.clear()
    device.get_history_range.return_value = window(9)
    device.get_history_page.side_effect = [PAIR * 2, TimeoutError(), PAIR * 2]
    with pytest.raises(TimeoutError):
        await history.sync(device)
    assert len(history.records()) == 4
    await history.sync(device)
    assert device.get_history_page.await_args_list == [
        call(0, 4),
        call(4, 4),
        call(4, 4),
    ]
    entry = history.entry
    entry.runtime_data.settings.history = history
    monkeypatch.setattr(
        services, "_async_get_switchbot_entry_for_device_id", lambda *_: entry
    )
    response = await services.async_get_meter_history(MagicMock())
    assert len(response["records"]) == 8
    assert response["records"][0] == dict(
        timestamp=START, temperature=22.1, humidity=60, co2=500
    )
    device.erase_history.assert_not_called()


async def test_reject_invalid_range_and_short_page(meter):
    history, device = meter
    device.get_history_range.return_value = window(4, 30000)
    await history.sync(device)
    device.get_history_page.assert_not_called()
    device.get_history_range.return_value = window(4)
    device.get_history_page.side_effect = [PAIR]
    with pytest.raises(ValueError):
        await history.sync(device)
    history.store.async_save.assert_not_called()
