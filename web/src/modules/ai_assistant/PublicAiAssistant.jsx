import React, { useEffect, useRef, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import { attachDialogA11y, scrollBehavior } from '../../core/a11y.js';
import Message from './public/Message.jsx';
import PanelHeader from './public/PanelHeader.jsx';
import SparkleIcon from './public/SparkleIcon.jsx';
import Welcome from './public/Welcome.jsx';
import { useAskChat } from './public/useAskChat.js';
import { useAskStatus } from './public/useAskStatus.js';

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
      className="u-position-fixed u-right-125 u-bottom-125 u-z-index-950"
    >
      <button
        ref={buttonRef}
        type="button"
        className="btn primary ai-launcher u-display-inline-flex u-items-center u-gap-45 u-radius-999px u-p-p6rem-1p05rem u-fw-600"
        onClick={onOpen}
        aria-haspopup="dialog"
        aria-expanded={false}
        data-testid="public-ai-launcher"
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
      className="u-display-flex u-items-center u-gap-45 u-border-top-1px-solid-slate-200 u-bg-white u-p-p6rem-p75rem"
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
        className="u-grow u-m-0 u-p-p45rem-p65rem u-fs-84 u-border-1px-solid-slate-500"
      />
      <BusyButton
        type="submit"
        className="btn primary u-p-p45rem-p8rem u-radius-8px u-fs-84"
        busy={loading}
        unavailable={!input.trim()}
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
      import('../../core/MarkdownMessage.jsx');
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
        <h2 className="u-mt-0">Ask City Hall</h2>
        <p className="muted u-mb-0">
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
        className="u-grow u-overflow-y-auto u-bg-slate-50 u-p-85 u-display-flex u-dir-column u-gap-60"
      >
        {messages.length === 0 ? (
          <Welcome onAsk={sendPrompt} />
        ) : (
          messages.map((m, idx) => <Message key={idx} message={m} />)
        )}
        {error && (
          <div
            role="alert"
            className="u-bg-red-50 u-border-1px-solid-red-200 u-radius-8px u-p-p5rem-p75rem u-fs-80 u-text-red-700"
          >
            {error}
          </div>
        )}
        <div ref={endRef} />
      </div>


      <AskForm inputRef={inputRef} input={input} setInput={setInput} loading={loading} sendPrompt={sendPrompt} />
      <div
        className="u-p-p35rem-p75rem-p5rem u-bg-slate-50 u-border-top-1px-solid-slate-100 u-fs-74 u-text-slate-600 u-leading-1p35"
      >
        Responses are AI-generated from published city records for convenience only. Verify official rules, fees, and deadlines in the City Code or with City Hall.
      </div>
      <div className="sr-only" role="status" data-testid="public-ai-status">{spoken}</div>
    </div>
  );
}
