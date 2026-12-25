"use strict";

/* The demo page: sends one receipt to the server and prints the answer as a
   receipt. has, pesos and SAID come from site.js, which loads first. */
{
  const MAX_EDGE = 1280;             // the server shrinks a photo to this anyway
  const MAX_BYTES = 4 * 1024 * 1024; // the server's own limit, see api/index.py

  const $ = (id) => document.getElementById(id);
  const drop = $("drop"), file = $("file"), slot = $("slot"), said = $("said"), ring = $("ring");
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const checks = Object.fromEntries([...slot.querySelectorAll("[data-check]")]
    .map((li) => [li.dataset.check, li.cloneNode(true)]));

  const MONEY = {
    subtotal: "Subtotal", vatable_sales: "VATable sales", vat_exempt_sales: "VAT-exempt sales",
    zero_rated_sales: "Zero-rated sales", vat_amount: "VAT", service_charge: "Service charge",
    discount_total: "Discount", total: "Total",
  };

  // What went wrong, what to do about it, and whether the same file is worth sending again.
  const TROUBLE = {
    kind: ["TAB can't read that kind of file", "Send a photo (JPG, PNG, WEBP, BMP or TIFF) or a PDF."],
    empty: ["That file is empty", "Open it on your device first to see if the receipt is there."],
    413: ["That file is too big", "The limit is 4 MB. From a long PDF, save only the page with the receipt."],
    422: ["TAB could not open that file", "It may be damaged or locked. Try a photo of the receipt instead."],
    429: ["That was a lot of receipts at once", "Wait a minute, then try again.", true],
    503: ["The server is busy with another receipt", "Wait a few seconds, then try again.", true],
    offline: ["The server did not answer", "Check your connection, then try again.", true],
    slow: ["That took too long", "Try again. If it happens twice, try a smaller photo.", true],
    other: ["Something went wrong on the server", "Try again. If it happens twice, one of the examples will show whether the demo is working.", true],
    blank: ["TAB could not find any amounts", "Lay the receipt flat, in good light, fill the frame with it and take the photo again."],
  };

  const el = (tag, className, ...inside) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...inside);
    return node;
  };
  const capital = (text) => text[0].toUpperCase() + text.slice(1);
  const money = (centavos) => pesos(centavos).replace("₱", "");

  // Every answer comes out of the printer as a new piece of paper.
  function print(state, title, ...rest) {
    const paper = el("div", "receipt", el("p", "shop", title), ...rest);
    paper.dataset.verdict = state;
    slot.querySelector(".feed").replaceChildren(paper);
    return paper;
  }

  function row(label, note, amount, bad) {
    const name = el("span", "", label);
    if (note) name.append(el("i", "", note));
    const cell = el("span", bad ? "cell bad" : "cell", el("span", "", has(amount) ? money(amount) : "not found"));
    if (bad) cell.append(ring.content.cloneNode(true));
    return el("div", "row", name, cell);
  }

  function trouble(why, again) {
    const [title, todo, worthIt] = TROUBLE[why] || TROUBLE.other;
    said.textContent = `${title}. ${todo}`;
    const parts = [el("p", "todo", todo)];
    if (worthIt && again) {
      const button = el("button", "again", "Try again");
      button.type = "button";
      button.addEventListener("click", again);
      parts.push(button);
    }
    print("skipped", title, ...parts);
  }

  function show(answer, sample) {
    const r = answer.receipt;
    const items = r.line_items || [];
    if (!has(r.total) && !has(r.subtotal) && !items.some((i) => has(i.amount))) return trouble("blank");

    const flagged = answer.flagged || [];
    const filed = answer.verdict === "commit";
    const meta = el("p", "meta");
    for (const line of [r.tin && `TIN ${r.tin}`, r.or_number && `No. ${r.or_number}`, r.date || "no date found"]) {
      if (line) meta.append(...(meta.childNodes.length ? [el("br")] : []), line);
    }
    const rows = items.map((i) => row(
      i.description || `Item ${i.line_no}`,
      has(i.qty) && has(i.unit_price) ? `${i.qty} @ ${money(i.unit_price)}` : "",
      i.amount, flagged.some((f) => f.startsWith(`item.${i.line_no}.`)),
    ));
    for (const [name, label] of Object.entries(MONEY)) {
      const bad = flagged.includes(name);
      if (!r[name] && !bad && name !== "total") continue; // not printed, or zero
      const line = row(label, name === "total" && r.currency !== "PHP" ? r.currency : "", r[name], bad);
      if (name === "total") line.classList.add("total");
      rows.push(line);
    }

    const list = el("ul", "checks");
    for (const c of answer.checks) {
      const li = checks[c.name].cloneNode(true);
      li.dataset.state = c.status;
      li.querySelector("use").setAttribute("href", `#i-${c.status}`);
      li.querySelector(".sr").textContent = SAID[c.status];
      li.querySelector("small").textContent = c.detail;
      list.append(li);
    }

    const how = answer.route === "text_layer"
      ? "This PDF had its text inside, so TAB copied it exactly."
      : "A photo has no text inside, so a text reader (OCR) read it.";
    const end = el("p", "end", `${how} It took ${answer.seconds} seconds, and your file is already deleted.`);
    if (sample) {
      const link = el("a", "", "Compare it with the original");
      link.href = `/samples/${sample}`;
      link.target = "_blank";
      end.append(" ", link);
    }
    const heading = filed ? "The sums agree" : "Look at this first";
    print(answer.verdict, r.merchant || "Shop name not found", meta,
      el("p", "stamp", filed ? "Filed" : "Held"), ...rows,
      el("div", "working", el("h3", "", heading), el("p", "", `${capital(answer.why)}.`), list, end));
    said.textContent = `${filed ? "Filed." : "Held for you."} ${capital(answer.why)}.`;
  }

  // Phone photos are far bigger than the reader needs, and bigger than the
  // server takes. What the browser can't open goes as it is.
  async function shrink(receipt) {
    if (receipt.type === "application/pdf") return receipt;
    let photo;
    try { photo = await createImageBitmap(receipt); } catch { return receipt; }
    const scale = Math.min(1, MAX_EDGE / Math.max(photo.width, photo.height));
    if (scale === 1 && receipt.size <= MAX_BYTES) return receipt;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(photo.width * scale);
    canvas.height = Math.round(photo.height * scale);
    const draw = canvas.getContext("2d");
    draw.fillStyle = "#fff"; // a see-through PNG would turn black
    draw.fillRect(0, 0, canvas.width, canvas.height);
    draw.imageSmoothingQuality = "high";
    draw.drawImage(photo, 0, 0, canvas.width, canvas.height);
    return new Promise((done) => { canvas.toBlob((small) => done(small || receipt), "image/jpeg", 0.92); });
  }

  async function send(receipt, sample) {
    if (slot.ariaBusy === "true") return;
    const again = () => send(receipt, sample);
    const kind = receipt ? (receipt.name.match(/\.\w+$/) || [""])[0].toLowerCase() : "";
    if (receipt && !file.accept.split(",").includes(kind)) return trouble("kind");
    if (receipt && !receipt.size) return trouble("empty");

    slot.ariaBusy = "true";
    said.textContent = "Reading the receipt.";
    const clock = el("p", "meta", "0 seconds");
    print("reading", "Reading it now", clock);
    if (slot.getBoundingClientRect().top > innerHeight * 0.6) {
      slot.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
    }
    const began = Date.now();
    const tick = setInterval(() => {
      const s = Math.round((Date.now() - began) / 1000);
      clock.textContent = s === 1 ? "1 second" : `${s} seconds`;
    }, 1000);

    try {
      let body, headers;
      if (sample) {
        body = JSON.stringify({ sample });
        headers = { "Content-Type": "application/json" };
      } else {
        body = await shrink(receipt);
        if (body.size > MAX_BYTES) return trouble(413);
        // Only the kind of file goes along: its name can say who it is about.
        headers = { "X-Filename": `receipt${body === receipt ? kind : ".jpg"}` };
      }
      const res = await fetch("/api/check", { method: "POST", headers, body, signal: AbortSignal.timeout(70_000) });
      if (!res.ok) return trouble(res.status, again);
      show(await res.json(), sample);
    } catch (error) {
      trouble(error.name === "TimeoutError" ? "slow" : error.name === "TypeError" ? "offline" : "other", again);
    } finally {
      clearInterval(tick);
      slot.ariaBusy = "false";
    }
  }

  file.addEventListener("change", () => {
    const [receipt] = file.files;
    if (receipt) send(receipt);
    file.value = ""; // so the same file can be chosen twice
  });
  for (const button of document.querySelectorAll("[data-sample]")) {
    button.addEventListener("click", () => send(null, button.dataset.sample));
    if (new URLSearchParams(location.search).get("sample") === button.dataset.sample) button.click();
  }

  const carries = (e) => e.dataTransfer && e.dataTransfer.types.includes("Files");
  document.addEventListener("dragover", (e) => {
    if (!carries(e)) return;
    e.preventDefault();
    drop.classList.add("over");
  });
  document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) drop.classList.remove("over"); });
  document.addEventListener("drop", (e) => {
    if (!carries(e)) return;
    e.preventDefault();
    drop.classList.remove("over");
    if (e.dataTransfer.files[0]) send(e.dataTransfer.files[0]);
  });

  // The address people should call is wherever this copy of the page runs.
  for (const code of document.querySelectorAll(".code code")) {
    code.textContent = code.textContent.replace("https://tab-receipts.vercel.app", location.origin);
  }

  fetch("/api/health").catch(() => { /* only wakes the server early; the upload reports its own trouble */ });
}
