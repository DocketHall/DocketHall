import React, { useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { hasControlChars, safeHttpUrl } from './safeUrl.js';

function renderTextWithLinks(text, keyPrefix, allowStaffLinks = false) {
  const linkRe = /((?:City\s+)?Code\s+§+\s*\d+(?:\.\d+)+(?:\([^)]+\))*|Sections?\s+\d+(?:\.\d+)+(?:\([^)]+\))*|§+\s*\d+(?:\.\d+)+(?:\([^)]+\))*|(?<![$,\d])\b\d{3}\.\d{2,3}(?:\.\d+)?(?:\([^)]+\))*(?!\d|%)|\bPRM-\d{4}-\d{3,4}\b|\bCMP-\d{4}-\d{3,4}\b)/gi;
  const out = [];
  let last = 0;
  let m;
  let k = 0;
  while ((m = linkRe.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const raw = m[0];
    if (allowStaffLinks && /^PRM-/i.test(raw)) {
      out.push(
        <a
          key={`${keyPrefix}-p-${k++}`}
          href="/app/permits-review"
          className="u-color-blue-600 u-text-decoration-underline u-font-weight-600"
          title="Open Permit Review Queue"
        >
          {raw}
        </a>
      );
    } else if (allowStaffLinks && /^CMP-/i.test(raw)) {
      out.push(
        <a
          key={`${keyPrefix}-cmp-${k++}`}
          href="/app/complaints-manage"
          className="u-color-blue-600 u-text-decoration-underline u-font-weight-600"
          title="Open Complaints Management"
        >
          {raw}
        </a>
      );
    } else if (/^PRM-|^CMP-/i.test(raw)) {
      out.push(raw);
    } else {
      const secMatch = raw.match(/\d+(?:\.\d+)+/);
      const sec = secMatch ? secMatch[0] : '';
      out.push(
        <a
          key={`${keyPrefix}-c-${k++}`}
          href={`/code?sec=${encodeURIComponent(sec)}`}
          target="_blank"
          rel="noreferrer"
          className="u-color-blue-600 u-text-decoration-underline u-font-weight-600"
          title={`Open City Code § ${sec}`}
        >
          {raw}
        <span className="sr-only"> (opens in new tab)</span></a>
      );
    }
    last = m.index + raw.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function linkifyChildren(children, allowStaffLinks, prefix = 'lnk') {
  return React.Children.map(children, (child, idx) => {
    if (typeof child === 'string') {
      return renderTextWithLinks(child, `${prefix}-${idx}`, allowStaffLinks);
    }
    if (React.isValidElement(child) && child.props?.children != null) {
      // Links and code from the message itself are rendered by our own components, so look at the source tag.
      const tag = typeof child.type === 'string' ? child.type : (child.props.node?.tagName || '');
      if (tag === 'a' || tag === 'code' || tag === 'pre') {
        return child;
      }
      return React.cloneElement(
        child,
        undefined,
        linkifyChildren(child.props.children, allowStaffLinks, `${prefix}-${idx}`)
      );
    }
    return child;
  });
}

function formatMathExpression(expr) {
  let s = String(expr || '').trim();
  for (let pass = 0; pass < 3; pass++) {
    s = s.replace(/\\(?:text|mathrm|mathbf|mathit)\{([^{}]*)\}/g, '$1');
  }
  s = s.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, '($1) / ($2)');
  s = s
    .replace(/\\left\s*/g, '')
    .replace(/\\right\s*/g, '')
    .replace(/\\times/g, '×')
    .replace(/\\cdot/g, '·')
    .replace(/\\pm/g, '±')
    .replace(/\\leq?/g, '≤')
    .replace(/\\geq?/g, '≥')
    .replace(/\\approx/g, '≈')
    .replace(/\\neq?/g, '≠')
    .replace(/\\%/g, '%')
    .replace(/\\\{/g, '{')
    .replace(/\\\}/g, '}')
    .replace(/\\,/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return s;
}

export function normalizeSafeHref(rawHref) {
  const href = String(rawHref || '').trim();
  if (!href || hasControlChars(href)) return null;
  if (href.startsWith('//') || href.includes('\\') || /%5c/i.test(href)) return null;
  if (href.startsWith('#')) return href;
  const candidate = (!/^[a-z][a-z0-9+.-]*:/i.test(href) && !href.startsWith('/'))
    ? `/${href.replace(/^\.\//, '')}`
    : href;
  return safeHttpUrl(candidate) || null;
}

/** Images in AI text load from this site only: another site would learn who read the reply and what its address contains. */
export function sameSiteImageSrc(rawSrc) {
  const src = normalizeSafeHref(rawSrc);
  if (!src) return null;
  try {
    const url = new URL(src, window.location.origin);
    return url.origin === window.location.origin ? url.pathname + url.search : null;
  } catch {
    return null;
  }
}

function preprocessMarkdown(rawText) {
  return String(rawText || '')
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, expr) => formatMathExpression(expr))
    .replace(/\$(?=[^\d\s])([^$\n]*[\\=^_][^$\n]*)\$/g, (_, expr) => formatMathExpression(expr))
    .replace(/^(\s*)•\s+/gm, '$1- ')
    .replace(/([^\n])\n([-*_]{3,})(?=\n|$)/g, '$1\n\n$2');
}

