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
    return embedded ? <div className="card"><p className="muted">Loading Ask City Hall…</p></div> : null;
  }
  if (!status.enabled || !status.configured) {
    return embedded ? (
      <div className="card">
        <h2 className="u-margin-top-0">Ask City Hall</h2>
        <p className="muted u-margin-bottom-0">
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
        className="u-position-fixed u-right-1p25rem u-bottom-1p25rem u-z-index-950"
      >
        <button
          ref={launcherBtnRef}
          type="button"
          className="btn primary ai-launcher u-display-inline-flex u-align-items-center u-gap-0p45rem u-border-radius-999px u-padding-0p6rem-1p05rem u-font-weight-600"
          onClick={() => setOpen(true)}
          aria-haspopup="dialog"
          aria-expanded={open}
          data-testid="public-ai-launcher"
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
        background: 'var(--c-white)',
        border: '1px solid var(--c-slate-300)',
        borderRadius: '12px',
        boxShadow: '0 4px 16px rgba(15, 23, 42, 0.08)',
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
        background: 'var(--c-white)',
        border: '1px solid var(--c-slate-300)',
        borderRadius: '12px',
        boxShadow: '0 14px 36px rgba(15, 23, 42, 0.22)',
        overflow: 'hidden',
      }}
    >
      <div
        className="u-display-flex u-align-items-center u-justify-content-space-between u-gap-0p5rem u-padding-0p65rem-0p85rem u-background-primary u-color-white"
      >
        <div className="u-display-flex u-align-items-center u-gap-0p5rem u-min-width-0">
          <SparkleIcon size={17} />
          <div className="u-min-width-0">
            <strong className="u-font-size-0p92rem u-display-block u-line-height-1p2">Ask City Hall</strong>
            <span className="u-font-size-0p74rem u-opacity-0p85">Public records &amp; municipal code</span>
          </div>
        </div>
        <div className="u-display-flex u-align-items-center u-gap-0p25rem">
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
              className="u-background-rgba-255-255-255-0p14 u-color-white u-border-none u-border-radius-6px u-padding-0p25rem-0p5rem u-min-width-24px u-min-height-24px u-font-size-0p75rem u-cursor-pointer"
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
              className="u-background-rgba-255-255-255-0p14 u-color-white u-border-none u-border-radius-6px u-padding-0p25rem-0p55rem u-min-width-24px u-min-height-24px u-font-size-0p85rem u-line-height-1 u-cursor-pointer"
            >
              &times;
            </button>
          )}
        </div>
      </div>

      <div
        className="u-flex-1 u-overflow-y-auto u-background-slate-50 u-padding-0p85rem u-display-flex u-flex-direction-column u-gap-0p6rem"
      >
        {messages.length === 0 ? (
          <div className="u-display-flex u-flex-direction-column u-gap-0p65rem">
            <div
              className="u-background-white u-border-1px-solid-slate-200 u-border-radius-10px u-padding-0p65rem-0p75rem u-font-size-0p82rem u-color-slate-600 u-line-height-1p45"
            >
              Ask about published municipal code, upcoming public meetings, city notices, calendar events, forms, or staff directory info.
            </div>
            <div className="u-font-size-0p72rem u-font-weight-600 u-text-transform-uppercase u-letter-spacing-0p04em u-color-slate-600">
              Try asking
            </div>
            <div className="u-display-flex u-flex-direction-column u-gap-0p4rem">
              {STARTER_PROMPTS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => sendPrompt(q)}
                  className="u-text-align-left u-background-white u-border-1px-solid-slate-500 u-border-radius-8px u-padding-0p5rem-0p7rem u-font-size-0p82rem u-color-slate-800 u-cursor-pointer"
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
              className="u-display-flex" style={{ justifyContent: m.role === 'user' ? 'flex-end' : 'flex-start' }}
            >
              <div
                style={{
                  maxWidth: '88%',
                  borderRadius: '12px',
                  padding: '.55rem .75rem',
                  fontSize: '.83rem',
                  lineHeight: 1.45,
                  ...(m.role === 'user'
                    ? { background: 'var(--cd-primary, #0f2942)', color: 'var(--c-white)', whiteSpace: 'pre-wrap' }
                    : { background: 'var(--c-white)', border: '1px solid var(--c-slate-200)', color: 'var(--c-slate-900)' }),
                }}
              >
                {m.role === 'user' ? (
                  m.text
                ) : m.streaming && !m.text ? (
                  <div className="ai-thinking-bubble u-padding-0 u-background-transparent u-border-none">
                    <span className="ai-thinking-dots" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </span>
                    <span>{m.statusText || 'Searching public records…'}</span>
                  </div>
                ) : (
                  <Suspense fallback={<span className="u-white-space-pre-wrap">{m.text}</span>}>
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
            className="u-background-red-50 u-border-1px-solid-red-200 u-border-radius-8px u-padding-0p5rem-0p75rem u-font-size-0p8rem u-color-red-700"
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
        className="u-display-flex u-align-items-center u-gap-0p45rem u-border-top-1px-solid-slate-200 u-background-white u-padding-0p6rem-0p75rem"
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
            border: '1px solid var(--c-slate-500)',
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
        className="u-padding-0p35rem-0p75rem-0p5rem u-background-slate-50 u-border-top-1px-solid-slate-100 u-font-size-0p74rem u-color-slate-600 u-line-height-1p35"
      >
        Responses are AI-generated from published city records for convenience only. Verify official rules, fees, and deadlines in the City Code or with City Hall.
      </div>
      <div className="sr-only" role="status" data-testid="public-ai-status">{spoken}</div>
    </div>
  );
}
