import React, { Suspense, lazy } from 'react';
import ErrorBoundary from '../../../core/ErrorBoundary.jsx';
import type { ChatTurn } from '../types.js';

const MarkdownMessage = lazy(() => import('../../../core/MarkdownMessage.jsx'));

export default function Message({ message: m, outsideSites }: { message: ChatTurn; outsideSites: string[] }) {
  const plain = <span className="wrap-anywhere keep-lines">{m.text}</span>;
  return (
    <div
      data-asked={m.role === 'user' || undefined}
      style={{
        display: 'flex',
        justifyContent: m.role === 'user' ? 'flex-end' : 'flex-start',
      }}
    >
      <div
        style={{
          maxWidth: '88%',
          borderRadius: '12px',
          padding: '.55rem .75rem',
          fontSize: '.83rem',
          lineHeight: 1.45,
          ...(m.role === 'user'
            ? { background: 'var(--cd-primary)', color: 'var(--cd-white)', whiteSpace: 'pre-wrap' }
            : { background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', color: 'var(--cd-slate-900)' }),
        }}
      >
        {m.role === 'user' ? (
          m.text
        ) : m.streaming && !m.text ? (
          <div className="icon-row">
            <span className="ai-thinking-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            <span>{m.statusText || 'Searching public records…'}</span>
          </div>
        ) : (
          <ErrorBoundary fallback={plain}>
            <Suspense fallback={plain}>
              <MarkdownMessage text={m.text} outsideSites={outsideSites} />
            </Suspense>
          </ErrorBoundary>
        )}
      </div>
    </div>
  );
}
