/* global Chart, Logic */
const $ = (id) => document.getElementById(id);
const S = { meta: null, series: null, baseline: null, sel: 0, span: 48, chart: null };

const getJSON = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); };
const fmt = (s) => s.replace("T", " ").slice(0, 16);

// Inline marker plugin: seed cutoff (solid), trust horizon (dashed amber + shading beyond), selected hour.
const markers = {
  id: "markers",
  afterDatasetsDraw(chart) {
    if (!S.meta || !S.series) return;
    const { ctx, chartArea: a, scales: { x } } = chart;
    const hrs = S.series.hours;
    const px = (s) => { const i = Logic.indexOfHour(hrs, s); return i < 0 ? null : x.getPixelForValue(i); };
    // Each marker labels its own row so labels never overlap when markers coincide.
    const line = (xp, color, dash, label, row) => {
      if (xp == null || xp < a.left || xp > a.right) return;
      ctx.save(); ctx.strokeStyle = color; ctx.setLineDash(dash); ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(xp, a.top); ctx.lineTo(xp, a.bottom); ctx.stroke();
      ctx.setLineDash([]); ctx.font = "11px system-ui";
      const w = ctx.measureText(label).width, y = a.top + 11 + row * 14;
      const lx = xp + 3 + w > a.right ? xp - 3 - w : xp + 3; // flip left near the right edge
      ctx.fillStyle = "rgba(255,255,255,0.85)"; ctx.fillRect(lx - 1, y - 10, w + 2, 13);
      ctx.fillStyle = color; ctx.fillText(label, lx, y);
      ctx.restore();
    };
    const hz = px(Logic.plusHours(S.meta.seed_cutoff, S.meta.trust_horizon_hours));
    if (hz != null && hz < a.right) {
      ctx.save(); ctx.fillStyle = "rgba(217,119,6,0.08)";
      const l = Math.max(hz, a.left); ctx.fillRect(l, a.top, a.right - l, a.bottom - a.top); ctx.restore();
    }
    line(px(S.meta.seed_cutoff), "#1f2328", [], "seed cutoff", 0);
    line(hz, "#d97706", [5, 4], "trust horizon", 1);
    line(x.getPixelForValue(S.sel), "#7c3aed", [2, 2], "selected", 2);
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
  const d = [
    { label: "actual", data: S.series.actual, borderColor: "#1f2328" },
    { label: "forecast", data: S.series.forecast, borderColor: "#2563eb" },
    { label: "projection", data: joinedProjection(), borderColor: "#d97706" },
  ];
  if ($("baseline").checked && S.baseline)
    d.push({ label: "Baseline (avg Apr–Sep 2026)", data: S.baseline, borderColor: "#8c959f", borderDash: [5, 4] });
  return d.map((x) => ({ ...x, pointRadius: 0, borderWidth: 1.5, spanGaps: false }));
}

function render() {
  const hrs = S.series.hours;
  const [lo, hi] = Logic.windowAround(S.sel, S.span, hrs.length);
  if (!S.chart) {
    S.chart = new Chart($("chart"), {
      type: "line", plugins: [markers],
      data: { labels: hrs.map(fmt), datasets: datasets() },
      options: {
        animation: false, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        scales: { x: { ticks: { maxTicksLimit: 10, maxRotation: 0 } }, y: { beginAtZero: true } },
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

let hotspotReq = 0;
async function select(i) {
  const hrs = S.series.hours;
  S.sel = Math.max(0, Math.min(i, hrs.length - 2)); // T+1 must exist in the window
  $("slider").value = S.sel;
  const t = hrs[S.sel];
  $("caption").textContent = `Selected hour ${fmt(t)} → forecast for T+1 (${fmt(Logic.plusHours(t, 1))})`;
  const note = Logic.trustNote(t, S.meta, S.series.forecast[S.sel + 1] != null);
  $("trust").textContent = note.text;
  $("trust").className = note.warn ? "warn" : "";
  render();
  const req = ++hotspotReq;
  try {
    const rows = await getJSON(`/api/hotspots?hour=${encodeURIComponent(t)}&n=10`);
    if (req !== hotspotReq) return;
    if (!rows.length) { $("hotspots").innerHTML = `<tr><td colspan="4">No forecast for this hour (the seed's first week has no t-168 history).</td></tr>`; return; }
    $("hotspots").innerHTML = rows.map((r, k) =>
      `<tr><td>${k + 1}</td><td>${r.zone_name} <span class="muted">${r.borough}</span></td>` +
      `<td class="num">${r.value.toFixed(1)}</td><td><span class="badge ${r.kind}">${r.kind}</span></td></tr>`).join("");
  } catch (e) {
    if (req === hotspotReq) $("hotspots").innerHTML = `<tr><td colspan="4">${e.message}</td></tr>`;
  }
}

async function loadSeries() {
  const z = encodeURIComponent($("zone").value);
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
  $("status").textContent = `Seed cutoff ${fmt(m.seed_cutoff)} · projection end ${fmt(m.projection_end)} · ` +
    `polling /api/meta every 60 s (last ${fmt(m.server_time)} ${m.timezone}) · seed built ${m.seed_file.generated_at || "?"}`;
}

async function poll() {
  try {
    const m = await getJSON("/api/meta");
    const refetch = Logic.needsRefetch(S.meta, m);
    S.meta = m; status();
    if (refetch) await loadSeries();
  } catch (e) { $("status").textContent = `Polling failed: ${e.message}`; }
}

async function init() {
  S.meta = await getJSON("/api/meta");
  for (const z of S.meta.zones) $("zone").add(new Option(`${z.name} (${z.borough})`, z.id));
  status();
  await loadSeries();
  $("zone").onchange = loadSeries;
  $("baseline").onchange = render;
  $("slider").oninput = (e) => select(+e.target.value);
  for (const b of $("ranges").querySelectorAll("button")) b.onclick = () => {
    $("ranges").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    S.span = +b.dataset.h; render();
  };
  setInterval(poll, 60e3);
}

init().catch((e) => { $("status").textContent = `Failed to load: ${e.message}`; });
