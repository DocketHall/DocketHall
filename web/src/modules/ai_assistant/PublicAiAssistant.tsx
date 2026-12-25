import React, { useEffect, useRef, useState, type CSSProperties, type Ref, type RefObject } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import { attachDialogA11y, scrollBehavior } from '../../core/a11y.js';
import Message from './public/Message.jsx';
import PanelHeader from './public/PanelHeader.jsx';
import SparkleIcon from './public/SparkleIcon.jsx';
import Welcome from './public/Welcome.jsx';
import { useAskChat } from './public/useAskChat.js';
import { useAskStatus } from './public/useAskStatus.js';

const EMBEDDED_STYLE: CSSProperties = {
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

const FLOATING_STYLE: CSSProperties = {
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

function Launcher({ buttonRef, onOpen }: { buttonRef: Ref<HTMLButtonElement>; onOpen: () => void }) {
  return (
    <div
      className="svc-ai-launcher-dock is-fixed"
    >
      <button
        ref={buttonRef}
        type="button"
        className="btn primary icon-label ai-launcher"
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

interface AskFormProps {
  inputRef: RefObject<HTMLInputElement | null>;
  input: string;
  setInput: (input: string) => void;
  loading: boolean;
  sendPrompt: () => void;
}

function AskForm({ inputRef, input, setInput, loading, sendPrompt }: AskFormProps) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        sendPrompt();
      }}
      className="icon-row box-pad-sm"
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
        className="grow small-text flush-top flush-bottom"
      />
      <BusyButton
        type="submit"
        className="btn primary"
        busy={loading}
        unavailable={!input.trim()}
      >
        Send
      </BusyButton>
    </form>
  );
}

export default function PublicAiAssistant({ activeTab = 'home', embedded = false }: { activeTab?: string; embedded?: boolean }) {
  const [open, setOpen] = useState(embedded);
  const endRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const launcherBtnRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const wasOpenRef = useRef(false);
  const status = useAskStatus();
  const { messages, input, setInput, loading, error, spoken, sendPrompt, clear } = useAskChat({ activeTab, embedded, inputRef });

  useEffect(() => {
    if (open || embedded) {
      import('../../core/MarkdownMessage.jsx');
    }
  }, [open, embedded]);

  // The last question goes to the top, so its answer is read from the beginning. Following the end of the
  // conversation instead would scroll a long answer out of sight as it arrives.
  useEffect(() => {
    if (!open && !embedded) return;
    const asked = panelRef.current?.querySelectorAll('[data-asked]');
    const behavior = loading ? 'auto' : scrollBehavior();
    if (error) endRef.current?.scrollIntoView?.({ behavior, block: 'nearest' });
    else asked?.[asked.length - 1]?.scrollIntoView?.({ behavior, block: 'start' });
  }, [messages, loading, error, open, embedded]);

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
        <h2>Ask City Hall</h2>
        <p className="muted flush">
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
        className="stack-md box-pad surface svc-ai-log"
      >
        {messages.length === 0 ? (
          <Welcome onAsk={sendPrompt} />
        ) : (
          messages.map((m, idx) => <Message key={idx} message={m} outsideSites={status.outsideSites} />)
        )}
        {error && (
          <div
            role="alert"
            className="box-error box-pad-sm text-error small-text"
          >
            {error}
          </div>
        )}
        <div ref={endRef} />
      </div>


      <AskForm inputRef={inputRef} input={input} setInput={setInput} loading={loading} sendPrompt={sendPrompt} />
      <div
        className="muted hint-label box-pad-sm"
      >
        Responses are AI-generated from published city records for convenience only. Verify official rules, fees, and deadlines in the City Code or with City Hall.
      </div>
      <div className="sr-only" role="status" data-testid="public-ai-status">{spoken}</div>
    </div>
  );
}
