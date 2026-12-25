/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { useToast } from './toast.jsx';

interface PageLinksProps {
  path: string;
  name?: string;
}

/** The two actions as descriptions, for a row menu that lays them out itself. */
export function usePageLinkItems() {
  const showToast = useToast();
  return ({ path, name }: PageLinksProps) => {
    const url = `${window.location.origin}${path}`;
    const copy = async () => {
      try {
        await navigator.clipboard.writeText(url);
        showToast('Link copied', 'ok');
      } catch {
        showToast(`Copy this link: ${url}`, 'error');
      }
    };
    return [
      { key: 'view-page', label: 'View page', props: { href: path, target: '_blank', rel: 'noopener noreferrer', 'aria-label': `View page for ${name} (opens in new tab)` } },
      { key: 'copy-link', label: 'Copy link', props: { onClick: copy, 'aria-label': `Copy link for ${name}` } },
    ];
  };
}

/** "View page" and "Copy link" for something that has its own public address. */
export default function PageLinks({ path, name }: PageLinksProps) {
  const [view, copy] = usePageLinkItems()({ path, name });
  return (
    <>
      <a className="btn sm" {...view.props}>{view.label}</a>{' '}
      <button type="button" className="btn sm" {...copy.props}>{copy.label}</button>
    </>
  );
}
