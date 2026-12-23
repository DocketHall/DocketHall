/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import ActionMenu from './ActionMenu.jsx';
import PageLinks, { usePageLinkItems } from './PageLinks.jsx';

/** The elements that are really there, with fragments opened up. */
function flatten(children) {
  return React.Children.toArray(children).flatMap((child) => {
    if (!React.isValidElement(child)) return [];
    const element = /** @type {React.ReactElement<any>} */ (child);
    return element.type === React.Fragment ? flatten(element.props.children) : [element];
  });
}

/** The menu entry that does what a button or link does. */
function toItem({ key, props }) {
  return {
    key,
    label: props.children,
    ariaLabel: props['aria-label'],
    href: props.href,
    target: props.target,
    rel: props.rel,
    download: props.download,
    onClick: props.onClick,
    disabled: Boolean(props.disabled || props.busy || props.unavailable),
    danger: String(props.className || '').split(' ').includes('danger'),
  };
}

/**
 * The actions of one list row: the first stays a button and the rest go in a menu.
 * Write every action as an ordinary button or link, the main one first.
 *
 * @param {{ label: string, focusGroup?: string, children: React.ReactNode }} props
 *   `label` names the menu and should name the row. `focusGroup` is the menu button's
 *   `data-focus-group`, so focus lands on the next row when this one is removed.
 */
export default function RowActions({ label, focusGroup, children }) {
  const pageLinkItems = usePageLinkItems();
  const [first, ...rest] = flatten(children).flatMap((child) => (
    child.type === PageLinks
      ? pageLinkItems(child.props).map((item) => <a key={item.key} className="btn sm" {...item.props}>{item.label}</a>)
      : [child]
  ));
  if (!first) return null;
  return (
    <div className="actions row-actions">
      {first}
      <ActionMenu label={label} focusGroup={focusGroup} items={rest.map(toItem)} />
    </div>
  );
}
