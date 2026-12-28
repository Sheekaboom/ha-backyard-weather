/* Weather page cards: wx-now-card, wx-hourly-card, wx-daily-card, wx-lightning-card, wx-alerts-card */
const ICON = {
  sunny: "mdi:weather-sunny", "clear-night": "mdi:weather-night", partlycloudy: "mdi:weather-partly-cloudy",
  cloudy: "mdi:weather-cloudy", fog: "mdi:weather-fog", rainy: "mdi:weather-rainy", pouring: "mdi:weather-pouring",
  snowy: "mdi:weather-snowy", "snowy-rainy": "mdi:weather-snowy-rainy", hail: "mdi:weather-hail",
  lightning: "mdi:weather-lightning", "lightning-rainy": "mdi:weather-lightning-rainy", windy: "mdi:weather-windy",
};
const LABEL = {
  sunny: "Sunny", "clear-night": "Clear", partlycloudy: "Partly cloudy", cloudy: "Cloudy", fog: "Fog", rainy: "Rain",
  pouring: "Heavy rain", snowy: "Snow", "snowy-rainy": "Wintry mix", hail: "Thunderstorm with hail",
  lightning: "Lightning nearby", "lightning-rainy": "Thunderstorm", windy: "Windy",
};
const DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
const compass = (d) => DIRS[Math.round(d / 22.5) % 16];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v) => (v === null || v === undefined || v === "" || isNaN(v) ? null : Number(v));
const fix = (v, d = 0) => (num(v) === null ? "–" : (Math.round(Number(v) * 10 ** d) / 10 ** d + 0).toFixed(d));

const CSS = `
  :host { display:flex; flex-direction:column; --wx-temp:#f47230; --wx-feels:#7a4fd0; --wx-rain:#257de0; --wx-ink:var(--primary-text-color); --wx-soft:var(--secondary-text-color);
    --wx-line:var(--divider-color); --wx-bg:var(--ha-card-background, var(--card-background-color, #fff));
    --wx-warn:#d28e05; --wx-serious:#e76624; --wx-critical:#d03b3b; }
  :host([dark]) { --wx-temp:#e76624; --wx-feels:#a184ea; --wx-rain:#338ced; }
  ha-card { padding:16px; container-type:inline-size; color:var(--wx-ink); flex:1 0 auto; box-sizing:border-box; }
  h2 { font-size:16px; font-weight:500; margin:0 0 12px; line-height:1.3; }
  .soft { color:var(--wx-soft); } .small { font-size:13px; line-height:1.4; }
  button { font:inherit; color:inherit; background:none; border:0; padding:0; text-align:left; cursor:pointer; }
  button:focus-visible, summary:focus-visible { outline:2px solid var(--primary-color); outline-offset:2px; border-radius:6px; }
  .num { font-variant-numeric:tabular-nums; }
  details summary { cursor:pointer; color:var(--wx-soft); font-size:13px; padding:6px 0; }
  table { border-collapse:collapse; width:100%; font-size:13px; } th,td { text-align:right; padding:4px 6px; border-bottom:1px solid var(--wx-line); white-space:nowrap; }
  th:first-child,td:first-child { text-align:left; } th { color:var(--wx-soft); font-weight:500; } .scroll { overflow-x:auto; }
`;

class WxBase extends HTMLElement {
  constructor() { super(); this.attachShadow({ mode: "open" }); }
  setConfig(c) { this._config = c || {}; this._sig = null; }
  static getStubConfig() { return {}; }
  getCardSize() { return 5; }
  getGridOptions() { return { columns: "full", rows: "auto", min_columns: 6 }; }
  set hass(h) {
    this._hass = h;
    this.toggleAttribute("dark", !!h.themes?.darkMode);
    const sig = this.watch.map((e) => h.states[e]);
    if (this._sig && sig.every((s, i) => s === this._sig[i])) return;
    this._sig = sig;
    this.paint();
  }
  st(e) { const s = this._hass.states[e]; return s && !["unknown", "unavailable"].includes(s.state) ? s.state : null; }
  at(e, a) { return this._hass.states[e]?.attributes?.[a]; }
  time(ts, opt = { hour: "numeric", minute: "2-digit" }) {
    const l = this._hass.locale || {};
    const o = { timeZone: this._hass.config.time_zone, ...opt };
    if (o.hour && l.time_format === "24") o.hourCycle = "h23";
    return new Intl.DateTimeFormat(l.language || "en-US", o).format(new Date(ts * 1000));
  }
  hour(ts) { return this.time(ts, { hour: "numeric" }); }
  paint() {
    const open = [...this.shadowRoot.querySelectorAll("details")].map((d) => d.open);
    this.shadowRoot.innerHTML = `<style>${CSS}${this.css || ""}</style><ha-card>${this.view()}</ha-card>`;
    this.shadowRoot.querySelectorAll("details").forEach((d, i) => { if (open[i]) d.open = true; });
    this.shadowRoot.querySelectorAll("[data-e]").forEach((b) => b.addEventListener("click", () =>
      this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: b.dataset.e } }))));
    this.after?.();
  }
}

