const PDFJS = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38";
let eventSeq = 0;

function nextEventId() {
  eventSeq += 1;
  return `pdf-ev-${Date.now()}-${eventSeq}`;
}
let pdfjsPromise;
const readers = new WeakMap();
// PDF bytes by id, kept for the whole browser page so Python sends each file once.
const documents = new Map();

function pdfSource(component) {
  const {pdf_id: id, pdf_base64: sent} = component.data;
  if (!id) return sent;
  if (sent) {
    documents.delete(id);
    documents.set(id, sent);
    if (documents.size > 4) documents.delete(documents.keys().next().value);
  }
  return documents.get(id) ?? "";
}

function loadPdfJs() {
  pdfjsPromise ??= import(PDFJS + "/build/pdf.mjs").then((pdfjs) => {
    pdfjs.GlobalWorkerOptions.workerSrc = PDFJS + "/build/pdf.worker.mjs";
    return pdfjs;
  }).catch((error) => {
    pdfjsPromise = undefined;
    throw error;
  });
  return pdfjsPromise;
}

function rectangles(range, sheet) {
  const page = sheet.getBoundingClientRect();
  return Array.from(range.getClientRects()).flatMap((rect) => {
    const x = Math.max(rect.left, page.left);
    const y = Math.max(rect.top, page.top);
    const width = Math.min(rect.right, page.right) - x;
    const height = Math.min(rect.bottom, page.bottom) - y;
    if (width < 1 || height < 1) return [];
    return [{
      x: (x - page.left) / page.width, y: (y - page.top) / page.height,
      width: width / page.width, height: height / page.height,
    }];
  });
}

function normalized(text) {
  return text.normalize("NFKC").replace(/\s+/g, " ").trim().toLowerCase();
}

function quoteRange(layer, quote) {
  const needle = normalized(quote || "");
  if (!needle) return null;

  // Track the original text nodes so a match can span PDF.js text runs and lines.
  let text = "";
  const positions = [];
  for (const element of layer.querySelectorAll("span, br")) {
    if (element.tagName === "BR") {
      if (text && !text.endsWith(" ")) {
        text += " ";
        positions.push(null);
      }
      continue;
    }
    const node = element.firstChild;
    if (node?.nodeType !== Node.TEXT_NODE) continue;
    let offset = 0;
    for (const character of node.data) {
      const end = offset + character.length;
      let value = character.normalize("NFKC").toLowerCase().replace(/\s/g, " ");
      if (value === " " && (!text || text.endsWith(" "))) value = "";
      text += value;
      for (let index = 0; index < value.length; index++) {
        positions.push({node, offset, end});
      }
      offset = end;
    }
  }
  const start = text.indexOf(needle);
  if (start < 0) return null;
  const first = positions[start];
  const last = positions[start + needle.length - 1];
  if (!first || !last) return null;
  const range = new Range();
  range.setStart(first.node, first.offset);
  range.setEnd(last.node, last.end);
  return range;
}

function savedRectangles(annotation) {
  let rects = annotation.rects ?? annotation.rects_json;
  if (typeof rects === "string") {
    try { rects = JSON.parse(rects); } catch { return []; }
  }
  return Array.isArray(rects) ? rects.filter((rect) => rect &&
    [rect.x, rect.y, rect.width, rect.height].every(
      (value) => Number.isFinite(value) && value >= 0 && value <= 1,
    ) && rect.width > 0 && rect.height > 0 &&
    rect.x + rect.width <= 1.000001 && rect.y + rect.height <= 1.000001) : [];
}

