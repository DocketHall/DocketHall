/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useRef } from 'react';
import type { ActionMenuItem } from './ActionMenu.jsx';
import type { ComponentProps, ReactElement, ReactNode } from 'react';

/** What an action's button or link may carry. */
interface ActionProps {
  children?: ReactNode;
  'aria-label'?: string;
  'data-focus-group'?: string;
  href?: string;
  target?: string;
  rel?: string;
  download?: string | boolean;
  onClick?: ActionMenuItem['onClick'];
  disabled?: boolean;
  busy?: unknown;
  unavailable?: unknown;
  className?: string;
}

type ActionElement = ReactElement<ActionProps>;
import ActionMenu from './ActionMenu.jsx';
import { useRowFocus } from './holdFocus.js';
import PageLinks, { usePageLinkItems } from './PageLinks.jsx';

/** The elements that are really there, with fragments opened up. */
function flatten(children: ReactNode): ActionElement[] {
  return React.Children.toArray(children).flatMap((child) => {
    if (!React.isValidElement<ActionProps>(child)) return [];
    return child.type === React.Fragment ? flatten(child.props.children) : [child];
  });
}

/** The menu entry that does what a button or link does. */
function toItem({ key, props }: ActionElement) {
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
function RowBox({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useRowFocus(ref, '.row-actions');
  return <div ref={ref} className="actions row-actions">{children}</div>;
}

/**
 * The actions of one list row: the first stays a button and the rest go in a menu. A menu of
 * one would only hide it, so a second action alone is a button too.
 * Write every action as an ordinary button or link, the main one first.
 *
 * `label` names the menu and should name the row. `focusGroup` is the menu button's
 * `data-focus-group`, so focus lands on the next row when this one is removed.
 */
export default function RowActions({ label, focusGroup, children }: { label: string; focusGroup?: string; children: ReactNode }) {
  const pageLinkItems = usePageLinkItems();
  const [first, ...rest] = flatten(children).flatMap((child) => (
    child.type === PageLinks
      // A PageLinks element carries PageLinks' own props.
      ? pageLinkItems(child.props as ComponentProps<typeof PageLinks>).map(({ key, label: text, props }) => (props.href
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
