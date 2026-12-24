"use strict";

/* TAB's checks, ported from tab/checks.py so the receipt on the front page can
   answer while you type. Only the parts that receipt can change are here: no
   service charge, discount, exempt sales or foreign money.
   tests/test_site_js.py runs both versions on random receipts and fails if one
   word differs. */

const TOLERANCE = 5; // centavos
const VAT_PERCENT = 12;

const has = (x) => x !== null && x !== undefined;
const near = (a, b) => has(a) && has(b) && Math.abs(a - b) <= TOLERANCE;
const pesos = (c) => (c < 0 ? "-" : "") + "₱" + (Math.abs(c) / 100).toLocaleString("en-US",
  { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function check(r) {
  const out = [];
  const add = (name, status, detail) => out.push({ name, status, detail });
  const { total, subtotal, vat_amount: vat, vatable_sales: parts, line_items: items } = r;

  if (!has(total)) add("total_sane", "fail", "no total was read from this receipt");
  else if (total <= 0) add("total_sane", "fail", `total is ${pesos(total)}, which cannot be right`);
  else add("total_sane", "pass", `total ${pesos(total)}, merchant present`);

  add("date_sane", "pass", r.date);

  const whole = items.filter((i) => has(i.amount));
  const bad = whole.filter((i) => !near(i.qty * i.unit_price, i.amount));
  if (!whole.length) add("line_math", "skip", "no line has quantity, unit price and amount");
  else if (bad.length) {
    const i = bad[0];
    add("line_math", "fail", `line ${i.line_no}: ${i.qty} × ${pesos(i.unit_price)} is `
      + `${pesos(i.qty * i.unit_price)}, but the line reads ${pesos(i.amount)}`
      + (bad.length > 1 ? ` (${bad.length} lines disagree)` : ""));
  } else add("line_math", "pass", `${whole.length} lines multiply correctly`);

  const added = whole.length ? whole.reduce((sum, i) => sum + i.amount, 0) : null;
  const [basis, called] = has(subtotal) ? [subtotal, "subtotal"] : [total, "total"];
  if (!has(added) || !has(basis)) add("item_sum", "skip", "no line amounts, or nothing to compare them to");
  else if (near(added, basis)) add("item_sum", "pass", `${items.length} items add up to the ${called}, ${pesos(basis)}`);
  else add("item_sum", "fail", `items add up to ${pesos(added)} but the ${called} says ${pesos(basis)}. `
    + `Difference: ${pesos(Math.abs(added - basis))}`);

  if (!has(parts) || !has(subtotal)) add("vat_split", "skip", "no VAT breakdown to check");
  else {
    const label = near(parts, subtotal) ? "VAT-exclusive, subtotal"
      : has(vat) && near(parts, subtotal - vat) ? "VAT-inclusive, subtotal" : null;
    if (label) add("vat_split", "pass", `VATable + exempt + zero-rated reach ${pesos(parts)} (${label})`);
    else add("vat_split", "fail", `VAT breakdown adds to ${pesos(parts)}, which does not match the subtotal of ${pesos(subtotal)}`);
  }

  if (!has(vat) || !has(parts)) add("vat_rate", "skip", "no VAT amount or no VATable sales stated");
  else {
    const due = Math.round(parts * VAT_PERCENT / 100);
    if (near(vat, due)) add("vat_rate", "pass", `VAT ${pesos(vat)} is ${VAT_PERCENT}% of ${pesos(parts)}`);
    else add("vat_rate", "fail", `VAT should be ${pesos(due)} (${VAT_PERCENT}% of ${pesos(parts)}) but the receipt says ${pesos(vat)}`);
  }

  const ways = [];
  if (has(subtotal)) {
    ways.push(["VAT-inclusive", subtotal]);
    if (has(vat)) ways.push(["VAT-exclusive", subtotal + vat]);
  }
  if (has(parts)) {
    if (has(vat)) ways.push(["VAT-inclusive breakdown", parts + vat]);
    ways.push(["VAT-exclusive breakdown", parts]);
  }
  if (!has(total) || !ways.length) add("total_math", "skip", "not enough parts to rebuild the total");
  else {
    const match = ways.find((w) => near(total, w[1]));
    if (match) add("total_math", "pass", `the parts reach ${pesos(total)} (${match[0]})`);
    else {
      const best = ways.reduce((a, b) => (Math.abs(total - b[1]) < Math.abs(total - a[1]) ? b : a))[1];
      add("total_math", "fail", `the parts add up to ${pesos(best)} but the receipt says ${pesos(total)}. `
        + `Difference: ${pesos(Math.abs(total - best))}`);
    }
  }
  return out;
}

const SAID = { pass: "Passed: ", fail: "Failed: ", skip: "Could not run: " };
const SUMS = ["line_math", "item_sum", "vat_split", "vat_rate", "total_math"];

function verdict(checks) {
  const failed = checks.find((c) => c.status === "fail");
  if (failed) return ["needs_review", failed.detail];
  const passed = checks.filter((c) => c.status === "pass" && SUMS.includes(c.name));
  if (!passed.length) return ["needs_review", "nothing on this receipt could be checked against itself"];
  if (!passed.some((c) => c.name === "item_sum" || c.name === "total_math")) {
    return ["needs_review", "nothing on this receipt could be checked against its total"];
  }
  return ["commit", `${passed.length} arithmetic checks passed`];
}

const BLAMES = {
  total_math: ["total"], item_sum: ["subtotal"], vat_rate: ["vat_amount", "vatable_sales"],
  vat_split: ["vatable_sales"], total_sane: ["total"],
};

// The amounts to ring in red.
function accused(checks, r) {
  const names = new Set();
  for (const c of checks) {
    if (c.status !== "fail") continue;
    for (const f of BLAMES[c.name] || []) names.add(f);
    if (c.name === "line_math") {
      for (const i of r.line_items) {
        if (has(i.amount) && !near(i.qty * i.unit_price, i.amount)) names.add(`item.${i.line_no}.amount`);
      }
    }
  }
  return [...names].sort();
}

function sentence([outcome, why]) {
  return `${outcome === "commit" ? "Filed." : "Held for you."} ${why[0].toUpperCase()}${why.slice(1)}.`;
}

// "1,190.50" to 119050. Blank is null (not printed), nonsense is undefined.
function centavos(text) {
  const t = text.trim().replace(/^₱\s*/, "");
  if (!t) return null;
  if (!/^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,2})?$/.test(t)) return undefined;
  return Math.round(parseFloat(t.replace(/,/g, "")) * 100);
}