/* ---------- Current conditions ---------- */
class WxNow extends WxBase {
  watch = ["weather.backyard", "sensor.wx_short_term", "sensor.wx_temperature", "sensor.wx_feels_like", "sensor.wx_humidity", "sensor.wx_dew_point",
    "sensor.wx_pressure", "sensor.wx_pressure_change_3h", "sensor.wx_wind_speed", "sensor.wx_wind_gust", "sensor.wx_wind_dir", "sensor.wx_max_gust",
    "sensor.wx_rain_today", "sensor.wx_rain_rate", "sensor.wx_uv", "sensor.wx_solar", "sensor.wx_air_quality", "sensor.wx_high_today", "sensor.wx_low_today", "sensor.wx_model"];
  css = `
    .top { display:grid; grid-template-columns:1fr auto; gap:16px; align-items:center; }
    .t { font-size:72px; line-height:1; font-weight:300; letter-spacing:-.03em; } .t sup { font-size:.4em; vertical-align:top; position:relative; top:.2em; }
    .feels { font-size:20px; margin:6px 0 2px; display:block; } .cond { display:flex; align-items:center; gap:8px; font-size:18px; margin:8px 0 4px; } .cond ha-icon { --mdc-icon-size:28px; }
    .wind { text-align:center; } .wind svg { width:128px; height:128px; display:block; }
    ul { list-style:none; margin:16px 0 0; padding:0; display:grid; gap:8px; } li { display:flex; gap:10px; align-items:center; font-size:15px; line-height:1.35; }
    li ha-icon { --mdc-icon-size:22px; flex:none; color:var(--wx-soft); } li.warning ha-icon { color:var(--wx-warn); } li.serious ha-icon { color:var(--wx-serious); }
    .grid { display:grid; grid-template-columns:repeat(4,1fr); gap:14px 12px; margin-top:16px; padding-top:16px; border-top:1px solid var(--wx-line); }
    .grid { align-items:start; } .grid button { display:flex; flex-direction:column; justify-content:flex-start; min-height:44px; width:100%; } .grid b { display:block; font-size:18px; font-weight:500; line-height:1.3; white-space:nowrap; }
    .grid b i { font-style:normal; font-size:12px; font-weight:400; color:var(--wx-soft); margin-left:2px; } .grid span { font-size:12px; color:var(--wx-soft); display:block; }
    .miss { background:color-mix(in srgb, var(--wx-warn) 15%, transparent); border-radius:8px; padding:10px 12px; margin-bottom:14px; font-size:14px; line-height:1.4; }
    @container (max-width:330px) { .grid { grid-template-columns:repeat(3,1fr); } .t { font-size:60px; } .wind svg { width:104px; height:104px; } }
  `;
  view() {
    const live = num(this.st("sensor.wx_temperature"));
    const hrs = this.at("sensor.wx_short_term", "hourly") || [];
    const t = live ?? num(hrs[0]?.temp);
    const w = this.st("weather.backyard");
    const day = (this.at("sensor.wx_model", "daily") || [])[0] || {};
    const items = this.at("sensor.wx_short_term", "items") || [];
    const hi = this.st("sensor.wx_high_today"), lo = this.st("sensor.wx_low_today");
    const dp = num(this.st("sensor.wx_pressure_change_3h"));
    const pt = dp === null ? "" : dp <= -0.02 ? "falling" : dp >= 0.02 ? "rising" : "steady";
    const aqi = num(this.st("sensor.wx_air_quality"));
    const aq = aqi === null ? "" : aqi <= 50 ? "good" : aqi <= 100 ? "moderate" : aqi <= 150 ? "sensitive groups" : aqi <= 200 ? "unhealthy" : "very unhealthy";
    const stat = (e, l, v, u, s = "") => `<button data-e="${e}"><span>${l}</span><b class="num">${v}<i>${u}</i></b><span>${s}</span></button>`;
    return `
      ${live === null ? `<div class="miss">No reading from the weather station. ${t === null ? "" : "Showing the online forecast instead. "}Check the Ecowitt integration, or choose the sensors by hand in the Backyard Weather settings.</div>` : ""}
      <div class="top"><div>
        <button class="t num" data-e="sensor.wx_temperature" aria-label="Temperature ${fix(t)} degrees">${fix(t)}<sup>°</sup></button>
        <button class="feels num" data-e="sensor.wx_feels_like">Feels like ${fix(this.st("sensor.wx_feels_like") ?? hrs[0]?.feels)}°</button>
        <div class="cond">${w ? `<ha-icon icon="${ICON[w] || "mdi:weather-cloudy"}"></ha-icon>${LABEL[w] || esc(w)}` : ""}</div>
        <div class="soft small num">So far today ${fix(hi)}° / ${fix(lo)}°</div>
      </div><button class="wind" data-e="sensor.wx_wind_speed" aria-label="Wind">${this.dial()}</button></div>
      ${items.length ? `<ul>${items.slice(0, 5).map((i) => `<li class="${esc(i.level)}"><ha-icon icon="${esc(i.icon)}"></ha-icon><span>${esc(i.text)}</span></li>`).join("")}</ul>` : ""}
      <div class="grid">
        ${stat("sensor.wx_humidity", "Humidity", fix(this.st("sensor.wx_humidity")), "%", `dew ${fix(this.st("sensor.wx_dew_point"))}°`)}
        ${stat("sensor.wx_pressure", "Pressure", fix(this.st("sensor.wx_pressure"), 2), "in", pt)}
        ${stat("sensor.wx_rain_today", "Rain today", fix(this.st("sensor.wx_rain_today"), 2), "in", num(this.st("sensor.wx_rain_rate")) > 0 ? `${fix(this.st("sensor.wx_rain_rate"), 2)} in/h` : "")}
        ${stat("sensor.wx_max_gust", "Top gust", fix(this.st("sensor.wx_max_gust")), "mph", "today")}
        ${stat("sensor.wx_uv", "UV", fix(this.st("sensor.wx_uv")), "", day.uv != null ? `peak ${fix(day.uv)}` : "")}
        ${stat("sensor.wx_solar", "Sun", fix(this.st("sensor.wx_solar")), "W/m²")}
        ${stat("sensor.wx_air_quality", "Air quality", fix(aqi), "", aq)}
        <div><button data-e="sun.sun"><span>Sun up, down</span><b class="num" style="font-size:14px">${day.sunrise ? this.time(day.sunrise) : "–"}</b><b class="num" style="font-size:14px">${day.sunset ? this.time(day.sunset) : ""}</b></button></div>
      </div>`;
  }
  dial() {
    const d = num(this.st("sensor.wx_wind_dir")), s = this.st("sensor.wx_wind_speed"), g = this.st("sensor.wx_wind_gust");
    let ticks = "";
    for (let i = 0; i < 36; i++) ticks += `<line x1="64" y1="${i % 9 ? 6 : 4}" x2="64" y2="10" transform="rotate(${i * 10} 64 64)" stroke="var(--wx-line)" stroke-width="${i % 9 ? 1 : 2}"/>`;
    const l = (x, y, c) => `<text x="${x}" y="${y}" text-anchor="middle" font-size="10" fill="var(--wx-soft)">${c}</text>`;
    // The arrow sits where the wind comes from and points the way it blows.
    const arrow = d === null ? "" : `<g transform="rotate(${d} 64 64)"><path d="M64 25 L57 5 L64 9 L71 5 Z" fill="var(--wx-ink)"/></g>`;
    return `<svg viewBox="0 0 128 128" aria-hidden="true">${ticks}${l(64, 21, "N")}${l(111, 67.5, "E")}${l(64, 115, "S")}${l(17, 67.5, "W")}${arrow}
      <text x="64" y="66" text-anchor="middle" font-size="30" font-weight="400" fill="var(--wx-ink)">${fix(s)}</text>
      <text x="64" y="80" text-anchor="middle" font-size="11" fill="var(--wx-soft)">mph ${d === null ? "" : compass(d)}</text>
      <text x="64" y="94" text-anchor="middle" font-size="11" fill="var(--wx-soft)">gust ${fix(g)}</text></svg>`;
  }
}

