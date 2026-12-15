import React, { useState } from 'react';

export const TERM_GLOSSARY = {
  Variance: 'Permission to build slightly closer to a property line or outside a standard rule when a lot has a unique hardship.',
  'Conditional Use Permit': 'Special approval for a land use (such as a home business or pool) that requires council/planning review.',
  Escrow: 'A refundable deposit held by the city to cover engineering/review costs or ensure work is completed properly.',
  Setback: 'The minimum distance a building, shed, deck, or fence must sit back from your property line or the street.',
  'Right-of-Way': 'Publicly controlled land along streets, alleys, and sidewalks, including boulevards and utility strips.',
};

/**
 * Subtle dotted-underlined term with a plain-English hover/tap explanation.
 */
export default function TermTip({ term, tip, children }) {
  const [open, setOpen] = useState(false);
  const explanation = tip || TERM_GLOSSARY[term] || '';
  if (!explanation) return <>{children || term}</>;

  return (
    <span className="term-tip-wrap">
      <button
        type="button"
        className="term-tip-btn"
        title={explanation}
        aria-label={`${term}: ${explanation}`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === 'Escape' && open) {
            e.stopPropagation();
            setOpen(false);
          }
        }}
      >
        {children || term}
      </button>
      {open && (
        <span className="term-tip-popover" role="tooltip">
          {explanation}
        </span>
      )}
    </span>
  );
}
