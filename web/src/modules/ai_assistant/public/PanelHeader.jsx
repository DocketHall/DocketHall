import React from 'react';
import SparkleIcon from './SparkleIcon.jsx';

export default function PanelHeader({ embedded, hasMessages, onClear, onClose }) {
  return (
    <div
      className="svc-ai-header"
    >
      <div className="media-row">
        <SparkleIcon size={17} />
        <div className="shrinkable wrap-anywhere">
          <strong className="hint-label">Ask City Hall</strong>
          <span className="small-text">Public records &amp; municipal code</span>
        </div>
      </div>
      <div className="row-fixed">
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
