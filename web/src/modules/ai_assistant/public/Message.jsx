import React, { Suspense, lazy } from 'react';

const MarkdownMessage = lazy(() => import('../../../core/MarkdownMessage.jsx'));

export default function Message({ message: m }) {
  return (
    <div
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
          <div className="ai-thinking-bubble" style={{ padding: 0, background: 'transparent', border: 'none' }}>
            <span className="ai-thinking-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            <span>{m.statusText || 'Searching public records…'}</span>
          </div>
        ) : (
          <Suspense fallback={<span style={{ whiteSpace: 'pre-wrap' }}>{m.text}</span>}>
            <MarkdownMessage text={m.text} />
          </Suspense>
        )}
      </div>
    </div>
  );
}
