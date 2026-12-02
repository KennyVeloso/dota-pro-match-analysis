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
    "duplicate-check": "annual-counts", "annual-method": "annual-counts", draft: "starting-side",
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
  const table = byId("character-rates");
  function showCharacterYears() {
    const {value, dataset} = characterYears.selectedOptions[0];
    for (const body of table.tBodies) body.hidden = body.dataset.endYear !== value;
    for (const heading of table.querySelectorAll("[data-year-label]")) {
      heading.textContent = dataset[heading.dataset.yearLabel];
    }
    byId("character-result").textContent = dataset.result;
    byId("character-sample").textContent = dataset.sample;
  }
  characterYears.addEventListener("change", showCharacterYears);
  showCharacterYears();
  byId("character-year-control").hidden = false;
}
