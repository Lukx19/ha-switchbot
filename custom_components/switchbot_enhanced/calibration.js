// The module is served locally by Home Assistant. Only the server can start the meter.
(() => {
  const key = Symbol.for("switchbot_enhanced.calibration");
  if (window[key]) return;
  window[key] = true;
  const hass = () => document.querySelector("home-assistant")?.hass;
  let active;
  function show(state) {
    active?.dismiss();
    const host = document.createElement("div");
    document.body.append(host);
    const root = host.attachShadow({mode: "open"});
    root.innerHTML = `
      <style>
        dialog {--ink:#172933;--sub:#50636d;--paper:#fff;--accent:#007993;--soft:#dae8ec;
          --good:#10704e;--fair:#945100;--weak:#b83039;
          box-sizing:border-box;width:min(410px,calc(100vw - 24px));max-height:90vh;
          max-height:90dvh;overflow:auto;border:0;border-radius:24px;padding:22px;
          color:var(--ink);background:var(--paper);font:15px/1.47 var(--ha-font-family-body,Roboto,Arial,sans-serif);
          box-shadow:0 12px 64px #0004}
        dialog.dark {--ink:#f2f7f9;--sub:#b1c2ca;--paper:#1d2b33;--accent:#6ad7ee;
          --soft:#354852;--good:#68deb3;--fair:#ffca71;--weak:#ff9399}
        dialog::backdrop {background:#06152399}
        [hidden]{display:none!important}
        header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:8px}
        header{font-size:12px;font-weight:600;color:var(--sub);margin-bottom:18px}
        #name{overflow-wrap:anywhere;min-width:0} #step{white-space:nowrap}
        h2{outline:none;font-size:22px;line-height:1.2;letter-spacing:-.5px;margin:0}
        .spin:before{content:"";display:inline-block;border:3px solid var(--soft);border-top-color:var(--accent);
          border-radius:50%;width:15px;height:15px;vertical-align:-3px;margin-right:10px;animation:rotate 1s linear infinite}
        @keyframes rotate{to{transform:rotate(360deg)}}
        @media(prefers-reduced-motion:reduce){.spin:before{animation:none}}
        p{margin:10px 0 0;color:var(--sub)}p:empty{display:none}
        footer{margin-top:20px;flex-wrap:wrap}
        button{cursor:pointer;font:inherit;font-weight:600;font-size:14px;min-height:44px;
          border:0;border-radius:24px;padding:9px 16px;color:var(--sub);background:transparent}
        #next{background:var(--accent);color:var(--paper);margin-left:auto}
        #back{padding-inline:4px}button:disabled{opacity:.55;cursor:default}
        #clock{font-size:42px;font-weight:550;line-height:1.1;letter-spacing:-1px;color:var(--accent);
          font-variant-numeric:tabular-nums;margin:18px 0 7px}
        progress{display:block;width:100%;height:5px;border:none;border-radius:5px;
          overflow:hidden;appearance:none;background:var(--soft);accent-color:var(--accent)}
        progress::-webkit-progress-bar{background:var(--soft)}
        progress::-webkit-progress-value{background:var(--accent)}
        progress::-moz-progress-bar{background:var(--accent)}
        #signal{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-top:16px;
          font-weight:600;font-size:13px;color:var(--sub)}
        #signal[data-level=good]{color:var(--good)}
        #signal[data-level=fair]{color:var(--fair)}
        #signal[data-level=weak]{color:var(--weak)}
        #bars{display:flex;align-items:end;gap:2px}
        i{width:3px;border-radius:2px;background:currentColor}
        small,#hint,#source,#refresh{color:var(--sub);font-weight:400;font-size:13px}
        #hint{margin-top:5px}#summary{margin-top:16px}
        .row{padding:4px 0;font-size:14px;font-variant-numeric:tabular-nums}
        @media(max-width:380px){dialog{padding:18px}button{padding-inline:12px}h2{font-size:20px}}
      </style>
      <dialog aria-labelledby="title" aria-describedby="body">
        <header><span id="name"></span><span id="step"></span></header>
        <h2 tabindex="-1" id="title" aria-live="polite"></h2>
        <p id="body"></p>
        <section hidden><div id="clock" role="timer"></div><progress aria-label="Time elapsed"></progress></section>
        <div id="signal" hidden>
          <span id="bars" aria-hidden="true"><i style="height:5px"></i><i style="height:8px"></i><i style="height:11px"></i><i style="height:14px"></i></span>
          <span id="label"></span><small id="strength"></small>
        </div>
        <p id="hint"></p>
        <div id="summary" hidden aria-live="polite">
          <div class="row">Meter CO₂ <b id="meter"></b></div>
          <div class="row" id="estimate" hidden>Outdoor estimate <b id="ppm"></b></div>
          <p id="refresh"></p><p id="source"></p>
        </div>
        <footer><button id="back"></button><button id="next"></button></footer>
      </dialog>`;
    const el = s => root.querySelector(s);
    const dialog = active = el("dialog");
    dialog.classList.toggle("dark", !!hass()?.themes?.darkMode);
    const back = el("#back"), next = el("#next");
    let timer, deadline, signalTimer, reading = false, busy = false;
    const request = action => hass().callWS({
      type:"switchbot_enhanced/calibration", entity_id:state.entity_id, session:state.session, action
    });

    async function updateSignal() {
      if (reading || !dialog.open) return;
      reading = true;
      let info;
      try { info = await request("signal"); }
      catch { info = {}; }
      finally { reading = false; }
      const line = el("#signal");
      if (!dialog.open || line.hidden) return;
      const {rssi, age} = info || {};
      const valid = Number.isFinite(rssi) && rssi > -127 && rssi < 0 && Number.isFinite(age);
      const level = !valid || age > 30 ? "unknown" :
        rssi >= -65 ? "good" : rssi > -75 ? "fair" : "weak";
      line.dataset.level = level;
      const label = {good:"Good", fair:"Fair", weak:"Weak", unknown:valid ? "Old reading" : "Unavailable"};
      el("#label").textContent = "Bluetooth · " + label[level];
      el("#strength").textContent = valid ? (age > 30 ? age+"s ago" : rssi+" dBm") : "";
      const count = {good:4, fair:3, weak:1, unknown:0}[level];
      root.querySelectorAll("i").forEach((bar,i) => bar.style.opacity = i < count ? 1 : .24);
      const placing = state.phase === "place";
      const low = count < 2;
      el("#hint").textContent = placing ?
        (low ? "Try a closer spot or open a window." : "No special height or angle needed.") :
        (low ? "If you move the meter, repeat the outdoor minute." : "");
      if (state.phase === "waiting" && next.textContent === "Start calibration") {
        back.textContent = low ? "Move meter" : "Cancel";
        back.onclick = () => send(low ? "reposition" : "cancel");
      }
    }

    el("#name").textContent = state.name;
    function stopTimers() {
      clearInterval(timer);
      clearInterval(signalTimer);
      timer = signalTimer = null;
    }
    dialog.onclose = dialog.dismiss = () => {
      if (dialog.open) dialog.close();
      stopTimers();
      host.remove();
      if (active === dialog) active = null;
    };
    function page(step, title, body, primary, secondary, signal = false) {
      stopTimers();
      el("#step").textContent = step ? step + " of 4" : "";
      el("#title").textContent = title;
      el("#title").classList.toggle("spin", !primary);
      el("#body").textContent = body;
      el("section").hidden = el("#summary").hidden = true;
      el("#hint").textContent = "";
      el("#signal").hidden = !signal;
      el("footer").hidden = !primary;
      for (const [button, spec] of [[next,primary],[back,secondary]]) {
        button.hidden = !spec;
        button.textContent = spec?.[0] || "";
        button.onclick = spec?.[1] ? () => send(spec[1]) : dialog.dismiss;
      }
      if (signal) {
        updateSignal();
        signalTimer = setInterval(updateSignal, 3000);
      }
      el("#title").focus();
    }
    const cancel = ["Cancel","cancel"], close = ["Close"], retry = ["Try again","status"];
    function problem(error) {
      switch (error?.code) {
        case "meter_busy":
          return page(3,"Meter is busy","Home Assistant is reading settings. Wait a few seconds and try again.",retry,cancel);
        case "out_of_range":
          return page(3,"Meter out of reach","Check Bluetooth and move closer. Repeat the outdoor minute if you move it.",["Check again","reposition"],cancel);
        case "connect_failed":
          return page(3,"Couldn’t connect","Calibration didn’t start. Close the SwitchBot app and check Bluetooth range.",retry,["Move meter","reposition"],true);
        case "not_allowed":
          return page(0,"Meter unavailable","Check that the meter is in Home Assistant and you can control it.",close);
        case "invalid_step":
          return page(0,"Reopen calibration","This window is out of date. Tap Calibrate again to check the current step.",close);
        default:
          return page(0,"Connection lost","Keep the meter still. Check whether calibration started before trying again.",["Check status","status"],close);
      }
    }
    function connecting() {
      page(3,"Connecting…","Keep the meter still. This can take up to 45 seconds.");
    }
    async function send(action) {
      if (busy || !dialog.open) return;
      busy = true;
      back.disabled = next.disabled = true;
      if (action === "start") connecting();
      try {
        const response = await request(action);
        if (!dialog.open) return;
        if (response.phase === "idle") dialog.dismiss();
        else if (action === "status" && response.phase === state.phase && !el("#summary").hidden) {
          updateSummary(response);
        } else if (action !== "status" || response.phase !== state.phase || !timer) render(response);
      } catch (error) {
        if (dialog.open) problem(error);
      } finally {
        busy = false;
        back.disabled = next.disabled = false;
      }
    }
    function updateSummary(data) {
      const meter = Number.isFinite(data.meter_ppm) && data.meter_ppm > 0;
      const estimate = Number.isFinite(data.outdoor_ppm) && data.outdoor_ppm > 0;
      el("#meter").textContent = meter ? data.meter_ppm+" ppm" : "No new reading";
      el("#refresh").textContent = meter ? "" : "While outside, press the top button once and check the display.";
      el("#estimate").hidden = !estimate;
      el("#ppm").textContent = estimate ? "≈ "+data.outdoor_ppm+" ppm" : "";
      el("#source").textContent = estimate ? "Open-Meteo regional estimate. For comparison only." : "";
      if (meter) {
        clearInterval(timer);
        timer = null;
      }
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
      page(3,"Ready to calibrate?","Keep the meter still outside for five minutes. Once started, calibration can’t be stopped here.",
        ["Start calibration","start"],cancel,true);
    }
    function render(data) {
      state = data;
      if (data.phase === "place") {
        page(1,"Take the meter outside","Choose a dry, shaded spot away from exhaust. Keep the vents clear and step back.",
          ["It’s outside","prepare"],cancel,true);
      } else if (data.phase === "waiting") {
        if (data.remaining <= 0) return confirmStart();
        page(2,"Cooling down","Let the meter settle in fresh air. Already outside for a minute? Tap Skip.",
          ["Skip","already_outside"],cancel,true);
        countdown(60);
      } else if (data.phase === "sending") {
        connecting();
        timer = setInterval(() => send("status"), 1500);
      } else if (data.phase === "running" || data.phase === "uncertain") {
        const ok = data.phase === "running";
        page(4,ok ? "Calibrating CO₂" : "Start not confirmed",
          ok ? "Keep the meter still outside. You can close this window and return to the timer." :
               "Calibration may be running. Keep the meter still outside until the timer ends. Don’t restart.",close);
        if (data.remaining > 0) countdown(300);
        else timer = setInterval(() => send("status"), 1000);
      } else if (data.phase === "finished" || data.phase === "unconfirmed") {
        const ok = data.phase === "finished";
        page(4,ok ? "CO₂ calibration summary" : "CO₂ start unconfirmed",
          ok ? "Five minutes passed. The meter confirmed the start, but it can’t confirm the result." :
               "The meter didn’t confirm the start. Check its screen before trying again.",["Done","done"]);
        el("#summary").hidden = false;
        // Only refresh Home Assistant's cache. Never issue another Bluetooth command.
        let checks = 0;
        timer = setInterval(() => {
          if (++checks >= 60) clearInterval(timer);
          send("status");
        }, 5000);
        updateSummary(data);
      } else {
        problem({code:"invalid_step"});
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
