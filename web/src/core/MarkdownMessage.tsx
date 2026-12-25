import React, { useMemo } from 'react';
import type { ReactNode } from 'react';
import type { Components } from 'react-markdown';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { hasControlChars, safeHttpUrl } from './safeUrl.js';

/** What is read from an element that react-markdown made. */
interface ElementProps {
  children?: ReactNode;
  node?: { tagName?: string };
}

function renderTextWithLinks(text: string, keyPrefix: string, allowStaffLinks = false) {
  const linkRe = /((?:City\s+)?Code\s+§+\s*\d+(?:\.\d+)+(?:\([^)]+\))*|Sections?\s+\d+(?:\.\d+)+(?:\([^)]+\))*|§+\s*\d+(?:\.\d+)+(?:\([^)]+\))*|(?<![$,\d])\b\d{3}\.\d{2,3}(?:\.\d+)?(?:\([^)]+\))*(?!\d|%)|\bPRM-\d{4}-\d{3,4}\b|\bCMP-\d{4}-\d{3,4}\b)/gi;
  const out: ReactNode[] = [];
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
          className="text-link strong"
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
          className="text-link strong"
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
          className="text-link strong"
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

function linkifyChildren(children: ReactNode, allowStaffLinks: boolean, prefix = 'lnk'): ReactNode {
  return React.Children.map(children, (child, idx) => {
    if (typeof child === 'string') {
      return renderTextWithLinks(child, `${prefix}-${idx}`, allowStaffLinks);
    }
    if (React.isValidElement<ElementProps>(child) && child.props?.children != null) {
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

function formatMathExpression(expr: unknown) {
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

export function normalizeSafeHref(rawHref: unknown) {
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
export function sameSiteImageSrc(rawSrc: unknown) {
  const src = normalizeSafeHref(rawSrc);
  if (!src) return null;
  try {
    const url = new URL(src, window.location.origin);
    return url.origin === window.location.origin && IMAGE_PATHS.some((path) => path.test(url.pathname)) ? url.pathname + url.search : null;
  } catch {
    return null;
  }
}

export const textOf = (children: ReactNode): string => React.Children.toArray(children)
  .map((child) => (React.isValidElement<ElementProps>(child)
    ? textOf(child.props.children)
    : String(child)))
  .join('');

/** The site a link leads to, or '' for this site and for links whose own text is the full address. */
function outsideHost(href: string, text: string) {
  if (!href.startsWith('http')) return '';
  const url = new URL(href);
  if (url.host === window.location.host) return '';
  return text.trim() === href && !url.username && !url.password ? '' : url.host;
}

function preprocessMarkdown(rawText: unknown) {
  return String(rawText || '')
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, expr) => formatMathExpression(expr))
    .replace(/\$(?=[^\d\s])([^$\n]*[\\=^_][^$\n]*)\$/g, (_, expr) => formatMathExpression(expr))
    .replace(/^(\s*)•\s+/gm, '$1- ')
    .replace(/([^\n])\n([-*_]{3,})(?=\n|$)/g, '$1\n\n$2');
}

export function MarkdownMessage({ text, allowStaffLinks = false }: { text?: string | null; allowStaffLinks?: boolean }) {
  const normalized = useMemo(() => preprocessMarkdown(text), [text]);

  const components = useMemo<Components>(
    () => ({
      p: ({ children }) => (
        <p className="gap-below-sm flush-top">
          {linkifyChildren(children, allowStaffLinks, 'p')}
        </p>
      ),
      h1: ({ children }) => (
        <h3 className="block-title gap-above-sm">
          {linkifyChildren(children, allowStaffLinks, 'h1')}
        </h3>
      ),
      h2: ({ children }) => (
        <h4 className="block-title gap-above-sm">
          {linkifyChildren(children, allowStaffLinks, 'h2')}
        </h4>
      ),
      h3: ({ children }) => (
        <h5 className="item-title gap-around">
          {linkifyChildren(children, allowStaffLinks, 'h3')}
        </h5>
      ),
      h4: ({ children }) => (
        <h6 className="item-title gap-around">
          {linkifyChildren(children, allowStaffLinks, 'h4')}
        </h6>
      ),
      ul: ({ children }) => (
        <ul className="indented-list">{children}</ul>
      ),
      ol: ({ start, children }) => (
        <ol start={start} className="indented-list">
          {children}
        </ol>
      ),
      li: ({ children }) => (
        <li className="gap-below-sm">
          {linkifyChildren(children, allowStaffLinks, 'li')}
        </li>
      ),
      img: ({ src, alt }) => {
        const safeSrc = sameSiteImageSrc(src);
        if (!safeSrc) return <span>{alt || ''}</span>;
        return <img src={safeSrc} alt={alt || ''} />;
      },
      blockquote: ({ children }) => (
        <blockquote>
          {children}
        </blockquote>
      ),
      hr: () => (
        <hr />
      ),
      pre: ({ children }) => (
        <pre
          tabIndex={0}
          className="scroll-x"
        >
          {children}
        </pre>
      ),
      code: ({ className, children }) => (
        <code
          className={className}
        >
          {children}
        </code>
      ),
      table: ({ children }) => (
        <div role="region" aria-label="Message data table" tabIndex={0} className="scroll-x gap-around">
          <table aria-label="Message data"
            className="small-text panel"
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
        >
          {linkifyChildren(children, allowStaffLinks, 'th')}
        </th>
      ),
      td: ({ children }) => (
        <td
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
    <div className="rich-content">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {normalized}
      </ReactMarkdown>
    </div>
  );
}

export default MarkdownMessage;