/* ---------- Next 24 hours ---------- */
class WxHourly extends WxBase {
  watch = ["sensor.wx_short_term"];
  css = `
    .chart { position:relative; touch-action:pan-y; } .chart svg { display:block; width:100%; }
    .key { display:flex; flex-wrap:wrap; gap:4px 16px; margin:-4px 0 8px; } .key span { display:flex; align-items:center; gap:6px; } .key svg { width:22px; height:8px; }
    .tip { position:absolute; top:0; pointer-events:none; background:var(--wx-bg); border:1px solid var(--wx-line); border-radius:8px; padding:8px 10px; font-size:13px; line-height:1.5; box-shadow:0 2px 8px rgba(0,0,0,.18); white-space:nowrap; z-index:2; }
    .tip b { font-weight:500; } .tip[hidden] { display:none; }
    .ic { position:absolute; transform:translateX(-50%); --mdc-icon-size:20px; color:var(--wx-soft); }
    .rain { margin:0 0 16px; } .bars { display:flex; align-items:flex-end; gap:2px; height:48px; border-bottom:1px solid var(--wx-line); } .bars i { flex:1; background:var(--wx-rain); border-radius:4px 4px 0 0; min-height:0; }
    .ax { display:flex; justify-content:space-between; } .score { margin-top:10px; }
  `;
  connectedCallback() { this._ro = new ResizeObserver(() => { const w = this.clientWidth; if (this._hass && w && Math.abs(w - (this._w || 0)) > 4) { this._w = w; this.paint(); } }); this._ro.observe(this); }
  disconnectedCallback() { this._ro?.disconnect(); }
  view() {
    const H = this.at("sensor.wx_short_term", "hourly") || [];
    if (H.length < 2) return `<h2>Next 24 hours</h2><div class="soft">Waiting for the first forecast download. This can take a minute after a restart.</div>`;
    this.H = H;
    const W = Math.max(260, (this.clientWidth || 600) - 34), L = 30, R = 10, T = 48, TH = 130, PT = T + TH + 34, PH = 44, B = 40;
    const n = H.length, x = (i) => L + ((W - L - R) * (i + 0.5)) / n;
    const all = H.flatMap((h) => [h.temp, h.raw, h.feels]).filter((v) => v != null);
    let lo = Math.floor((Math.min(...all) - 2) / 5) * 5, hi = Math.ceil((Math.max(...all) + 2) / 5) * 5;
    const step = hi - lo > 40 ? 20 : hi - lo > 20 ? 10 : 5;
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    const y = (v) => T + TH - ((v - lo) / (hi - lo)) * TH;
    const line = (k) => H.map((h, i) => (h[k] == null ? "" : `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(h[k]).toFixed(1)}`)).join("");
    // Feels like is only drawn where it differs from the temperature
    const apart = (h) => h?.feels != null && Math.abs(h.feels - h.temp) >= 1;
    let feels = "";
    H.forEach((h, i) => { if (apart(h)) feels += `${apart(H[i - 1]) ? "L" : "M"}${x(i).toFixed(1)} ${y(h.feels).toFixed(1)}${apart(H[i - 1]) || apart(H[i + 1]) ? "" : "h.1"}`; });
    let s = "";
    for (let v = lo; v <= hi; v += step) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--wx-line)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}°</text>`;
    const every = W < 480 ? 4 : W < 800 ? 3 : 2;
    const bw = Math.min(24, (W - L - R) / n - 2);
    H.forEach((h, i) => {
      if (h.chance > 0) { const bh = Math.max(1, (h.chance / 100) * PH), r = Math.min(4, bh, bw / 2); s += `<path d="M${x(i) - bw / 2} ${PT + PH}v${-(bh - r)}q0 ${-r} ${r} ${-r}h${bw - 2 * r}q${r} 0 ${r} ${r}v${bh - r}z" fill="var(--wx-rain)"/>`; }
      if (i % every === 0) {
        s += `<text x="${x(i)}" y="${PT + PH + 16}" text-anchor="middle">${esc(this.hour(h.t))}</text>`;
        if (h.wind != null) s += `<text x="${x(i)}" y="${PT + PH + 34}" text-anchor="middle">${h.dir == null ? "" : `<tspan>${compass(h.dir).replace(/^(.)(..)$/, "$2")} </tspan>`}${fix(h.wind)}</text>`;
      }
    });
    const maxPop = H.reduce((a, h, i) => (h.chance > H[a].chance ? i : a), 0);
    if (H[maxPop].chance >= 10) s += `<text class="v" x="${Math.min(W - 24, Math.max(L + 12, x(maxPop)))}" y="${PT + PH - (H[maxPop].chance / 100) * PH - 5}" text-anchor="middle">${H[maxPop].chance}%</text>`;
    const pk = H.reduce((a, h, i) => (h.temp > H[a].temp ? i : a), 0), mn = H.reduce((a, h, i) => (h.temp < H[a].temp ? i : a), 0);
    for (const [i, dy] of [[pk, -9], [mn, 18]]) s += `<circle cx="${x(i)}" cy="${y(H[i].temp)}" r="4" fill="var(--wx-temp)" stroke="var(--wx-bg)" stroke-width="2"/><text class="v" x="${Math.min(W - 14, Math.max(L + 14, x(i)))}" y="${y(H[i].temp) + dy}" text-anchor="middle">${fix(H[i].temp)}°</text>`;
    this.geo = { x, n, W, L, R };
    const icons = H.map((h, i) => (i % every ? "" : `<ha-icon class="ic" icon="${ICON[h.cond] || "mdi:weather-cloudy"}" style="left:${(x(i) / W) * 100}%;top:4px"></ha-icon>`)).join("");
    return `<h2>Next 24 hours</h2>${this.rain()}
      <div class="key small soft"><span><svg><line x1="0" x2="22" y1="4" y2="4" stroke="var(--wx-temp)" stroke-width="2"/></svg>Temperature, tuned with your station</span>
      ${feels ? `<span><svg><line x1="0" x2="22" y1="4" y2="4" stroke="var(--wx-feels)" stroke-width="2"/></svg>Feels like</span>` : ""}
      <span><svg><line x1="0" x2="22" y1="4" y2="4" stroke="var(--wx-soft)" stroke-width="2" stroke-dasharray="4 3"/></svg>Online models only</span></div>
      <div class="chart"><svg viewBox="0 0 ${W} ${PT + PH + B}" height="${PT + PH + B}" role="img" aria-label="Hourly temperature, chance of precipitation and wind. The same numbers are in the table below.">
        <style>text{font-size:12px;fill:var(--wx-soft);font-variant-numeric:tabular-nums} text.v{fill:var(--wx-ink);font-weight:500;paint-order:stroke;stroke:var(--wx-bg);stroke-width:3px}</style>
        <path d="${line("raw")}" fill="none" stroke="var(--wx-soft)" stroke-width="2" stroke-dasharray="4 3" opacity=".8"/>
        ${feels ? `<path d="${feels}" fill="none" stroke="var(--wx-feels)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>` : ""}
        ${s}<path d="${line("temp")}" fill="none" stroke="var(--wx-temp)" stroke-width="2" stroke-linejoin="round" style="mix-blend-mode:normal"/>
        <text x="${L}" y="${PT - 8}">Chance of precipitation</text><line x1="${L}" x2="${W - R}" y1="${PT + PH}" y2="${PT + PH}" stroke="var(--wx-line)"/>
        <line id="cross" y1="${T}" y2="${PT + PH}" stroke="var(--wx-soft)" visibility="hidden"/><circle id="dot" r="5" fill="var(--wx-temp)" stroke="var(--wx-bg)" stroke-width="2" visibility="hidden"/>
      </svg>${icons}<div class="tip num" hidden></div></div>
      <div class="soft small">Bottom row: wind direction and speed in mph</div>
      ${this.score()}
      <details><summary>Show as a table</summary><div class="scroll"><table class="num"><tr><th>Time</th><th>Temp</th><th>Feels</th><th>Models</th><th>Precip.</th><th>Humidity</th><th>Wind</th><th>Gust</th></tr>
      ${H.map((h) => `<tr><td>${esc(this.hour(h.t))}</td><td>${fix(h.temp)}°</td><td>${fix(h.feels)}°</td><td>${fix(h.raw)}°</td><td>${h.chance}%</td><td>${fix(h.hum)}%</td><td>${h.dir == null ? "" : compass(h.dir)} ${fix(h.wind)}</td><td>${fix(h.gust)}</td></tr>`).join("")}</table></div></details>`;
  }
  rain() {
    const r = this.at("sensor.wx_short_term", "rain15") || [];
    if (!r.length) return "";
    if (!r.some((q) => q.in_h >= 0.01)) return `<div class="rain soft small">No rain or snow expected in the next 3 hours.</div>`;
    const m = Math.max(0.1, ...r.map((q) => q.in_h));
    return `<div class="rain"><div class="small soft" style="margin-bottom:6px">Precipitation in the next 3 hours, peak ${fix(Math.max(...r.map((q) => q.in_h)), 2)} in/h</div>
      <div class="bars">${r.map((q) => `<i style="height:${(q.in_h / m) * 100}%" title="${esc(this.time(q.t))}: ${fix(q.in_h, 2)} in/h"></i>`).join("")}</div>
      <div class="ax small soft num"><span>${esc(this.time(r[0].t))}</span><span>${esc(this.time(r[Math.floor(r.length / 2)].t))}</span><span>${esc(this.time(r[r.length - 1].t + 900))}</span></div></div>`;
  }
  score() {
    const c = num(this.at("sensor.wx_short_term", "checked")) || 0, a = this.at("sensor.wx_short_term", "miss_models") || [], b = this.at("sensor.wx_short_term", "miss_station") || [];
    if (c < 24) return `<div class="score small soft">Still learning your location. ${c >= 1 ? `${Math.floor(c)} of 24 hourly checks done` : "The first check comes about 3 hours after setup"}, then accuracy shows here.</div>`;
    const f = (i) => `${fix(b[i], 1)}° (models alone ${fix(a[i], 1)}°)`;
    return `<div class="score small soft num">Typical temperature miss at your station: 1 hour ahead ${f(0)}, 3 hours ${f(2)}, 6 hours ${f(5)}.</div>`;
  }
  after() {
    const c = this.shadowRoot.querySelector(".chart"); if (!c) return;
    const tip = c.querySelector(".tip"), cross = c.querySelector("#cross"), dot = c.querySelector("#dot"), svg = c.querySelector("svg");
    const { x, n, W, L, R } = this.geo;
    const hide = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); };
    const show = (e) => {
      const b = svg.getBoundingClientRect(), px = ((e.clientX - b.left) / b.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.floor(((px - L) / (W - L - R)) * n))), h = this.H[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      tip.innerHTML = `<b>${esc(this.time(h.t, { weekday: "short", hour: "numeric" }))}, ${LABEL[h.cond] || ""}</b><br>${fix(h.temp)}° (models ${fix(h.raw)}°)<br>Feels like ${fix(h.feels)}°<br>Precipitation ${h.chance}%${h.snow > 0 ? `, ${fix(h.snow, 1)} in snow` : h.qpf > 0 ? `, ${fix(h.qpf, 2)} in` : ""}<br>Wind ${h.dir == null ? "" : compass(h.dir)} ${fix(h.wind)}, gust ${fix(h.gust)} mph<br>Humidity ${fix(h.hum)}%`;
      tip.hidden = false;
      const at = (x(i) / W) * b.width; tip.style.left = `${at > b.width / 2 ? at - tip.offsetWidth - 12 : at + 12}px`;
    };
    c.addEventListener("pointermove", show); c.addEventListener("pointerdown", show); c.addEventListener("pointerleave", hide);
  }
}

/* ---------- 10 days ---------- */
class WxDaily extends WxBase {
  watch = ["sensor.wx_model"];
  css = `
    .d { display:grid; grid-template-columns:44px 26px 62px 34px 1fr 34px; gap:0 8px; align-items:center; min-height:48px; padding:4px 0; box-sizing:border-box; border-top:1px solid var(--wx-line); font-size:15px; } .d:first-of-type { border-top:0; }
    .d ha-icon { --mdc-icon-size:22px; color:var(--wx-soft); } .p { font-size:13px; line-height:1.25; white-space:nowrap; } .hi { font-weight:500; text-align:right; } .lo { text-align:right; color:var(--wx-soft); }
    .r { position:relative; height:6px; border-radius:3px; background:var(--wx-line); } .r i { position:absolute; top:0; bottom:0; border-radius:3px; background:var(--wx-temp); }
    .n { grid-column:3 / -1; font-size:12px; color:var(--wx-soft); padding-bottom:4px; margin-top:2px; line-height:1.35; }
  `;
  view() {
    const today = this.time(Date.now() / 1000, { dateStyle: "short" });
    const D = (this.at("sensor.wx_model", "daily") || []).filter((d) => d.t + 86400 > Date.now() / 1000).slice(0, 10);
    if (!D.length) return `<h2>Next 10 days</h2><div class="soft">Waiting for the first forecast download.</div>`;
    const lo = Math.min(...D.map((d) => d.lo)), hi = Math.max(...D.map((d) => d.hi)), pos = (v) => ((v - lo) / (hi - lo || 1)) * 100;
    const up = this.st("sensor.wx_model");
    return `<h2>Next ${D.length} days</h2>${D.map((d) => {
      const name = this.time(d.t, { dateStyle: "short" }) === today ? "Today" : this.time(d.t, { weekday: "short" });
      const notes = [];
      if (d.gust >= 30) notes.push(`gusts ${fix(d.gust)} mph`);
      const sp = d.hi_range ? d.hi_range[1] - d.hi_range[0] : 0;
      if (sp >= 8) notes.push(`models disagree, high ${fix(d.hi_range[0])}° to ${fix(d.hi_range[1])}°`);
      return `<div class="d num"><span>${esc(name)}</span><ha-icon icon="${ICON[d.cond] || "mdi:weather-cloudy"}" title="${LABEL[d.cond] || ""}"></ha-icon>
        <span class="p soft">${d.chance >= 10 ? `${fix(d.chance)}%${d.snow >= 0.1 ? `<br>${fix(d.snow, 1)}″ snow` : d.qpf >= 0.01 ? `<br>${fix(d.qpf, 2)} in` : ""}` : ""}</span>
        <span class="lo">${fix(d.lo)}°</span><span class="r"><i style="left:${pos(d.lo)}%;right:${100 - pos(d.hi)}%"></i></span><span class="hi">${fix(d.hi)}°</span>
        ${notes.length ? `<span class="n">${esc(notes.join(", "))}</span>` : ""}</div>`;
    }).join("")}<div class="soft small" style="margin-top:8px">Average of NOAA, ECMWF and Open-Meteo models${up ? `, updated ${esc(this.time(Date.parse(up) / 1000))}` : ""}</div>`;
  }
}

/* ---------- Lightning ---------- */
class WxLightning extends WxBase {
  watch = ["sensor.wx_lightning"];
  // Keeps "3 min ago" true between strikes
  connectedCallback() { this._timer = setInterval(() => this._hass && this.paint(), 30000); }
  disconnectedCallback() { clearInterval(this._timer); }
  css = `
    .w { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:16px; align-items:center; } .w svg { width:100%; max-width:300px; display:block; margin:auto; }
    .big { font-size:44px; line-height:1.05; font-weight:300; } .big i { font-style:normal; font-size:16px; } dl { margin:12px 0 0; display:grid; grid-template-columns:auto auto; gap:6px 12px; font-size:14px; justify-content:start; } dt { color:var(--wx-soft); } dd { margin:0; }
    .safe { margin-top:14px; padding:10px 12px; border-radius:8px; display:flex; gap:10px; align-items:center; font-size:14px; line-height:1.35; background:color-mix(in srgb, var(--wx-serious) 16%, transparent); } .safe ha-icon { color:var(--wx-serious); flex:none; }
    @container (max-width:300px) { .w { grid-template-columns:1fr; } }
  `;
  view() {
    const a = this._hass.states["sensor.wx_lightning"]?.attributes || {}, now = Date.now() / 1000;
    const stay = a.clear_at && a.clear_at > now ? `<div class="safe"><ha-icon icon="mdi:home-lightning-bolt-outline"></ha-icon><span>Stay inside until at least ${esc(this.time(a.clear_at))}. That is 30 minutes after the last strike within 10 miles.</span></div>` : "";
    if (a.nearest == null) return `<h2>Lightning</h2><div class="soft">${a.watching ? "No strikes detected in the last 30 minutes." : "No lightning data right now. Check the Blitzortung integration."}</div>${stay}`;
    const ago = (t) => { const m = Math.max(0, Math.round((now - t) / 60)); return m < 1 ? "just now" : `${m} min ago`; };
    const R = 100, out = Math.max(...(a.strikes || []).map((s) => s.mi)), M = out <= 20 ? 20 : out <= 40 ? 40 : 60;
    const pt = (s) => { const r = (Math.min(s.mi, M) / M) * R, b = (s.b * Math.PI) / 180; return [110 + r * Math.sin(b), 110 - r * Math.cos(b)]; };
    let g = [0.5, 1].map((f) => `<circle cx="110" cy="110" r="${R * f}" fill="none" stroke="var(--wx-line)"/><text x="110" y="${110 + R * f - 4}" text-anchor="middle">${M * f} mi</text>`).join("");
    g += `<text x="110" y="22" text-anchor="middle">N</text><circle cx="110" cy="110" r="4" fill="var(--wx-ink)"/>`;
    [...(a.strikes || [])].filter((s) => s.mi <= M).reverse().forEach((s) => { const [x, y] = pt(s), o = Math.max(0.25, 1 - (now - s.t) / 2400); g += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="4" fill="var(--wx-temp)" stroke="var(--wx-bg)" stroke-width="1" opacity="${o.toFixed(2)}"/>`; });
    const [nx, ny] = pt({ mi: a.nearest, b: a.bearing }); g += `<circle cx="${nx}" cy="${ny}" r="8" fill="none" stroke="var(--wx-ink)" stroke-width="2"/>`;
    return `<h2>Lightning</h2><div class="w"><svg viewBox="0 0 220 220" role="img" aria-label="Strikes around home; nearest ${fix(a.nearest)} miles ${esc(a.compass)}"><style>text{font-size:11px;fill:var(--wx-soft)}</style>${g}</svg>
      <div><div class="soft small">Nearest strike</div><div class="big num">${fix(a.nearest, a.nearest < 10 ? 1 : 0)} <i>mi ${esc(a.compass)}</i></div>
      <dl class="num"><dt>When</dt><dd>${ago(a.nearest_time)}</dd><dt>Latest</dt><dd>${ago(a.latest_time)}</dd><dt>Last 10 min</dt><dd>${a.count_10}</dd><dt>Last 30 min</dt><dd>${a.count_30}</dd></dl>
      ${a.trend ? `<div style="margin-top:10px">Storm is ${esc(a.trend)}</div>` : ""}</div></div>
      ${stay}
      <div class="soft small" style="margin-top:10px">Data from Blitzortung.org volunteers. Some strikes are missed.</div>`;
  }
}

