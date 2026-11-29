/* global Chart, Logic */
const $ = (id) => document.getElementById(id);
const S = { meta: null, series: null, baseline: null, sel: 0, span: 48, chart: null };
const C = { navy: "#13294B", teal: "#0E7C7B", amber: "#B45309", base: "#8A97A8", muted: "#526073", hair: "#E6ECF2" };
const MONO = "'IBM Plex Mono', ui-monospace, monospace";

const getJSON = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); };
const fmt = (s) => s.replace("T", " ").slice(0, 16);
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const nice = (s) => `${MON[+s.slice(5, 7) - 1]} ${+s.slice(8, 10)}, ${s.slice(11, 16)}`;
const num = (v) => (v == null ? "—" : Math.round(v).toLocaleString("en-US"));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// Inline marker plugin: seed cutoff (solid), trust horizon (dashed amber + shading beyond), selected hour.
const markers = {
  id: "markers",
  afterDatasetsDraw(chart) {
    if (!S.meta || !S.series) return;
    const { ctx, chartArea: a, scales: { x } } = chart;
    const hrs = S.series.hours;
    const px = (s) => { const i = Logic.indexOfHour(hrs, s); return i < 0 ? null : x.getPixelForValue(i); };
    // Each marker labels its own row so labels never overlap when markers coincide.
    const line = (xp, color, dash, label, row, alpha = 1) => {
      if (xp == null || xp < a.left || xp > a.right) return;
      ctx.save(); ctx.globalAlpha = alpha; ctx.strokeStyle = color; ctx.setLineDash(dash); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(xp, a.top); ctx.lineTo(xp, a.bottom); ctx.stroke();
      ctx.globalAlpha = 1; ctx.setLineDash([]);
      if (label) {
        ctx.font = `11px ${MONO}`;
        const w = ctx.measureText(label).width, y = a.top + 11 + row * 14;
        const lx = xp + 5 + w > a.right ? xp - 5 - w : xp + 5; // flip left near the right edge
        ctx.fillStyle = "rgba(255,255,255,0.9)"; ctx.fillRect(lx - 2, y - 10, w + 4, 13);
        ctx.fillStyle = color; ctx.fillText(label, lx, y);
      }
      ctx.restore();
    };
    const hz = px(Logic.plusHours(S.meta.seed_cutoff, S.meta.trust_horizon_hours));
    if (hz != null && hz < a.right) {
      ctx.save(); ctx.fillStyle = "rgba(180,83,9,0.06)";
      const l = Math.max(hz, a.left); ctx.fillRect(l, a.top, a.right - l, a.bottom - a.top); ctx.restore();
    }
    line(px(S.meta.seed_cutoff), C.navy, [], "data ends", 0);
    line(hz, C.amber, [5, 4], "trust horizon", 1);
    // Selected hour: faint guide plus ring markers on each series.
    const sx = x.getPixelForValue(S.sel);
    line(sx, C.navy, [], null, 0, 0.3);
    if (sx >= a.left && sx <= a.right) {
      for (const ds of chart.data.datasets) {
        const v = ds.data[S.sel]; if (v == null) continue;
        ctx.save(); ctx.beginPath(); ctx.arc(sx, chart.scales.y.getPixelForValue(v), 4, 0, 2 * Math.PI);
        ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = ds.borderColor; ctx.stroke(); ctx.restore();
      }
    }
  },
};

// Start the projection line at the cutoff actual so it joins the actual line without a gap.
function joinedProjection() {
  const p = S.series.projection.slice();
  const i = Logic.indexOfHour(S.series.hours, S.meta.seed_cutoff);
  if (i >= 0) p[i] = S.series.actual[i];
  return p;
}

function datasets() {
  const d = [];
  if ($("baseline").checked && S.baseline)
    d.push({ label: "Baseline (avg Apr–Sep 2026)", data: S.baseline, borderColor: C.base, borderDash: [2, 3], borderWidth: 1.5 });
  d.push(
    { label: "forecast", data: S.series.forecast, borderColor: C.teal, borderWidth: 1.75 },
    { label: "actual", data: S.series.actual, borderColor: C.navy, borderWidth: 2 },
    { label: "projection", data: joinedProjection(), borderColor: C.amber, borderWidth: 2, borderDash: [6, 3] },
  );
  return d.map((x) => ({ ...x, pointRadius: 0, pointHoverRadius: 0, spanGaps: false, borderJoinStyle: "round" }));
}

