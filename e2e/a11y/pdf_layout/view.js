/** Runs in the browser. Shows a PDF in PDF.js's own page viewer, fitted to the width of the window. */
import * as pdfjs from '/pdfjs/legacy/build/pdf.mjs';

globalThis.pdfjsLib = pdfjs;
const { PDFViewer, EventBus, PDFLinkService } = await import('/pdfjs/legacy/web/pdf_viewer.mjs');
pdfjs.GlobalWorkerOptions.workerSrc = '/pdfjs/legacy/build/pdf.worker.mjs';

export async function show(url) {
  const container = document.getElementById('container');
  const eventBus = new EventBus();
  const linkService = new PDFLinkService({ eventBus });
  const viewer = new PDFViewer({ container, eventBus, linkService });
  linkService.setViewer(viewer);
  const pdf = await pdfjs.getDocument({ url, standardFontDataUrl: '/pdfjs/standard_fonts/', wasmUrl: '/pdfjs/wasm/' }).promise;
  const ready = new Promise((done) => eventBus.on('pagesinit', done, { once: true }));
  viewer.setDocument(pdf);
  linkService.setDocument(pdf);
  await ready;
  const fit = () => { viewer.currentScaleValue = 'page-width'; };
  fit();
  window.addEventListener('resize', fit); // what a viewer does when the device is turned
  // `screen` is the device's width: a phone widens its own idea of the window to fit a page that is too wide
  window.measure = async (screen) => {
    const pages = [];
    for (let number = 1; number <= pdf.numPages; number += 1) {
      const view = viewer.getPageView(number - 1);
      const drawn = new Promise((done) => {
        const wait = () => (view.renderingState === 3 && view.textLayer?.div.textContent !== undefined ? done() : setTimeout(wait, 20));
        wait();
      });
      view.div.scrollIntoView();
      viewer.update();
      await drawn;
      await new Promise((done) => setTimeout(done, 50));
      const box = view.div.getBoundingClientRect();
      const spans = [...view.div.querySelectorAll('.textLayer span:not(.markedContent)')].filter((s) => s.textContent.trim());
      pages.push({
        left: box.left, right: box.right,
        words: spans.map((s) => s.textContent).join(' ').replace(/\s+/g, ''),
        outside: spans.filter((s) => { const r = s.getBoundingClientRect(); return r.right > screen + 1 || r.left < -1; }).length,
      });
    }
    return { count: pdf.numPages, width: screen, scrollWidth: container.scrollWidth, pages };
  };
}
