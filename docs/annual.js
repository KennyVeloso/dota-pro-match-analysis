"use strict";

// Use the same data loader, formatters and SVG helpers as the checkpoint explorer.
function showAnnualTrends(data) {
  const years = data.years;
  const yearPicker = byId("trend-year");
  const minutePicker = byId("example-minute");
  const example = data.example;
  const leads = example.radiantGoldLead;
  const lastYear = Number(data.lastDate.slice(0, 4));
  const partial = data.lastDate.slice(5) !== "12-31";

  function yearLabel(year) {
    return year === lastYear && partial ? year + " through " + dateLabel(data.lastDate).replace(/, \d+$/, "") : String(year);
  }

  function rate(wins, games, scale) {
    return games ? scale * wins / games : null;
  }

  function annualPoints(numerator, denominator, scale) {
    return years.map(row => ({
      x: row.year,
      y: rate(row[numerator], row[denominator], scale)
    }));
  }

  function ticks(low, high, step) {
    const result = [];
    for (let t = low; t <= high; t += step) result.push(t);
    return result;
  }

  function tickBounds(points, low, high, step) {
    const observed = points.map(p => p.y).filter(Number.isFinite);
    return ticks(Math.floor(Math.min(low, ...observed) / step) * step,
                 Math.ceil(Math.max(high, ...observed) / step) * step, step);
  }

  yearPicker.add(new Option("All years", "all"));
  for (const row of years) yearPicker.add(new Option(yearLabel(row.year), row.year));
  const overview = [byId("comeback-reading").textContent, byId("side-reading").textContent];
  minutePicker.max = leads.length - 1;
  minutePicker.value = leads.indexOf(example.radiantWon ? Math.min(...leads) : Math.max(...leads));

  const comebackPoints = annualPoints("comeback_wins", "gold_games", 1000);
  const sidePoints = annualPoints("radiant_wins", "series_openers", 100);
  const examplePoints = leads.map((lead, minute) => ({x: minute, y: lead}));
  const charts = [
    {
      container: byId("comeback-plot"), points: comebackPoints, control: yearPicker,
      label: "Annual comeback wins per 1,000 games", yTicks: tickBounds(comebackPoints, 0, 6, 2),
      formatTick: String
    },
    {
      container: byId("side-plot"), points: sidePoints, control: yearPicker, reference: 50,
      label: "Annual share of opening games won by Radiant", yTicks: tickBounds(sidePoints, 46, 54, 2),
      formatTick: value => value + "%"
    },
    {
      container: byId("example-plot"), points: examplePoints, control: minutePicker, reference: 0,
      label: "Nigma Galaxy’s gold lead over Yakutou Brothers, minute by minute",
      yTicks: tickBounds(examplePoints, 0, 0, 10000),
      formatTick: value => value ? value / 1000 + "k" : "0"
    }
  ];

  function drawChart(chart) {
    const {container, points, control, reference, yTicks, formatTick} = chart;
    const width = container.clientWidth;
    if (!width) return;
    const height = width < 360 ? 164 : 180;
    const left = 39, right = width - 24, top = 14, bottom = height - 28;
    const first = points[0].x, last = points.at(-1).x;
    const x = value => left + (right - left) * (value - first) / Math.max(1, last - first);
    const y = value => bottom - (bottom - top) * (value - yTicks[0]) / (yTicks.at(-1) - yTicks[0]);
    const svg = svgTag("svg", {viewBox: "0 0 " + width + " " + height, role: "img", "aria-label": chart.label});
    for (const tick of yTicks) {
      svg.append(svgTag("line", {x1: left, x2: right, y1: y(tick), y2: y(tick),
        class: tick === reference ? "annual-reference" : "grid-line"}));
      svg.append(svgTag("text", {x: left - 7, y: y(tick) + 4, "text-anchor": "end", class: "tick"}, formatTick(tick)));
    }
    const stride = control === minutePicker ? 10 : (width < 540 ? 2 : 1);
    let path = "";
    let previous = false;
    for (const [index, point] of points.entries()) {
      if (index % stride === 0 || index === points.length - 1) {
        const label = control === yearPicker && partial && point.x === lastYear ? point.x + "*" : point.x;
        svg.append(svgTag("text", {x: x(point.x), y: bottom + 20, "text-anchor": "middle", class: "tick"}, label));
      }
      if (!Number.isFinite(point.y)) {
        previous = false;
        continue;
      }
      path += (previous ? " L " : " M ") + x(point.x) + " " + y(point.y);
      previous = true;
    }
    svg.append(svgTag("path", {d: path, class: "annual-line"}));
    for (const point of points) {
      if (!Number.isFinite(point.y)) continue;
      const active = point.x === Number(control.value);
      if (!active && control === minutePicker) continue;
      if (active) svg.append(svgTag("line", {x1: x(point.x), x2: x(point.x), y1: y(point.y),
        y2: bottom, class: "annual-guide"}));
      svg.append(svgTag("circle", {cx: x(point.x), cy: y(point.y), r: active ? 5 : 3,
        class: active ? "annual-dot active" : "annual-dot"}));
    }
    svg.addEventListener("click", event => {
      const pixel = event.clientX - svg.getBoundingClientRect().left;
      const xValue = first + (last - first) * (pixel - left) / (right - left);
      const nearest = points.reduce((a, b) => Math.abs(a.x - xValue) <= Math.abs(b.x - xValue) ? a : b);
      control.value = String(nearest.x);
      control.dispatchEvent(new Event(control === minutePicker ? "input" : "change"));
    });
    container.replaceChildren(svg);
  }

  function updateYear() {
    const row = years.find(r => r.year === Number(yearPicker.value));
    let [comebackText, sideText] = overview;
    if (row) {
      const label = yearLabel(row.year);
      comebackText = label + " · " + numbers.format(row.comeback_wins) + " comebacks in " +
        numbers.format(row.gold_games) + " games" + (row.gold_games ? " (" + (1000 * row.comeback_wins / row.gold_games).toFixed(1) + " per 1,000)." : ".");
      sideText = label + " · Radiant won " + numbers.format(row.radiant_wins) + " of " +
        numbers.format(row.series_openers) + " openers (" + percentage(row.radiant_wins, row.series_openers) + ").";
    }
    byId("comeback-reading").textContent = comebackText;
    byId("side-reading").textContent = sideText;
    drawChart(charts[0]);
    drawChart(charts[1]);
  }

  function updateExample() {
    const minute = Number(minutePicker.value);
    const lead = leads[minute];
    const leader = lead > 0 ? example.radiant : example.dire;
    const result = lead ? leader + " led by " + numbers.format(Math.abs(lead)) + " gold" : "the teams were even";
    byId("example-reading").textContent = "Minute " + minute + " · " + result + ".";
    minutePicker.setAttribute("aria-valuetext", byId("example-reading").textContent);
    drawChart(charts[2]);
  }

  byId("annual-rows").replaceChildren(...years.map(row => {
    const tr = tag("tr", "");
    const th = tag("th", row.year === lastYear && partial ? row.year + "*" : row.year);
    th.scope = "row";
    const paired = (wins, games) => numbers.format(wins) + " / " + numbers.format(games);
    tr.append(th, tag("td", paired(row.comeback_wins, row.gold_games)),
      tag("td", row.gold_games ? (1000 * row.comeback_wins / row.gold_games).toFixed(1) : "—"),
      tag("td", paired(row.radiant_wins, row.series_openers)), tag("td", percentage(row.radiant_wins, row.series_openers)));
    return tr;
  }));
  byId("trend-year-control").hidden = false;
  byId("example-control").hidden = false;
  byId("annual-table").hidden = false;
  yearPicker.addEventListener("change", () => {
    updateYear();
    byId("annual-update").textContent = byId("comeback-reading").textContent + " " + byId("side-reading").textContent;
  });
  minutePicker.addEventListener("input", updateExample);
  byId("comeback-example").addEventListener("toggle", () => drawChart(charts[2]));
  updateYear();
  updateExample();
  if ("ResizeObserver" in window) {
    for (const chart of charts) {
      let width = chart.container.clientWidth;
      new ResizeObserver(() => {
        if (width === chart.container.clientWidth) return;
        width = chart.container.clientWidth;
        drawChart(chart);
      }).observe(chart.container);
    }
  } else {
    window.addEventListener("resize", () => charts.forEach(drawChart));
  }
}

getData("data/annual-trends.json?v=1").then(showAnnualTrends).catch(() => {
  byId("annual-error").hidden = false;
});
