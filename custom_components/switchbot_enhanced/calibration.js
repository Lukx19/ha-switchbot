// The module is served locally by Home Assistant. Only the server can start the meter.
(() => {
  const key = Symbol.for("switchbot_enhanced.calibration");
  if (window[key]) return;
  window[key] = true;
  const hass = () => document.querySelector("home-assistant")?.hass;
  let active;
  function show(state) {
    active?.dismiss();
    const outdoor = state.outdoor_sensor;
    const host = document.createElement("div");
    document.body.append(host);
    const root = host.attachShadow({mode: "open"});
    root.innerHTML = `
      <style>
        dialog {box-sizing:border-box;width:min(460px,calc(100vw - 24px));max-height:90vh;
          max-height:90dvh;overflow:auto;border:0;border-radius:22px;padding:24px;
          color:var(--primary-text-color,#202b32);background:var(--card-background-color,#fff);
          font:16px/1.48 var(--ha-font-family-body,Roboto,Arial,sans-serif);
          box-shadow:0 12px 64px #0004}
        dialog::backdrop {background:#06152399}
        header,footer {display:flex;align-items:center;justify-content:space-between;gap:8px}
        header,small {font-size:13px;font-weight:600;color:var(--secondary-text-color,#536471)}
        header span:first-child {overflow-wrap:anywhere;min-width:0}
        header span:last-child {white-space:nowrap}
        nav {display:flex;gap:5px;margin:14px 0 22px}
        i {height:4px;flex:1;background:var(--divider-color,#d7e1e6);border-radius:3px}
        i.on {background:var(--primary-color,#007ca6)}
        h2 {outline:none;font-size:23px;line-height:1.2;letter-spacing:-.4px;margin:0 0 14px}
        p {margin:10px 0} ul {padding-left:20px;margin:12px 0} li {margin:8px 0}
        aside {padding:12px 14px;border-radius:12px;background:var(--secondary-background-color,#eef4f7);font-size:14px;margin:16px 0 0}
        footer {margin-top:24px;flex-wrap:wrap}
        button {cursor:pointer;font:inherit;font-weight:600;font-size:15px;min-height:44px;
          border:0;border-radius:22px;padding:10px 16px;color:inherit;background:transparent}
        #next {background:var(--primary-color,#007ca6);color:var(--text-primary-color,#fff);margin-left:auto}
        button:disabled {opacity:.55;cursor:default}
        #clock {font-size:44px;font-weight:500;line-height:1.2;font-variant-numeric:tabular-nums;text-align:center;margin-top:18px}
        progress {width:100%;height:10px;accent-color:var(--primary-color,#007ca6)}
        #signal {font-size:14px;margin:8px 0;font-weight:600}
        #signal {border-radius:10px;padding:8px 10px;background:#edf0f4;color:#364152}
        #signal[data-level="good"] {background:#dcfce7;color:#14532d}
        #signal[data-level="fair"] {background:#fef3c7;color:#854000}
        #signal[data-level="weak"] {background:#fee2e2;color:#991b1b}
        .dark #signal {background:#303845;color:#e5e7eb}
        .dark #signal[data-level="good"] {background:#123a2b;color:#86efac}
        .dark #signal[data-level="fair"] {background:#49330e;color:#fde68a}
        .dark #signal[data-level="weak"] {background:#481d25;color:#fecaca}
        #estimate {font-size:14px;margin-bottom:0}
        #error {color:var(--error-color,#b44120);font-size:14px}
        @media(max-height:740px), (max-width:380px){dialog{padding:17px;font-size:15px;line-height:1.35}nav{margin:10px 0 16px} h2{font-size:21px} li{margin:6px 0} aside{margin-top:12px;padding:10px} footer{margin-top:15px} button{padding:9px 12px}}
      </style>
      <dialog aria-labelledby="title">
        <header><span id="name"></span><span id="step"></span></header>
        <nav aria-hidden="true"><i></i><i></i><i></i><i></i></nav>
        <h2 tabindex="-1" id="title" aria-live="polite"></h2>
        <div id="signal" hidden></div>
        <div id="body"></div>
        <section hidden><div id="clock" role="timer"></div><progress aria-label="Time elapsed"></progress></section>
        <aside></aside><p hidden id="estimate"></p><p role="alert" id="error"></p>
        <footer><button id="back"></button><button id="next"></button></footer>
      </dialog>`;
    const el = s => root.querySelector(s);
    const dialog = active = el("dialog");
    dialog.classList.toggle("dark", !!hass()?.themes?.darkMode);
    const back = el("#back"), next = el("#next");
    let timer, deadline, signalTimer, reading = false, busy = false;
    async function updateSignal() {
      if (reading || busy || !dialog.open) return;
      const line = el("#signal");
      reading = true;
      try {
        const {rssi, age} = await hass().callWS({
          type: "switchbot_enhanced/calibration", action: "signal",
          entity_id: state.entity_id, session: state.session
        });
        if (!dialog.open || busy) return;
        const valid = Number.isFinite(rssi) && rssi > -127 && rssi < 0 && Number.isFinite(age);
        const stale = valid && age > 30;
        const level = !valid || stale ? "unknown" :
          rssi >= -65 ? "good" : rssi > -75 ? "fair" : "weak";
        line.dataset.level = level;
        const label = {good:"Good signal", fair:"Fair signal", weak:"Weak signal",
          unknown:"Signal may be stale"}[level];
        line.textContent = !valid ? "Bluetooth signal unavailable" :
          "Bluetooth · " + label + " · " + rssi + " dBm · heard " + age + "s ago";
        if (level !== "good" && state.phase === "place") {
          line.textContent += " Try a closer outdoor spot or open a window.";
        }
      } catch {
        line.dataset.level = "unknown";
        line.textContent = "Bluetooth signal unavailable";
      } finally {
        reading = false;
      }
    }
    el("#name").textContent = state.name;
    dialog.onclose = dialog.dismiss = () => {
      if (dialog.open) dialog.close();
      clearInterval(timer);
      clearInterval(signalTimer);
      host.remove();
      if (active === dialog) active = null;
    };
    async function send(action) {
      if (busy) return;
      busy = true;
      back.disabled = next.disabled = true;
      el("#error").textContent = "";
      if (action === "start") {
        next.textContent = "Connecting…";
        el("#signal").dataset.level = "unknown";
        el("#signal").textContent = "Allow up to 45 seconds. Keep the meter still.";
      }
      try {
        const response = await hass().callWS({
          type: "switchbot_enhanced/calibration",
          entity_id: state.entity_id, session: state.session, action
        });
        if (!dialog.open) return;
        if (response.phase === "idle") dialog.dismiss();
        else if (action !== "status" || response.phase !== state.phase || !timer) render(response);
      } catch (error) {
        clearInterval(timer);
        timer = null;
        el("#error").textContent = error?.message || "Connection interrupted. Reopen the wizard to check progress.";
        back.textContent = "Close";
        back.onclick = () => dialog.dismiss();
        next.textContent = "Check status";
        next.onclick = () => send("status");
      } finally {
        busy = false;
        back.disabled = next.disabled = false;
      }
    }
    function page(step, title, body, note, label, action) {
      clearInterval(signalTimer);
      const showSignal = step < 4 && state.phase !== "sending";
      el("#signal").hidden = !showSignal;
      if (showSignal) {
        updateSignal();
        signalTimer = setInterval(updateSignal, 3000);
      }
      el("#step").textContent = "Step " + step + " of 4";
      root.querySelectorAll("i").forEach((bar, i) => bar.classList.toggle("on", i < step));
      el("#title").textContent = title;
      el("#body").innerHTML = body; // Only static instructions are passed here.
      el("aside").textContent = note;
      const estimate = el("#estimate");
      const sensor = outdoor && hass()?.states?.[outdoor];
      const ppm = Number(sensor?.state);
      estimate.hidden = !(sensor?.attributes?.unit_of_measurement === "ppm" &&
        Number.isFinite(ppm) && ppm > 0);
      estimate.textContent = estimate.hidden ? "" :
        "Outdoor CO₂ estimate ≈ " + Math.round(ppm) + " ppm · Open-Meteo regional model. For comparison only.";
      back.hidden = step === 4 || !label;
      back.textContent = "Cancel";
      back.onclick = () => send("cancel");
      next.textContent = label || "Close";
      next.onclick = action ? () => send(action) : () => dialog.dismiss();
      el("#title").focus();
    }
    function tick() {
      const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      el("#clock").textContent = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
      const bar = el("progress");
      bar.value = bar.max - left;
      if (left > 0) return;
      clearInterval(timer);
      timer = null;
      if (state.phase === "waiting") confirmStart();
      else send("status");
    }
    function countdown(seconds) {
      el("section").hidden = false;
      el("progress").max = seconds;
      deadline = Date.now() + Math.ceil(state.remaining * 1000);
      timer = setInterval(tick, 500);
      tick();
    }
    function confirmStart() {
      el("section").hidden = true;
      page(3, "Ready to calibrate?", "<p>Confirm the meter has spent a full minute outdoors in fresh air. Leave it still for the next <b>five minutes</b>.</p>",
        "This changes the meter’s CO₂ calibration. Once started, closing this window cannot stop it.",
        "Start calibration", "start");
    }
    function render(data) {
      clearInterval(timer);
      state = data;
      el("section").hidden = true;
      if (data.phase === "place") {
        page(1, "Place the meter outdoors",
          "<p>Allow six minutes in fresh air.</p><ul><li>Use a dry, stable spot in the shade. Keep vents clear.</li><li>Step away to avoid breathing on it. Keep away from exhaust and air outlets.</li><li>Keep the meter within Bluetooth range of Home Assistant’s adapter or proxy.</li></ul>",
          "No exact height or angle is specified. Use the stand for stability.",
          "It’s outside", "prepare");
      } else if (data.phase === "waiting") {
        if (data.remaining <= 0) return confirmStart();
        page(2, "Let fresh air circulate", "<p>Leave the meter in place. Keep people away from the sensor while it settles.</p>",
          "Calibration starts only after you confirm on the next screen.", "Cancel", "cancel");
        back.hidden = true;
        countdown(60);
      } else if (data.phase === "sending") {
        page(3, "Contacting the meter…", "<p>Waiting for a Bluetooth response. Leave the meter still.</p>",
          "Do not send another command.");
        timer = setInterval(() => send("status"), 1500);
      } else if (data.phase === "running" || data.phase === "uncertain") {
        const ok = data.phase === "running";
        page(4, ok ? "Calibrating CO₂" : "Start not confirmed",
          ok ? "<p>The meter accepted the command. Keep it still outdoors until the timer ends.</p>" :
               "<p>The meter may have started. Keep it still outdoors for five minutes and do not retry yet.</p>",
          "Estimated time remaining. You can close this window and press Calibrate again to check progress.");
        if (data.remaining > 0) countdown(300);
        else timer = setInterval(() => send("status"), 1000);
      } else {
        page(4, "Five minutes elapsed",
          "<p>While still outdoors, press the top button once to refresh the reading. Check the CO₂ value before bringing the meter inside.</p>",
          data.phase === "finished" ? "The meter acknowledged the start. It does not report whether calibration succeeded." :
            "The start was never confirmed. Check Bluetooth range and the outdoor reading before trying again.",
          "Done", "done");
      }
    }
    dialog.showModal();
    render(state);
  }
  async function connect(attempt = 0) {
    const connection = hass()?.connection;
    if (!connection) return setTimeout(connect, 1000);
    try {
      await connection.subscribeMessage(show, {type:"switchbot_enhanced/subscribe"});
    } catch (error) {
      if (attempt < 4) setTimeout(() => connect(attempt + 1), 2000 * (attempt + 1));
      else console.warn("SwitchBot calibration wizard unavailable", error?.code);
    }
  }
  connect();
})();
