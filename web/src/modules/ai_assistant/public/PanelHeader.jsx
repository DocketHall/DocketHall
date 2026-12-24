import React from 'react';
import SparkleIcon from './SparkleIcon.jsx';

export default function PanelHeader({ embedded, hasMessages, onClear, onClose }) {
  return (
    <div
      className="svc-ai-header"
    >
      <div className="svc-ai-identity">
        <SparkleIcon size={17} />
        <div className="svc-shrinkable">
          <strong className="svc-ai-title">Ask City Hall</strong>
          <span className="svc-ai-subtitle">Public records &amp; municipal code</span>
        </div>
      </div>
      <div className="svc-ai-header-actions">
        {hasMessages && (
          <button
            type="button"
            onClick={onClear}
            title="Clear conversation"
            className="svc-ai-header-button"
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
            className="svc-ai-header-button"
          >
            &times;
          </button>
        )}
      </div>
    </div>
  );
}