/* ---------- Fire danger ---------- */
const FIRE = ["low", "moderate", "high", "very_high", "extreme"];
const FIRE_NAME = { low: "Low", moderate: "Moderate", high: "High", very_high: "Very high", extreme: "Extreme" };
class WxFire extends WxBase {
  watch = ["sensor.wx_fire_danger", "sensor.wx_humidity"];
  css = `
    .top { display:flex; align-items:center; gap:12px; } .top ha-icon { --mdc-icon-size:32px; color:var(--wx-soft); } .l2 .top ha-icon { color:var(--wx-warn); } .l3 .top ha-icon { color:var(--wx-serious); } .l4 .top ha-icon { color:var(--wx-critical); }
    .word { font-size:28px; font-weight:400; line-height:1.15; } .meter { display:grid; grid-template-columns:repeat(5,1fr); gap:2px; margin:14px 0 4px; } .meter i { height:8px; background:var(--wx-line); } .meter i:first-child { border-radius:4px 0 0 4px; } .meter i:last-child { border-radius:0 4px 4px 0; }
    .meter i.on { background:var(--wx-soft); } .l2 .meter i.on { background:var(--wx-warn); } .l3 .meter i.on { background:var(--wx-serious); } .l4 .meter i.on { background:var(--wx-critical); }
    .ends { display:flex; justify-content:space-between; } p { margin:12px 0 0; font-size:15px; line-height:1.4; } h3 { font-size:13px; font-weight:400; color:var(--wx-soft); margin:16px 0 6px; }
    .bars { display:flex; align-items:flex-end; gap:1px; height:50px; border-bottom:1px solid var(--wx-line); } .bars i { flex:1; background:var(--wx-soft); border-radius:2px 2px 0 0; } .bars i.b2 { background:var(--wx-warn); } .bars i.b3 { background:var(--wx-serious); } .bars i.b4 { background:var(--wx-critical); }
    .week { display:grid; gap:0; } .day { display:grid; grid-template-columns:44px 1fr 76px; gap:0 10px; align-items:center; min-height:34px; font-size:14px; } .day .t { display:grid; grid-template-columns:repeat(5,1fr); gap:2px; } .day .t i { height:8px; background:var(--wx-line); } .day .t i:first-child { border-radius:4px 0 0 4px; } .day .t i:last-child { border-radius:0 4px 4px 0; }
    .day .t i.on { background:var(--wx-soft); } .d2 .t i.on { background:var(--wx-warn); } .d3 .t i.on { background:var(--wx-serious); } .d4 .t i.on { background:var(--wx-critical); } .day .n { grid-column:2 / -1; font-size:12px; color:var(--wx-soft); padding-bottom:6px; }
    .ax { position:relative; height:18px; } .ax span { position:absolute; transform:translateX(-50%); white-space:nowrap; } .foot { margin-top:10px; }
  `;
  view() {
    const lv = this.st("sensor.wx_fire_danger"), a = this._hass.states["sensor.wx_fire_danger"]?.attributes || {};
    if (!lv) return `<h2>Fire danger</h2><div class="soft">Waiting for the station or the first forecast download.</div>`;
    const n = FIRE.indexOf(lv), H = a.hours || [], W = a.days || [], pk = a.peak;
    const why = [];
    if (a.warning) why.push("The National Weather Service has a Red Flag Warning out for your location.");
    if (a.ground === "snow") why.push(`About ${fix(a.snow_in)} in of snow on the ground keeps it low.`);
    else if (a.ground === "rain") why.push("Recent rain keeps it down.");
    else if (a.dry_days != null) why.push(a.dry_days >= 30 ? "No real rain (0.1 in or more in a day) in the last month." : `${a.dry_days} ${a.dry_days === 1 ? "day" : "days"} since real rain (0.1 in or more in a day).`);
    const higher = pk && FIRE.indexOf(pk.level) > n;
    const labels = H.map((h, i) => [i, h]).filter(([i, h]) => { const hr = +this.time(h.t, { hour: "2-digit", hourCycle: "h23" }); return (hr === 0 || hr === 12) && i > 2 && i < H.length - 5; });
    return `<h2>Fire danger</h2><div class="l${n}"><button class="top" data-e="sensor.wx_fire_danger"><ha-icon icon="mdi:fire"></ha-icon><span><span class="word">${FIRE_NAME[lv]}</span><br><span class="soft small num">Fire weather index ${fix(a.index)} of 100</span></span></button>
      <div class="meter" role="img" aria-label="Level ${n + 1} of 5">${FIRE.map((_, i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</div><div class="ends small soft"><span>Low</span><span>Extreme</span></div></div>
      ${higher ? `<p>${FIRE_NAME[pk.level]} around ${esc(this.time(pk.t, { weekday: "short", hour: "numeric" }))}: humidity ${fix(pk.hum)}%, gusts ${fix(pk.gust)} mph.</p>` : ""}
      ${why.length ? `<p>${why.map(esc).join(" ")}</p>` : ""}
      ${H.length ? `<h3>Next ${H.length} hours</h3><div class="bars">${H.map((h) => `<i class="b${h.level}" style="height:${(h.level + 1) * 20}%" title="${esc(this.time(h.t, { weekday: "short", hour: "numeric" }))}: ${FIRE_NAME[FIRE[h.level]]}, humidity ${fix(h.hum)}%, gusts ${fix(h.gust)} mph"></i>`).join("")}</div>
      <div class="ax small soft num">${labels.map(([i, h]) => `<span style="left:${((i + 0.5) / H.length) * 100}%">${esc(this.time(h.t, { weekday: "short", hour: "numeric" }))}</span>`).join("")}</div>` : ""}
      ${W.length ? `<h3>Next ${W.length} days, highest level each day</h3><div class="week">${W.map((d, i) => `<div class="day d${d.level}"><span>${i || this.time(d.t, { dateStyle: "short" }) !== this.time(Date.now() / 1000, { dateStyle: "short" }) ? esc(this.time(d.t, { weekday: "short" })) : "Today"}</span><span class="t" aria-hidden="true">${FIRE.map((_, k) => `<i class="${k <= d.level ? "on" : ""}"></i>`).join("")}</span><span>${FIRE_NAME[FIRE[d.level]]}</span>${d.level >= 2 ? `<span class="n num">humidity down to ${fix(d.hum)}%, gusts to ${fix(d.gust)} mph</span>` : ""}</div>`).join("")}</div>` : ""}
      <div class="soft small foot">Later days are less certain. An estimate from weather, not an official rating. Check local burn bans.</div>`;
  }
}