export function MarkdownMessage({ text, allowStaffLinks = false }) {
  const normalized = useMemo(() => preprocessMarkdown(text), [text]);

  const components = useMemo(
    () => ({
      p: ({ children }) => (
        <p className="u-margin-0-0-0p35rem-2">
          {linkifyChildren(children, allowStaffLinks, 'p')}
        </p>
      ),
      h1: ({ children }) => (
        <h3 className="u-font-weight-700 u-font-size-1p05em u-margin-0p45rem-0-0p25rem u-color-slate-900">
          {linkifyChildren(children, allowStaffLinks, 'h1')}
        </h3>
      ),
      h2: ({ children }) => (
        <h4 className="u-font-weight-700 u-font-size-0p98em u-margin-0p4rem-0-0p2rem u-color-slate-900">
          {linkifyChildren(children, allowStaffLinks, 'h2')}
        </h4>
      ),
      h3: ({ children }) => (
        <h5 className="u-font-weight-700 u-font-size-0p93em u-margin-0p35rem-0-0p15rem u-color-slate-900">
          {linkifyChildren(children, allowStaffLinks, 'h3')}
        </h5>
      ),
      h4: ({ children }) => (
        <h6 className="u-font-weight-700 u-font-size-0p9em u-margin-0p3rem-0-0p15rem u-color-slate-900">
          {linkifyChildren(children, allowStaffLinks, 'h4')}
        </h6>
      ),
      ul: ({ children }) => (
        <ul className="u-margin-0p25rem-0 u-padding-left-1p15rem">{children}</ul>
      ),
      ol: ({ start, children }) => (
        <ol start={start} className="u-margin-0p25rem-0 u-padding-left-1p25rem">
          {children}
        </ol>
      ),
      li: ({ children }) => (
        <li className="u-margin-bottom-0p15rem">
          {linkifyChildren(children, allowStaffLinks, 'li')}
        </li>
      ),
      img: ({ src, alt }) => {
        const safeSrc = sameSiteImageSrc(src);
        if (!safeSrc) return <span>{alt || ''}</span>;
        return <img src={safeSrc} alt={alt || ''} className="u-max-width-100pct u-border-radius-4px" />;
      },
      blockquote: ({ children }) => (
        <blockquote
          className="u-margin-0p35rem-0 u-padding-left-0p65rem u-border-left-3px-solid-slate-300 u-color-slate-600"
        >
          {children}
        </blockquote>
      ),
      hr: () => (
        <hr className="u-border-0 u-border-top-1px-solid-slate-300 u-margin-0p45rem-0" />
      ),
      pre: ({ children }) => (
        <pre
          tabIndex={0}
          className="u-background-slate-100 u-padding-0p5rem-0p65rem u-border-radius-6px u-overflow-x-auto u-font-size-0p8em u-margin-0p35rem-0"
        >
          {children}
        </pre>
      ),
      code: ({ className, children }) => (
        <code
          className={[className, 'u-background-slate-100 u-padding-0p05rem-0p28rem u-border-radius-4px u-font-size-0p8em'].filter(Boolean).join(' ')}
        >
          {children}
        </code>
      ),
      table: ({ children }) => (
        <div role="region" aria-label="Message data table" tabIndex={0} className="u-overflow-x-auto u-margin-0p35rem-0-0p5rem">
          <table aria-label="Message data"
            style={{
              width: '100%',
              borderCollapse: 'collapse',
              fontSize: '0.8em',
              border: '1px solid var(--c-slate-300)',
              background: 'var(--c-white)',
            }}
          >
            {children}
          </table>
        </div>
      ),
      thead: ({ children }) => (
        <thead>{children}</thead>
      ),
      tr: ({ children }) => (
        <tr>{children}</tr>
      ),
      th: ({ children }) => (
        <th scope="col"
          className="u-text-align-left u-padding-0p35rem-0p45rem u-border-1px-solid-slate-300 u-background-slate-100 u-font-weight-700 u-color-slate-900 u-vertical-align-bottom"
        >
          {linkifyChildren(children, allowStaffLinks, 'th')}
        </th>
      ),
      td: ({ children }) => (
        <td
          className="u-padding-0p35rem-0p45rem u-border-1px-solid-slate-300 u-vertical-align-top u-color-slate-800"
        >
          {linkifyChildren(children, allowStaffLinks, 'td')}
        </td>
      ),
      a: ({ href, children }) => {
        const safeHref = normalizeSafeHref(href);
        if (!safeHref) return <>{children}</>;
        const isExt = safeHref.startsWith('http');
        return (
          <a
            href={safeHref}
            target={isExt || safeHref.startsWith('/code') ? '_blank' : undefined}
            rel={isExt || safeHref.startsWith('/code') ? 'noreferrer' : undefined}
            className="u-color-blue-600 u-text-decoration-underline"
          >
            {children}
          </a>
        );
      },
    }),
    [allowStaffLinks]
  );

  return (
    <div className="u-line-height-1p45">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {normalized}
      </ReactMarkdown>
    </div>
  );
}

export default MarkdownMessage;