function render() {
  const hrs = S.series.hours;
  const [lo, hi] = Logic.windowAround(S.sel, S.span, hrs.length);
  $("legend-base").hidden = !$("baseline").checked;
  $("chart-title").textContent = `Pickups per hour, ${nice(hrs[lo])} to ${nice(hrs[hi - 1])}`;
  if (!S.chart) {
    const tick = { color: C.muted, font: { family: MONO, size: 11 } };
    S.chart = new Chart($("chart"), {
      type: "line", plugins: [markers],
      data: { labels: hrs.map(fmt), datasets: datasets() },
      options: {
        animation: false, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        scales: {
          x: { grid: { display: false }, border: { color: C.navy }, ticks: { ...tick, maxTicksLimit: 8, maxRotation: 0,
                 callback(v) { const s = hrs[v]; return s.slice(11, 13) === "00" ? nice(s).split(",")[0] : s.slice(11, 16); } } },
          y: { beginAtZero: true, grid: { color: C.hair }, border: { display: false },
               ticks: { ...tick, maxTicksLimit: 5, callback: (v) => (v >= 1000 ? `${v / 1000}k` : v) } },
        },
        onClick: (e) => { const i = Math.round(S.chart.scales.x.getValueForPixel(e.x)); if (i >= 0) select(i); },
      },
    });
  } else {
    S.chart.data.labels = hrs.map(fmt);
    S.chart.data.datasets = datasets();
  }
  S.chart.options.scales.x.min = lo;
  S.chart.options.scales.x.max = hi - 1;
  S.chart.update("none");
}

function readout() {
  const i = S.sel, s = S.series, b = S.baseline;
  const part = (l, v, c) => (v == null ? "" : `<span><span class="l">${l}</span> <span${c ? ` style="color:${c}"` : ""}>${num(v)}</span></span>`);
  $("caption").innerHTML = `<b>${nice(s.hours[i])}</b>` + part("actual", s.actual[i]) + part("forecast", s.forecast[i], C.teal) +
    part("projection", s.projection[i], C.amber) + ($("baseline").checked && b ? part("baseline", b[i]) : "");
}

function kpis() {
  const s = S.series, m = S.meta, b = S.baseline, t1 = S.sel + 1, h1 = s.hours[t1];
  const c = Logic.indexOfHour(s.hours, m.seed_cutoff);
  const v1 = s.forecast[t1] ?? s.projection[t1];
  $("k1l").textContent = `Next hour, ${nice(h1)}`;
  $("k1v").textContent = num(v1);
  if (v1 != null && b && b[t1]) {
    const d = (v1 - b[t1]) / b[t1] * 100;
    $("k1s").textContent = `${Math.abs(d).toFixed(1)}% ${d < 0 ? "under" : "over"} the ${num(b[t1])} baseline`;
  } else $("k1s").textContent = v1 == null ? "No forecast for this hour" : "";
  if (c >= 0) {
    const a = s.actual[c], f = s.forecast[c];
    $("k2l").textContent = `Last observed, ${nice(s.hours[c])}`;
    $("k2v").textContent = num(a);
    if (f != null && a) {
      const d = (f - a) / a * 100;
      $("k2s").innerHTML = `Model said ${num(f)} — <span class="amber">${Math.abs(d).toFixed(1)}% ${d < 0 ? "low" : "high"}</span>`;
    }
    let err = 0, tot = 0, n = 0;
    for (let k = Math.max(0, c - 29); k <= c; k++) {
      if (s.actual[k] == null || s.forecast[k] == null) continue;
      err += Math.abs(s.actual[k] - s.forecast[k]); tot += s.actual[k]; n++;
    }
    $("k3v").textContent = n && tot ? `${(err / tot * 100).toFixed(1)}%` : "—";
    $("k3s").textContent = n ? `Weighted; off by ${num(err / n)} pickups an hour on average` : "No overlapping hours";
  }
  const H = m.trust_horizon_hours, into = Math.round((Date.parse(h1 + "Z") - Date.parse(m.seed_cutoff + "Z")) / 3600e3);
  if (into <= 0) { $("k4v").innerHTML = `0<small> / ${H} h</small>`; $("k4s").textContent = "Inside observed history"; }
  else {
    $("k4v").innerHTML = `${into}<small> / ${H} h</small>`;
    $("k4s").textContent = into <= H ? "Within the trust horizon" : "Beyond the horizon — indicative only";
  }
}