/* ---------- NWS alerts ---------- */
class WxAlerts extends WxBase {
  watch = ["sensor.wx_alerts"];
  css = `
    ha-card { padding:4px 16px; } .a { border-top:1px solid var(--wx-line); } .a:first-child { border-top:0; } .a summary { display:flex; gap:12px; align-items:center; min-height:52px; padding:8px 0; color:var(--wx-ink); font-size:16px; list-style:none; } .a summary::-webkit-details-marker { display:none; }
    .a summary ha-icon { flex:none; color:var(--wx-warn); } .a.hot summary ha-icon { color:var(--wx-critical); } .a summary ha-icon:last-child { color:var(--wx-soft); margin-left:auto; transition:transform .15s; } .a[open] summary ha-icon:last-child { transform:rotate(180deg); }
    .a b { font-weight:500; display:block; } p { white-space:pre-line; font-size:14px; line-height:1.5; margin:0 0 12px; max-width:70ch; }
  `;
  view() {
    const A = this.at("sensor.wx_alerts", "alerts") || [];
    if (!A.length) return `<div class="soft" style="padding:12px 0">No active weather alerts for your location.</div>`;
    const tidy = (s) => esc(String(s).replace(/([^\n])\n(?!\n)/g, "$1 "));
    return A.map((a) => `<details class="a ${["Extreme", "Severe"].includes(a.severity) ? "hot" : ""}"><summary><ha-icon icon="mdi:alert"></ha-icon><span><b>${esc(a.event)}</b>
      <span class="small soft">${esc(a.severity)}${a.ends ? `, until ${esc(this.time(a.ends, { weekday: "short", hour: "numeric", minute: "2-digit" }))}` : ""}${a.hail ? `, hail${a.hail_in > 0 ? ` up to ${a.hail_in} in` : " possible"}` : ""}</span></span><ha-icon icon="mdi:chevron-down"></ha-icon></summary>
      <p>${tidy(a.text)}</p>${a.do ? `<p>${tidy(a.do)}</p>` : ""}</details>`).join("");
  }
}

