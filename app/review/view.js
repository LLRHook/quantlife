"use strict";
const get = id => document.getElementById(id);
const data = JSON.parse(get("data").textContent);
const {rows, fields, sources, counts} = data;
const modes = new Map([
  ["all", "All"], ["changed", "Changed"], ["left", "A only"],
  ["right", "B only"], ["ambiguous", "Ambiguous"], ["unpaired", "Unpaired"],
  ["same", "Matched"],
]);
const limit = 10;
let page = 0;
let filter = "all";
let results = [];

function element(tag, text, className) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function display(text) {
  return text ? text.replace(/T00:00:00$/, "").replace("T", " ") : "—";
}

function dateOf(row) {
  return row[4][0] || row[5][0] || row[4][1] || row[5][1];
}

function ref(row) {
  return ["A", "B"].flatMap((name, i) => {
    const source = row[i + 2];
    if (!source) return [];
    return [name + " · " + (source.includes("+") ? "rows " : "row ") + source];
  }).join("    /    ");
}

function tag(mode) {
  const label = element("span", modes.get(mode), "tag");
  label.dataset.mode = mode;
  return label;
}

function show(row, user = false) {
  const panel = get("details");
  panel.replaceChildren();
  for (const button of get("list").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", results[Number(button.dataset.index)] === row);
  }

  const title = element("h2", row ? row[1] : "No results");
  title.tabIndex = -1;
  title.id = "focus";
  const heading = element("div", null, "summary-line");
  heading.append(title);
  panel.append(element("p", "Selected record", "eyebrow"), heading);
  if (!row) {
    panel.append(element("p", rows.length ? "Try another filter or search." : "Both files are empty.", "short"));
    return;
  }
  const [mode, symbol, , , a, b, note] = row;
  heading.append(tag(mode));
  panel.append(element("p", ref(row), "ref"));

  const table = element("table");
  table.setAttribute("aria-label", "Values for " + symbol);
  const head = table.createTHead().insertRow();
  for (const item of ["Field", "A", "B"]) {
    const label = element("th", item);
    label.scope = "col";
    head.append(label);
  }
  const body = table.createTBody();
  let changed = 0;
  fields.forEach((name, i) => {
    const item = body.insertRow();
    const label = element("th", name);
    label.scope = "row";
    if (a.length && b.length && a[i] !== b[i]) {
      changed++;
      item.className = "delta";
      label.setAttribute("aria-label", name + " differs");
    }
    item.append(label, element("td", display(a[i])), element("td", display(b[i])));
  });
  panel.append(table);
  if (changed) {
    panel.append(element("p", changed === 1 ? "1 field differs." : changed + " fields differ.", "short"));
  }
  if (mode === "ambiguous") {
    panel.append(element("p", "More than one pairing is possible for this entry. Check the original rows.", "note"));
  }
  if (note) panel.append(element("p", note, "note"));

  const back = element("button", "Back to records");
  back.id = "back";
  back.onclick = () => get("list").querySelector('[aria-pressed="true"]').focus();
  panel.append(back);
  if (user && matchMedia("(max-width: 940px)").matches) {
    title.focus({preventScroll: true});
    panel.scrollIntoView({block: "start"});
  }
}

function showPage() {
  const start = page * limit;
  const visible = results.slice(start, start + limit);
  const pages = Math.ceil(results.length / limit);
  get("count").textContent = results.length.toLocaleString() + (results.length === 1 ? " result" : " results");
  get("list").replaceChildren();
  if (!visible.length) get("list").append(element("p", "No records to show.", "empty"));
  visible.forEach((row, i) => {
    const button = element("button", null, "record");
    button.dataset.index = start + i;
    button.append(element("strong", row[1]), element("span", dateOf(row).slice(0, 10), "day"), tag(row[0]));
    button.onclick = () => show(row, true);
    get("list").append(button);
  });
  get("page").textContent = pages ? "Page " + (page + 1) + " / " + pages : "0 / 0";
  get("prev").disabled = page === 0;
  get("next").disabled = page + 1 >= pages;
  get("print").disabled = get("download").disabled = !results.length;
  show(visible[0]);
  preparePrint(visible);
}

function preparePrint(visible) {
  const full = results.length;
  const start = page * limit;
  get("printHeading").textContent = !full ? "No matching rows" : modes.get(filter) + " · Rows " + (start + 1) + "–" +
    (start + visible.length) + " of " + full + " filtered results";
  get("printRows").replaceChildren();
  for (const row of visible) {
    const [mode, symbol, , , a, b, note] = row;
    const section = element("article");
    section.append(element("strong", symbol + " · " + modes.get(mode) + " · " + ref(row)));
    const parts = fields.map((name, i) => {
      const before = display(a[i]), after = display(b[i]);
      return name + " " + (before === after ? before : before + " → " + after);
    });
    section.append(element("p", parts.join("   ·   ")));
    if (note) section.append(element("p", note));
    get("printRows").append(section);
  }
}

const buckets = new Map([...modes.keys()].map(key => [key, []]));
for (const row of rows) buckets.get(row[0]).push(row);
buckets.set("all", [...buckets.values()].flat());

function update() {
  const query = get("query").value.trim().toLowerCase();
  const source = buckets.get(filter);
  results = query ? source.filter(row =>
    row[1].toLowerCase().includes(query) ||
    [row[4][0], row[4][1], row[5][0], row[5][1]].some(value => value?.toLowerCase().includes(query))
  ) : source;
  page = 0;
  for (const button of get("tabs").children) {
    button.setAttribute("aria-pressed", filter === button.dataset.mode);
  }
  showPage();
}

sources.forEach((name, i) => {
  const label = element("div", null, "side");
  const count = counts[i];
  label.append(element("b", i ? "B" : "A"), element("strong", name),
    element("span", count.toLocaleString() + (count === 1 ? " pair" : " pairs")));
  get("sources").append(label);
});
get("scope").textContent = fields.length === 8 ?
  "Two CSV files include P&L and hold days in the comparison." :
  "This report compares six shared fields. P&L and hold days are omitted when either file is a history review.";
for (const [mode, title] of modes) {
  const size = buckets.get(mode).length;
  if (!size && mode !== "all") continue;
  const button = element("button", title);
  button.dataset.mode = mode;
  button.append(element("b", size.toLocaleString()));
  button.onclick = () => { filter = mode; update(); };
  get("tabs").append(button);

  if (mode !== "all") {
    const segment = element("i");
    segment.dataset.mode = mode;
    segment.style.flex = String(size);
    get("strip").append(segment);
  }
}
get("query").oninput = update;
get("prev").onclick = () => { page--; showPage(); };
get("next").onclick = () => { page++; showPage(); };
get("print").onclick = () => window.print();
get("download").onclick = () => {
  const download = {
    format: "quantlife/comparison-v1", sources, fields,
    results: results.map(([status, symbol, refA, refB, a, b, note]) =>
      ({status, symbol, refA, refB, a, b, note})),
  };
  const url = URL.createObjectURL(new Blob([JSON.stringify(download)], {type: "application/json"}));
  const link = element("a");
  link.href = url;
  link.download = "comparison.json";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
};
update();
