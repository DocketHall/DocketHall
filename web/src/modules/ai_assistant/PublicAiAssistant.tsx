import { useWatch } from 'react-hook-form';
import Form from '../../core/Form.jsx';
import type { AppForm } from '../../core/form.js';
import React, { useEffect, useRef, useState, type CSSProperties, type RefObject } from 'react';
import { FocusScope } from 'react-aria/FocusScope';
import { useOverlay } from 'react-aria/useOverlay';
import BusyButton from '../../core/BusyButton.jsx';
import { scrollBehavior } from '../../core/a11y.js';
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

/** Drawn again when the panel closes, and then it takes the focus back. */
function Launcher({ autoFocus, onOpen }: { autoFocus: boolean; onOpen: () => void }) {
  return (
    <div
      className="svc-ai-launcher-dock is-fixed"
    >
      <button
        type="button"
        autoFocus={autoFocus}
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
  form: AppForm<{ prompt: string }>;
  loading: boolean;
}

function AskForm({ inputRef, form, loading }: AskFormProps) {
  const input = useWatch({ control: form.control, name: 'prompt' });
  return (
    <Form of={form} className="icon-row box-pad-sm">
      <input
        ref={inputRef}
        type="text"
        aria-label="Ask a question about city services"
        value={input}
        onChange={(e) => form.set('prompt', e.target.value)}
        placeholder="Ask about city rules, upcoming meetings, permits, or events..."
        maxLength={2000}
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
    </Form>
  );
}

export default function PublicAiAssistant({ activeTab = 'home', embedded = false }: { activeTab?: string; embedded?: boolean }) {
  const [open, setOpen] = useState(embedded);
  const [wasOpen, setWasOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const status = useAskStatus();
  const { messages, form, loading, error, spoken, ask, clear } = useAskChat({ activeTab, embedded, inputRef });

  useEffect(() => {
    if (open || embedded) {
      void import('../../core/MarkdownMessage.jsx');
    }
  }, [open, embedded]);

  const close = () => {
    setOpen(false);
    setWasOpen(true);
  };
  const { overlayProps } = useOverlay({ isOpen: open && !embedded, onClose: close }, panelRef);

  // The last question goes to the top, so its answer is read from the beginning. Following the end of the
  // conversation instead would scroll a long answer out of sight as it arrives.
  useEffect(() => {
    if (!open && !embedded) return;
    const asked = panelRef.current?.querySelectorAll('[data-asked]');
    const behavior = loading ? 'auto' : scrollBehavior();
    if (error) endRef.current?.scrollIntoView?.({ behavior, block: 'nearest' });
    else asked?.[asked.length - 1]?.scrollIntoView?.({ behavior, block: 'start' });
  }, [messages, loading, error, open, embedded]);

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

  if (!open && !embedded) return <Launcher autoFocus={wasOpen} onOpen={() => setOpen(true)} />;

  const inside = (
    <>
      <PanelHeader embedded={embedded} hasMessages={messages.length > 0} onClear={clear} onClose={close} />

      <div
        className="stack-md box-pad surface svc-ai-log"
      >
        {messages.length === 0 ? (
          <Welcome onAsk={ask} />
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


      <AskForm inputRef={inputRef} form={form} loading={loading} />
      <div
        className="muted hint-label box-pad-sm"
      >
        Responses are AI-generated from published city records for convenience only. Verify official rules, fees, and deadlines in the City Code or with City Hall.
      </div>
      <div className="sr-only" role="status" data-testid="public-ai-status">{spoken}</div>
    </>
  );
  if (embedded) return <div ref={panelRef} data-testid="public-ai-panel" aria-label="Ask City Hall" style={EMBEDDED_STYLE}>{inside}</div>;
  // The page beside it can still be read and used, so it is not modal.
  return (
    <FocusScope autoFocus>
      {/* eslint-disable-next-line no-restricted-syntax -- it stays open beside the page, so it is none of the shared ones */}
      <div {...overlayProps} ref={panelRef} role="dialog" data-testid="public-ai-panel" aria-label="Ask City Hall" style={FLOATING_STYLE}>
        {inside}
      </div>
    </FocusScope>
  );
}