/* ---------- Radar: Weather Radar Card, or how to get it ---------- */
class WxRadarLink extends WxBase {
  watch = [];
  css = `a { display:flex; align-items:center; gap:12px; min-height:28px; color:var(--wx-ink); text-decoration:none; font-size:16px; } a ha-icon:last-child { margin-left:auto; color:var(--wx-soft); }`;
  view() { return `<a href="/backyard-weather/radar"><ha-icon icon="mdi:radar"></ha-icon>Open radar<ha-icon icon="mdi:chevron-right"></ha-icon></a>`; }
}

class WxRadar extends HTMLElement {
  setConfig(c) {
    const { opens, wait, ...map } = c;
    this._opens = opens;
    this._wait = wait;
    this._config = { ...map, type: "custom:weather-radar-card" };
    this._card = null;
    // Take up the full height from the start, so the page doesn't move when the map arrives
    this.style.display = "block";
    this.style.minHeight = c.height || "400px";
    // The map only knows plain sizes and makes do with 400px otherwise, but it fills what it is given
    if (/^calc/.test(c.height)) this.style.height = c.height;
    this._ready = !wait && !!customElements.get("weather-radar-card");
    // Made once this is on the page, because the map has no insides to style before that
    if (this._ready) return this.connectedCallback();
    this._say("Loading the radar map…");
    // "wait" lets the rest of the page draw before the map starts downloading
    const ready = wait ? new Promise((go) => setTimeout(() => (window.requestIdleCallback || setTimeout)(go, { timeout: 2000 }), 600)) : null;
    Promise.all([customElements.whenDefined("weather-radar-card"), ready]).then(() => { this._ready = true; this.connectedCallback(); });
    setTimeout(() => this._explain(), 4000);
  }
  connectedCallback() { if (this._ready && !this._card && this.isConnected) this._make(); }
  _say(html) {
    this.innerHTML = `<ha-card style="box-sizing:border-box;height:100%;min-height:inherit;padding:16px;line-height:1.5;display:flex;align-items:center;justify-content:center;text-align:center;color:var(--secondary-text-color)"><span>${html}</span></ha-card>`;
  }
  async _explain() {
    if (this._card || !this._hass) return;
    // Still loading on a slow connection is not the same as not installed
    const files = await this._hass.callWS({ type: "lovelace/resources" }).catch(() => null);
    if (this._card || !files || files.some((f) => f.url.includes("weather-radar-card"))) return;
    this._say("The radar needs one more download. Open <b>Settings &gt; System &gt; Repairs</b> to add <b>Weather Radar Card</b> with one tap, then refresh this page.");
  }
  _make() {
    this._card = document.createElement("weather-radar-card");
    this._card.setConfig(this._config);
    if (this._hass) this._card.hass = this._hass;
    this.replaceChildren(this._card);
    this._clear();
    if (this._opens) this._cover();
  }
  /* An empty map is light gray, which glares in dark mode until the map has loaded. Let the card show through */
  _clear() {
    const root = this._card.shadowRoot;
    if (!root) return;
    const style = new CSSStyleSheet();
    style.replaceSync(".leaflet-container { background: transparent !important; }");
    root.adoptedStyleSheets = [...root.adoptedStyleSheets, style];
  }
  /* A tap anywhere on a small map opens the full one. The credits at the bottom stay clickable */
  _cover() {
    const link = document.createElement("a");
    link.href = this._opens;
    link.setAttribute("aria-label", "Open the full radar");
    link.style.cssText = "position:absolute;inset:0 0 34px;z-index:2;border-radius:12px";
    link.innerHTML = `<span style="position:absolute;top:10px;right:10px;padding:6px 12px;border-radius:16px;font-size:14px;background:var(--card-background-color);color:var(--primary-text-color);box-shadow:0 1px 3px rgba(0,0,0,.3)">Full radar</span>`;
    if (getComputedStyle(this).position === "static") this.style.position = "relative";
    this.append(link);
  }
  set hass(h) { this._hass = h; if (this._card) this._card.hass = h; }
  getCardSize() { return 9; }
  getGridOptions() { return { columns: "full", rows: "auto" }; }
}

