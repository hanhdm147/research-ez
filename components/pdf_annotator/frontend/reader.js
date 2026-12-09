const PDFJS = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38";
let eventSeq = 0;

function nextEventId() {
  eventSeq += 1;
  return `pdf-ev-${Date.now()}-${eventSeq}`;
}
let pdfjsPromise;
const readers = new WeakMap();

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

function createReader(root) {
  const find = (selector) => root.querySelector(selector);
  const scroll = find("[data-scroll]");
  const slot = find("[data-sheet]");
  const previous = [...root.querySelectorAll("[data-previous]")];    // above and below the page
  const next = [...root.querySelectorAll("[data-next]")];
  const pageInput = find("[data-page]");
  const columnInput = find("[data-column]");
  const highlight = find('[data-label="highlight"]');
  const translate = find('[data-label="translate"]');
  const translations = find("[data-translations]");
  const status = find("[data-status]");
  const focusNonces = new Set();
  let component, data, source, pdfjs, pdf, documentTask;
  let page, view, work, selection, pendingFocus, flashTimer;
  let statusKey = "";
  let failed = false;
  let dead = false;

  function setStatus(key) {
    statusKey = key;
    status.hidden = !key;
    status.textContent = data.labels[key] || "";
  }

  function updateControls() {
    pageInput.disabled = !pdf;
    pageInput.value = pdf ? page : "";
    pageInput.max = pdf?.numPages ?? 1;
    for (const total of root.querySelectorAll("[data-total]")) {
      total.textContent = pdf ? (total.closest(".rezc-pdf-bottom") ? `${page} / ` : "/ ") + pdf.numPages : "";
    }
    for (const button of previous) button.disabled = !pdf || page <= 1;
    for (const button of next) button.disabled = !pdf || page >= pdf.numPages;
    highlight.disabled = !selection || !columnInput.value;
    translate.disabled = !selection;
  }

  function triggerEvent(payload) {
    component.setTriggerValue("annotation", {event_id: nextEventId(), ...payload});
  }

  function renderSelectionPopover() {
    if (!view?.overlays) return;
    view.overlays.querySelector(".rezc-pdf-pop")?.remove();
    if (!selection?.rects?.length) return;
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
      const orderTag = col.col_order ? `${col.col_order}. ` : "";
      const shortName = String(col.name || "").length > 18
        ? String(col.name).slice(0, 17) + "…"
        : String(col.name || "");
      btn.textContent = `${orderTag}${shortName}`;
      btn.title = `${orderTag}${col.name || ""}`;
      if (/^#[a-f\d]{6}$/i.test(col.color_hex)) btn.style.backgroundColor = col.color_hex;
      btn.onclick = (event) => {
        event.stopPropagation();
        emit("assign_column", col);
      };
      pop.append(btn);
    }

    const trBtn = document.createElement("button");
    trBtn.type = "button";
    trBtn.className = "rezc-pdf-pop-tr";
    trBtn.textContent = "🌐 " + (data.labels.translate || "Translate");
    trBtn.onclick = (event) => {
      event.stopPropagation();
      emit("translate");
    };
    pop.append(trBtn);
    view.overlays.append(pop);
  }

  function updateAnnotations() {
    if (!view?.ready) return;
    view.saved.replaceChildren();
    view.overlays.replaceChildren();
    const list = find("[data-translation-list]");
    list.replaceChildren();
    for (const annotation of data.annotations) {
      if (Number(annotation.page_num) !== page) continue;
      let rects = savedRectangles(annotation);
      if (!rects.length) {
        const range = quoteRange(view.layer, annotation.quote_text);
        if (range) rects = rectangles(range, view.sheet);
      }
      const column = data.columns.find((item) => item.id === annotation.column_id);
      const color = annotation.color_hex || column?.color_hex;
      const safeColor = /^#[a-f\d]{6}$/i.test(color) ? color : "#fef08a";
      addMarks(view.saved, rects, safeColor);

      const anchor = rects[0];
      const colOrder = annotation.col_order ?? column?.col_order;
      const colName = annotation.column_name ?? column?.name ?? "";

      if (annotation.kind === "highlight" && anchor) {
        const tag = document.createElement("div");
        tag.className = "rezc-pdf-col-tag";
        tag.style.left = Math.min(0.95, Math.max(0.01, anchor.x)) * 100 + "%";
        tag.style.top = Math.max(0.015, anchor.y) * 100 + "%";
        tag.style.backgroundColor = safeColor;
        if (colName) tag.title = colOrder ? `C${colOrder}: ${colName}` : colName;
        const labelSpan = document.createElement("span");
        labelSpan.textContent = colOrder ? `[C${colOrder}]` : "•";
        tag.append(labelSpan);
        if (annotation.id != null) {
          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "rezc-pdf-mini-btn";
          delBtn.textContent = "×";
          delBtn.title = data.labels.delete || "Delete";
          delBtn.onclick = (event) => {
            event.stopPropagation();
            triggerEvent({action: "delete_annotation", annotation_id: annotation.id, page_num: page});
          };
          tag.append(delBtn);
        }
        view.overlays.append(tag);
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
                page_num: page,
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
              triggerEvent({action: "delete_annotation", annotation_id: annotation.id, page_num: page});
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

        const note = document.createElement("details");
        const summary = document.createElement("summary");
        summary.textContent = annotation.quote_text;
        const body = document.createElement("p");
        body.textContent = annotation.translation_text;
        note.open = !collapsed;
        note.append(summary, body);
        list.append(note);
      }
    }
    translations.hidden = !list.childElementCount;
    renderSelectionPopover();
  }

  function showFocus() {
    if (!pendingFocus || !view?.ready) return;
    const {quote_text: quote} = pendingFocus;
    pendingFocus = null;
    clearTimeout(flashTimer);
    view.focus.replaceChildren();
    const range = quoteRange(view.layer, quote);
    const rects = range ? rectangles(range, view.sheet) : [];
    if (!rects.length) {
      if (quote) setStatus("quote_missing");
      return;
    }
    setStatus("");
    addMarks(view.focus, rects, "", true);
    scroll.scrollTop = Math.max(0, rects[0].y * view.sheet.offsetHeight - scroll.clientHeight / 3);
    const layer = view.focus;
    flashTimer = setTimeout(() => layer.replaceChildren(), 2400);
  }

  async function renderPage() {
    if (!pdf || dead || scroll.clientWidth < 1) return;
    work?.canvas?.cancel();
    work?.text?.cancel();
    const current = {page, width: scroll.clientWidth};
    work = current;
    const oldScroll = view?.page === page ? scroll.scrollTop : 0;
    selection = null;
    view = null;
    translations.hidden = true;
    updateControls();
    setStatus("loading");
    try {
      const pdfPage = await pdf.getPage(current.page);
      if (work !== current) return;
      const base = pdfPage.getViewport({scale: 1});
      const viewport = pdfPage.getViewport({scale: current.width / base.width});
      const sheet = document.createElement("div");
      const canvas = document.createElement("canvas");
      const layer = document.createElement("div");
      const saved = document.createElement("div");
      const focus = document.createElement("div");
      const overlays = document.createElement("div");
      sheet.className = "rezc-pdf-sheet";
      sheet.style.height = viewport.height + "px";
      sheet.style.setProperty("--scale-factor", viewport.scale);
      canvas.setAttribute("aria-hidden", "true");
      layer.className = "textLayer";
      saved.className = focus.className = "rezc-pdf-marks";
      overlays.className = "rezc-pdf-overlays";
      sheet.append(canvas, saved, focus, layer, overlays);
      slot.replaceChildren(sheet);

      const pixelRatio = Math.min(window.devicePixelRatio || 1,
        8192 / Math.max(viewport.width, viewport.height),
        Math.sqrt(16000000 / (viewport.width * viewport.height)));
      canvas.width = Math.max(1, Math.round(viewport.width * pixelRatio));
      canvas.height = Math.max(1, Math.round(viewport.height * pixelRatio));
      canvas.style.width = viewport.width + "px";
      canvas.style.height = viewport.height + "px";
      current.canvas = pdfPage.render({
        canvasContext: canvas.getContext("2d"),
        viewport,
        transform: [canvas.width / viewport.width, 0, 0, canvas.height / viewport.height, 0, 0],
      });
      current.text = new pdfjs.TextLayer({
        textContentSource: pdfPage.streamTextContent(), container: layer, viewport,
      });
      await Promise.all([current.canvas.promise, current.text.render()]);
      if (work !== current) return;
      view = {sheet, layer, saved, focus, overlays, page, ready: true};
      setStatus("");
      updateAnnotations();
      scroll.scrollTop = oldScroll;
      showFocus();
    } catch {
      if (work === current) {
        slot.replaceChildren();
        setStatus("load_error");
      }
    }
  }

  function goTo(requestedPage) {
    if (!pdf) return;
    const target = Math.max(1, Math.min(pdf.numPages, Math.trunc(requestedPage) || 1));
    if (page !== target || (!view && work?.page !== target)) {
      page = target;
      void renderPage();
    } else {
      updateControls();
      showFocus();
    }
  }

  function acceptFocus() {
    const request = data.focus_request;
    if (!request?.nonce || focusNonces.has(request.nonce)) return;
    focusNonces.add(request.nonce);
    pendingFocus = request;
  }

  function resetDocument() {
    work?.canvas?.cancel();
    work?.text?.cancel();
    work = null;
    if (documentTask) void documentTask.destroy().catch(() => {});
    documentTask = null;
    pdf = view = selection = pendingFocus = null;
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
    if (view?.ready && native && !native.isCollapsed && native.rangeCount) {
      const range = native.getRangeAt(0);
      if (view.layer.contains(range.startContainer) && view.layer.contains(range.endContainer)) {
        // Range.toString() omits PDF.js line-break nodes. Native selection includes them.
        const quote = native.toString().replace(/\s+/g, " ").trim();
        const rects = rectangles(range, view.sheet);
        if (quote && rects.length) selection = {page_num: page, quote_text: quote, rects};
      }
    }
    renderSelectionPopover();
    updateControls();
  }

  function emit(action, explicitColumn = null) {
    if (!selection) return;
    const column = explicitColumn ?? data.columns.find((item) => String(item.id) === columnInput.value);
    if ((action === "assign_column" || action === "highlight") && !column) return;
    triggerEvent({
      action, ...selection, column_id: column?.id ?? null,
      color_hex: column?.color_hex ?? "#FEF08A",
    });
    selection = null;
    window.getSelection()?.removeAllRanges();
    renderSelectionPopover();
    updateControls();
  }

  for (const button of previous) button.onclick = () => goTo(page - 1);
  for (const button of next) button.onclick = () => goTo(page + 1);
  pageInput.onchange = () => goTo(Number(pageInput.value));
  columnInput.onchange = updateControls;
  highlight.onmousedown = translate.onmousedown = (event) => event.preventDefault();
  highlight.onclick = () => emit("assign_column");
  translate.onclick = () => emit("translate");
  root.onpointerup = (event) => {
    if (event.target.closest?.(".rezc-pdf-pop")) return;
    if (slot.contains(event.target)) captureSelection();
  };
  root.onkeyup = (event) => {
    if (slot.contains(event.target) || event.target === scroll) captureSelection();
  };
  const observer = new ResizeObserver(() => {
    if (pdf && scroll.clientWidth > 0 && work?.width !== scroll.clientWidth) void renderPage();
  });
  observer.observe(scroll);

  return {
    update(nextComponent) {
      component = nextComponent;
      data = component.data;
      for (const element of root.querySelectorAll("[data-label]")) {
        element.textContent = data.labels[element.dataset.label];
      }
      for (const [element, key] of [...previous.map((button) => [button, "previous_page"]),
        ...next.map((button) => [button, "next_page"]), [scroll, "document"], [columnInput, "column"]]) {
        element.setAttribute("aria-label", data.labels[key]);
      }
      const columnId = columnInput.value;
      columnInput.replaceChildren(...data.columns.map((column) =>
        new Option(column.col_order ? `${column.col_order}. ${column.name}` : column.name, String(column.id))));
      if (data.columns.some((column) => String(column.id) === columnId)) columnInput.value = columnId;
      columnInput.hidden = !data.columns.length;
      setStatus(statusKey);
      if (source !== data.pdf_base64 || failed) {
        source = data.pdf_base64;
        void openDocument();
      } else {
        acceptFocus();
        if (pendingFocus && pdf) goTo(pendingFocus.page_num);
        updateAnnotations();
        updateControls();
      }
    },
    destroy() {
      dead = true;
      observer.disconnect();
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
