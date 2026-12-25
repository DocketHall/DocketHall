import React, { useId, useState } from 'react';

const TERM_GLOSSARY: Record<string, string> = {
  Variance: 'Permission to build slightly closer to a property line or outside a standard rule when a lot has a unique hardship.',
  'Conditional Use Permit': 'Special approval for a land use (such as a home business or pool) that requires council/planning review.',
  Escrow: 'A refundable deposit held by the city to cover engineering/review costs or ensure work is completed properly.',
  Setback: 'The minimum distance a building, shed, deck, or fence must sit back from your property line or the street.',
  'Right-of-Way': 'Publicly controlled land along streets, alleys, and sidewalks, including boulevards and utility strips.',
};

/**
 * Subtle dotted-underlined term with a plain-English hover/tap explanation.
 */
interface TermTipProps {
  term: string;
  tip?: string;
  children?: React.ReactNode;
}

export default function TermTip({ term, tip, children }: TermTipProps) {
  const [open, setOpen] = useState(false);
  const tipId = useId();
  const explanation = tip || TERM_GLOSSARY[term] || '';
  if (!explanation) return <>{children || term}</>;

  return (
    <span className="term-tip-wrap">
      <button
        type="button"
        className="term-tip-btn"
        aria-expanded={open}
        aria-describedby={open ? tipId : undefined}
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
        <span id={tipId} className="term-tip-popover" role="tooltip">
          {explanation}
        </span>
      )}
    </span>
  );
}
