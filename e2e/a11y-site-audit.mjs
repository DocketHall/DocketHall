#!/usr/bin/env node
/**
 * Standalone Accessibility Site Auditor (Phases 4 & 5 CLI).
 *
 * Point at ANY website or DocketHall instance:
 *   node e2e/a11y-site-audit.mjs --url http://localhost:8080 --routes /,/agendas,/permits --fuzz-palettes --check-pdfs
 *
 * Checks per route:
 *   - axe-core WCAG 2.1/2.2 AA violations
 *   - CDP Accessibility-Tree Oracle (landmarks, headings, table headers, names)
 *   - Composited foreground/background contrast (+ optional synthetic palette fuzz)
 *   - Reflow at 320px (400% zoom) & WCAG 1.4.12 text-spacing injection
 *   - Discovered PDF links validated via e2e/a11y/tools/validate_pdf_ua_tree.py (+ veraPDF if installed)
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { inspectAxTree, auditCompositedContrast } from './fixtures/axOracle.js';

function parseArgs(argv) {
  const args = {
    url: 'http://localhost:8080',
    routes: ['/'],
    outDir: path.resolve(process.cwd(), 'artifacts/site-audit'),
    fuzzPalettes: false,
    checkPdfs: false,
    maxPdfs: 10,
  };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--url' && argv[i + 1]) args.url = argv[++i].replace(/\/+$/, '');
    else if (k === '--routes' && argv[i + 1]) args.routes = argv[++i].split(',').map((s) => s.trim()).filter(Boolean);
    else if (k === '--out' && argv[i + 1]) args.outDir = path.resolve(argv[++i]);
    else if (k === '--fuzz-palettes') args.fuzzPalettes = true;
    else if (k === '--check-pdfs') args.checkPdfs = true;
    else if (k === '--max-pdfs' && argv[i + 1]) args.maxPdfs = Number(argv[++i]) || 10;
  }
  return args;
}

const TEXT_SPACING_CSS = `
  * { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }
  p { margin-bottom: 2em !important; }
`;

async function main() {
  const opts = parseArgs(process.argv);
  fs.mkdirSync(opts.outDir, { recursive: true });
  const browser = await chromium.launch();
  const report = {
    target: opts.url,
    timestamp: new Date().toISOString(),
    routes: [],
    paletteFuzz: [],
    pdfs: [],
  };
  const discoveredPdfUrls = new Set();

  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();

    for (const route of opts.routes) {
      const fullUrl = route.startsWith('http') ? route : `${opts.url}${route.startsWith('/') ? '' : '/'}${route}`;
      await page.setViewportSize({ width: 1280, height: 800 });
      const res = await page.goto(fullUrl, { waitUntil: 'networkidle', timeout: 30_000 });
      const status = res?.status() || 0;

      // Collect axe violations
      const axe = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze();

      // AX-tree oracle + composited contrast
      const ax = await inspectAxTree(page, route);
      const contrast = await auditCompositedContrast(page, route);

      // Discover same-origin linked PDFs (deduplicate download/summary variants; prevent cross-origin SSRF)
      if (opts.checkPdfs) {
        const baseOrigin = new URL(opts.url).origin;
        const pdfLinks = await page.evaluate((origin) =>
          Array.from(document.querySelectorAll('a[href]'))
            .map((a) => a.href)
            .filter((h) => {
              try {
                return new URL(h).origin === origin && /\.pdf(\?|$)|\/(packet|minutes)\.pdf/i.test(h);
              } catch {
                return false;
              }
            }),
          baseOrigin,
        );
        for (const u of pdfLinks) {
          const clean = u.replace(/[?&](download|summary)=1/g, '').replace(/\?$/, '');
          discoveredPdfUrls.add(clean);
        }
      }

      // Text-spacing check at 1280px
      await page.addStyleTag({ content: TEXT_SPACING_CSS });
      const textSpacingOverflow = await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth));

      // Reflow check at 320px (400% zoom)
      await page.setViewportSize({ width: 320, height: 640 });
      await page.waitForTimeout(80);
      const reflow320Overflow = await page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth));

      report.routes.push({
        route,
        url: fullUrl,
        status,
        axeViolationCount: axe.violations.length,
        axeViolations: axe.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.length })),
        ax,
        contrast,
        textSpacingOverflowPx: textSpacingOverflow,
        reflow320OverflowPx: reflow320Overflow,
      });

      if (opts.fuzzPalettes && route === opts.routes[0]) {
        await page.setViewportSize({ width: 1280, height: 800 });
        await page.goto(fullUrl, { waitUntil: 'networkidle' });
        for (const pal of [
          { name: 'civic-navy', primary: '#1e3a8a', accent: '#0f766e' },
          { name: 'forest', primary: '#14532d', accent: '#1d4ed8' },
          { name: 'burgundy', primary: '#7f1d1d', accent: '#334155' },
        ]) {
          await page.evaluate((p) => {
            document.documentElement.style.setProperty('--cd-primary', p.primary);
            document.documentElement.style.setProperty('--cd-accent', p.accent);
          }, pal);
          await page.waitForTimeout(50);
          report.paletteFuzz.push(await auditCompositedContrast(page, `palette:${pal.name}`));
        }
      }
    }

    // Download and validate discovered PDFs
    if (opts.checkPdfs && discoveredPdfUrls.size > 0) {
      const tmpDir = path.join(opts.outDir, '_pdfs');
      fs.mkdirSync(tmpDir, { recursive: true });
      const validator = path.resolve(process.cwd(), 'e2e/a11y/tools/validate_pdf_ua_tree.py');
      const urls = Array.from(discoveredPdfUrls).slice(0, opts.maxPdfs);
      const hasHostTools = (() => {
        try {
          execFileSync('python3', ['-c', 'import sys; sys.path.insert(0, "api"); import app.pdf.check_worker, app.pdf.verapdf'], { stdio: 'ignore' });
          return true;
        } catch {
          return false;
        }
      })();
      for (let i = 0; i < urls.length; i++) {
        const u = urls[i];
        try {
          if (i > 0) await page.waitForTimeout(350);
          const resp = await page.request.get(u);
          if (resp.status() !== 200) {
            report.pdfs.push({ url: u, error: `HTTP ${resp.status()}`, passed: false });
            continue;
          }
          const body = await resp.body();
          if (!body.subarray(0, 8).toString('ascii').includes('%PDF-')) {
            report.pdfs.push({ url: u, error: 'Not a PDF response', passed: false });
            continue;
          }
          const pdfFile = path.join(tmpDir, `doc_${i}.pdf`);
          fs.writeFileSync(pdfFile, body);
          let pyOut = '';
          try {
            pyOut = hasHostTools
              ? execFileSync('python3', [validator, '--skip-verapdf', pdfFile], { encoding: 'utf-8' })
              : execFileSync('docker', [
                  'run', '--rm',
                  '-v', `${validator}:/validator.py:ro`,
                  '-v', `${pdfFile}:/data/doc.pdf:ro`,
                  'dockethall-api:latest',
                  'python', '/validator.py', '/data/doc.pdf',
                ], { encoding: 'utf-8' });
          } catch (pyErr) {
            if (pyErr && typeof pyErr.stdout === 'string' && pyErr.stdout.trim().startsWith('{')) {
              pyOut = pyErr.stdout;
            } else {
              throw pyErr;
            }
          }
          const parsed = JSON.parse(pyOut);
          report.pdfs.push({ url: u, ...(parsed.results?.[0] || parsed) });
        } catch (err) {
          report.pdfs.push({ url: u, error: String(err.message || err).slice(0, 200), passed: false });
        }
      }
    }
  } finally {
    await browser.close();
  }

  const jsonPath = path.join(opts.outDir, 'site-audit-report.json');
  fs.writeFileSync(jsonPath, JSON.stringify(report, null, 2));

  const mdLines = [
    `# Accessibility Site Audit: ${opts.url}`,
    ``,
    `- **Generated:** ${report.timestamp}`,
    `- **Routes audited:** ${report.routes.length}`,
    `- **PDFs audited:** ${report.pdfs.length}`,
    ``,
    `## Route Summary`,
    `| Route | Status | axe Violations | AX Issues | Contrast Failures | 320px Overflow | Text-Spacing Overflow |`,
    `|---|---:|---:|---:|---:|---:|---:|`,
    ...report.routes.map(
      (r) =>
        `| \`${r.route}\` | ${r.status} | ${r.axeViolationCount} | ${r.ax.summary.issueCount} | ${r.contrast.failureCount} | ${r.reflow320OverflowPx}px | ${r.textSpacingOverflowPx}px |`
    ),
  ];
  if (report.paletteFuzz.length > 0) {
    mdLines.push('', '## Synthetic Palette Contrast Fuzz', '| Palette | Checked | Failures |', '|---|---:|---:|');
    for (const p of report.paletteFuzz) {
      mdLines.push(`| ${p.label} | ${p.checked} | ${p.failureCount} |`);
    }
  }
  if (report.pdfs.length > 0) {
    mdLines.push('', '## Linked PDF/UA-1 Validation', '| PDF URL | Passed | Issues |', '|---|---|---|');
    for (const p of report.pdfs) {
      mdLines.push(`| ${p.url} | ${p.passed ? 'Yes' : 'No'} | ${(p.issues || [p.error || '']).join('; ')} |`);
    }
  }

  const mdPath = path.join(opts.outDir, 'site-audit-summary.md');
  fs.writeFileSync(mdPath, mdLines.join('\n') + '\n');
  console.log(`Site audit written to:\n  ${jsonPath}\n  ${mdPath}`);
  console.log(mdLines.join('\n'));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
