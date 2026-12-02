"use strict";

const byId = id => document.getElementById(id);
const numbers = new Intl.NumberFormat("en-US");
const dateFormat = new Intl.DateTimeFormat("en-US", { dateStyle: "long", timeZone: "UTC" });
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

function revealLinkedDetails() {
  const id = window.location.hash.slice(1);
  const replacements = {
    scheduling: "ti-comebacks", "time-budget": "ti-comebacks", "scheduling-method": "ti-comebacks",
    "match-trends": "prize-pool", sponsorship: "annual-trends", method: "annual-trends",
    "duplicate-check": "annual-counts", "annual-method": "annual-counts", draft: "draft-order",
    "replay-check": "ti-comebacks", "recovered-games": "ti-comebacks"
  };
  const replacement = Object.hasOwn(replacements, id) ? replacements[id] : null;
  const target = byId(replacement || id);
  if (target instanceof HTMLDetailsElement) target.open = true;
  if (target && replacement) {
    const address = new URL(window.location.href);
    address.hash = replacement;
    history.replaceState(history.state, "", address);
    target.scrollIntoView();
  }
}
window.addEventListener("hashchange", revealLinkedDetails);
revealLinkedDetails();

const characterYears = byId("character-years");
if (characterYears) {
  const body = byId("character-rows");
  const limit = byId("character-limit");
  const rates = new Intl.NumberFormat("en-US", {style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2});
  const characters = Array.from(body.rows, row => ({
    row,
    name: row.cells[1].textContent.toLowerCase(),
    picks: row.dataset.picks.split(",").map(Number),
    wins: row.dataset.wins.split(",").map(Number)
  }));

  function showCharacterRanking() {
    const option = characterYears.selectedOptions[0];
    const index = Number(option.dataset.index);
    const games = Number(option.dataset.games);
    const ranked = characters.filter(character => character.picks[index] > 0);
    ranked.sort((a, b) => {
      const difference = b.picks[index] - a.picks[index];
      if (difference) return difference;
      return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
    });
    let previous = 0;
    let rank = 0;
    const visible = [];
    for (const [i, character] of ranked.entries()) {
      const picks = character.picks[index];
      if (picks !== previous) rank = i + 1;
      if (limit.value === "10" && rank > 10) break;
      previous = picks;
      const cells = character.row.cells;
      const pickRate = rates.format(picks / games);
      cells[0].textContent = String(rank);
      cells[2].textContent = numbers.format(picks);
      cells[3].querySelector(".edition-track > span").style.width = pickRate;
      cells[3].querySelector(".character-pick-rate > span:last-child").textContent = pickRate;
      cells[4].textContent = rates.format(character.wins[index] / picks);
      visible.push(character.row);
    }
    body.replaceChildren(...visible);
    byId("character-caption").textContent = "Characters ranked by picks, " + option.textContent;
    byId("character-result").textContent = option.dataset.result;
    byId("character-sample").textContent = option.dataset.sample;
  }
  characterYears.addEventListener("change", showCharacterRanking);
  limit.addEventListener("change", showCharacterRanking);
  showCharacterRanking();
  byId("character-controls").hidden = false;
}

function readDraftSideData(body) {
  return Array.from(body.rows, row => {
    const matchups = {};
    for (const cell of row.querySelectorAll("td[data-matchup]")) {
      const wins = Number(cell.dataset.wins);
      const games = Number(cell.dataset.games);
      matchups[cell.dataset.matchup] = {wins, games, label: cell.textContent, rate: games ? 100 * wins / games : null};
    }
    return {year: row.dataset.year, label: row.cells[0].textContent, matchups};
  });
}

