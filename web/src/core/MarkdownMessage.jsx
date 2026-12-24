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
          style={{ color: 'var(--cd-blue-600)', textDecoration: 'underline', fontWeight: 600 }}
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
          style={{ color: 'var(--cd-blue-600)', textDecoration: 'underline', fontWeight: 600 }}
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
          style={{ color: 'var(--cd-blue-600)', textDecoration: 'underline', fontWeight: 600 }}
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

// The addresses that serve a picture. Anything else on this site would run as a request by the signed-in reader.
const IMAGE_PATHS = [
  /^\/api\/branding\/(?:logo|hero)$/,
  /^\/api\/gallery\/public\/photos\/\d+\/image$/,
  /^\/api\/codification\/images\/\d+\/[a-f0-9]{12}\.(?:png|jpg|gif|webp)$/,
  /^\/api\/blog\/public\/(?:posts|categories)\/\d+\/image$/,
];

/** Pictures in AI text and guides load from this site only: another site would learn who read them and what their address contains. */
export function sameSiteImageSrc(rawSrc) {
  const src = normalizeSafeHref(rawSrc);
  if (!src) return null;
  try {
    const url = new URL(src, window.location.origin);
    return url.origin === window.location.origin && IMAGE_PATHS.some((path) => path.test(url.pathname)) ? url.pathname + url.search : null;
  } catch {
    return null;
  }
}

export const textOf = (children) => React.Children.toArray(children)
  .map((child) => (React.isValidElement(child)
    ? textOf(/** @type {import('react').ReactElement<{ children?: unknown }>} */ (child).props.children)
    : String(child)))
  .join('');

/** The site a link leads to, or '' for this site and for links whose own text is the full address. */
function outsideHost(href, text) {
  if (!href.startsWith('http')) return '';
  const url = new URL(href);
  if (url.host === window.location.host) return '';
  return text.trim() === href && !url.username && !url.password ? '' : url.host;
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
        <p style={{ margin: '0 0 0.35rem' }}>
          {linkifyChildren(children, allowStaffLinks, 'p')}
        </p>
      ),
      h1: ({ children }) => (
        <h3 style={{ fontWeight: 700, fontSize: '1.05em', margin: '0.45rem 0 0.25rem', color: 'var(--cd-slate-900)' }}>
          {linkifyChildren(children, allowStaffLinks, 'h1')}
        </h3>
      ),
      h2: ({ children }) => (
        <h4 style={{ fontWeight: 700, fontSize: '0.98em', margin: '0.4rem 0 0.2rem', color: 'var(--cd-slate-900)' }}>
          {linkifyChildren(children, allowStaffLinks, 'h2')}
        </h4>
      ),
      h3: ({ children }) => (
        <h5 style={{ fontWeight: 700, fontSize: '0.93em', margin: '0.35rem 0 0.15rem', color: 'var(--cd-slate-900)' }}>
          {linkifyChildren(children, allowStaffLinks, 'h3')}
        </h5>
      ),
      h4: ({ children }) => (
        <h6 style={{ fontWeight: 700, fontSize: '0.9em', margin: '0.3rem 0 0.15rem', color: 'var(--cd-slate-900)' }}>
          {linkifyChildren(children, allowStaffLinks, 'h4')}
        </h6>
      ),
      ul: ({ children }) => (
        <ul style={{ margin: '0.25rem 0', paddingLeft: '1.15rem' }}>{children}</ul>
      ),
      ol: ({ start, children }) => (
        <ol start={start} style={{ margin: '0.25rem 0', paddingLeft: '1.25rem' }}>
          {children}
        </ol>
      ),
      li: ({ children }) => (
        <li style={{ marginBottom: '0.15rem' }}>
          {linkifyChildren(children, allowStaffLinks, 'li')}
        </li>
      ),
      img: ({ src, alt }) => {
        const safeSrc = sameSiteImageSrc(src);
        if (!safeSrc) return <span>{alt || ''}</span>;
        return <img src={safeSrc} alt={alt || ''} style={{ maxWidth: '100%', borderRadius: 4 }} />;
      },
      blockquote: ({ children }) => (
        <blockquote
          style={{
            margin: '0.35rem 0',
            paddingLeft: '0.65rem',
            borderLeft: '3px solid var(--cd-slate-300)',
            color: 'var(--cd-slate-600)',
          }}
        >
          {children}
        </blockquote>
      ),
      hr: () => (
        <hr style={{ border: 0, borderTop: '1px solid var(--cd-slate-300)', margin: '0.45rem 0' }} />
      ),
      pre: ({ children }) => (
        <pre
          tabIndex={0}
          style={{
            background: 'var(--cd-slate-100)',
            padding: '0.5rem 0.65rem',
            borderRadius: '6px',
            overflowX: 'auto',
            fontSize: '0.8em',
            margin: '0.35rem 0',
          }}
        >
          {children}
        </pre>
      ),
      code: ({ className, children }) => (
        <code
          className={className}
          style={{
            background: 'var(--cd-slate-100)',
            padding: '0.05rem 0.28rem',
            borderRadius: '4px',
            fontSize: '0.8em',
          }}
        >
          {children}
        </code>
      ),
      table: ({ children }) => (
        <div role="region" aria-label="Message data table" tabIndex={0} style={{ overflowX: 'auto', margin: '0.35rem 0 0.5rem' }}>
          <table aria-label="Message data"
            style={{
              width: '100%',
              borderCollapse: 'collapse',
              fontSize: '0.8em',
              border: '1px solid var(--cd-slate-300)',
              background: 'var(--cd-white)',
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
          style={{
            textAlign: 'left',
            padding: '0.35rem 0.45rem',
            border: '1px solid var(--cd-slate-300)',
            background: 'var(--cd-slate-100)',
            fontWeight: 700,
            color: 'var(--cd-slate-900)',
            verticalAlign: 'bottom',
          }}
        >
          {linkifyChildren(children, allowStaffLinks, 'th')}
        </th>
      ),
      td: ({ children }) => (
        <td
          style={{
            padding: '0.35rem 0.45rem',
            border: '1px solid var(--cd-slate-300)',
            verticalAlign: 'top',
            color: 'var(--cd-slate-800)',
          }}
        >
          {linkifyChildren(children, allowStaffLinks, 'td')}
        </td>
      ),
      a: ({ href, children }) => {
        const safeHref = normalizeSafeHref(href);
        if (!safeHref) return <>{children}</>;
        const newTab = safeHref.startsWith('http') || safeHref.startsWith('/code');
        const host = outsideHost(safeHref, textOf(children));
        return (
          <a
            href={safeHref}
            target={newTab ? '_blank' : undefined}
            rel={newTab ? 'noreferrer' : undefined}
            style={{ color: 'var(--cd-blue-600)', textDecoration: 'underline' }}
          >
            {children}{host && ` (${host})`}
            {newTab && <span className="sr-only"> (opens in new tab)</span>}
          </a>
        );
      },
    }),
    [allowStaffLinks]
  );

  return (
    <div style={{ lineHeight: 1.45 }}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {normalized}
      </ReactMarkdown>
    </div>
  );
}

export default MarkdownMessage;
