/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { useToast } from './toast.jsx';

/** "View page" and "Copy link" for something that has its own public address. */
export default function PageLinks({ path, name }) {
  const showToast = useToast();
  const url = `${window.location.origin}${path}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      showToast('Link copied', 'ok');
    } catch {
      showToast(`Copy this link: ${url}`, 'error');
    }
  }

  return (
    <>
      <a className="btn sm" href={path} target="_blank" rel="noopener noreferrer" aria-label={`View page for ${name} (opens in new tab)`}>View page</a>{' '}
      <button type="button" className="btn sm" aria-label={`Copy link for ${name}`} onClick={copy}>Copy link</button>
    </>
  );
}
