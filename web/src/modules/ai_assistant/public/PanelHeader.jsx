import React from 'react';
import SparkleIcon from './SparkleIcon.jsx';

export default function PanelHeader({ embedded, hasMessages, onClear, onClose }) {
  return (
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
        {hasMessages && (
          <button
            type="button"
            onClick={onClear}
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
            onClick={onClose}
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
  );
}
