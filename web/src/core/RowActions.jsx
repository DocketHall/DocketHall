/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useRef } from 'react';
import ActionMenu from './ActionMenu.jsx';
import { useRowFocus } from './holdFocus.js';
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

/** Drawn only when the row has actions, so that its element is there when it mounts. */
function RowBox({ children }) {
  const ref = useRef(null);
  useRowFocus(ref, '.row-actions');
  return <div ref={ref} className="actions row-actions">{children}</div>;
}

/**
 * The actions of one list row: the first stays a button and the rest go in a menu. A menu of
 * one would only hide it, so a second action alone is a button too.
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
      ? pageLinkItems(child.props).map(({ key, label: text, props }) => (props.href
        ? <a key={key} className="btn sm" {...props}>{text}</a>
        : <button key={key} type="button" className="btn sm" {...props}>{text}</button>))
      : [child]
  ));
  if (!first) return null;
  return (
    <RowBox>
      {first}
      {rest.length === 1
        ? React.cloneElement(rest[0], { 'data-focus-group': rest[0].props['data-focus-group'] || focusGroup })
        : <ActionMenu label={label} focusGroup={focusGroup} items={rest.map(toItem)} />}
    </RowBox>
  );
}
