import React, { useEffect, useRef, useState } from 'react';
import BusyButton from './BusyButton.jsx';
import { attachDialogA11y, scrollBehavior } from './a11y.js';
import Message from './publicAssistant/Message.jsx';
import PanelHeader from './publicAssistant/PanelHeader.jsx';
import SparkleIcon from './publicAssistant/SparkleIcon.jsx';
import Welcome from './publicAssistant/Welcome.jsx';
import { useAskChat } from './publicAssistant/useAskChat.js';
import { useAskStatus } from './publicAssistant/useAskStatus.js';

/** @type {import('react').CSSProperties} */
const EMBEDDED_STYLE = {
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
};

/** @type {import('react').CSSProperties} */
const FLOATING_STYLE = {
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
};

function Launcher({ buttonRef, onOpen }) {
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
        ref={buttonRef}
        type="button"
        className="btn primary ai-launcher"
        onClick={onOpen}
        aria-haspopup="dialog"
        aria-expanded={false}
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

function AskForm({ inputRef, input, setInput, loading, sendPrompt }) {
  return (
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
  );
}

export default function PublicAiAssistant({ activeTab = 'home', embedded = false }) {
  const [open, setOpen] = useState(embedded);
  const endRef = useRef(null);
  const panelRef = useRef(null);
  const launcherBtnRef = useRef(null);
  const inputRef = useRef(null);
  const wasOpenRef = useRef(false);
  const status = useAskStatus();
  const { messages, input, setInput, loading, error, spoken, sendPrompt, clear } = useAskChat({ activeTab, embedded, inputRef });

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

  if (!open && !embedded) {
    return <Launcher buttonRef={launcherBtnRef} onOpen={() => setOpen(true)} />;
  }

  return (
    <div
      ref={panelRef}
      role={embedded ? undefined : 'dialog'}
      aria-modal={embedded ? undefined : 'true'}
      data-testid="public-ai-panel"
      aria-label="Ask City Hall"
      style={embedded ? EMBEDDED_STYLE : FLOATING_STYLE}
    >
      <PanelHeader embedded={embedded} hasMessages={messages.length > 0} onClear={clear} onClose={() => setOpen(false)} />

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
          <Welcome onAsk={sendPrompt} />
        ) : (
          messages.map((m, idx) => <Message key={idx} message={m} />)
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


      <AskForm inputRef={inputRef} input={input} setInput={setInput} loading={loading} sendPrompt={sendPrompt} />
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
