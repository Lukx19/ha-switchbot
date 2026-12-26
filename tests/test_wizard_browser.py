"""Optional Chromium smoke tests with a simulated Home Assistant connection."""

from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
MODULE = Path(__file__).parents[1] / "custom_components/switchbot_enhanced/calibration.js"


@pytest.mark.parametrize(("width", "height"), [(360, 640), (1100, 780)])
def test_dialog(width, height):
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_default_timeout(4000)
        page.clock.install()
        page.set_content("<home-assistant></home-assistant>")
        page.evaluate("""() => {
            window.calls = [];
            const meter = {entity_id:"button.meter",session:"test",name:"Living room"};
            document.querySelector("home-assistant").hass = {
              connection: {subscribeMessage(f) {
                window.openWizard = (phase, remaining, outdoor_sensor) => f({...meter,phase,remaining,outdoor_sensor});
              }},
              callWS: async ({action}) => {
                calls.push(action);
                const phase = {prepare:"waiting", start:"running", status:"finished",
                               done:"idle", cancel:"idle"}[action];
                return {...meter, phase, remaining:action==="prepare" ? 60 : 300};
              }
            };
        }""")
        page.add_script_tag(path=str(MODULE))
        page.evaluate("openWizard('place', 0)")
        next_button = page.locator("#next")
        assert next_button.bounding_box()["y"] + next_button.bounding_box()["height"] <= height
        next_button.click()
        assert page.locator("#clock").inner_text() == "1:00"
        page.clock.fast_forward(61000)
        assert page.evaluate("calls") == ["prepare"]
        assert next_button.inner_text() == "Start calibration"
        next_button.click()
        assert page.locator("#clock").inner_text() == "5:00"
        next_button.click()
        page.evaluate("openWizard('running', 217)")
        assert page.locator("#clock").inner_text() == "3:37"
        page.clock.fast_forward(218000)
        assert page.locator("h2").inner_text() == "Five minutes elapsed"
        next_button.click()
        assert page.evaluate("calls") == ["prepare", "start", "status", "done"]
        page.evaluate("""() => {
            const ha = document.querySelector("home-assistant").hass;
            ha.states = {"sensor.outside": {state:"424.7",attributes:{unit_of_measurement:"ppm"}}};
        }""")
        page.evaluate("openWizard('place', 0, 'sensor.outside')")
        assert "425 ppm" in page.locator("#estimate").inner_text()
        next_button.click()
        assert "425 ppm" in page.locator("#estimate").inner_text()
        page.evaluate("""document.querySelector("home-assistant").hass.states["sensor.outside"].state="unavailable" """)
        page.clock.fast_forward(61000)
        assert page.locator("#estimate").is_hidden()
        assert next_button.inner_text() == "Start calibration"
        browser.close()
