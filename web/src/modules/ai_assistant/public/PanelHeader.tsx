import React from 'react';
import SparkleIcon from './SparkleIcon.jsx';

interface PanelHeaderProps {
  embedded: boolean;
  hasMessages: boolean;
  onClear: () => void;
  onClose: () => void;
}

export default function PanelHeader({ embedded, hasMessages, onClear, onClose }: PanelHeaderProps) {
  return (
    <div
      className="between box-pad-sm ruled"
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
            className="btn sm"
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
            className="btn sm"
          >
            &times;
          </button>
        )}
      </div>
    </div>
  );
}
