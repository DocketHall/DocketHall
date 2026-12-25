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

import React from 'react';
import type { KeyboardEvent } from 'react';
import type { Setter, TextEditing, ToolProps } from '../componentTypes.js';
import ColorMenu from './ColorMenu.jsx';
import LanguageMenu from './LanguageMenu.jsx';

/** The formatting buttons above the textarea. */
interface FormattingToolbarProps {
  fieldId: string;
  editing: TextEditing;
  color: { open: boolean; setOpen: Setter<boolean>; selected: string; setSelected: (color: string) => void };
  language: { open: boolean; setOpen: Setter<boolean> };
  toolIndex: number;
  setToolIndex: (index: number) => void;
  onLink: () => void;
  onPhoto: () => void;
}

export default function FormattingToolbar({ fieldId, editing, color, language, toolIndex, setToolIndex, onLink, onPhoto }: FormattingToolbarProps) {
  const { wrapSelection, prefixLine, insertDivider } = editing;
  // Toolbar pattern: one tab stop, arrow keys move between the buttons.
  const tool = (index: number): ToolProps => ({ 'data-tool': index, tabIndex: toolIndex === index ? 0 : -1, onFocus: () => setToolIndex(index) });
  const handleToolbarKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement; // keys are pressed on elements
    if (!target.hasAttribute('data-tool') || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
    const buttons = [...e.currentTarget.querySelectorAll<HTMLElement>('[data-tool]')];
    const at = buttons.indexOf(target);
    const moves: Record<string, number> = {
      ArrowRight: (at + 1) % buttons.length,
      ArrowLeft: (at - 1 + buttons.length) % buttons.length,
      Home: 0,
      End: buttons.length - 1,
    };
    const next = moves[e.key];
    e.preventDefault();
    buttons[next].focus();
  };

  const applyTextColor = (picked: string) => {
    const clean = String(picked || '').trim();
    if (!/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(clean) && !/^[a-z]{3,20}$/i.test(clean)) return;
    color.setSelected(clean);
    color.setOpen(false);
    wrapSelection(`{color:${clean}}`, '{/color}', 'colored text');
  };

  return (
    <div className="surface box-pad-sm cluster anchor" role="toolbar" aria-label="Text formatting tools" onKeyDown={handleToolbarKeyDown}>
      <button type="button" className="btn sm" {...tool(0)} title="Heading 2" aria-label="H2 — Heading 2" onClick={() => prefixLine('## ', 'Section Heading')}>H2</button>
      <button type="button" className="btn sm" {...tool(1)} title="Heading 3" aria-label="H3 — Heading 3" onClick={() => prefixLine('### ', 'Subheading')}>H3</button>
      <button type="button" className="btn sm" {...tool(2)} title="Bold" aria-label="Bold" onClick={() => wrapSelection('**', '**', 'bold text')}><strong>B</strong></button>
      <button type="button" className="btn sm" {...tool(3)} title="Italic" aria-label="Italic" onClick={() => wrapSelection('*', '*', 'italic text')}><em>I</em></button>
      <ColorMenu
        fieldId={fieldId}
        toolProps={tool(4)}
        open={color.open}
        setOpen={color.setOpen}
        selectedColor={color.selected}
        setSelectedColor={color.setSelected}
        onPick={applyTextColor}
      />
      <LanguageMenu
        fieldId={fieldId}
        toolProps={tool(5)}
        open={language.open}
        setOpen={language.setOpen}
        onPick={(code) => wrapSelection(`{lang:${code}}`, '{/lang}', 'text')}
      />
      <button type="button" className="btn sm" {...tool(6)} title="Bullet List" aria-label="Bullet list" onClick={() => prefixLine('- ', 'List item')}>• List</button>
      <button type="button" className="btn sm" {...tool(7)} title="Numbered List" aria-label="1. List — Numbered list" onClick={() => prefixLine('1. ', 'Step one')}>1. List</button>
      <button type="button" className="btn sm" {...tool(8)} title="Callout / Quote" onClick={() => prefixLine('> ', 'Callout note')}>Quote</button>
      <button type="button" className="btn sm" {...tool(9)} title="Insert Link" onClick={onLink}>Link</button>
      <button type="button" className="btn sm" {...tool(10)} title="Insert Photo from Gallery" onClick={onPhoto}>Photo</button>
      <button type="button" className="btn sm" {...tool(11)} title="Insert Divider" onClick={insertDivider}>Divider</button>
    </div>
  );
}
