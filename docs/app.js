"use strict";

const byId = id => document.getElementById(id);
const numbers = new Intl.NumberFormat("en-US");
const dateFormat = new Intl.DateTimeFormat("en-US", { dateStyle: "long", timeZone: "UTC" });
let study;
let series = [];
let selectedYear;
let minute = 20;
let band = "all";
let comebacks = false;

function dateLabel(iso) {
  return dateFormat.format(new Date(iso.slice(0, 10) + "T00:00:00Z"));
}

function percentage(wins, n) {
  return n ? (100 * wins / n).toFixed(1) + "%" : "—";
}

function tag(name, content) {
  const item = document.createElement(name);
  item.textContent = content;
  return item;
}

function svgTag(name, attrs, content) {
  const item = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, val] of Object.entries(attrs)) item.setAttribute(key, val);
  if (content !== undefined) item.textContent = content;
  return item;
}

async function getData(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(url + " could not be loaded");
  return response.json();
}

function resultText(row) {
  if (!row.n) return "No qualifying matches";
  return percentage(row.wins, row.n) + " · " + numbers.format(row.wins) + " wins in " +
    numbers.format(row.n) + " matches";
}

function mixEnabled() { return band === "all" && byId("mix").checked; }

function fixedMixValue(year) {
  const rate = study.standardized?.find(r => r.year === year && r.minute === minute)?.rate;
  return comebacks && Number.isFinite(rate) ? 1 - rate : rate;
}

function selectYear(year, focus = false) {
  const row = series.find(s => s.year === year);
  if (!row || !row.n) return;
  selectedYear = year;
  const points = byId("plot").querySelectorAll(".year-target");
  for (const point of points) {
    const chosen = Number(point.dataset.year) === year;
    point.setAttribute("tabindex", chosen ? "0" : "-1");
    point.setAttribute("aria-pressed", String(chosen));
    point.querySelector(".marker").classList.toggle("active-marker", chosen);
    point.querySelector(".guide").setAttribute("visibility", chosen ? "visible" : "hidden");
    if (chosen && focus) point.focus();
  }
  byId("point-year").textContent = String(year);
  const adjusted = mixEnabled() ? fixedMixValue(year) : null;
  byId("point-stats").textContent = resultText(row) +
    (Number.isFinite(adjusted) ? " · Fixed mix " + percentage(adjusted, 1) : "");
}

function draw() {
  const plot = byId("plot");
  if (!series.length || plot.clientWidth === 0) return;
  const width = plot.clientWidth;
  const small = width < 430;
  const height = small ? 198 : 224;
  const left = small ? 38 : 45;
  const right = width - (small ? 19 : 23);
  const top = 22;
  const bottom = height - 30;
  const present = series.filter(s => s.n);
  const minimum = Math.min(40, ...present.map(s => Math.floor(10 * s.wins / s.n) * 10));
  const x = year => left + (year - series[0].year) / Math.max(1, series.at(-1).year - series[0].year) * (right - left);
  const y = value => bottom - (value - minimum) / (100 - minimum) * (bottom - top);
  const svg = svgTag("svg", { viewBox: "0 0 " + width + " " + height, role: "group",
    "aria-label": "Yearly win rate for teams " + (comebacks ? "behind" : "ahead") + " at " + minute + " minutes. Use the left and right arrow keys to select a year." });
  for (let tick = minimum; tick <= 100; tick += 10) {
    if (minimum < 30 && tick % 20 !== 0 && tick !== 50) continue;
    svg.append(svgTag("line", { x1: left, x2: right, y1: y(tick), y2: y(tick),
      class: tick === 50 ? "baseline" : "grid-line" }));
    svg.append(svgTag("text", { x: left - 6, y: y(tick) + 4, class: "tick", "text-anchor": "end" }, tick + "%"));
  }
  for (const [i, row] of series.entries()) {
    if (small && i % 2 && i !== series.length - 1) continue;
    svg.append(svgTag("text", { x: x(row.year), y: bottom + 20, class: "tick",
      "text-anchor": "middle" }, row.year));
  }
  // Interrupt the line whenever an annual group has no observations.
  let path = "";
  let hasPrevious = false;
  for (const row of series) {
    if (!row.n) { hasPrevious = false; continue; }
    path += (hasPrevious ? " L " : " M ") + x(row.year) + " " + y(100 * row.wins / row.n);
    hasPrevious = true;
  }
  if (path) svg.append(svgTag("path", { d: path, class: "trend-line" }));
  if (mixEnabled()) {
    let adjustedPath = "";
    let contiguous = false;
    for (const row of series) {
      const rate = fixedMixValue(row.year);
      if (!Number.isFinite(rate)) { contiguous = false; continue; }
      adjustedPath += (contiguous ? " L " : " M ") + x(row.year) + " " + y(100 * rate);
      contiguous = true;
    }
    if (adjustedPath) svg.append(svgTag("path", { d: adjustedPath, class: "mix-line" }));
  }
  for (const [i, row] of present.entries()) {
    const px = x(row.year);
    const py = y(100 * row.wins / row.n);
    const element = svgTag("g", { role: "button", "data-year": row.year, class: "year-target",
      "aria-label": row.year + ". " + resultText(row) });
    element.append(
      svgTag("line", { x1: px, x2: px, y1: py + 4, y2: bottom, visibility: "hidden", class: "guide" }),
      svgTag("circle", { cx: px, cy: py, r: 4.7, class: "marker" }),
      svgTag("circle", { cx: px, cy: py, r: small ? 10 : 14, fill: "transparent", class: "hit" })
    );
    element.addEventListener("click", () => selectYear(row.year));
    element.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse") selectYear(row.year);
    });
    element.addEventListener("keydown", event => {
      const position = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: present.length - 1 };
      if (event.key in position) {
        event.preventDefault();
        selectYear(present[Math.max(0, Math.min(present.length - 1, position[event.key]))].year, true);
      } else if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectYear(row.year);
      }
    });
    svg.append(element);
  }
  plot.replaceChildren(svg);
  if (present.length) {
    const chosen = present.find(s => s.year === selectedYear) || present.at(-1);
    selectYear(chosen.year);
  } else {
    byId("point-year").textContent = "";
    byId("point-stats").textContent = "No qualifying matches for these filters.";
  }
}