let hotspotReq = 0;
async function select(i) {
  const hrs = S.series.hours;
  S.sel = Math.max(0, Math.min(i, hrs.length - 2)); // T+1 must exist in the window
  $("slider").value = S.sel;
  const t = hrs[S.sel];
  const note = Logic.trustNote(t, S.meta, S.series.forecast[S.sel + 1] != null);
  $("trust").textContent = note.text;
  $("trust").className = note.warn ? "warn" : "";
  readout(); kpis(); render();
  const t1 = Logic.plusHours(t, 1);
  const req = ++hotspotReq;
  try {
    const rows = await getJSON(`/api/hotspots?hour=${encodeURIComponent(t)}&n=10`);
    if (req !== hotspotReq) return;
    const kind = rows[0] ? rows[0].kind : "forecast";
    $("hot-when").textContent = `${kind === "projection" ? "projected" : "forecast"}, ${nice(t1)}`;
    $("hot-when").className = `mono ${kind === "projection" ? "amber" : ""}`;
    if (!rows.length) { $("hotspots").innerHTML = `<li class="empty">No forecast for this hour (the seed's first week has no t-168 history).</li>`; return; }
    const max = rows[0].value || 1;
    $("hotspots").innerHTML = rows.map((r, k) =>
      `<li><span class="rank">${k + 1}</span><div class="name"><b>${esc(r.zone_name)}</b> <span>${esc(r.borough)}</span></div>` +
      `<div class="val">${r.value.toFixed(1)}</div><div class="bar ${r.kind}"><div style="width:${Math.round(r.value / max * 100)}%"></div></div></li>`).join("");
  } catch (e) {
    if (req === hotspotReq) $("hotspots").innerHTML = `<li class="empty">${esc(e.message)}</li>`;
  }
}

async function loadSeries() {
  const sel = $("zone");
  const z = encodeURIComponent(sel.value);
  $("zone-title").textContent = sel.value === "all" ? "All 50 modeled zones" : sel.selectedOptions[0].dataset.name;
  const keep = S.series ? S.series.hours[S.sel] : null;
  const [series, base] = await Promise.all([getJSON(`/api/series?zone=${z}`), getJSON(`/api/baseline?zone=${z}`)]);
  S.series = series; S.baseline = base.baseline;
  $("slider").max = series.hours.length - 2;
  let i = keep ? Logic.indexOfHour(series.hours, keep) : -1;
  if (i < 0) i = Logic.indexOfHour(series.hours, S.meta.seed_cutoff); // default: T+1 is first projected hour
  await select(i);
}

function status() {
  const m = S.meta;
  $("subtitle").textContent = `Pickups per hour. Data ends ${nice(m.seed_cutoff)}; everything after is projected.`;
  $("status").hidden = true;
}

// Footer stays hidden unless loading or polling fails.
function fail(msg) {
  $("status").textContent = msg;
  $("status").hidden = false;
}

async function poll() {
  try {
    const m = await getJSON("/api/meta");
    const refetch = Logic.needsRefetch(S.meta, m);
    S.meta = m; status();
    if (refetch) await loadSeries();
  } catch (e) { fail(`Polling failed: ${e.message}`); }
}

async function init() {
  S.meta = await getJSON("/api/meta");
  for (const z of S.meta.zones) {
    const o = new Option(`${z.name} · ${z.borough}`, z.id); o.dataset.name = z.name; $("zone").add(o);
  }
  status();
  await loadSeries();
  $("zone").onchange = loadSeries;
  $("baseline").onchange = () => { readout(); render(); };
  $("slider").oninput = (e) => select(+e.target.value);
  for (const b of $("ranges").querySelectorAll("button")) b.onclick = () => {
    $("ranges").querySelectorAll("button").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
    S.span = +b.dataset.h; render();
  };
  setInterval(poll, 60e3);
}

init().catch((e) => fail(`Failed to load: ${e.message}`));
