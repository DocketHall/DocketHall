/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { isUrgent, pendingWords, useActionItems } from './actionItems.js';
import ActionGavelPanel from './ActionGavelPanel.jsx';

function GavelIcon({ active }: { active: boolean }) {
  return (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke={active ? 'var(--cd-red-600)' : 'currentColor'}
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m14 13-7.5 7.5c-.83.83-2.17.83-3 0 0 0 0 0 0 0a2.12 2.12 0 0 1 0-3L11 10" />
      <path d="m16 16 6-6" />
      <path d="m8 8 6-6" />
      <path d="m9 7 8 8" />
      <path d="m21 11-8-8" />
    </svg>
  );
}

/** Whether this is in a question the list itself asked, which leaves the list open behind it. */
const inDialogOnTop = (el: Element) => Boolean(el.closest?.('[aria-modal="true"]'));

export default function ActionGavel({ me, onNavigate }: { me?: object | null; onNavigate?: (route: string) => void }) {
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState('all');
  const wrapRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);
  const popoverId = useId();
  const { items, more, loading, reload, busyKey, resolveOne, resolveAll } = useActionItems(me, () => popoverRef.current ?? triggerRef.current);

  useEffect(() => {
    if (!open) return undefined;
    popoverRef.current?.focus?.();
    const onPointerDown = (e: MouseEvent) => {
      const at = e.target as Element; // what the mouse pressed
      if (wrapRef.current && !wrapRef.current.contains(at) && !inDialogOnTop(at)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !inDialogOnTop(e.target as Element)) {
        setOpen(false);
        triggerRef.current?.focus?.();
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  const categories = useMemo(() => {
    const set = new Set(items.map((it) => it.category));
    return Array.from(set);
  }, [items]);

  const visibleItems = useMemo(() => {
    if (filter === 'all') return items;
    return items.filter((it) => it.category === filter);
  }, [items, filter]);

  if (!me) return null;

  const count = items.length;
  const hasUrgent = items.some(isUrgent);
  const pending = pendingWords(count, more);
  const badge = count > 99 ? '99+' : `${count}${more ? '+' : ''}`;

  const handleOpenRoute = (route: string) => {
    setOpen(false);
    if (onNavigate) {
      onNavigate(route);
    } else {
      window.location.href = `/app${route.startsWith('#') ? route : `#${route}`}`;
    }
  };

  return (
    <div
      ref={wrapRef}
      className="anchor"
      onBlur={(e) => {
        // Close when focus moves elsewhere. A null target (a click on plain text) keeps it open.
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget) && !inDialogOnTop(e.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={triggerRef}
        type="button"
        className={`btn sm icon-label${count > 0 ? ' danger' : ''}${hasUrgent ? ' is-urgent' : ''}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        aria-label={`Action items, ${pending}`}
        title={count > 0 ? `Action items: ${pending}` : 'Action items (all caught up)'}
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) reload();
        }}
      >
        <GavelIcon active={count > 0} />
        {count > 0 && <span className="strong">{badge}</span>}
      </button>

      {open && (
        <div
          ref={popoverRef}
          id={popoverId}
          tabIndex={-1}
          className="popover"
          role="dialog"
          aria-label="Pending action items"
        >
          <ActionGavelPanel
            items={items}
            visibleItems={visibleItems}
            categories={categories}
            filter={filter}
            onFilter={setFilter}
            loading={loading}
            busyKey={busyKey}
            onRefresh={reload}
            onOpenRoute={handleOpenRoute}
            onResolveOne={resolveOne}
            onResolveAll={() => resolveAll(visibleItems, () => setFilter('all'))}
          />
        </div>
      )}
    </div>
  );
}