function refresh() {
  minute = Number(document.querySelector("input[name=minute]:checked").value);
  band = byId("band").value;
  comebacks = byId("outcome").value === "comeback";
  const group = comebacks ? "team behind" : "team ahead";
  const metric = comebacks ? "Comeback rate" : "Win rate";
  const results = study.rows.filter(r => r.minute === minute && r.band === band)
    .map(r => comebacks ? {...r, wins: r.n - r.wins} : r);
  series = study.years.map(year => results.find(r => r.year === year) || { year, n: 0, wins: 0 });
  const overall = results.find(r => r.year === 0) ||
    series.reduce((a,r) => ({ n: a.n + r.n, wins: a.wins + r.wins }), {n: 0, wins: 0});
  byId("mix-control").hidden = band !== "all" || !study.standardized?.length;
  byId("mix-key").hidden = !mixEnabled();
  byId("mix-column").hidden = !mixEnabled();
  byId("rate").textContent = percentage(overall.wins, overall.n);
  byId("overall-title").textContent = metric + " across all years";
  byId("trend-title").textContent = metric + " by year";
  byId("wins-column").textContent = comebacks ? "Comeback wins" : "Leader wins";
  byId("denominator").textContent = overall.n ? "The " + group + " won " + numbers.format(overall.wins) +
    " of " + numbers.format(overall.n) + " qualifying matches." : "No games in this selection.";
  const observed = series.filter(r => r.n);
  const ordered = observed.slice().sort((a,b) => a.wins/a.n - b.wins/b.n);
  if (ordered.length > 1) {
    const low = ordered[0], high = ordered.at(-1);
    byId("annual-summary").textContent = "At " + minute + " minutes, the yearly " + metric.toLowerCase() + " ranged from " +
      percentage(low.wins, low.n) + " in " + low.year + " to " + percentage(high.wins, high.n) + " in " + high.year + ".";
  } else {
    byId("annual-summary").textContent = "Choose when to measure the lead and how far apart the teams were.";
  }
  const majority = observed.filter(r => r.wins > r.n/2);
  byId("frequency").textContent = observed.length ?
    "The " + group + " won more often than it lost in " + (majority.length === observed.length ? "all " + observed.length :
      majority.length + " of " + observed.length) + " sampled years." : "";
  const bandName = byId("band").selectedOptions[0].textContent;
  byId("table-caption").textContent = metric + " by year at " + minute + " minutes, " + bandName;
  byId("year-table").replaceChildren(...series.map(row => {
    const tr = document.createElement("tr");
    const head = tag("th", row.year);
    head.scope = "row";
    tr.append(head, tag("td", numbers.format(row.n)), tag("td", numbers.format(row.wins)),
      tag("td", percentage(row.wins, row.n)));
    if (mixEnabled()) {
      const rate = fixedMixValue(row.year);
      tr.append(tag("td", Number.isFinite(rate) ? percentage(rate, 1) : "—"));
    }
    return tr;
  }));
  draw();
}

