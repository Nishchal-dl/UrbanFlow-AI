// Pure dashboard logic (no DOM). Hours are naive NYC wall-clock ISO strings; we do
// arithmetic on them as if UTC so DST never shifts a label.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.Logic = factory();
})(typeof self !== "undefined" ? self : this, function () {
  const HOUR = 3600e3;
  const ms = (s) => Date.parse(s + "Z");
  const iso = (t) => new Date(t).toISOString().slice(0, 19);

  function plusHours(s, h) { return iso(ms(s) + h * HOUR); }

  function indexOfHour(hours, s) { return hours.indexOf(s); }

  // Trust note for the forecast of T+1 given a selected hour T. `hasForecast` is false
  // for seed hours with no one-step forecast (the first week lacks t-168 history).
  function trustNote(selected, meta, hasForecast = true) {
    const t1 = ms(selected) + HOUR, cut = ms(meta.seed_cutoff);
    const horizon = cut + meta.trust_horizon_hours * HOUR;
    const label = iso(t1).replace("T", " ").slice(0, 16);
    if (t1 <= cut && !hasForecast)
      return { kind: "none", warn: false,
               text: `${label}: no forecast for this hour (the seed's first week has no t-168 history).` };
    if (t1 <= cut)
      return { kind: "forecast", warn: false,
               text: `${label}: model forecast from real observed history.` };
    const h = Math.round((t1 - cut) / HOUR);
    if (t1 <= horizon)
      return { kind: "within", warn: false,
               text: `${label}: projection, ${h} h past the seed cutoff (within the ${meta.trust_horizon_hours} h trust horizon).` };
    return { kind: "beyond", warn: true,
             text: `${label}: projection ${h} h past the seed cutoff, beyond the ${meta.trust_horizon_hours} h trust horizon. Treat as indicative only.` };
  }

  // [lo, hi) index window of width `span` (0 = all) with ~60% history before `sel`.
  function windowAround(sel, span, n) {
    if (!span || span >= n) return [0, n];
    let lo = Math.round(sel - span * 0.6);
    lo = Math.max(0, Math.min(lo, n - span));
    return [lo, lo + span];
  }

  function needsRefetch(prev, next) { return !prev || prev.projection_end !== next.projection_end; }

  return { plusHours, indexOfHour, trustNote, windowAround, needsRefetch };
});
