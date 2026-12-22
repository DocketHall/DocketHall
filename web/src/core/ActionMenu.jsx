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

import React, { useEffect, useRef, useState } from 'react';

/** Fixed to the window, so a scrolling table cannot cut the menu off. */
function place(btn) {
  const below = btn.bottom < window.innerHeight * 0.65;
  return {
    right: Math.max(8, document.documentElement.clientWidth - btn.right),
    ...(below ? { top: btn.bottom + 4 } : { bottom: window.innerHeight - btn.top + 4 }),
  };
}

/**
 * Accessible overflow action menu ("⋯ More actions") with keyboard navigation,
 * Escape-to-close + focus restoration, and outside-click dismissal.
 */
export default function ActionMenu({ items = [], label = 'More actions' }) {
  const [open, setOpen] = useState(false);
  const btnRef = useRef(null);
  const menuRef = useRef(null);
  const [pos, setPos] = useState(null);
  const visibleItems = items.filter((it) => it && !it.hidden);

  useEffect(() => {
    if (!open) return undefined;
    const onDocDown = (e) => {
      if (
        menuRef.current &&
        !menuRef.current.contains(e.target) &&
        btnRef.current &&
        !btnRef.current.contains(e.target)
      ) {
        setOpen(false);
      }
    };
    const onKey = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setOpen(false);
        btnRef.current?.focus?.();
      }
    };
    const close = () => setOpen(false);
    // The page may still be settling from the scroll that brought the button into view.
    const anchor = btnRef.current?.getBoundingClientRect();
    const onScroll = () => {
      const now = btnRef.current?.getBoundingClientRect();
      if (!now || !anchor) return;
      if (Math.abs(now.top - anchor.top) > 40 || Math.abs(now.left - anchor.left) > 40) close();
      else setPos(place(now));
    };
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', close);
    document.addEventListener('mousedown', onDocDown);
    document.addEventListener('keydown', onKey);
    requestAnimationFrame(() => {
      menuRef.current?.querySelector('[role="menuitem"]:not([disabled])')?.focus?.({ preventScroll: true });
    });
    return () => {
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', close);
      document.removeEventListener('mousedown', onDocDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  if (visibleItems.length === 0) return null;

  const toggle = () => {
    setPos(place(btnRef.current.getBoundingClientRect()));
    setOpen((v) => !v);
  };

  const handleMenuKeyDown = (e) => {
    const els = Array.from(menuRef.current?.querySelectorAll('[role="menuitem"]:not([disabled])') || []);
    if (els.length === 0) return;
    const idx = els.indexOf(document.activeElement);
    // Tab leaves the menu: close it and continue from the opener.
    if (e.key === 'Tab') {
      btnRef.current?.focus();
      setOpen(false);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      els[(idx + 1) % els.length]?.focus();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      els[(idx - 1 + els.length) % els.length]?.focus();
    } else if (e.key === 'Home') {
      e.preventDefault();
      els[0]?.focus();
    } else if (e.key === 'End') {
      e.preventDefault();
      els[els.length - 1]?.focus();
    }
  };

  return (
    <div style={{ position: 'relative', display: 'inline-block' }}>
      <button
        ref={btnRef}
        type="button"
        className="btn sm"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        onClick={toggle}
      >
        <span aria-hidden="true">⋯</span>
        <span className="sr-only">{label}</span>
      </button>
      {open && (
        <div
          ref={menuRef}
          role="menu"
          aria-label={label}
          onKeyDown={handleMenuKeyDown}
          style={{
            position: 'fixed',
            ...pos,
            minWidth: 190,
            background: '#fff',
            border: '1px solid #cbd5e1',
            borderRadius: 10,
            boxShadow: '0 10px 25px rgba(15, 23, 42, .12)',
            padding: '.3rem',
            zIndex: 60,
            display: 'flex',
            flexDirection: 'column',
            gap: '.15rem',
          }}
        >
          {visibleItems.map((it, idx) => (
            <button
              key={it.key || idx}
              type="button"
              role="menuitem"
              disabled={Boolean(it.disabled)}
              onClick={() => {
                // Before onClick, so a dialog it opens returns focus to the opener.
                btnRef.current?.focus();
                setOpen(false);
                it.onClick?.();
              }}
              style={{
                textAlign: 'left',
                width: '100%',
                padding: '.45rem .65rem',
                border: 'none',
                borderRadius: 6,
                background: 'transparent',
                color: it.danger ? '#b91c1c' : '#1e293b',
                fontSize: '.88rem',
                fontWeight: 500,
                cursor: it.disabled ? 'default' : 'pointer',
              }}
            >
              {it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
