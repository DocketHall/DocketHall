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

import React, { useEffect, useRef } from 'react';
import { LANGUAGES } from '../richTextA11y.js';

export default function LanguageMenu({ fieldId, toolProps, open: langMenuOpen, setOpen: setLangMenuOpen, onPick }) {
  const langBtnRef = useRef(null);

  useEffect(() => {
    if (!langMenuOpen) return undefined;
    document.getElementById(`${fieldId}-lang-es`)?.focus();
    const onKeyDown = (ev) => {
      if (ev.key === 'Escape') {
        setLangMenuOpen(false);
        langBtnRef.current?.focus?.();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [langMenuOpen, fieldId, setLangMenuOpen]);

  return (
    <div className="rte-color-wrap">
      <button
        ref={langBtnRef}
        type="button"
        className="rte-btn"
        {...toolProps}
        title="Mark text in another language"
        aria-label="Language of selected text"
        aria-haspopup="dialog"
        aria-expanded={langMenuOpen}
        onClick={() => setLangMenuOpen((o) => !o)}
      >
        Lang<span aria-hidden="true">{' ▾'}</span>
      </button>
      {langMenuOpen && (
        <div className="rte-color-popover" data-escape-layer role="dialog" aria-label="Choose the language of the selected text" style={{ maxHeight: 240, overflow: 'auto' }}>
          {LANGUAGES.map(([code, name]) => (
            <button
              key={code}
              id={`${fieldId}-lang-${code}`}
              type="button"
              className="rte-btn"
              onClick={() => {
                setLangMenuOpen(false);
                onPick(code);
              }}
            >
              {name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
