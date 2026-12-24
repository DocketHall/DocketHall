import React from 'react';
import SparkleIcon from './SparkleIcon.jsx';

export default function PanelHeader({ embedded, hasMessages, onClear, onClose }) {
  return (
    <div
      className="u-display-flex u-items-center u-justify-space-between u-gap-50 u-p-p65rem-p85rem u-bg-primary u-text-white"
    >
      <div className="u-display-flex u-items-center u-gap-50 u-minw-0">
        <SparkleIcon size={17} />
        <div className="u-minw-0">
          <strong className="u-fs-90 u-block u-leading-1p2">Ask City Hall</strong>
          <span className="u-fs-75 u-opacity-0p85">Public records &amp; municipal code</span>
        </div>
      </div>
      <div className="u-display-flex u-items-center u-gap-25">
        {hasMessages && (
          <button
            type="button"
            onClick={onClear}
            title="Clear conversation"
            className="u-bg-glass u-text-white u-border-none u-radius-6px u-p-p25rem-p5rem u-minw-24px u-minh-24px u-fs-75 u-cursor-pointer"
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
            className="u-bg-glass u-text-white u-border-none u-radius-6px u-p-p25rem-p55rem u-minw-24px u-minh-24px u-fs-85 u-leading-1 u-cursor-pointer"
          >
            &times;
          </button>
        )}
      </div>
    </div>
  );
}