if (typeof document === "undefined") {
  module.exports = { check, verdict, accused, sentence, centavos };
} else {
  const root = document.documentElement;
  let saved = null;
  try { saved = localStorage.getItem("theme"); } catch { /* storage is blocked: follow the system */ }
  if (saved === "light" || saved === "dark") root.dataset.theme = saved;

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  // The place of each one in its row, so the stylesheet can start them in turn.
  const inTurn = (all) => all.forEach((el, i) => el.style.setProperty("--i", i));
  const once = (el, threshold, then) => new IntersectionObserver((seen, watch) => {
    if (!seen.some((s) => s.isIntersecting)) return;
    watch.disconnect();
    then();
  }, { threshold }).observe(el);

  document.addEventListener("DOMContentLoaded", () => {
    const theme = document.getElementById("theme");
    theme.hidden = false;
    const flip = () => {
      const now = root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      root.dataset.theme = now === "dark" ? "light" : "dark";
      try { localStorage.setItem("theme", root.dataset.theme); } catch { /* it still changes for this visit */ }
    };
    // The new colours spread out from the button.
    theme.addEventListener("click", () => {
      if (!document.startViewTransition || calm.matches) return flip();
      const b = theme.getBoundingClientRect();
      const at = `${b.x + b.width / 2}px ${b.y + b.height / 2}px`;
      root.classList.add("flipping");
      const change = document.startViewTransition(flip);
      change.ready.then(() => root.animate(
        { clipPath: [`circle(0px at ${at})`, `circle(${Math.hypot(innerWidth, innerHeight)}px at ${at})`] },
        { duration: 650, easing: "cubic-bezier(.4, 0, .2, 1)", pseudoElement: "::view-transition-new(root)" },
      ), () => { /* the page was hidden: the colours changed without it */ });
      change.finished.finally(() => root.classList.remove("flipping"));
    });

    const menu = document.getElementById("menu");
    menu.addEventListener("click", (e) => {
      if (e.target.closest("a") && menu.matches(":popover-open")) menu.hidePopover();
    });

    for (const button of document.querySelectorAll(".copy")) {
      button.hidden = false;
      button.addEventListener("click", async () => {
        const code = button.parentElement.querySelector("code");
        try {
          await navigator.clipboard.writeText(code.textContent);
          button.textContent = "Copied";
        } catch {
          getSelection().selectAllChildren(code);
          button.textContent = "Press Ctrl+C";
        }
        setTimeout(() => { button.textContent = "Copy"; }, 2000);
      });
    }

    // Mark the menu link of the section in the middle of the screen.
    const links = new Map();
    for (const a of document.querySelectorAll("#menu a, .doc aside a")) {
      const section = a.hash && a.pathname === location.pathname && document.getElementById(a.hash.slice(1));
      if (section) links.set(section, a);
    }
    const watch = new IntersectionObserver((seen) => {
      for (const s of seen) {
        if (s.isIntersecting) links.get(s.target).setAttribute("aria-current", "true");
        else links.get(s.target).removeAttribute("aria-current");
      }
    }, { rootMargin: "-45% 0px -50% 0px" });
    for (const section of links.keys()) watch.observe(section);

    const receipt = document.getElementById("receipt");
    if (receipt) play(receipt);
    if (receipt && !calm.matches) {
      tell(document.getElementById("stage"));
      fill(document.querySelector(".grid"));
    }
  });

  // The picture beside the three steps follows the step being read. Where the
  // steps sit above it instead, it runs through all three once.
  function tell(stage) {
    const wide = matchMedia("(min-width: 62rem)");
    const steps = [...document.querySelectorAll(".steps li")];
    const go = (n) => {
      stage.dataset.step = n;
      steps.forEach((li, i) => li.classList.toggle("on", i === n - 1));
    };
    inTurn(stage.querySelectorAll(".read"));
    if (stage.getBoundingClientRect().top > innerHeight * 0.6) go(0);
    const watch = new IntersectionObserver((seen) => {
      for (const s of seen) if (s.isIntersecting && wide.matches) go(steps.indexOf(s.target) + 1);
    }, { rootMargin: "-50% 0px -50% 0px" });
    for (const li of steps) watch.observe(li);
    once(stage, 0.5, () => {
      if (!wide.matches) [1, 2, 3].forEach((n) => setTimeout(go, (n - 1) * 1300, n));
    });
  }

  // The chart fills in from the first receipt to the last, once.
  function fill(grid) {
    const fresh = grid.querySelectorAll(".new");
    if (grid.getBoundingClientRect().top < innerHeight) return inTurn(fresh);
    inTurn([...grid.children]);
    grid.classList.add("empty");
    once(grid, 0.25, () => {
      grid.classList.remove("empty");
      setTimeout(inTurn, 1500, fresh); // after this only the switch moves them
    });
  }

  function play(receipt) {
    const inputs = [...receipt.querySelectorAll("input")];
    const by = Object.fromEntries(inputs.map((i) => [i.name, i]));
    const said = document.getElementById("verdict");

    const run = () => {
      const money = {};
      for (const input of inputs) {
        const value = centavos(input.value);
        input.setAttribute("aria-invalid", value === undefined);
        money[input.name] = has(value) ? value : null;
      }
      const r = {
        ...money,
        date: receipt.dataset.date,
        line_items: [...receipt.querySelectorAll("[data-line]")].map((row) => ({
          line_no: Number(row.dataset.line),
          qty: Number(row.dataset.qty),
          unit_price: Number(row.dataset.unit),
          amount: money[`item.${row.dataset.line}.amount`],
        })),
      };
      const checks = check(r);
      const result = verdict(checks);
      const blamed = accused(checks, r);
      receipt.dataset.verdict = result[0];
      receipt.querySelector(".stamp").textContent = result[0] === "commit" ? "Filed" : "Held";
      for (const input of inputs) input.parentElement.classList.toggle("bad", blamed.includes(input.name));
      for (const c of checks) {
        const li = receipt.querySelector(`[data-check="${c.name}"]`);
        li.dataset.state = c.status;
        li.querySelector("use").setAttribute("href", `#i-${c.status}`);
        li.querySelector(".sr").textContent = SAID[c.status];
        li.querySelector("small").textContent = c.status === "pass" ? "" : c.detail;
      }
      const text = sentence(result);
      if (said.textContent === text) return;
      said.textContent = text;
      if (!calm.matches) said.animate({ opacity: [0, 1], translate: ["0 .4rem", "0 0"] }, { duration: 300, easing: "ease-out" });
    };

    for (const input of inputs) {
      input.readOnly = false;
      input.addEventListener("focus", () => input.select());
    }
    receipt.addEventListener("input", () => { receipt.classList.add("live"); run(); });

    const line = document.querySelector(".tryline");
    line.hidden = false;
    line.addEventListener("click", (e) => {
      const set = e.target.dataset.set;
      if (!set) return;
      if (set === "reset") for (const i of inputs) i.value = i.defaultValue;
      else {
        const [name, value] = set.split("=");
        by[name].value = value;
      }
      receipt.classList.add("live");
      run();
    });
    run(); // the browser may have kept what was typed before a reload
  }
}