function initialize(data) {
  study = data;
  byId("band").replaceChildren(...data.bands.filter(b => b.id !== "standardized").map(b => new Option(b.label,b.id)));
  byId("band").value = "all";
  const note = "Select a point to see its match count. The dashed line marks a 50% win rate.";
  byId("year-note").textContent = note + " The 2026 sample runs through " + dateLabel(data.lastDate) + ".";
  byId("controls").addEventListener("change", refresh);
  byId("controls").addEventListener("submit", e => e.preventDefault());
  refresh();
  if ("ResizeObserver" in window) {
    let lastWidth = byId("plot").clientWidth;
    new ResizeObserver(() => {
      const width = byId("plot").clientWidth;
      if (width !== lastWidth) { lastWidth = width; draw(); }
    }).observe(byId("plot"));
  } else window.addEventListener("resize", draw);
}

function showDraft(d) {
  byId("draft-copy").textContent = "On " + numbers.format(d.testN) + " later matches from " +
    dateLabel(d.testStart) + " through " + dateLabel(d.testEnd) +
    ", compare a forecast based on both teams’ past results with a forecast that also uses the heroes they picked.";
  const rows = [["Team ratings", d.baselineBrier], ["Team ratings and hero picks", d.draftBrier]];
  for (const [name, score] of rows) {
    const tr = document.createElement("tr");
    tr.append(tag("td", name), tag("td", score.toFixed(5)));
    byId("draft-table").append(tr);
  }
  const crossesZero = d.deltaCI[0] <= 0 && d.deltaCI[1] >= 0;
  byId("draft-note").textContent = "Lower Brier scores mean more accurate probabilities. " +
    (crossesZero ? "The difference was small. A 95% interval resampling whole weeks includes zero." :
      "The 95% interval for the score difference resamples whole calendar weeks.");
  byId("draft").hidden = false;
}

function showScheduling(data) {
  if (!Number.isInteger(data.all.overTwoHours)) throw new Error("Scheduling comparison unavailable");
  const picker = byId("schedule-period");
  for (const year of Object.keys(data.years)) {
    picker.add(new Option(year === "2026" ? "2026 through Sep 13" : year, year));
  }
  function update() {
    const row = picker.value === "all" ? data.all : data.years[picker.value];
    const forecastOver = row.n - row.forecastFit;
    const difference = row.overTwoHours - forecastOver;
    byId("schedule-difference").textContent = numbers.format(Math.abs(difference));
    byId("schedule-direction").textContent = (difference >= 0 ? "fewer" : "more") +
      " series would have run over with the second plan";
    byId("schedule-count").textContent = numbers.format(row.n) + " series tested";
    byId("forecast-minutes").textContent = Math.round(row.forecastMinutes) + " minutes";
    byId("fixed-over").textContent = numbers.format(row.overTwoHours);
    byId("forecast-over").textContent = numbers.format(forecastOver);
    const barMax = Math.max(row.overTwoHours, forecastOver, 1);
    byId("fixed-bar").max = byId("forecast-bar").max = barMax;
    byId("fixed-bar").value = row.overTwoHours;
    byId("forecast-bar").value = forecastOver;
  }
  picker.addEventListener("change", update);
  update();
  byId("schedule-filter").hidden = false;
}

function revealLinkedDetails() {
  const target = byId(window.location.hash.slice(1));
  if (target instanceof HTMLDetailsElement) target.open = true;
}
window.addEventListener("hashchange", revealLinkedDetails);
revealLinkedDetails();

getData("data/scheduling.json?v=2").then(showScheduling).catch(() => {
  // The complete test-period comparison is already rendered in the HTML.
  byId("schedule-filter").hidden = true;
});
getData("data/gold.json").then(initialize).catch(() => {
  byId("error").textContent = "The match data could not be loaded. Reload the page or open the yearly CSV below.";
  byId("error").hidden = false;
  byId("denominator").textContent = "Match counts unavailable.";
});
getData("data/draft.json").then(showDraft).catch(() => {
  byId("draft").hidden = true;
});
