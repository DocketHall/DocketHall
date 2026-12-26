/**
 * Runs in the browser. Reads a PDF's tag tree with PDF.js and builds a web page from the tags alone, so that the
 * content can be tried in a narrow window. What the file does not tag is not on that page, and is listed apart.
 */
import * as pdfjs from '/pdfjs/legacy/build/pdf.mjs';

pdfjs.GlobalWorkerOptions.workerSrc = '/pdfjs/legacy/build/pdf.worker.mjs';

const TAGS = {
  Document: 'div', Sect: 'section', Div: 'div', Part: 'div', Art: 'article', NonStruct: 'span', Span: 'span', P: 'p',
  H: 'h2', H1: 'h1', H2: 'h2', H3: 'h3', H4: 'h4', H5: 'h5', H6: 'h6', L: 'ul', LI: 'li', Lbl: 'span', LBody: 'div',
  Table: 'table', THead: 'thead', TBody: 'tbody', TFoot: 'tfoot', TR: 'tr', TH: 'th', TD: 'td', Caption: 'caption',
  Link: 'span', Reference: 'span', Note: 'aside', TOC: 'ul', TOCI: 'li', Figure: 'span', Form: 'span', Quote: 'q', BlockQuote: 'blockquote',
};

const multiply = (m, n) => pdfjs.Util.transform(m, n);

/** Whether most of `inner` lies within `outer`: both are [left, bottom, right, top]. */
function holds(outer, inner) {
  const wide = Math.max(0, Math.min(outer[2], inner[2]) - Math.max(outer[0], inner[0]));
  const high = Math.max(0, Math.min(outer[3], inner[3]) - Math.max(outer[1], inner[1]));
  return wide * high >= 0.9 * (inner[2] - inner[0]) * (inner[3] - inner[1]);
}

/** Where each piece of marked content draws pictures or shapes, in PDF units, for figures with no box of their own. */
async function drawnBoxes(page) {
  const { fnArray, argsArray } = await page.getOperatorList();
  const boxes = {};
  const pictures = []; // the marks around each image that is drawn
  const marks = [];
  const stack = [];
  let ctm = [1, 0, 0, 1, 0, 0];
  const add = (x0, y0, x1, y1) => {
    const corners = [[x0, y0], [x0, y1], [x1, y0], [x1, y1]].map(([x, y]) => [ctm[0] * x + ctm[2] * y + ctm[4], ctm[1] * x + ctm[3] * y + ctm[5]]);
    const xs = corners.map((c) => c[0]);
    const ys = corners.map((c) => c[1]);
    for (const mark of marks.filter((m) => m !== null)) {
      const b = boxes[mark] ?? [Infinity, Infinity, -Infinity, -Infinity];
      boxes[mark] = [Math.min(b[0], ...xs), Math.min(b[1], ...ys), Math.max(b[2], ...xs), Math.max(b[3], ...ys)];
    }
  };
  fnArray.forEach((fn, i) => {
    const args = argsArray[i];
    const { OPS } = pdfjs;
    if (fn === OPS.save) stack.push(ctm);
    else if (fn === OPS.restore) ctm = stack.pop() ?? ctm;
    else if (fn === OPS.transform) ctm = multiply(ctm, args);
    else if (fn === OPS.paintFormXObjectBegin) { stack.push(ctm); if (args[0]) ctm = multiply(ctm, args[0]); }
    else if (fn === OPS.paintFormXObjectEnd) ctm = stack.pop() ?? ctm;
    else if (fn === OPS.beginMarkedContentProps) marks.push(typeof args[1] === 'number' ? args[1] : null);
    else if (fn === OPS.beginMarkedContent) marks.push(null);
    else if (fn === OPS.endMarkedContent) marks.pop();
    else if ([OPS.paintImageXObject, OPS.paintInlineImageXObject, OPS.paintImageMaskXObject].includes(fn)) { add(0, 0, 1, 1); pictures.push(marks.filter((m) => m !== null)); }
    else if (fn === OPS.constructPath && args[2]) add(args[2][0], args[2][1], args[2][2], args[2][3]);
  });
  return { boxes, pictures };
}

/** The words of each piece of marked content, and each run of words that no mark with an id holds. */
async function words(page) {
  const { items } = await page.getTextContent({ includeMarkedContent: true });
  const marked = {};
  const loose = [];
  const open = [];
  let run = '';
  const endRun = () => { if (run.trim()) loose.push(run.trim()); run = ''; };
  for (const item of items) {
    if (item.type === 'beginMarkedContentProps' || item.type === 'beginMarkedContent') {
      open.push({ id: item.id ?? null, artifact: item.tag === 'Artifact' });
    } else if (item.type === 'endMarkedContent') {
      open.pop();
    } else {
      const holder = [...open].reverse().find((m) => m.id || m.artifact);
      const text = item.str + (item.hasEOL ? ' ' : '');
      if (holder?.id && !holder.artifact) marked[holder.id] = (marked[holder.id] ?? '') + text;
      else { run += text; if (item.hasEOL) endRun(); }
    }
  }
  endRun();
  return { marked, loose };
}

