import React, { Suspense, lazy, useEffect, useRef, useState } from 'react';
import BusyButton from './BusyButton.jsx';
import { attachDialogA11y, scrollBehavior } from './a11y.js';
import { aiHistoryPayload } from './aiHistory.js';
import { formatApiError } from './api.js';
import { publicData, publicRequest } from './publicRequest.js';

const MarkdownMessage = lazy(() => import('./MarkdownMessage.jsx'));

const STARTER_PROMPTS = [
  'What are the rules for fence or setback permits?',
  'When is the next City Council meeting?',
  'Show recent public notices and announcements',
  'How do I contact city staff?',
];

function SparkleIcon({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3L12 3z" />
    </svg>
  );
}

/** The answer as it should be read aloud: no Markdown punctuation or link addresses. */
function speakable(markdown) {
  return String(markdown || '')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`#>|]+/g, ' ')
    .replace(/[ \t]+/g, ' ')
    .trim();
}

export default function PublicAiAssistant({ activeTab = 'home', embedded = false }) {
  const [open, setOpen] = useState(embedded);
  const [status, setStatus] = useState({ loaded: false, enabled: false, configured: false });
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const endRef = useRef(null);
  const panelRef = useRef(null);
  const launcherBtnRef = useRef(null);
  const inputRef = useRef(null);
  // Spoken status: each answer is read once, when it has finished arriving.
  const [spoken, setSpoken] = useState('');
  const wasOpenRef = useRef(false);
  const streamAbortRef = useRef(null);
  useEffect(() => () => streamAbortRef.current?.abort(), []);

  useEffect(() => {
    let active = true;
    publicData('/api/ai/public/status', { enabled: false, configured: false })
      .then((data) => {
        if (active) {
          setStatus({
            loaded: true,
            enabled: Boolean(data?.enabled),
            configured: Boolean(data?.configured),
          });
        }
      })
      .catch(() => {
        if (active) {
          setStatus({ loaded: true, enabled: false, configured: false });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (open || embedded) {
      import('./MarkdownMessage.jsx');
    }
  }, [open, embedded]);

  useEffect(() => {
    const behavior = loading ? 'auto' : scrollBehavior();
    if (open && !embedded) {
      endRef.current?.scrollIntoView?.({ behavior });
    } else if (embedded && (messages.length > 0 || loading)) {
      endRef.current?.scrollIntoView?.({ behavior });
    }
  }, [messages, loading, open, embedded]);

  useEffect(() => {
    if (embedded) return undefined;
    if (open) {
      wasOpenRef.current = true;
      return attachDialogA11y(panelRef.current, () => setOpen(false));
    }
    if (wasOpenRef.current) {
      wasOpenRef.current = false;
      requestAnimationFrame(() => launcherBtnRef.current?.focus?.());
    }
    return undefined;
  }, [open, embedded]);

  if (!status.loaded) {
    return embedded ? <div className="card"><p className="muted" role="status">Loading Ask City Hall…</p></div> : null;
  }
  if (!status.enabled || !status.configured) {
    return embedded ? (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Ask City Hall</h2>
        <p className="muted" style={{ marginBottom: 0 }}>
          Ask City Hall is not currently enabled on this portal.
        </p>
      </div>
    ) : null;
  }

  async function sendPrompt(rawText) {
    const text = (rawText ?? input).trim();
    if (!text || loading) return;

    const history = aiHistoryPayload(messages);

    setMessages((prev) => [
      ...prev,
      { role: 'user', text },
      { role: 'assistant', text: '', statusText: 'Searching public records…', streaming: true },
    ]);
    setInput('');
    setError('');
    setLoading(true);
    setSpoken('Searching public records…');
    // Starter questions disappear once used; keep focus in the conversation.
    inputRef.current?.focus();

    const updateLastAssistant = (updater) => {
      setMessages((prev) => {
        const next = [...prev];
        const idx = next.length - 1;
        if (idx >= 0 && next[idx]?.role === 'assistant') {
          next[idx] = updater(next[idx]);
        }
        return next;
      });
    };

    try {
      streamAbortRef.current?.abort();
      const ctrl = new AbortController();
      streamAbortRef.current = ctrl;
      const res = await publicRequest('/api/ai/public/command/stream', {
        method: 'POST',
        credentials: 'same-origin',
        signal: ctrl.signal,
        json: {
          prompt: text,
          history,
          page_context: { route: embedded ? '/assistant' : '/', title: activeTab || 'home' },
        },
      });
      if (!res.ok || !res.body) {
        const data = await res.json().catch(() => ({}));
        throw new Error(formatApiError(data, `Request failed (${res.status})`));
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = '';
      let finalPayload = null;
      let streamed = '';
      let streamErr = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const blocks = buf.split('\n\n');
        buf = blocks.pop() || '';
        for (const block of blocks) {
          let evName = 'message';
          const dataLines = [];
          for (const line of block.split('\n')) {
            if (line.startsWith('event:')) evName = line.slice(6).trim();
            else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;
          let payload = {};
          try {
            payload = JSON.parse(dataLines.join('\n'));
          } catch {
            continue;
          }
          if (evName === 'status') {
            updateLastAssistant((m) => ({ ...m, statusText: payload.text || 'Searching public records…' }));
          } else if (evName === 'reset') {
            streamed = '';
            updateLastAssistant((m) => ({ ...m, text: '' }));
          } else if (evName === 'delta') {
            const chunk = payload.text || '';
            if (chunk) {
              streamed += chunk;
              updateLastAssistant((m) => ({ ...m, text: (m.text || '') + chunk, statusText: '' }));
            }
          } else if (evName === 'done') {
            finalPayload = payload;
          } else if (evName === 'error') {
            streamErr = payload.detail || 'Unable to reach the assistant right now.';
          }
        }
      }

      if (streamErr) {
        throw new Error(streamErr);
      }
      const data = finalPayload || {};
      const answer = data.reply || streamed || 'No response returned.';
      updateLastAssistant((m) => ({ ...m, text: answer, statusText: '', streaming: false }));
      setSpoken(speakable(answer));
    } catch (err) {
      if (err?.name === 'AbortError' || streamAbortRef.current?.signal?.aborted) return;
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last?.role === 'assistant' && !last.text) {
          return prev.slice(0, -1);
        }
        return prev.map((m, i) => (i === prev.length - 1 ? { ...m, streaming: false, statusText: '' } : m));
      });
      setSpoken('');
      setError(err.message || 'Unable to reach the assistant right now.');
    } finally {
      setLoading(false);
    }
  }

  if (!open && !embedded) {
    return (
      <div
        style={{
          position: 'fixed',
          right: '1.25rem',
          bottom: '1.25rem',
          zIndex: 950,
        }}
      >
        <button
          ref={launcherBtnRef}
          type="button"
          className="btn primary ai-launcher"
          onClick={() => setOpen(true)}
          aria-haspopup="dialog"
          aria-expanded={open}
          data-testid="public-ai-launcher"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '.45rem',
            borderRadius: '999px',
            padding: '.6rem 1.05rem',
            fontWeight: 600,
          }}
        >
          <SparkleIcon size={16} />
          <span>Ask City Hall</span>
        </button>
      </div>
    );
  }

  return (
    <div
      ref={panelRef}
      role={embedded ? undefined : 'dialog'}
      aria-modal={embedded ? undefined : 'true'}
      data-testid="public-ai-panel"
      aria-label="Ask City Hall"
      style={embedded ? {
        width: '100%',
        height: 'min(640px, 75vh)',
        minHeight: '420px',
        display: 'flex',
        flexDirection: 'column',
        background: 'var(--cd-white)',
        border: '1px solid var(--cd-slate-300)',
        borderRadius: '12px',
        boxShadow: '0 4px 16px var(--cd-shade-faint)',
        overflow: 'hidden',
      } : {
        position: 'fixed',
        right: '1rem',
        bottom: '1rem',
        width: 'min(400px, calc(100vw - 1.5rem))',
        height: 'min(520px, calc(100vh - 2rem))',
        zIndex: 950,
        display: 'flex',
        flexDirection: 'column',
        background: 'var(--cd-white)',
        border: '1px solid var(--cd-slate-300)',
        borderRadius: '12px',
        boxShadow: '0 14px 36px var(--cd-shade-strong)',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '.5rem',
          padding: '.65rem .85rem',
          background: 'var(--cd-primary)',
          color: 'var(--cd-white)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', minWidth: 0 }}>
          <SparkleIcon size={17} />
          <div style={{ minWidth: 0 }}>
            <strong style={{ fontSize: '.92rem', display: 'block', lineHeight: 1.2 }}>Ask City Hall</strong>
            <span style={{ fontSize: '.74rem', opacity: 0.85 }}>Public records &amp; municipal code</span>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.25rem' }}>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setMessages([]);
                setError('');
                setSpoken('');
                inputRef.current?.focus();
              }}
              title="Clear conversation"
              style={{
                background: 'var(--cd-glass)',
                color: 'var(--cd-white)',
                border: 'none',
                borderRadius: '6px',
                padding: '.25rem .5rem',
                minWidth: '24px',
                minHeight: '24px',
                fontSize: '.75rem',
                cursor: 'pointer',
              }}
            >
              Clear
            </button>
          )}
          {!embedded && (
            <button
              type="button"
              onClick={() => setOpen(false)}
              title="Close assistant"
              aria-label="Close assistant"
              style={{
                background: 'var(--cd-glass)',
                color: 'var(--cd-white)',
                border: 'none',
                borderRadius: '6px',
                padding: '.25rem .55rem',
                minWidth: '24px',
                minHeight: '24px',
                fontSize: '.85rem',
                lineHeight: 1,
                cursor: 'pointer',
              }}
            >
              &times;
            </button>
          )}
        </div>
      </div>

      <div
        style={{
          flex: 1,
          overflowY: 'auto',
          background: 'var(--cd-slate-50)',
          padding: '.85rem',
          display: 'flex',
          flexDirection: 'column',
          gap: '.6rem',
        }}
      >
        {messages.length === 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.65rem' }}>
            <div
              style={{
                background: 'var(--cd-white)',
                border: '1px solid var(--cd-slate-200)',
                borderRadius: '10px',
                padding: '.65rem .75rem',
                fontSize: '.82rem',
                color: 'var(--cd-slate-600)',
                lineHeight: 1.45,
              }}
            >
              Ask about published municipal code, upcoming public meetings, city notices, calendar events, forms, or staff directory info.
            </div>
            <div style={{ fontSize: '.72rem', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-slate-600)' }}>
              Try asking
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem' }}>
              {STARTER_PROMPTS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => sendPrompt(q)}
                  style={{
                    textAlign: 'left',
                    background: 'var(--cd-white)',
                    border: '1px solid var(--cd-slate-500)',
                    borderRadius: '8px',
                    padding: '.5rem .7rem',
                    fontSize: '.82rem',
                    color: 'var(--cd-slate-800)',
                    cursor: 'pointer',
                  }}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m, idx) => (
            <div
              key={idx}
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
          ))
        )}
        {error && (
          <div
            role="alert"
            style={{
              background: 'var(--cd-red-50)',
              border: '1px solid var(--cd-red-200)',
              borderRadius: '8px',
              padding: '.5rem .75rem',
              fontSize: '.8rem',
              color: 'var(--cd-red-700)',
            }}
          >
            {error}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendPrompt();
        }}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '.45rem',
          borderTop: '1px solid var(--cd-slate-200)',
          background: 'var(--cd-white)',
          padding: '.6rem .75rem',
        }}
      >
        <input
          ref={inputRef}
          type="text"
          aria-label="Ask a question about city services"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about city rules, upcoming meetings, permits, or events..."
          maxLength={2000}
          readOnly={loading}
          style={{
            flex: 1,
            margin: 0,
            padding: '.45rem .65rem',
            fontSize: '.84rem',
            borderRadius: '8px',
            border: '1px solid var(--cd-slate-500)',
          }}
        />
        <BusyButton
          type="submit"
          className="btn primary"
          busy={loading}
          unavailable={!input.trim()}
          style={{ padding: '.45rem .8rem', borderRadius: '8px', fontSize: '.84rem' }}
        >
          Send
        </BusyButton>
      </form>
      <div
        style={{
          padding: '.35rem .75rem .5rem',
          background: 'var(--cd-slate-50)',
          borderTop: '1px solid var(--cd-slate-100)',
          fontSize: '.74rem',
          color: 'var(--cd-slate-600)',
          lineHeight: 1.35,
        }}
      >
        Responses are AI-generated from published city records for convenience only. Verify official rules, fees, and deadlines in the City Code or with City Hall.
      </div>
      <div className="sr-only" role="status" data-testid="public-ai-status">{spoken}</div>
    </div>
  );
}