function addMarks(container, rects, color, focused = false) {
  const marks = rects.map(({x, y, width, height}) => {
    const mark = document.createElement("div");
    mark.className = focused ? "rezc-pdf-mark rezc-pdf-focus" : "rezc-pdf-mark";
    Object.assign(mark.style, {
      left: x * 100 + "%", top: y * 100 + "%",
      width: width * 100 + "%", height: height * 100 + "%",
    });
    if (/^#[a-f\d]{6}$/i.test(color)) mark.style.backgroundColor = color;
    container.append(mark);
    return mark;
  });
  return marks;
}

// Same rules as core/pdf_text_clean.clean_quote, for the commands that never reach Python.
function cleanQuote(text) {
  return text.replace(/\u00ad/g, "")
    .replace(/(\p{L})-[ \t]*\r?\n\s*(?=\p{Ll})/gu, "$1")
    .replace(/([\p{L}\p{N}])-[ \t]*\r?\n\s*(?=[\p{L}\p{N}])/gu, "$1-")
    .replace(/\s+/g, " ").trim();
}

// Translation and Scholar pages: keep the address under the length browsers and sites accept.
function externalUrl(prefix, text, suffix = "") {
  const limit = 1800 - prefix.length - suffix.length;
  let cut = text;
  while (encodeURIComponent(cut).length > limit) cut = cut.slice(0, Math.floor(cut.length * 0.9));
  return {url: prefix + encodeURIComponent(cut) + suffix, truncated: cut.length < text.length};
}

// Fill a Python-supplied template such as "C{n} · {name}"; unknown fields stay as written.
function fill(template, values) {
  return String(template ?? "").replace(/\{(\w+)\}/g, (field, name) => (name in values ? String(values[name]) : field));
}

function createReader(root) {
  const find = (selector) => root.querySelector(selector);
  const scroll = find("[data-scroll]");
  const slot = find("[data-sheet]");
  const sidebar = find("[data-sidebar]");
  const sidebarTabs = [...sidebar.querySelectorAll("[data-tab]")];
  const outline = find("[data-outline]");
  const outlineTree = find("[data-outline-tree]");
  const outlineEmpty = find("[data-outline-empty]");
  const rail = find("[data-thumbnails]");
  const notes = find("[data-notes]");
  const suggest = find("[data-suggest]");
  const progress = find("[data-progress]");
  const emptyColumns = find("[data-empty-columns]");
  // R-06: one legend line above the section map (labels.map_with_quotes); index.html stays unchanged.
  const mapLegend = document.createElement("p");
  mapLegend.className = "rezc-pdf-map-legend";
  mapLegend.hidden = true;
  outlineTree.before(mapLegend);
  let noteFilter = null;
  let panelTab, activeSection, preferredSection;
  let outlineEntries = [];
  const thumbnailQueue = new Set();
  const thumbnailCache = new Map();
  let thumbnailButtons = [];
  let thumbnailPage, thumbnailTask;
  let renderingThumbnails = false;
  const thumbnailObserver = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const image = entry.target.firstElementChild;
      if (entry.isIntersecting && !image.hasAttribute("src")) thumbnailQueue.add(image);
      else thumbnailQueue.delete(image);
    }
    void renderThumbnails();
  }, {root: rail, rootMargin: "160px 0px"});
  const previous = [...root.querySelectorAll("[data-previous]")];    // above and below the page
  const next = [...root.querySelectorAll("[data-next]")];
  const pageInput = find("[data-page]");
  const translations = find("[data-translations]");
  const status = find("[data-status]");
  const focusNonces = new Set();
  const assignNonces = new Set();
  let menu, target, flashId, growTimer;
  const flashNonces = new Set();
  let component, data, source, pdfjs, pdf, documentTask;
  const views = new Map();
  let placeholders = [];
  let page, width, selection, pendingFocus, flashTimer, reportTimer, scrollFrame;
  let reportedPage;
  let acknowledged;
  let statusKey = "";
  let failed = false;
  let dead = false;

  function setStatus(key) {
    statusKey = key;
    status.hidden = !key;
    status.textContent = data.labels[key] || "";
  }

  // R-02: the C-number is the column's place in data.columns (sorted by col_order in Python).
  function columnNumber(column) {
    const index = column ? data.columns.indexOf(column) : -1;
    return index < 0 ? null : index + 1;
  }

  function columnTag(column) {
    const n = columnNumber(column);
    return n ? fill(data.labels.column_tag, {n}) : "";
  }

  function columnLabel(column, name = column?.name ?? "") {
    const n = columnNumber(column);
    return n ? fill(data.labels.column_label, {n, name}) : String(name);
  }

  function updateControls() {
    pageInput.closest("label").hidden = Boolean(data.page_ratios?.length);
    pageInput.disabled = !pdf;
    pageInput.value = pdf ? page : "";
    pageInput.max = pdf?.numPages ?? 1;
    for (const total of root.querySelectorAll("[data-total]")) {
      if (!pdf) total.textContent = "";
      else if (total.closest(".rezc-pdf-bottom")) total.textContent = fill(data.labels.page_of, {p: page, n: pdf.numPages});
      else total.textContent = "/ " + pdf.numPages;
    }
    for (const button of previous) button.disabled = !pdf || page <= 1;
    for (const button of next) button.disabled = !pdf || page >= pdf.numPages;
  }

  function triggerEvent(payload) {
    component.setTriggerValue("annotation", {event_id: nextEventId(), ...payload});
  }

  function renderSelectionPopover() {
    slot.querySelector(".rezc-pdf-pop")?.remove();
    const view = views.get(selection?.page_num);
    if (!view?.ready || !selection.rects.length) return;
    const first = selection.rects[0];
    const pop = document.createElement("div");
    pop.className = "rezc-pdf-pop";
    const centerX = Math.min(0.92, Math.max(0.08, first.x + first.width / 2));
    const topY = Math.max(0.03, first.y);
    pop.style.left = centerX * 100 + "%";
    pop.style.top = topY * 100 + "%";
    pop.onmousedown = (event) => event.preventDefault();

    for (const col of data.columns) {
      const btn = document.createElement("button");
      btn.type = "button";
      const shortName = String(col.name || "").length > 18
        ? String(col.name).slice(0, 17) + "…"
        : String(col.name || "");
      btn.textContent = columnLabel(col, shortName);
      btn.title = columnLabel(col);
      if (/^#[a-f\d]{6}$/i.test(col.color_hex)) btn.style.backgroundColor = col.color_hex;
      btn.onclick = (event) => {
        event.stopPropagation();
        emit("assign_column", col);
      };
      pop.append(btn);
    }
    view.overlays.append(pop);
  }

  // R-03: the right edge of the page's text, as a fraction of the page width (cached per drawn page).
  function textRightEdge(view) {
    if (view.textRight != null) return view.textRight;
    const box = view.sheet.getBoundingClientRect();
    let right = 0;
    for (const span of view.layer.querySelectorAll("span")) {
      const rect = span.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0 && span.textContent.trim()) right = Math.max(right, rect.right - box.left);
    }
    if (box.width > 0 && right > 0) view.textRight = right / box.width;
    return view.textRight ?? null;
  }

  // R-03: put a column tag in the page's right margin, level with the first line of its highlight.
  // Tags never overlap each other: a tag that would sit on an earlier one moves just below it.
  function placeTag(view, tag, anchor, placed) {
    const sheetWidth = view.sheet.offsetWidth;
    const sheetHeight = view.sheet.offsetHeight;
    if (!sheetWidth || !sheetHeight) {   // page not laid out yet: right edge, first line
      tag.style.right = "4px";
      tag.style.top = Math.max(0.015, anchor.y) * 100 + "%";
      return;
    }
    const tagWidth = tag.offsetWidth;
    const tagHeight = tag.offsetHeight;
    const gap = 4;
    const reserve = 18;   // room for the × that appears on hover, so the tag stays on the page
    const edge = textRightEdge(view);
    const fromText = edge == null ? sheetWidth : edge * sheetWidth + gap;
    const left = Math.max(gap, Math.min(fromText, sheetWidth - tagWidth - reserve - gap));
    let top = (anchor.y + anchor.height / 2) * sheetHeight - tagHeight / 2;
    top = Math.max(gap, Math.min(top, sheetHeight - tagHeight - gap));
    for (const other of placed.sort((first, second) => first.top - second.top)) {
      if (top < other.top + other.height + 2 && top + tagHeight + 2 > other.top) top = other.top + other.height + 2;
    }
    placed.push({top, height: tagHeight});
    tag.style.left = left + "px";
    tag.style.top = top + "px";
  }

  function updateAnnotations(view) {
    if (!view?.ready) return;
    view.saved.replaceChildren();
    view.overlays.replaceChildren();
    view.hits = [];
    const placed = [];
    for (const annotation of data.annotations) {
      if (Number(annotation.page_num) !== view.page) continue;
      let rects = savedRectangles(annotation);
      if (!rects.length) {
        const range = quoteRange(view.layer, annotation.quote_text);
        if (range) rects = rectangles(range, view.sheet);
      }
      const column = data.columns.find((item) => item.id === annotation.column_id);
      const color = annotation.color_hex || column?.color_hex;
      const safeColor = /^#[a-f\d]{6}$/i.test(color) ? color : "#fef08a";
      const marks = addMarks(view.saved, rects, safeColor);
      const fresh = annotation.id != null && annotation.id === flashId;
      if (fresh) for (const mark of marks) mark.classList.add("rezc-pdf-grow");
      if (annotation.kind === "highlight" && annotation.id != null) view.hits.push({annotation, rects});

      const anchor = rects[0];
      const colName = annotation.column_name ?? column?.name ?? "";
      const colTag = columnTag(column);

      if (annotation.kind === "highlight" && anchor) {
        const tag = document.createElement("div");
        tag.className = "rezc-pdf-col-tag";
        tag.style.backgroundColor = safeColor;
        if (colName) tag.title = column ? columnLabel(column, colName) : colName;
        const labelSpan = document.createElement("span");
        labelSpan.textContent = annotation.mark === "key" ? "★" : colTag || "•";
        tag.append(labelSpan);
        if (annotation.id != null) {
          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "rezc-pdf-mini-btn";
          delBtn.textContent = "×";
          delBtn.title = data.labels.delete || "Delete";
          delBtn.onclick = (event) => {
            event.stopPropagation();
            // same as "Remove" in the right-click menu: the quote also leaves its table cell
            triggerEvent({action: "unlink", annotation_id: annotation.id, page_num: view.page});
          };
          tag.append(delBtn);
        }
        if (fresh) tag.classList.add("rezc-pdf-badge-flash");
        tag.tabIndex = 0;   // keyboard users reach the × through :focus-within
        view.overlays.append(tag);
        placeTag(view, tag, anchor, placed);
      }

      if (annotation.kind === "translation" && annotation.translation_text) {
        const collapsed = Boolean(Number(annotation.is_collapsed));
        if (anchor) {
          const card = document.createElement("div");
          card.className = collapsed ? "rezc-pdf-tr-card is-collapsed" : "rezc-pdf-tr-card";
          card.style.left = Math.min(0.75, Math.max(0.01, anchor.x)) * 100 + "%";
          card.style.top = Math.max(0.025, anchor.y) * 100 + "%";

          const head = document.createElement("div");
          head.className = "rezc-pdf-tr-head";
          const titleSpan = document.createElement("span");
          titleSpan.textContent = "💬 " + (data.labels.translation_note || "Translation");
          head.append(titleSpan);

          const actions = document.createElement("span");
          actions.className = "rezc-pdf-tr-actions";
          if (annotation.id != null) {
            const togBtn = document.createElement("button");
            togBtn.type = "button";
            togBtn.className = "rezc-pdf-mini-btn";
            togBtn.textContent = collapsed ? "+" : "−";
            togBtn.title = collapsed ? (data.labels.expand || "Expand") : (data.labels.collapse || "Collapse");
            togBtn.onclick = (event) => {
              event.stopPropagation();
              triggerEvent({
                action: "toggle_translation",
                annotation_id: annotation.id,
                is_collapsed: !collapsed,
                page_num: view.page,
              });
            };
            actions.append(togBtn);

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "rezc-pdf-mini-btn";
            delBtn.textContent = "×";
            delBtn.title = data.labels.delete || "Delete";
            delBtn.onclick = (event) => {
              event.stopPropagation();
              triggerEvent({action: "delete_annotation", annotation_id: annotation.id, page_num: view.page});
            };
            actions.append(delBtn);
          }
          head.append(actions);
          card.append(head);

          if (!collapsed) {
            const body = document.createElement("div");
            body.className = "rezc-pdf-tr-body";
            body.textContent = annotation.translation_text;
            card.append(body);
          }
          view.overlays.append(card);
        }

      }
    }
  }

  function updateTranslations() {
    const list = find("[data-translation-list]");
    list.replaceChildren();
    for (const annotation of data.annotations) {
      if (Number(annotation.page_num) !== page || annotation.kind !== "translation"
          || !annotation.translation_text) continue;
      const note = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = annotation.quote_text;
      const body = document.createElement("p");
      body.textContent = annotation.translation_text;
      note.open = !Number(annotation.is_collapsed);
      note.append(summary, body);
      list.append(note);
    }
    translations.hidden = !list.childElementCount;
  }

  // One short confirmation on the excerpt that was just assigned; CSS turns it off for reduced motion.
  function acceptFlash() {
    const nonce = data.flash?.nonce;
    if (!nonce || flashNonces.has(nonce)) return false;
    flashNonces.add(nonce);
    flashId = data.flash.id;
    clearTimeout(growTimer);
    growTimer = setTimeout(() => { flashId = null; }, 400);
    return true;
  }

  function showFocus() {
    const view = views.get(Number(pendingFocus?.page_num));
    if (!view?.ready) return;
    const {quote_text: quote, quiet, rects: saved} = pendingFocus;
    pendingFocus = null;
    clearTimeout(flashTimer);
    for (const active of views.values()) active.focus?.replaceChildren();
    const range = saved?.length ? null : quoteRange(view.layer, quote);
    const rects = saved?.length ? saved : range ? rectangles(range, view.sheet) : [];
    if (!rects.length) {
      if (quote && !quiet) setStatus("quote_missing");
      return;
    }
    setStatus("");
    addMarks(view.focus, rects, "", true);
    scroll.scrollTop = view.sheet.parentElement.offsetTop +
      Math.max(0, rects[0].y * view.sheet.offsetHeight - scroll.clientHeight / 3);
    if (scroll.scrollWidth > scroll.clientWidth) {
      const left = view.sheet.getBoundingClientRect().left - scroll.getBoundingClientRect().left;
      scroll.scrollLeft += left + rects[0].x * view.sheet.offsetWidth - scroll.clientWidth / 4;
    }
    const layer = view.focus;
    flashTimer = setTimeout(() => layer.replaceChildren(), 2400);
  }

  function release(view) {
    views.delete(view.page);
    view.canvasTask?.cancel();
    view.textTask?.cancel();
    if (view.canvas) {
      view.canvas.width = 0;
      view.canvas.height = 0;
    }
    view.sheet?.remove();
    view.pdfPage?.cleanup();
  }

  async function renderPage(target) {
    const view = {page: target};
    views.set(target, view);
    try {
      const pdfPage = await pdf.getPage(target);
      if (views.get(target) !== view) return;
      view.pdfPage = pdfPage;
      const base = pdfPage.getViewport({scale: 1});
      const viewport = pdfPage.getViewport({scale: width / base.width});
      const sheet = document.createElement("div");
      const canvas = document.createElement("canvas");
      const layer = document.createElement("div");
      const saved = document.createElement("div");
      const focus = document.createElement("div");
      const overlays = document.createElement("div");
      Object.assign(view, {sheet, canvas, layer, saved, focus, overlays});
      sheet.className = "rezc-pdf-sheet";
      sheet.style.height = viewport.height + "px";
      sheet.style.setProperty("--scale-factor", viewport.scale);
      canvas.setAttribute("aria-hidden", "true");
      layer.className = "textLayer";
      saved.className = focus.className = "rezc-pdf-marks";
      overlays.className = "rezc-pdf-overlays";
      sheet.append(canvas, saved, focus, layer, overlays);
      placeholders[target - 1].append(sheet);

      const pixelRatio = Math.min(window.devicePixelRatio || 1, 2,
        8192 / Math.max(viewport.width, viewport.height),
        Math.sqrt(4000000 / (viewport.width * viewport.height)));
      canvas.width = Math.max(1, Math.round(viewport.width * pixelRatio));
      canvas.height = Math.max(1, Math.round(viewport.height * pixelRatio));
      canvas.style.width = viewport.width + "px";
      canvas.style.height = viewport.height + "px";
      view.canvasTask = pdfPage.render({
        canvasContext: canvas.getContext("2d"),
        viewport,
        transform: [canvas.width / viewport.width, 0, 0, canvas.height / viewport.height, 0, 0],
      });
      view.textTask = new pdfjs.TextLayer({
        textContentSource: pdfPage.streamTextContent(), container: layer, viewport,
      });
      await Promise.all([view.canvasTask.promise, view.textTask.render()]);
      if (views.get(target) !== view) return;
      view.ready = true;
      updateAnnotations(view);
      if (target === page && statusKey !== "quote_missing") setStatus("");
      showFocus();
      if (target === page) {
        updateOutlinePage();
        renderWindow();
      }
    } catch {
      if (views.get(target) === view) {
        view.failed = true;
        if (target === page) setStatus("load_error");
      }
    }
  }

  function renderWindow() {
    if (!width) return;
    const radius = data.page_radius ?? 3;
    const start = Math.max(1, page - radius);
    const end = Math.min(pdf.numPages, page + radius);
    for (const view of views.values()) {
      if (view.page < start || view.page > end) {
        if (selection?.page_num === view.page) selection = null;
        release(view);
      }
    }
    // Draw the current page first; its neighbors start once it is on screen.
    const eager = views.get(page)?.ready || views.get(page)?.failed ? radius : 0;
    for (let distance = 0; distance <= eager; distance++) {
      const targets = distance === 0 ? [page] : [page + distance, page - distance];
      for (const target of targets) {
        if (target >= start && target <= end && !views.has(target)) void renderPage(target);
      }
    }
    const current = views.get(page);
    if (statusKey !== "quote_missing") setStatus(current?.failed ? "load_error" : "");
    updateControls();
    updateTranslations();
  }

  function setBranch(section, open) {
    section.children.hidden = !open;
    section.disclosure.setAttribute("aria-expanded", String(open));
    section.disclosure.setAttribute("aria-label", data.labels[open ? "collapse" : "expand"]);
    section.disclosure.textContent = open ? "▾" : "▸";
  }

  function buildOutline() {
    const tree = document.createDocumentFragment();
    const stack = [];
    const entries = mapSections().map((entry, index) => {
      while (stack.length && stack.at(-1).level >= entry.level) stack.pop();
      const parent = stack.at(-1);
      const wrapper = document.createElement("div");
      const row = document.createElement("div");
      row.className = "rezc-pdf-outline-row";
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.outlinePage = entry.page;
      button.textContent = entry.title;
      const disclosure = document.createElement("button");
      disclosure.type = "button";
      disclosure.className = "rezc-pdf-disclosure";
      disclosure.hidden = true;
      const children = document.createElement("div");
      children.className = "rezc-pdf-outline-children";
      const section = {...entry, button, disclosure, children, parent};
      button.onclick = () => {
        preferredSection = section;
        pendingFocus = {page_num: section.page, quote_text: section.anchor, quiet: true};
        goTo(section.page, true);
      };
      disclosure.onclick = () => setBranch(section, children.hidden);
      if (parent && parent.disclosure.hidden) {
        parent.disclosure.hidden = false;
        setBranch(parent, true);
      }
      const marks = document.createElement("span");
      marks.className = "rezc-pdf-dots";
      section.marks = marks;
      section.index = index;
      row.append(disclosure, button, marks);
      wrapper.append(row, children);
      (parent?.children ?? tree).append(wrapper);
      stack.push(section);
      return section;
    });
    outlineTree.replaceChildren(tree);
    outlineEmpty.hidden = Boolean(entries.length);
    outlineEntries = entries.sort((first, second) => first.page - second.page);
    activeSection = preferredSection = null;
    for (const view of views.values()) view.outlineOffsets = null;
  }

  function mapSections() {
    return data.reading_map?.sections ?? data.outline ?? [];
  }

  function columnById(id) {
    return data.columns.find((item) => item.id === id);
  }

  function dot(color) {
    const mark = document.createElement("i");
    if (/^#[a-f\d]{6}$/i.test(color)) mark.style.backgroundColor = color;
    return mark;
  }

  function updateMap() {
    const map = data.reading_map;
    progress.hidden = sidebar.hidden || !map?.total || !rail.hidden;
    progress.querySelector("progress").max = map?.total || 1;
    progress.querySelector("progress").value = map?.done ?? 0;
    progress.querySelector("small").textContent = map?.summary ?? "";
    const sections = mapSections();
    for (const section of outlineEntries) {
      const ids = sections[section.index]?.column_ids ?? [];
      section.marks.replaceChildren(...ids.map((id) => {
        const mark = dot(columnById(id)?.color_hex);
        mark.title = columnById(id) ? columnLabel(columnById(id)) : "";
        return mark;
      }));
      // R-06: no "empty" word per section; a section without quotes is greyed out instead.
      section.button.closest(".rezc-pdf-outline-row").classList.toggle("is-empty", !ids.length && Boolean(map?.total));
    }
    mapLegend.hidden = !map?.total || !outlineEntries.length;
    mapLegend.replaceChildren(dot(""), data.labels.map_with_quotes ?? "");
    emptyColumns.replaceChildren();
    const empty = (map?.empty_columns ?? []).map(columnById).filter(Boolean);
    if (!empty.length) return;
    const title = document.createElement("p");
    title.textContent = data.labels.map_empty_columns;
    emptyColumns.append(title, ...empty.map((column) => {
      const button = document.createElement("button");
      button.type = "button";
      button.append(dot(column.color_hex), columnLabel(column));
      button.setAttribute("aria-pressed", String(column.id === data.active_column_id));
      button.onclick = () => component.setStateValue("picked_column", {column_id: column.id, event_id: nextEventId()});
      return button;
    }));
  }

  // A faint chip under the column picker; it changes the column only when pressed.
  function updateSuggestion() {
    const hint = data.suggestion;
    suggest.hidden = !hint;
    if (!hint) return;
    suggest.textContent = hint.label;
    suggest.title = hint.help;
    suggest.onclick = () => component.setStateValue("picked_column",
      {column_id: hint.column_id, event_id: nextEventId()});
  }

  function updateNotes() {
    const all = data.annotations.filter((item) => item.kind !== "evidence");
    const ids = [...new Set(all.map((item) => item.column_id).filter((id) => id != null))];
    if (noteFilter != null && !ids.includes(noteFilter)) noteFilter = null;
    const chips = document.createElement("div");
    chips.className = "rezc-pdf-chips";
    for (const id of ids.length ? [null, ...ids] : []) {
      const chip = document.createElement("button");
      chip.type = "button";
      if (id == null) chip.textContent = data.labels.map_all;
      else {
        chip.append(dot(columnById(id)?.color_hex), columnTag(columnById(id)));
        chip.title = columnById(id) ? columnLabel(columnById(id)) : "";
      }
      chip.setAttribute("aria-pressed", String(noteFilter === id));
      chip.onclick = () => {
        noteFilter = id;
        updateNotes();
      };
      chips.append(chip);
    }
    const items = all.filter((item) => noteFilter == null || item.column_id === noteFilter).map((item) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "rezc-pdf-note";
      const head = document.createElement("small");
      head.append(dot(item.color_hex), `p.${item.page_num}`, item.mark === "key" ? " ★" : "");
      const body = document.createElement("span");
      body.textContent = item.quote_text;
      button.append(head, body);
      button.onclick = () => {
        pendingFocus = {page_num: item.page_num, quote_text: item.quote_text, rects: savedRectangles(item)};
        goTo(Number(item.page_num), true);
      };
      return button;
    });
    if (!items.length) {
      const none = document.createElement("p");
      none.textContent = data.labels.map_no_notes;
      items.push(none);
    }
    notes.replaceChildren(chips, ...items);
  }

  function outlineOffset(section, view) {
    if (!section.anchor || !view?.ready) return null;
    view.outlineOffsets ??= new Map();
    if (!view.outlineOffsets.has(section)) {
      const range = quoteRange(view.layer, section.anchor);
      const rects = range ? rectangles(range, view.sheet) : [];
      view.outlineOffsets.set(section, rects[0]?.y ?? null);
    }
    return view.outlineOffsets.get(section);
  }

  function updateOutlinePage() {
    if (sidebar.hidden || outline.hidden || !page || !outlineEntries.length) return;
    const view = views.get(page);
    const slotPage = placeholders[page - 1];
    const pageHeight = view?.sheet?.offsetHeight || slotPage.offsetHeight;
    const probe = (scroll.scrollTop - slotPage.offsetTop + scroll.clientHeight / 3 + 2) / pageHeight;
    if (preferredSection?.page !== page) preferredSection = null;
    let current, firstOnPage;
    let resolved = false;
    for (const section of outlineEntries) {
      if (section.page > page) break;
      if (section.page < page) {
        current = section;
        continue;
      }
      firstOnPage ??= section;
      const offset = outlineOffset(section, view);
      if (offset != null) {
        resolved = true;
        if (offset <= probe) current = section;
      }
    }
    if (preferredSection && outlineOffset(preferredSection, view) == null) {
      current = preferredSection;
    } else if (!resolved && firstOnPage) {
      current = firstOnPage;
    }
    current ??= firstOnPage;
    if (current === activeSection) return;
    activeSection?.button.removeAttribute("aria-current");
    activeSection = current;
    if (!current) return;
    current.button.setAttribute("aria-current", "location");
    for (let parent = current.parent; parent; parent = parent.parent) setBranch(parent, true);
    const bounds = current.button.getBoundingClientRect();
    const visible = outline.getBoundingClientRect();
    if (bounds.top < visible.top || bounds.bottom > visible.bottom) {
      outline.scrollTop += bounds.top - visible.top - (outline.clientHeight - bounds.height) / 2;
    }
  }

  function showPanel(tab, open) {
    panelTab = tab;
    sidebar.hidden = !open;
    outline.hidden = !open || tab !== "outline";
    notes.hidden = !open || tab !== "notes";
    rail.hidden = !open || tab !== "thumbnails";
    if (rail.hidden) thumbnailQueue.clear();
    for (const button of sidebarTabs) {
      const selected = button.dataset.tab === tab;
      button.setAttribute("aria-selected", String(selected));
      button.tabIndex = selected ? 0 : -1;
    }
  }

  function switchTab(tab) {
    if (tab === panelTab) return;
    showPanel(tab, !sidebar.hidden);
    component.setStateValue("panel_tab", tab);
    updateMap();
    updateOutlinePage();
    updateThumbnailPage(true);
  }

  for (const button of sidebarTabs) {
    // The thumbnail button is a toggle: pressing it again returns to the section map.
    button.onclick = () => switchTab(button.dataset.tab === "thumbnails" && panelTab === "thumbnails"
      ? "outline" : button.dataset.tab);
    button.onkeydown = (event) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const step = event.key === "ArrowLeft" ? sidebarTabs.length - 1 : 1;
      const nextButton = event.key === "Home" ? sidebarTabs[0] : event.key === "End" ? sidebarTabs.at(-1)
        : sidebarTabs[(sidebarTabs.indexOf(button) + step) % sidebarTabs.length];
      switchTab(nextButton.dataset.tab);
      nextButton.focus();
    };
  }

  async function renderThumbnails() {
    if (renderingThumbnails) return;
    renderingThumbnails = true;
    while (pdf && !rail.hidden && thumbnailQueue.size) {
      const image = thumbnailQueue.values().next().value;
      thumbnailQueue.delete(image);
      if (image.hasAttribute("src")) continue;
      const activePdf = pdf;
      try {
        const target = Number(image.parentElement.dataset.thumbnailPage);
        const pdfPage = await activePdf.getPage(target);
        if (pdf !== activePdf || rail.hidden || !image.isConnected) continue;
        const base = pdfPage.getViewport({scale: 1});
        const viewport = pdfPage.getViewport({scale: Math.min(108 / base.width, 144 / base.height)});
        const canvas = document.createElement("canvas");
        canvas.width = Math.ceil(viewport.width);
        canvas.height = Math.ceil(viewport.height);
        thumbnailTask = pdfPage.render({canvasContext: canvas.getContext("2d"), viewport});
        await thumbnailTask.promise;
        if (pdf !== activePdf || !image.isConnected) continue;
        image.src = canvas.toDataURL("image/webp", 0.8);
        thumbnailCache.set(image, true);
        if (thumbnailCache.size > 64) {
          const oldest = thumbnailCache.keys().next().value;
          thumbnailCache.delete(oldest);
          oldest.removeAttribute("src");
        }
      } catch {
        // The page number remains available as a jump even if its preview fails.
      } finally {
        thumbnailTask = null;
      }
    }
    renderingThumbnails = false;
  }

  function prepareThumbnails() {
    thumbnailButtons = placeholders.map((_, index) => {
      const button = document.createElement("button");
      const image = document.createElement("img");
      const label = document.createElement("span");
      button.type = "button";
      button.dataset.thumbnailPage = index + 1;
      image.alt = "";
      label.textContent = index + 1;
      button.append(image, label);
      button.onclick = () => goTo(index + 1, true);
      return button;
    });
    rail.replaceChildren(...thumbnailButtons);
    for (const button of thumbnailButtons) thumbnailObserver.observe(button);
  }

  function updateThumbnailPage(reveal = false) {
    if (rail.hidden || !pdf) return;
    if (!thumbnailButtons.length) prepareThumbnails();
    if (thumbnailPage === page && !reveal) return;
    thumbnailButtons[thumbnailPage - 1]?.removeAttribute("aria-current");
    const current = thumbnailButtons[page - 1];
    thumbnailPage = page;
    if (!current) return;
    current.setAttribute("aria-current", "page");
    const top = current.offsetTop;
    if (top < rail.scrollTop || top + current.offsetHeight > rail.scrollTop + rail.clientHeight) {
      rail.scrollTop = top - (rail.clientHeight - current.offsetHeight) / 2;
    }
  }

  function layoutPages() {
    const zoom = data.fit_width ? 1 : (data.zoom_percent ?? 100) / 100;
    const newWidth = Math.round(scroll.clientWidth * zoom);
    if (!newWidth || !placeholders.length) return;
    const current = placeholders[page - 1];
    const offset = current && width ? (scroll.scrollTop - current.offsetTop) / width : 0;
    const horizontalRange = scroll.scrollWidth - scroll.clientWidth;
    const horizontalOffset = horizontalRange > 0 ? scroll.scrollLeft / horizontalRange : 0.5;
    if (newWidth !== width) {
      for (const view of views.values()) release(view);
      selection = null;
      width = newWidth;
      placeholders.forEach((placeholder, index) => {
        placeholder.style.width = width + "px";
        placeholder.style.height = width * (data.page_ratios?.[index] ?? Math.SQRT2) + "px";
      });
      scroll.scrollLeft = horizontalOffset * (scroll.scrollWidth - scroll.clientWidth);
    }
    // Leave enough room to align the final page with the top of the viewport.
    slot.style.paddingBottom = Math.max(0, scroll.clientHeight - placeholders.at(-1).offsetHeight) + "px";
    if (current) scroll.scrollTop = current.offsetTop + Math.max(0, offset) * width;
    if (page) renderWindow();
  }

  function reportPage(immediate = false) {
    clearTimeout(reportTimer);
    if (!data.page_ratios?.length || page === reportedPage) return;
    const publish = () => {
      reportedPage = page;
      component.setStateValue("visible_page", {page_num: page, event_id: nextEventId()});
    };
    if (immediate) publish();
    else reportTimer = setTimeout(publish, 600);
  }

  function goTo(requestedPage, immediate = false) {
    if (!pdf) return;
    const target = Math.max(1, Math.min(pdf.numPages, Math.trunc(requestedPage) || 1));
    if (pendingFocus && Number(pendingFocus.page_num) !== target) pendingFocus = null;
    selection = null;
    renderSelectionPopover();
    setStatus("");
    page = target;
    scroll.scrollTop = placeholders[page - 1].offsetTop;
    renderWindow();
    showFocus();
    updateOutlinePage();
    updateThumbnailPage();
    reportPage(immediate);
  }

  function onScroll() {
    if (scrollFrame) return;
    scrollFrame = requestAnimationFrame(() => {
      scrollFrame = null;
      if (!pdf || !width) return;
      const top = scroll.scrollTop + 2;
      let low = 0;
      let high = placeholders.length - 1;
      while (low < high) {
        const middle = Math.ceil((low + high) / 2);
        if (placeholders[middle].offsetTop <= top) low = middle;
        else high = middle - 1;
      }
      if (page === low + 1) {
        updateOutlinePage();
        return;
      }
      page = low + 1;
      pendingFocus = null;
      setStatus("");
      renderWindow();
      updateOutlinePage();
      updateThumbnailPage();
      reportPage();
    });
  }

  function acceptFocus() {
    const request = data.focus_request;
    if (!request?.nonce || focusNonces.has(request.nonce)) return;
    focusNonces.add(request.nonce);
    pendingFocus = request;
  }

  function resetDocument() {
    closeMenu();
    clearTimeout(reportTimer);
    cancelAnimationFrame(scrollFrame);
    scrollFrame = null;
    for (const view of views.values()) release(view);
    placeholders = [];
    thumbnailObserver.disconnect();
    thumbnailTask?.cancel();
    thumbnailQueue.clear();
    thumbnailCache.clear();
    thumbnailButtons = [];
    thumbnailPage = null;
    rail.replaceChildren();
    activeSection?.button.removeAttribute("aria-current");
    activeSection = preferredSection = null;
    page = width = reportedPage = null;
    if (documentTask) void documentTask.destroy().catch(() => {});
    documentTask = null;
    pdf = selection = pendingFocus = null;
    clearTimeout(flashTimer);
    translations.hidden = true;
    slot.replaceChildren();
    focusNonces.clear();
  }

  async function openDocument() {
    resetDocument();
    failed = false;
    acceptFocus();
    updateControls();
    if (!source) {
      setStatus("empty");
      return;
    }
    setStatus("loading");
    const requestedSource = source;
    let task;
    try {
      pdfjs = await loadPdfJs();
      if (dead || requestedSource !== source || documentTask) return;
      const encoded = requestedSource.replace(/^data:application\/pdf;base64,/i, "");
      const bytes = Uint8Array.from(atob(encoded), (character) => character.charCodeAt(0));
      task = pdfjs.getDocument({
        data: bytes, isEvalSupported: false,
        cMapUrl: PDFJS + "/cmaps/", cMapPacked: true,
        standardFontDataUrl: PDFJS + "/standard_fonts/",
      });
      documentTask = task;
      const loaded = await task.promise;
      if (dead || documentTask !== task) return;
      pdf = loaded;
      placeholders = Array.from({length: pdf.numPages}, (_, index) => {
        const placeholder = document.createElement("div");
        placeholder.dataset.pdfPage = index + 1;
        return placeholder;
      });
      slot.replaceChildren(...placeholders);
      layoutPages();
      reportedPage = Number(pendingFocus?.page_num ?? data.initial_page);
      goTo(pendingFocus?.page_num ?? data.initial_page);
    } catch {
      if (!dead && requestedSource === source && (!task || task === documentTask)) {
        failed = true;
        setStatus("load_error");
      }
    }
  }

  function captureSelection() {
    const native = window.getSelection();
    selection = null;
    if (native && !native.isCollapsed && native.rangeCount) {
      const range = native.getRangeAt(0);
      const view = [...views.values()].find((candidate) => candidate.ready &&
        candidate.layer.contains(range.startContainer) && candidate.layer.contains(range.endContainer));
      if (view) {
        // Range.toString() omits PDF.js line-break nodes. Native selection includes them.
        // Line breaks stay in: Python and cleanQuote() need them to join hyphenated words.
        const quote = native.toString().trim();
        const rects = rectangles(range, view.sheet);
        if (quote && rects.length) selection = {page_num: view.page, quote_text: quote, rects};
      }
    }
    renderSelectionPopover();
    updateControls();
  }

  function activeColumn() {
    return data.columns.find((item) => item.id === data.active_column_id) ?? data.columns[0];
  }

  // The "Assign" button lives in the app toolbar; the selection lives here.
  function acceptAssign() {
    const nonce = data.assign_request?.nonce;
    if (!nonce || assignNonces.has(nonce)) return;
    assignNonces.add(nonce);
    if (!selection) setStatus("select_first");
    else setTimeout(() => emit("assign_column"), 0);
  }

  function emit(action, explicitColumn = null, extra = {}) {
    if (!selection) return;
    const column = explicitColumn ?? activeColumn();
    if ((action === "assign_column" || action === "highlight") && !column) return;
    triggerEvent({
      action, ...selection, column_id: column?.id ?? null,
      color_hex: column?.color_hex ?? "#FEF08A", ...extra,
    });
    clearSelection();
  }

  function clearSelection() {
    selection = null;
    window.getSelection()?.removeAllRanges();
    closeMenu();
    renderSelectionPopover();
    updateControls();
  }

  function selectedText() {
    return selection?.quote_text ?? target?.quote_text ?? "";
  }

  function selectedPage() {
    return selection?.page_num ?? Number(target?.page_num);
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      setStatus("copied");
    } catch {
      setStatus("copy_failed");
    }
  }

  function copyWithCitation() {
    const cite = data.cite ?? {};
    const source = [cite.author, cite.year, "p." + selectedPage()].filter(Boolean).join(", ");
    void copy(`"${cleanQuote(selectedText())}" (${source})`);
    closeMenu();
  }

  function copyAsPrompt() {
    const {labels, cite = {}} = data;
    void copy([`${labels.prompt_paper}: ${cite.title ?? ""}`, `${labels.prompt_page}: ${selectedPage()}`,
      `${labels.prompt_quote}: "${cleanQuote(selectedText())}"`].join("\n"));
    closeMenu();
  }

  function openExternal(prefix, suffix) {
    const {url, truncated} = externalUrl(prefix, cleanQuote(selectedText()), suffix);
    window.open(url, "_blank", "noopener");
    closeMenu();
    if (truncated) setStatus("truncated");
  }

  const translateSelection = () => openExternal(
    `https://translate.google.com/?sl=auto&tl=${encodeURIComponent(data.translate_to ?? "en")}&text=`, "&op=translate");
  const lookUpSelection = () => openExternal("https://scholar.google.com/scholar?q=", "");

  function removeHighlight() {
    if (target?.id == null) return;
    triggerEvent({action: "unlink", annotation_id: target.id, page_num: Number(target.page_num)});
    clearSelection();
  }

  function closeMenu() {
    menu?.remove();
    menu = null;
    target = null;
  }

  function menuButton(label, hint, action, color) {
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("role", "menuitem");
    const text = document.createElement("span");
    if (color && /^#[a-f\d]{6}$/i.test(color)) {
      const dot = document.createElement("i");
      dot.style.backgroundColor = color;
      text.append(dot);
    }
    text.append(label);
    const key = document.createElement("kbd");
    key.textContent = hint;
    button.append(text, key);
    button.onclick = (event) => {
      event.stopPropagation();
      action();
    };
    return button;
  }

  function askNote() {
    if (!menu || !selection || !activeColumn()) return;
    let input = menu.querySelector("input");
    if (!input) {
      input = document.createElement("input");
      input.type = "text";
      input.maxLength = 300;
      input.placeholder = data.labels.menu_note_placeholder;
      input.onkeydown = (event) => {
        event.stopPropagation();
        if (event.key === "Enter") emit("assign_column", null, {note: input.value});
        if (event.key === "Escape") closeMenu();
      };
      menu.querySelector("[data-note]").after(input);
    }
    input.focus();
  }

  function openMenu(x, y, hit) {
    closeMenu();
    target = hit;
    const {labels} = data;
    menu = document.createElement("div");
    menu.className = "rezc-pdf-menu";
    menu.setAttribute("role", "menu");
    // Keep the text selected while the menu is used; the note box still takes focus.
    menu.onmousedown = (event) => { if (event.target.tagName !== "INPUT") event.preventDefault(); };
    if (selection) {
      const column = activeColumn();
      if (column) {
        menu.append(menuButton(labels.menu_assign_last, "Enter", () => emit("assign_column")));
        const title = document.createElement("p");
        title.textContent = labels.menu_assign_to;
        const list = document.createElement("div");
        list.className = "rezc-pdf-menu-columns";
        data.columns.forEach((item, index) => list.append(menuButton(
          columnLabel(item), index < 9 ? String(index + 1) : "",
          () => emit("assign_column", item), item.color_hex)));
        menu.append(title, list);
        const note = menuButton(labels.menu_note, "Shift+A", askNote);
        note.dataset.note = "";
        menu.append(note);
      }
      menu.append(
        menuButton(labels.menu_highlight_only, "H", () => emit("highlight_only")),
        menuButton(labels.menu_key_quote, "Q", () => emit("key_quote")),
      );
    }
    menu.append(
      menuButton(labels.menu_copy_cite, "Alt+C", copyWithCitation),
      menuButton(labels.menu_copy_prompt, "Alt+Shift+C", copyAsPrompt),
      menuButton(labels.menu_translate, "T", translateSelection),
      menuButton(labels.menu_scholar, "S", lookUpSelection),
    );
    if (hit) menu.append(menuButton(labels.menu_remove, "Del", removeHighlight));
    slot.querySelector(".rezc-pdf-pop")?.remove();     // the column chips would cover the menu
    root.append(menu);
    // Keep the whole menu on screen: the viewer can reach below the bottom of the window.
    const box = root.getBoundingClientRect();
    const bottom = Math.min(box.bottom, window.innerHeight);
    menu.style.left = Math.max(0, Math.min(x - box.left, box.width - menu.offsetWidth - 4)) + "px";
    menu.style.top = Math.min(y, bottom - menu.offsetHeight - 4) - box.top + "px";
  }

  function highlightAt(x, y) {
    for (const view of views.values()) {
      if (!view.ready) continue;
      const box = view.sheet.getBoundingClientRect();
      if (x < box.left || x > box.right || y < box.top || y > box.bottom) continue;
      const px = (x - box.left) / box.width;
      const py = (y - box.top) / box.height;
      return view.hits?.find(({rects}) => rects.some((rect) => px >= rect.x && px <= rect.x + rect.width
        && py >= rect.y && py <= rect.y + rect.height))?.annotation ?? null;
    }
    return null;
  }

  function onContextMenu(event) {
    if (!slot.contains(event.target)) return;
    captureSelection();
    const hit = highlightAt(event.clientX, event.clientY);
    if (!selection && !hit) {
      closeMenu();
      return;                       // nothing of ours here: keep the browser's own menu
    }
    event.preventDefault();
    openMenu(event.clientX, event.clientY, hit);
  }

  function onKeyDown(event) {
    if (event.key === "Escape") return closeMenu();
    if (event.ctrlKey || event.metaKey || event.repeat) return;
    if (event.target.closest?.("input, textarea, select, [contenteditable='true']")) return;
    if (document.querySelector('[role="dialog"]')) return;
    const native = window.getSelection();
    const inPdf = native && !native.isCollapsed && slot.contains(native.anchorNode);
    if (!menu && !(selection && inPdf)) return;
    const run = (action) => {
      event.preventDefault();
      action();
    };
    if (event.altKey) {
      if (event.code === "KeyC") run(event.shiftKey ? copyAsPrompt : copyWithCitation);
      return;
    }
    const key = event.key.toLowerCase();
    if (event.shiftKey) {
      if (key === "a" && selection) {
        run(() => {
          if (!menu) {
            const box = native.getRangeAt(0).getBoundingClientRect();
            openMenu(box.left, box.bottom, null);
          }
          askNote();
        });
      }
      return;
    }
    if (key === "t") return run(translateSelection);
    if (key === "s") return run(lookUpSelection);
    if (key === "delete" && target) return run(removeHighlight);
    if (!selection) return;
    // Enter on a focused menu item presses that item.
    if (key === "enter" && !event.target.closest?.("button")) run(() => emit("assign_column"));
    else if (key === "h") run(() => emit("highlight_only"));
    else if (key === "q") run(() => emit("key_quote"));
    else if (/^[1-9]$/.test(key) && data.columns[Number(key) - 1]) {
      run(() => emit("assign_column", data.columns[Number(key) - 1]));
    }
  }

  function onOutsidePointer(event) {
    if (menu && !menu.contains(event.target)) closeMenu();
  }

  for (const button of previous) button.onclick = () => goTo(page - 1);
  for (const button of next) button.onclick = () => goTo(page + 1);
  pageInput.onchange = () => goTo(Number(pageInput.value));
  root.onpointerup = (event) => {
    if (event.button === 2 || event.target.closest?.(".rezc-pdf-pop, .rezc-pdf-menu")) return;
    if (slot.contains(event.target)) captureSelection();
  };
  root.oncontextmenu = onContextMenu;
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("pointerdown", onOutsidePointer);
  scroll.addEventListener("scroll", closeMenu, {passive: true});
  root.onkeyup = (event) => {
    if (slot.contains(event.target) || event.target === scroll) captureSelection();
  };
  scroll.addEventListener("scroll", onScroll, {passive: true});
  const observer = new ResizeObserver(() => {
    if (pdf && scroll.clientWidth > 0) layoutPages();
  });
  observer.observe(scroll);

  return {
    update(nextComponent) {
      component = nextComponent;
      const previousData = data;
      data = component.data;
      const flashing = acceptFlash();
      root.dataset.tone = data.paper_tone ?? "white";
      showPanel(data.panel_tab ?? "outline", Boolean(data.panel_open));
      sidebar.setAttribute("aria-label", data.labels.navigation_panel);
      find("[data-sidebar-tabs]").setAttribute("aria-label", data.labels.navigation_panel);
      sidebarTabs[2].setAttribute("aria-label", data.labels.thumbnails);
      sidebarTabs[2].title = data.labels.thumbnails;
      for (const [button, panel] of [[sidebarTabs[0], outline], [sidebarTabs[1], notes], [sidebarTabs[2], rail]]) {
        const id = component.key + "-" + button.dataset.tab;
        button.id = id + "-tab";
        panel.id = id + "-panel";
        button.setAttribute("aria-controls", panel.id);
        panel.setAttribute("aria-labelledby", button.id);
      }
      const shape = (value) => JSON.stringify((value?.reading_map?.sections ?? value?.outline ?? [])
        .map((entry) => [entry.level, entry.title, entry.page, entry.anchor]));
      if (!previousData || shape(previousData) !== shape(data)) buildOutline();
      else if (previousData?.labels.collapse !== data.labels.collapse) {
        for (const section of outlineEntries) {
          if (!section.disclosure.hidden) setBranch(section, !section.children.hidden);
        }
      }
      for (const element of root.querySelectorAll("[data-label]")) {
        element.textContent = data.labels[element.dataset.label];
      }
      updateMap();
      updateNotes();
      updateSuggestion();
      for (const [element, key] of [...previous.map((button) => [button, "previous_page"]),
        ...next.map((button) => [button, "next_page"]), [scroll, "document"]]) {
        element.setAttribute("aria-label", data.labels[key]);
      }
      // R-05: the pager under the page shows text buttons (prev_page_text / next_page_text); the text is the name.
      for (const [buttons, key] of [[previous, "prev_page_text"], [next, "next_page_text"]]) {
        for (const button of buttons.filter((item) => item.closest(".rezc-pdf-bottom"))) {
          button.textContent = data.labels[key];
          button.removeAttribute("aria-label");
        }
      }
      setStatus(statusKey);
      const nextSource = pdfSource(component);
      if (data.pdf_id && !nextSource) {
        // Python thinks the browser holds this PDF but it does not: ask for it again.
        acknowledged = null;
        setStatus("loading");
        component.setStateValue("pdf_cached", "");
        return;
      }
      if (data.pdf_id && data.pdf_base64 && acknowledged !== data.pdf_id) {
        acknowledged = data.pdf_id;
        component.setStateValue("pdf_cached", data.pdf_id);
      }
      if (source !== nextSource || failed) {
        source = nextSource;
        void openDocument();
      } else {
        if (pdf && (previousData?.zoom_percent !== data.zoom_percent
            || previousData?.fit_width !== data.fit_width
            || previousData?.panel_open !== data.panel_open
            || previousData?.panel_tab !== data.panel_tab)) {
          layoutPages();
          updateThumbnailPage(true);
        }
        updateOutlinePage();
        acceptFocus();
        if (pendingFocus && pdf && previousData?.focus_request?.nonce !== data.focus_request?.nonce) {
          // Python already knows the page for a jump it requested.
          reportedPage = Number(pendingFocus.page_num);
          goTo(pendingFocus.page_num);
        }
        if (flashing || JSON.stringify(previousData?.annotations) !== JSON.stringify(data.annotations)
            || JSON.stringify(previousData?.columns) !== JSON.stringify(data.columns)
            || JSON.stringify(previousData?.labels) !== JSON.stringify(data.labels)) {
          for (const view of views.values()) updateAnnotations(view);
          updateTranslations();
          renderSelectionPopover();
        }
        updateControls();
        acceptAssign();
      }
    },
    destroy() {
      dead = true;
      observer.disconnect();
      scroll.removeEventListener("scroll", onScroll);
      scroll.removeEventListener("scroll", closeMenu);
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onOutsidePointer);
      resetDocument();
    },
  };
}

export default function (component) {
  const root = component.parentElement.querySelector(".rezc-pdf-annotator");
  if (!root) return;
  let reader = readers.get(root);
  if (!reader) {
    reader = createReader(root);
    readers.set(root, reader);
  }
  reader.update(component);
  return () => {
    reader.destroy();
    readers.delete(root);
  };
}
