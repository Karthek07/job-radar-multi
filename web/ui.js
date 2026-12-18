import { html, useState, useEffect } from "./vendor/preact-htm.js";

// ------------------------------------------------------------------ helpers

export const PIPE = ["applied", "interview", "offer", "rejected"];
export const LABEL = { saved: "Saved", applied: "Applied", interview: "Interview", offer: "Offer", rejected: "Rejected", hidden: "Not interested" };
export const scoreColor = (s) => (s >= 80 ? "var(--good)" : s >= 65 ? "var(--blue)" : s >= 50 ? "var(--warn)" : "var(--ink-3)");
export const clone = (o) => JSON.parse(JSON.stringify(o));
export const lines = (s) => (s || "").split("\n").map((x) => x.replace(/^\s*[•\-*]\s*/, "").trim()).filter(Boolean);
export const commas = (s) => (s || "").split(/,(?![^(]*\))|\n/).map((x) => x.trim()).filter(Boolean);

/** When a job was posted, in ms. A bare date ("2026-12-02", or midnight UTC, as most job boards send) is that day
 * in your own time zone, so a job posted "Dec 2" never shows up as Dec 1 in Toronto. */
export function postedAt(job, field = "posted") {
  const v = String(job[field] || "");
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:T00:00(?::00(?:\.0+)?)?(?:Z|[+-]00:?00)?)?$/.exec(v);
  if (m) return new Date(+m[1], +m[2] - 1, +m[3]).getTime();
  return Date.parse(v) || 0;
}

export function age(job) {
  const t = postedAt(job) || postedAt(job, "first_seen");
  if (!t) return "";
  const h = (Date.now() - t) / 36e5;
  return h < 1 ? "now" : h < 24 ? `${Math.floor(h)}h` : `${Math.floor(h / 24)}d`;
}
export const ageHours = (job) => { const t = postedAt(job); return t ? (Date.now() - t) / 36e5 : 1e9; };

/** Calendar days since posting in your time zone: 0 = today, 1 = yesterday... (999 when unknown). */
export function daysAgo(job, now = new Date()) {
  const t = postedAt(job);
  if (!t) return 999;
  const d = new Date(t);
  const a = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const b = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  return Math.max(0, Math.round((a - b) / 864e5));
}

/** "Posted" choices: within the last 24 hours (or today), today or yesterday, the last 7 days. */
export const POSTED = [["24h", "Last 24 hours"], ["2d", "Last 2 days"], ["7d", "Last 7 days"]];
export function postedWithin(job, key) {
  const h = ageHours(job), d = daysAgo(job);
  return key === "24h" ? h < 24 || d === 0 : key === "2d" ? h < 48 || d <= 1 : key === "7d" ? d <= 6 : true;
}

/** Heading for a day group: Today, Yesterday, Mon, Dec 1. */
export function dayLabel(job) {
  const d = daysAgo(job);
  if (d === 999) return "Date not given";
  if (d === 0) return "Today";
  if (d === 1) return "Yesterday";
  return new Date(postedAt(job)).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
}

export function store(key, val) { try { localStorage.setItem(key, JSON.stringify(val)); } catch {} }
export function restore(key, d) { try { return JSON.parse(localStorage.getItem(key) || "null") ?? d; } catch { return d; } }

export async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

/** Plain word for a 0–100 score, so a number never has to be decoded. */
export const fitWord = (s) => (s >= 80 ? "Strong" : s >= 65 ? "Good" : s >= 50 ? "Fair" : "Weak");

/** The job-fit ring with its name and a word under it. */
export function FitRing({ score }) {
  return html`<div class="fitring" title="Job fit: title, level, years asked, location and how recent the job is"><${Ring} score=${score} />
    <small>Job fit</small><b style=${`color:${scoreColor(score)}`}>${fitWord(score)}</b></div>`;
}

export function Ring({ score, big }) {
  return html`<div class=${"ring" + (big ? " big" : "")} style=${`--p:${score};--c:${scoreColor(score)}`} aria-label=${`Match score ${score} of 100`}><span>${score}</span></div>`;
}

export const ago = (t) => (age({ posted: t }) === "now" ? "just now" : age({ posted: t }) + " ago");
export const firstName = (resume) => ((resume?.contact?.name || "").trim().split(/\s+/)[0] || "");