/* ---------- The page: columns that stack on their own, so nothing leaves a hole ---------- */
let lastHeight = 0;
class WxPage extends HTMLElement {
  setConfig(c) {
    this._config = c;
    this._items = null;
    this._mode = null;
    // If the page is made anew, it starts as tall as it was, so the scroll position holds
    if (lastHeight) this.style.minHeight = `${lastHeight}px`;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>
      :host { display:block; box-sizing:border-box; padding:16px; }
      .all { max-width:1760px; margin:0 auto; display:grid; gap:16px;
        /* Home Assistant takes the borders off a card that fills a page. The cards in here are ordinary ones */
        --ha-card-border-radius:var(--restore-card-border-radius); --ha-card-border-width:var(--restore-card-border-width); --ha-card-box-shadow:var(--restore-card-box-shadow); }
      .cols { display:grid; gap:16px; } .col { display:flex; flex-direction:column; gap:16px; min-width:0; } .col:empty { display:none; }
      .two .cols { grid-template-columns:minmax(320px,2fr) minmax(0,3fr); } .three .cols { grid-template-columns:minmax(330px,1fr) minmax(0,1.8fr) minmax(330px,1fr); }
      .item { min-width:0; } .item[hidden] { display:none; }
      /* All columns end at the same height: the map or chart in them grows, or else the last card does */
      .grow { flex:1 0 auto; display:flex; flex-direction:column; } .grow > * { flex:1 0 auto; }
      .fill { position:relative; } .fill > * { position:absolute; inset:0; }
      h2 { font-size:16px; font-weight:500; margin:8px 0 -4px; color:var(--primary-text-color); } .below { display:grid; gap:16px; }
      .two .below { grid-template-columns:1fr 1fr; } .three .below { grid-template-columns:repeat(4,1fr); } .below > .item { min-width:0; }
      @media (max-width:600px) { :host { padding:8px; } .all, .cols, .col, .below { gap:8px; } }
    </style><div class="all"><div class="col top"></div><div class="cols"><div class="col" id="a"></div><div class="col" id="b"></div><div class="col" id="c"></div></div><h2></h2><div class="below"></div></div>`;
    this.shadowRoot.querySelector("h2").textContent = c.below_title || "";
    this._build();
  }
  async _build() {
    const config = this._config, helpers = await window.loadCardHelpers();
    if (config !== this._config) return;
    this._items = config.cards.map((entry) => {
      const box = document.createElement("div");
      box.className = entry.fill ? "item fill" : "item";
      if (entry.fill) box.style.minHeight = entry.fill;
      const make = () => {
        const card = helpers.createCardElement(entry.card);
        // A card that loads late asks to be made again
        card.addEventListener("ll-rebuild", (e) => { e.stopPropagation(); make(); }, { once: true });
        if (this._hass) card.hass = this._hass;
        item.card = card;
        box.replaceChildren(card);
      };
      const item = { ...entry, box, make, card: null };
      // A card that is not shown is not made, so a hidden map downloads nothing
      if (entry.when) box.hidden = true; else make();
      return item;
    });
    this._mode = null;
    this._show();
    this._place();
    setTimeout(() => { this.style.minHeight = ""; }, 1500);
  }
  /* Which card goes where: one column on phones, two on laptops, three on wall screens */
  _place() {
    const width = this.clientWidth;
    if (!this._items || !width) return;
    const mode = width < 760 ? "one" : width < 1240 ? "two" : "three";
    const bare = this._bare = this._config.radar_switch && this._hass?.states[this._config.radar_switch]?.state === "off";
    if (`${mode}${bare}` === this._mode) return;
    this._mode = `${mode}${bare}`;
    const $ = (s) => this.shadowRoot.querySelector(s);
    $(".all").className = `all ${mode}`;
    for (const item of this._items) {
      const col = item.at === "top" || item.at === "below" ? item.at : mode === "three" ? (bare && item.bare) || item.at : mode === "two" ? (bare && item.bare_two) || item.two || item.at : "a";
      const home = $(col.length > 1 ? `.${col}` : `#${col}`);
      if (item.box.parentNode !== home || home.lastChild !== item.box) home.append(item.box);
    }
    this._even();
  }
  _show() {
    let changed = false;
    for (const item of this._items || []) {
      if (!item.when) continue;
      const s = this._hass?.states[item.when.entity]?.state;
      if (item.card && (!s || s === "unavailable")) continue; // Home Assistant is restarting
      const hide = !("above" in item.when ? Number(s) > item.when.above : s === item.when.state);
      if (hide !== item.box.hidden) {
        item.box.hidden = hide;
        if (hide) { item.box.replaceChildren(); item.card = null; } else item.make();
        changed = true;
      }
    }
    if (changed) { this._place(); this._even(); }
  }
  _even() {
    for (const col of this.shadowRoot.querySelectorAll(".cols .col")) {
      const shown = [...col.children].filter((b) => !b.hidden), grow = shown.find((b) => b.classList.contains("fill")) || shown.at(-1);
      for (const b of col.children) b.classList.toggle("grow", b === grow);
    }
    const top = this.shadowRoot.querySelector(".top");
    top.style.display = [...top.children].some((b) => !b.hidden) ? "" : "none";
  }
  set hass(h) { this._hass = h; for (const i of this._items || []) if (i.card) i.card.hass = h; this._show(); }
  connectedCallback() { this._ro = new ResizeObserver(() => { this._place(); if (this._items) lastHeight = this.offsetHeight; }); this._ro.observe(this); }
  disconnectedCallback() { this._ro?.disconnect(); }
  getCardSize() { return 30; }
}

