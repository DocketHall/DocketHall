import React from 'react';

const STARTER_PROMPTS = [
  'What are the rules for fence or setback permits?',
  'When is the next City Council meeting?',
  'Show recent public notices and announcements',
  'How do I contact city staff?',
];

/** What can be asked, shown until the first question. */
export default function Welcome({ onAsk: sendPrompt }) {
  return (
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
  );
}