/** Next automatic search: every 4 hours at the given minute past the hour (UTC hours 0,4,8,…). */
export function nextRun(minute) {
  const now = new Date();
  const t = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 0, minute, 0));
  while (t <= now) t.setUTCHours(t.getUTCHours() + 4);
  return t;
}
export const clock = (d) => d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export function untilText(d) {
  const m = Math.max(0, Math.round((d - Date.now()) / 60000));
  return m < 60 ? `in ${m} min` : `in ${Math.floor(m / 60)} h ${m % 60} min`;
}

/** Small radar with a turning sweep, used while a search runs. */
export function RadarPulse({ size = 44 }) {
  return html`<svg class="pulse" width=${size} height=${size} viewBox="0 0 100 100" aria-hidden="true">
    <circle cx="50" cy="50" r="46" fill="none" stroke="currentColor" stroke-opacity=".35" />
    <circle cx="50" cy="50" r="30" fill="none" stroke="currentColor" stroke-opacity=".25" />
    <circle cx="50" cy="50" r="14" fill="none" stroke="currentColor" stroke-opacity=".2" />
    <g class="pulse-sweep"><path d="M50 50 L50 4 A46 46 0 0 1 82.5 17.5 Z" fill="currentColor" fill-opacity=".35" /></g>
    <circle class="pulse-blip" cx="68" cy="34" r="4" fill="var(--amber)" />
    <circle class="pulse-blip b2" cx="34" cy="64" r="3.5" fill="var(--amber)" />
  </svg>`;
}

/** Only plain web links; anything else (javascript:, data:...) is dropped. */
export const safeUrl = (u) => (/^https?:\/\/\S+$/i.test(String(u || "").trim()) ? String(u).trim() : "");

// ---------------------------------------------------------------------------- remote / hybrid / on-site
// Same rules as engine/util.py (work_mode); the engine stamps job.work_mode, this covers jobs saved before that.
const HYBRID = /\bhybrid\b|\b(?:\d|one|two|three|four)\s*(?:-|to|or)?\s*(?:\d|two|three|four|five)?\s*days?\s*(?:a|per|each)?\s*(?:week\s*)?(?:in|at)\s*(?:the|our)?\s*(?:office|site)|\bin[- ]office\s+\d|\bpartially remote\b|\bremote\s*\/\s*(?:in[- ]office|on[- ]?site)\b|\bflex(?:ible)?\s+(?:work\s+)?(?:model|schedule)\b.{0,40}\boffice\b|\bmode\s*hybride\b|\bhybride\b/i;
const NOT_REMOTE = /\b(?:not|no|non)[- ](?:a\s+)?remote\b|\bremote\s+(?:work\s+)?(?:is\s+)?not\s+(?:available|possible|an option)\b|\b(?:fully|100%|5 days)\s+(?:in[- ]office|on[- ]?site)\b|\bon[- ]?site\s+only\b/i;
const REMOTE = /\b(?:fully|100%|completely|entirely)\s+remote\b|\bremote[- ](?:first|only|position|role|job|opportunity|based)\b|\bwork\s+(?:from\s+home|remotely)\b|\bwfh\b|\btélétravail\b|^remote\b|\(remote\)|\bremote\s*[-–,|]\s|\bremote$/i;

export const WORK_MODES = [["remote", "Remote"], ["hybrid", "Hybrid"], ["onsite", "On-site"]];
export const MODE_LABEL = Object.fromEntries(WORK_MODES);

/** "remote" | "hybrid" | "onsite" */
export function workMode(j) {
  if (j.work_mode) return j.work_mode;
  const head = `${j.title || ""} | ${j.location || ""}`;
  const text = String(j.description || "").slice(0, 8000);
  if (HYBRID.test(head)) return "hybrid";
  if (/\bremote\b/i.test(head) && !NOT_REMOTE.test(head)) return HYBRID.test(text) ? "hybrid" : "remote";
  if (NOT_REMOTE.test(head)) return "onsite";
  if (HYBRID.test(text)) return "hybrid";
  if (j.remote) return "remote";
  if (REMOTE.test(text) && !NOT_REMOTE.test(text)) return "remote";
  return "onsite";
}