async function canvasOf(page, scale) {
  const viewport = page.getViewport({ scale });
  const canvas = document.createElement('canvas');
  canvas.width = viewport.width;
  canvas.height = viewport.height;
  await page.render({ canvas, viewport }).promise;
  return { canvas, viewport };
}

function crop({ canvas, viewport }, box) {
  const [ax, ay] = viewport.convertToViewportPoint(box[0], box[1]);
  const [bx, by] = viewport.convertToViewportPoint(box[2], box[3]);
  const out = document.createElement('canvas');
  out.width = Math.max(1, Math.abs(bx - ax));
  out.height = Math.max(1, Math.abs(by - ay));
  out.getContext('2d').drawImage(canvas, Math.min(ax, bx), Math.min(ay, by), out.width, out.height, 0, 0, out.width, out.height);
  return out.toDataURL();
}

/** Builds the page into `into`. Returns the words the tags hold and the words they do not. */
export async function derive(url, into) {
  const task = pdfjs.getDocument({ url, standardFontDataUrl: '/pdfjs/standard_fonts/', wasmUrl: '/pdfjs/wasm/' });
  const pdf = await task.promise;
  const tagged = [];
  const loose = [];
  const unknown = new Set();
  const misplaced = [];
  for (let number = 1; number <= pdf.numPages; number += 1) {
    const page = await pdf.getPage(number);
    const tree = await page.getStructTree();
    const text = await words(page);
    const links = Object.fromEntries((await page.getAnnotations()).map((a) => [`pdfjs_internal_id_${a.id}`, a.url ?? '#']));
    loose.push(...text.loose.map((words_) => ({ page: number, words: words_ })));
    const drawn = await drawnBoxes(page);
    const figures = new Set();
    let picture;
    const used = new Set();
    const idsUnder = (node) => (node.type === 'content' ? [node.id] : (node.children ?? []).flatMap(idsUnder));
    const build = async (node, parent) => {
      if (node.type === 'content') {
        const said = text.marked[node.id];
        used.add(node.id);
        if (said) { parent.append(said); tagged.push(said); }
        return;
      }
      if (node.type) return; // a link's own box: the Link element carries its target
      if (node.role === 'Root') { for (const child of node.children) await build(child, parent); return; }
      if (!(node.role in TAGS)) unknown.add(node.role);
      const link = node.role === 'Link' && (node.children ?? []).find((c) => c.type === 'annotation');
      const element = document.createElement(link ? 'a' : TAGS[node.role] ?? 'div');
      element.dataset.role = node.role;
      if (link) element.href = links[link.id] ?? '#';
      if (node.colSpan > 1) element.colSpan = node.colSpan;
      if (node.rowSpan > 1) element.rowSpan = node.rowSpan;
      if (node.lang) element.lang = node.lang;
      if (node.role === 'Figure') {
        picture ??= await canvasOf(page, 3);
        const mcids = idsUnder(node).map((id) => Number(id.split('_mc')[1]));
        mcids.forEach((m) => figures.add(m));
        const boxes = mcids.map((m) => drawn.boxes[m]).filter(Boolean);
        const box = node.bbox ?? (boxes.length && boxes.reduce((a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])]));
        // A viewer that reflows takes the picture from the box the tag declares, so the box must hold what is drawn.
        const drawnAt = boxes.length && boxes.reduce((a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])]);
        if (node.bbox && drawnAt && !holds(node.bbox, drawnAt)) misplaced.push({ page: number, alt: node.alt ?? '' });
        const image = document.createElement('img');
        image.alt = node.alt ?? '';
        if (box) { image.src = crop(picture, box); image.style.width = `${(Math.abs(box[2] - box[0]) * 96) / 72}px`; }
        element.append(image);
        parent.append(element);
        idsUnder(node).forEach((id) => { used.add(id); if (text.marked[id]) tagged.push(text.marked[id]); });
        return;
      }
      for (const child of node.children ?? []) await build(child, element);
      if (element.tagName === 'TABLE') {
        const scroller = document.createElement('div');
        // Only a table of data may scroll sideways: one with no header cells has to fit the window.
        if (element.querySelector('th')) scroller.className = 'data-table';
        scroller.append(element);
        parent.append(scroller);
      } else parent.append(element, /^(SPAN|A|Q)$/.test(element.tagName) ? '' : '\n');
    };
    if (tree) await build(tree, into);
    // An image outside every figure tag is on the page and not in the tags.
    const untagged = drawn.pictures.filter((around) => !around.some((m) => figures.has(m))).length;
    loose.push(...Array.from({ length: untagged }, () => ({ page: number, words: 'an image outside every figure tag', picture: true })));
    loose.push(...Object.entries(text.marked).filter(([id]) => !used.has(id)).map(([, said]) => ({ page: number, words: said })));
  }
  await task.destroy();
  return { tagged, loose, unknown: [...unknown], misplaced };
}