function drawDraftSidePlot(side, history, yearControl, extent, scopeLabel) {
  const container = byId(side + "-draft-plot");
  const width = container.clientWidth;
  if (!width || !history.length) return;
  const height = 164, left = 37, right = width - 23, top = 13, bottom = height - 27;
  const firstYear = Number(history[0].year), lastYear = Number(history.at(-1).year);
  const x = year => left + (right - left) * (Number(year) - firstYear) / Math.max(1, lastYear - firstYear);
  const y = value => bottom - (bottom - top) * (value - 50 + extent) / (2 * extent);
  const name = side === "radiant" ? "Radiant" : "Dire";
  const svg = svgTag("svg", {viewBox: "0 0 " + width + " " + height, role: "img",
    "aria-label": name + " win rates by year with first and second pick, " + scopeLabel});
  for (let i = -2; i <= 2; i++) {
    const rate = 50 + i * extent / 2;
    svg.append(svgTag("line", {x1: left, x2: right, y1: y(rate), y2: y(rate),
      class: i === 0 ? "annual-reference" : "grid-line"}));
    svg.append(svgTag("text", {x: left - 5, y: y(rate) + 4, "text-anchor": "end", class: "tick"}, rate + "%"));
  }
  const labelStep = width < 350 ? 5 : 2;
  for (const [index, row] of history.entries()) {
    if (index % labelStep === 0 || index === history.length - 1) {
      const label = row.label.includes("(partial)") ? row.year + "*" : row.year;
      svg.append(svgTag("text", {x: x(row.year), y: bottom + 19, "text-anchor": "middle", class: "tick"}, label));
    }
  }
  const selected = yearControl.value;
  if (selected !== "all") {
    svg.append(svgTag("line", {x1: x(selected), x2: x(selected), y1: top, y2: bottom, class: "side-year-guide"}));
  }
  for (const order of ["first", "second"]) {
    const markers = [];
    let path = "", previousYear = null;
    for (const row of history) {
      const item = row.matchups[side + "_" + order];
      if (item.rate === null) continue;
      const px = x(row.year), py = y(item.rate);
      path += (previousYear === Number(row.year) - 1 ? " L " : " M ") + px + " " + py;
      previousYear = Number(row.year);
      const radius = row.year === selected ? 4.5 : 2.6;
      const marker = order === "first" ? svgTag("circle", {cx: px, cy: py, r: radius}) :
        svgTag("rect", {x: px - radius, y: py - radius, width: 2 * radius, height: 2 * radius});
      marker.setAttribute("class", "side-point pick-" + order + (row.year === selected ? " selected" : ""));
      marker.append(svgTag("title", {}, row.label + " · " + name + " " + order + " pick · " + item.label +
        " (" + numbers.format(item.wins) + " wins in " + numbers.format(item.games) + " games)"));
      markers.push(marker);
    }
    svg.append(svgTag("path", {d: path, class: "side-trace pick-" + order}), ...markers);
  }
  svg.addEventListener("click", event => {
    const bounds = svg.getBoundingClientRect();
    const pixel = (event.clientX - bounds.left) * width / bounds.width;
    const nearest = history.reduce((a, b) => Math.abs(x(a.year) - pixel) <= Math.abs(x(b.year) - pixel) ? a : b);
    yearControl.value = nearest.year;
    yearControl.dispatchEvent(new Event("change"));
  });
  container.replaceChildren(svg);
}

const draftScope = byId("draft-scope");
if (draftScope) {
  const year = byId("draft-year");
  const table = byId("draft-year-table");
  const sideTable = byId("draft-side-table");
  const histories = new Map();
  let maxDeviation = 0;
  for (const body of sideTable.tBodies) {
    const rows = readDraftSideData(body);
    const annual = rows.filter(row => row.year !== "all");
    histories.set(body.dataset.scope, {rows, annual});
    for (const row of annual) {
      for (const item of Object.values(row.matchups)) {
        if (item.rate !== null) maxDeviation = Math.max(maxDeviation, Math.abs(item.rate - 50));
      }
    }
  }
  const axisExtent = Math.max(5, 5 * Math.ceil(maxDeviation / 5));
  const sides = ["radiant", "dire"];
  for (const side of sides) byId(side + "-history").hidden = false;
  byId("draft-chart-hint").hidden = false;

  function drawDraftHistories() {
    const history = histories.get(draftScope.value).annual;
    for (const side of sides) drawDraftSidePlot(side, history, year, axisExtent, draftScope.selectedOptions[0].textContent);
  }

  function showDraftOrder() {
    const scope = draftScope.value;
    for (const body of table.tBodies) body.hidden = body.dataset.scope !== scope;
    for (const body of sideTable.tBodies) body.hidden = body.dataset.scope !== scope;
    const group = table.querySelector("tbody:not([hidden])");
    const row = group.querySelector('tr[data-year="' + year.value + '"]');
    const first = Number(row.dataset.first);
    const second = Number(row.dataset.second);
    const games = first + second;
    byId("draft-first-rate").textContent = row.cells[2].textContent;
    byId("draft-second-rate").textContent = row.cells[3].textContent;
    byId("draft-first-wins").textContent = numbers.format(first) + " wins";
    byId("draft-second-wins").textContent = numbers.format(second) + " wins";
    byId("draft-bar").hidden = !games;
    byId("draft-first-bar").style.width = (games ? 100 * first / games : 0) + "%";
    const period = year.selectedOptions[0].textContent;
    const unit = scope === "openers" ? "best-of-three opening games" : "games";
    byId("draft-sample").textContent = period + " · " + numbers.format(games) + " " + unit + " with a complete draft.";
    const scopeLabel = draftScope.selectedOptions[0].textContent.toLowerCase();
    byId("draft-table-caption").textContent = "Draft win rates by year for " + scopeLabel;
    byId("draft-side-caption").textContent = "Win rates by map side and pick order for " + scopeLabel;
    const selected = histories.get(scope).rows.find(r => r.year === year.value);
    for (const side of sides) {
      const label = byId(side + "-draft-period");
      label.textContent = selected.label;
      label.hidden = selected.year === "all";
    }
    for (const [key, item] of Object.entries(selected.matchups)) {
      byId(key + "-rate").textContent = item.label;
      byId(key + "-count").textContent = numbers.format(item.wins) + " wins in " + numbers.format(item.games) + " games";
    }
    drawDraftHistories();
  }
  draftScope.addEventListener("change", showDraftOrder);
  year.addEventListener("change", showDraftOrder);
  showDraftOrder();
  byId("draft-controls").hidden = false;
  if ("ResizeObserver" in window) {
    const container = byId("radiant-draft-plot");
    let width = container.clientWidth;
    new ResizeObserver(() => {
      if (width !== container.clientWidth) {
        width = container.clientWidth;
        drawDraftHistories();
      }
    }).observe(container);
  } else {
    window.addEventListener("resize", drawDraftHistories);
  }
}