for (const [tag, cls, name] of [["wx-now-card", WxNow, "Weather: now"], ["wx-hourly-card", WxHourly, "Weather: next 24 hours"], ["wx-daily-card", WxDaily, "Weather: 10 days"],
  ["wx-lightning-card", WxLightning, "Weather: lightning"], ["wx-fire-card", WxFire, "Weather: fire danger"], ["wx-alerts-card", WxAlerts, "Weather: NWS alerts"], ["wx-radar-card", WxRadar, "Weather: radar"], ["wx-radar-link", WxRadarLink, "Weather: link to the radar"], ["wx-page", WxPage, "Weather: whole page"]]) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
  (window.customCards = window.customCards || []).push({ type: tag, name, description: "Part of the Ecowitt weather page" });
}

/* ---------- Staying put when the connection comes back ----------
   After every short break in the connection, Home Assistant loads the dashboard
   again and makes all cards anew: the map starts over and the page jumps to the
   top.  If nothing in this dashboard has changed, it keeps what is there.  If a
   later version works differently, it simply makes them anew again. */
customElements.whenDefined("ha-panel-lovelace").then(() => {
  const panel = customElements.get("ha-panel-lovelace").prototype, apply = panel._setLovelaceConfig;
  if (typeof apply !== "function") return;
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  panel._setLovelaceConfig = function (config, raw, mode) {
    const now = this.lovelace;
    try {
      if (this.panel?.url_path === "backyard-weather" && now && now.mode === mode && same(now.rawConfig, raw) && same(now.locale, this.hass.locale)) return undefined;
    } catch (e) { /* then the usual way */ }
    return apply.call(this, config, raw, mode);
  };
});

/* ---------- The Weather summary on Home Assistant's own Overview ----------
   Home Assistant has no setting for this, so the Overview's layout is adjusted
   after it is made.  If a later version works differently, its own summary
   simply stays. */
if (new URL(import.meta.url).searchParams.get("overview") === "1") {
  const mine = "weather.backyard";
  const swap = (part) => {
    if (Array.isArray(part)) return part.map(swap);
    if (!part || typeof part !== "object") return part;
    if (part.type === "tile" && String(part.entity).startsWith("weather.") && String(part.state_content) === "temperature,state") {
      return { ...part, entity: mine, state_content: ["temperature", "summary"], tap_action: { action: "navigate", navigation_path: "/backyard-weather/home" } };
    }
    const out = { ...part };
    for (const key of ["sections", "cards", "sidebar"]) if (out[key]) out[key] = swap(out[key]);
    return out;
  };
  customElements.whenDefined("home-overview-view-strategy").then(() => {
    const strategy = customElements.get("home-overview-view-strategy");
    const make = strategy.generate;
    if (typeof make !== "function") return;
    strategy.generate = async function (config, hass, ...rest) {
      const view = await make.call(this, config, hass, ...rest);
      try { return hass.states[mine] ? swap(view) : view; } catch (e) { return view; }
    };
  });
}
