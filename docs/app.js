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

const draftScope = byId("draft-scope");
if (draftScope) {
  const year = byId("draft-year");
  const table = byId("draft-year-table");

  function showDraftOrder() {
    const scope = draftScope.value;
    for (const body of table.tBodies) body.hidden = body.dataset.scope !== scope;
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
    byId("draft-table-caption").textContent = "Draft win rates by year for " + draftScope.selectedOptions[0].textContent.toLowerCase();
  }
  draftScope.addEventListener("change", showDraftOrder);
  year.addEventListener("change", showDraftOrder);
  showDraftOrder();
  byId("draft-controls").hidden = false;
}
