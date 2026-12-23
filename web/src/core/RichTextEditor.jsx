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

import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { api } from './api.js';
import { LANGUAGES, getRichTextIssues } from './richTextA11y.js';
import ModalDialog from './ModalDialog.jsx';
import RichTextContent from './RichTextContent.jsx';
import { safeHttpUrl } from './safeUrl.js';

const TEXT_COLOR_PRESETS = [
  { label: 'Crimson', value: '#b91c1c' },
  { label: 'Amber', value: '#b45309' },
  { label: 'Forest', value: '#15803d' },
  { label: 'Teal', value: '#0f766e' },
  { label: 'Navy', value: '#1d4ed8' },
  { label: 'Purple', value: '#6d28d9' },
  { label: 'Slate', value: '#334155' },
  { label: 'Muted', value: '#64748b' },
];

export default function RichTextEditor({
  id,
  label,
  value,
  onChange,
  rows = 8,
  placeholder = '',
  helpText = '',
  required = false,
}) {
  const autoId = useId();
  const fieldId = id || autoId;
  const [mode, setMode] = useState('write');
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerLoading, setPickerLoading] = useState(false);
  const [galleryPhotos, setGalleryPhotos] = useState([]);
  const [galleryAlbums, setGalleryAlbums] = useState([]);
  const [galleryQuery, setGalleryQuery] = useState('');
  const [galleryUnavailable, setGalleryUnavailable] = useState(false);
  const [quickUploadFile, setQuickUploadFile] = useState(null);
  const [quickAlbumId, setQuickAlbumId] = useState('');
  const [quickAlt, setQuickAlt] = useState('');
  const [quickBusy, setQuickBusy] = useState(false);
  const [quickErr, setQuickErr] = useState('');
  const [colorMenuOpen, setColorMenuOpen] = useState(false);
  const [selectedColor, setSelectedColor] = useState('#1d4ed8');
  const [linkModalOpen, setLinkModalOpen] = useState(false);
  const [linkUrl, setLinkUrl] = useState('https://');
  const [linkText, setLinkText] = useState('');
  const [linkErr, setLinkErr] = useState('');
  const [imageUrlModalOpen, setImageUrlModalOpen] = useState(false);
  const [imageUrlInput, setImageUrlInput] = useState('/');
  const [imageAltInput, setImageAltInput] = useState('');
  const [imageUrlErr, setImageUrlErr] = useState('');
  const [langMenuOpen, setLangMenuOpen] = useState(false);
  const [toolIndex, setToolIndex] = useState(0);
  const langBtnRef = useRef(null);
  const taRef = useRef(null);
  const colorWrapRef = useRef(null);
  const colorBtnRef = useRef(null);
  const firstSwatchRef = useRef(null);
  const current = String(value || '');
  // Uploads finish later: always edit the newest text, not the text at click time.
  const latestRef = useRef(current);
  useLayoutEffect(() => { latestRef.current = current; }, [current]);

  useEffect(() => {
    if (!colorMenuOpen) return undefined;
    firstSwatchRef.current?.focus?.();
    const onPointerDown = (e) => {
      if (colorWrapRef.current && !colorWrapRef.current.contains(e.target)) {
        setColorMenuOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setColorMenuOpen(false);
        colorBtnRef.current?.focus?.();
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [colorMenuOpen]);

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
  }, [langMenuOpen, fieldId]);

  // Toolbar pattern: one tab stop, arrow keys move between the buttons.
  const tool = (index) => ({ 'data-tool': index, tabIndex: toolIndex === index ? 0 : -1, onFocus: () => setToolIndex(index) });
  const handleToolbarKeyDown = (e) => {
    if (!e.target.hasAttribute('data-tool') || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
    const buttons = [...e.currentTarget.querySelectorAll('[data-tool]')];
    const at = buttons.indexOf(e.target);
    const next = {
      ArrowRight: (at + 1) % buttons.length,
      ArrowLeft: (at - 1 + buttons.length) % buttons.length,
      Home: 0,
      End: buttons.length - 1,
    }[e.key];
    e.preventDefault();
    buttons[next].focus();
  };

  const applyEdit = (buildNext) => {
    const el = taRef.current;
    const src = latestRef.current;
    const start = el ? el.selectionStart : src.length;
    const end = el ? el.selectionEnd : src.length;
    const selected = src.slice(start, end);
    const { text, selStart, selEnd } = buildNext(src, start, end, selected);
    onChange(text);
    requestAnimationFrame(() => {
      if (!taRef.current) return;
      taRef.current.focus();
      if (typeof selStart === 'number' && typeof selEnd === 'number') {
        taRef.current.setSelectionRange(selStart, selEnd);
      }
    });
  };

  const wrapSelection = (before, after, fallback = 'text') => {
    applyEdit((src, start, end, selected) => {
      const inner = selected || fallback;
      const inserted = `${before}${inner}${after}`;
      const next = `${src.slice(0, start)}${inserted}${src.slice(end)}`;
      return {
        text: next,
        selStart: start + before.length,
        selEnd: start + before.length + inner.length,
      };
    });
  };

  const applyTextColor = (color) => {
    const clean = String(color || '').trim();
    if (!/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(clean) && !/^[a-z]{3,20}$/i.test(clean)) return;
    setSelectedColor(clean);
    setColorMenuOpen(false);
    wrapSelection(`{color:${clean}}`, '{/color}', 'colored text');
  };

  const prefixLine = (prefix, fallback = 'Item') => {
    applyEdit((src, start, end, selected) => {
      const lineStart = start === 0 ? 0 : src.lastIndexOf('\n', start - 1) + 1;
      if (!selected) {
        const nl = src.indexOf('\n', start);
        const line = src.slice(lineStart, nl === -1 ? src.length : nl);
        if (line.trim()) {
          return {
            text: `${src.slice(0, lineStart)}${prefix}${src.slice(lineStart)}`,
            selStart: start + prefix.length,
            selEnd: start + prefix.length,
          };
        }
      }
      const chunk = selected || fallback;
      const formatted = chunk
        .split('\n')
        .map((ln) => `${prefix}${ln}`)
        .join('\n');
      const targetStart = selected ? start : lineStart;
      const next = `${src.slice(0, targetStart)}${formatted}${src.slice(end)}`;
      return {
        text: next,
        selStart: targetStart + prefix.length,
        selEnd: targetStart + formatted.length,
      };
    });
  };

  const openLinkModal = () => {
    const el = taRef.current;
    const selected = el ? current.slice(el.selectionStart, el.selectionEnd) : '';
    setLinkUrl('https://');
    setLinkText(selected || '');
    setLinkErr('');
    setLinkModalOpen(true);
  };

  const handleInsertLinkSubmit = (e) => {
    e.preventDefault();
    const cleanUrl = linkUrl.trim();
    if (!cleanUrl || cleanUrl === 'https://') {
      setLinkErr('Please enter a valid link URL.');
      return;
    }
    const labelText = linkText.trim();
    if (!labelText) {
      setLinkErr('Enter link text that says where the link goes.');
      return;
    }
    setLinkModalOpen(false);
    applyEdit((src, start, end) => {
      const snippet = `[${labelText}](${cleanUrl})`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      return {
        text: next,
        selStart: start + 1,
        selEnd: start + 1 + labelText.length,
      };
    });
  };

  const handleInsertImageUrlSubmit = (e) => {
    e.preventDefault();
    const cleanUrl = imageUrlInput.trim();
    const cleanAlt = imageAltInput.trim();
    if (!cleanUrl || cleanUrl === 'https://') {
      setImageUrlErr('Please enter an image URL.');
      return;
    }
    if (!cleanUrl.startsWith('/') || !safeHttpUrl(cleanUrl)) {
      // The site's security policy blocks images hosted elsewhere.
      setImageUrlErr('Use an image stored on this site (an address starting with /). To use a picture from elsewhere, upload it to the Photo Gallery first.');
      return;
    }
    if (!cleanAlt) {
      setImageUrlErr('Alternative (Alt) text is required so screen readers can describe the image.');
      return;
    }
    setImageUrlModalOpen(false);
    setPickerOpen(false);
    insertImageMarkdown(cleanUrl, cleanAlt);
  };

  const insertDivider = () => {
    applyEdit((src, start, end) => {
      const needBefore = start > 0 && src[start - 1] !== '\n' ? '\n\n' : (start > 1 && src[start - 2] !== '\n' ? '\n' : '');
      const snippet = `${needBefore}---\n\n`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      const pos = start + snippet.length;
      return { text: next, selStart: pos, selEnd: pos };
    });
  };

  const insertImageMarkdown = (url, alt, caption = '') => {
    // Never invent a description: an empty one is reported by the accessibility check.
    const cleanAlt = (alt || '').replace(/[[\]]/g, '').trim();
    const capLine = caption && caption.trim() ? `\n*${caption.trim()}*` : '';
    applyEdit((src, start, end) => {
      const needBefore = start > 0 && src[start - 1] !== '\n' ? '\n\n' : '';
      const snippet = `${needBefore}![${cleanAlt}](${url})${capLine}\n\n`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      const pos = start + snippet.length;
      return { text: next, selStart: pos, selEnd: pos };
    });
  };

  const openPhotoPicker = async () => {
    setPickerOpen(true);
    setPickerLoading(true);
    setQuickErr('');
    setGalleryUnavailable(false);
    try {
      const [photoList, albumList] = await Promise.all([
        api('/api/gallery/photos'),
        api('/api/gallery/albums').catch(() => []),
      ]);
      setGalleryPhotos(Array.isArray(photoList) ? photoList : []);
      const albs = Array.isArray(albumList) ? albumList : [];
      setGalleryAlbums(albs);
      if (albs.length > 0 && !quickAlbumId) setQuickAlbumId(String(albs[0].id));
    } catch {
      setGalleryUnavailable(true);
    } finally {
      setPickerLoading(false);
    }
  };

  const handleQuickUpload = async (e) => {
    e.preventDefault();
    if (!quickAlbumId || !quickUploadFile) {
      setQuickErr('Select an album and an image file.');
      return;
    }
    if (!quickAlt.trim()) {
      setQuickErr('Alternative (Alt) Text is required.');
      return;
    }
    setQuickBusy(true);
    setQuickErr('');
    try {
      const fd = new FormData();
      fd.append('file', quickUploadFile);
      fd.append('alt_text', quickAlt.trim());
      fd.append('title', quickAlt.trim().slice(0, 60));
      const created = await api(`/api/gallery/albums/${quickAlbumId}/photos`, {
        method: 'POST',
        body: fd,
      });
      if (created?.image_url) {
        insertImageMarkdown(created.image_url, created.alt_text, created.caption);
        setQuickUploadFile(null);
        setQuickAlt('');
        setPickerOpen(false);
      }
    } catch (err) {
      setQuickErr(err.message || 'Upload failed');
    } finally {
      setQuickBusy(false);
    }
  };

  const issues = getRichTextIssues(current);

  return (
    <div className="field">
      <div className="between u-gap-0p5rem u-margin-bottom-0p2rem">
        {label ? <label htmlFor={fieldId}>{label}{required ? ' *' : ''}</label> : <span />}
        <div className="actions u-gap-0p3rem">
          <button
            type="button"
            className={`btn sm${mode === 'write' ? ' primary' : ''}`}
            aria-pressed={mode === 'write'}
            onClick={() => setMode('write')}
          >
            Write
          </button>
          <button
            type="button"
            className={`btn sm${mode === 'preview' ? ' primary' : ''}`}
            aria-pressed={mode === 'preview'}
            onClick={() => {
              setColorMenuOpen(false);
              setMode('preview');
            }}
          >
            Preview
          </button>
        </div>
      </div>

      {mode === 'write' ? (
        <>
          <div className="rte-toolbar" role="toolbar" aria-label="Text formatting tools" onKeyDown={handleToolbarKeyDown}>
            <button type="button" className="rte-btn" {...tool(0)} title="Heading 2" aria-label="H2 — Heading 2" onClick={() => prefixLine('## ', 'Section Heading')}>H2</button>
            <button type="button" className="rte-btn" {...tool(1)} title="Heading 3" aria-label="H3 — Heading 3" onClick={() => prefixLine('### ', 'Subheading')}>H3</button>
            <button type="button" className="rte-btn" {...tool(2)} title="Bold" aria-label="Bold" onClick={() => wrapSelection('**', '**', 'bold text')}><strong>B</strong></button>
            <button type="button" className="rte-btn" {...tool(3)} title="Italic" aria-label="Italic" onClick={() => wrapSelection('*', '*', 'italic text')}><em>I</em></button>
            <div ref={colorWrapRef} className="rte-color-wrap">
              <button
                ref={colorBtnRef}
                type="button"
                className="rte-btn"
                {...tool(4)} title="Text Color"
                aria-label="A — Text Color"
                aria-haspopup="dialog"
                aria-expanded={colorMenuOpen}
                onClick={() => setColorMenuOpen((o) => !o)}
              >
                <span className="u-padding-bottom-1px" style={{ borderBottom: `3px solid ${selectedColor}` }}>A</span>
                <span aria-hidden="true">{' ▾'}</span>
              </button>
              {colorMenuOpen && (
                <div className="rte-color-popover" data-escape-layer role="dialog" aria-label="Choose text color">
                  <div className="rte-color-swatches">
                    {TEXT_COLOR_PRESETS.map((c, idx) => (
                      <button
                        key={c.value}
                        ref={idx === 0 ? firstSwatchRef : undefined}
                        type="button"
                        className="rte-color-swatch"
                        style={{ background: c.value }}
                        title={`${c.label} (${c.value})`}
                        aria-label={`${c.label} (${c.value})`}
                        onClick={() => applyTextColor(c.value)}
                      />
                    ))}
                  </div>
                  <div className="rte-color-custom">
                    <label htmlFor={`${fieldId}-custom-color`} className="u-font-size-0p76rem u-color-334e68 u-font-weight-600">Custom:</label>
                    <input
                      id={`${fieldId}-custom-color`}
                      type="color"
                      value={selectedColor}
                      onChange={(e) => setSelectedColor(e.target.value)}
                      className="u-width-28px u-height-24px u-padding-0 u-border-1px-solid-slate-500 u-border-radius-4px u-cursor-pointer"
                    />
                    <button type="button" className="rte-btn" onClick={() => applyTextColor(selectedColor)}>Apply</button>
                  </div>
                </div>
              )}
            </div>
            <div className="rte-color-wrap">
              <button
                ref={langBtnRef}
                type="button"
                className="rte-btn"
                {...tool(5)}
                title="Mark text in another language"
                aria-label="Language of selected text"
                aria-haspopup="dialog"
                aria-expanded={langMenuOpen}
                onClick={() => setLangMenuOpen((o) => !o)}
              >
                Lang<span aria-hidden="true">{' ▾'}</span>
              </button>
              {langMenuOpen && (
                <div className="rte-color-popover u-max-height-240px u-overflow-auto" data-escape-layer role="dialog" aria-label="Choose the language of the selected text">
                  {LANGUAGES.map(([code, name]) => (
                    <button
                      key={code}
                      id={`${fieldId}-lang-${code}`}
                      type="button"
                      className="rte-btn"
                      onClick={() => {
                        setLangMenuOpen(false);
                        wrapSelection(`{lang:${code}}`, '{/lang}', 'text');
                      }}
                    >
                      {name}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <button type="button" className="rte-btn" {...tool(6)} title="Bullet List" aria-label="Bullet list" onClick={() => prefixLine('- ', 'List item')}>• List</button>
            <button type="button" className="rte-btn" {...tool(7)} title="Numbered List" aria-label="1. List — Numbered list" onClick={() => prefixLine('1. ', 'Step one')}>1. List</button>
            <button type="button" className="rte-btn" {...tool(8)} title="Callout / Quote" onClick={() => prefixLine('> ', 'Callout note')}>Quote</button>
            <button type="button" className="rte-btn" {...tool(9)} title="Insert Link" onClick={openLinkModal}>Link</button>
            <button type="button" className="rte-btn" {...tool(10)} title="Insert Photo from Gallery" onClick={openPhotoPicker}>Photo</button>
            <button type="button" className="rte-btn" {...tool(11)} title="Insert Divider" onClick={insertDivider}>Divider</button>
          </div>
          <textarea
            ref={taRef}
            id={fieldId}
            rows={rows}
            required={required}
            placeholder={placeholder}
            value={current}
            onChange={(e) => onChange(e.target.value)}
            style={{ borderTopLeftRadius: 0, borderTopRightRadius: 0 }}
          />
        </>
      ) : (
        <div className="rte-preview">
          {current.trim()
            ? <RichTextContent text={current} />
            : <p className="muted u-margin-0">Nothing to preview yet.</p>}
        </div>
      )}

      {helpText && (
        <div className="muted u-font-size-0p78rem u-margin-top-0p2rem">{helpText}</div>
      )}
      <div role="status" className="u-color-amber-800 u-font-size-0p82rem" style={{ marginTop: issues.length ? '.25rem' : 0 }}>
        {issues.length > 0 && (
          <>
            <strong>Check accessibility ({issues.length})</strong>
            <ul className="u-margin-0p15rem-0-0 u-padding-left-1p1rem">
              {issues.map((issue) => <li key={issue}>{issue}</li>)}
            </ul>
          </>
        )}
      </div>

      {linkModalOpen && (
        <ModalDialog className="modal-backdrop" ariaLabel="Insert Link" onClose={() => setLinkModalOpen(false)}>
          <div className="modal-card u-max-width-460px u-width-94vw">
            <div className="between u-margin-bottom-0p65rem">
              <h3 className="u-margin-0">Insert Link</h3>
              <button type="button" className="btn sm" onClick={() => setLinkModalOpen(false)}>Close</button>
            </div>
            <form onSubmit={handleInsertLinkSubmit}>
              <div className="field u-margin-bottom-0p65rem">
                <label htmlFor={`${fieldId}-link-url`}>Link URL (https://..., /#..., or mailto:...) *</label>
                <input aria-required="true"
                  id={`${fieldId}-link-url`}
                  type="text"
                  value={linkUrl}
                  onChange={(e) => { setLinkUrl(e.target.value); setLinkErr(''); }}
                  required
                />
              </div>
              <div className="field u-margin-bottom-0p65rem">
                <label htmlFor={`${fieldId}-link-text`}>Descriptive Link Text</label>
                <input
                  id={`${fieldId}-link-text`}
                  type="text"
                  placeholder="e.g. Download 2026 Budget (PDF)"
                  value={linkText}
                  onChange={(e) => setLinkText(e.target.value)}
                />
              </div>
              {linkErr && <div role="alert" className="error-msg u-margin-bottom-0p5rem">{linkErr}</div>}
              <div className="actions u-justify-content-flex-end">
                <button type="button" className="btn" onClick={() => setLinkModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn primary">Insert Link</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}

      {imageUrlModalOpen && (
        <ModalDialog className="modal-backdrop" ariaLabel="Insert Image by URL" onClose={() => setImageUrlModalOpen(false)}>
          <div className="modal-card u-max-width-460px u-width-94vw">
            <div className="between u-margin-bottom-0p65rem">
              <h3 className="u-margin-0">Insert Image by URL</h3>
              <button type="button" className="btn sm" onClick={() => setImageUrlModalOpen(false)}>Close</button>
            </div>
            <form onSubmit={handleInsertImageUrlSubmit}>
              <div className="field u-margin-bottom-0p65rem">
                <label htmlFor={`${fieldId}-img-url`}>Image address on this site (/...) *</label>
                <input aria-required="true"
                  id={`${fieldId}-img-url`}
                  type="text"
                  value={imageUrlInput}
                  onChange={(e) => { setImageUrlInput(e.target.value); setImageUrlErr(''); }}
                  required
                />
              </div>
              <div className="field u-margin-bottom-0p65rem">
                <label htmlFor={`${fieldId}-img-alt`}>Alternative (Alt) Text *</label>
                <input aria-required="true"
                  id={`${fieldId}-img-alt`}
                  type="text"
                  placeholder="Describe the image for screen readers..."
                  value={imageAltInput}
                  onChange={(e) => { setImageAltInput(e.target.value); setImageUrlErr(''); }}
                  required
                />
              </div>
              {imageUrlErr && <div role="alert" className="error-msg u-margin-bottom-0p5rem">{imageUrlErr}</div>}
              <div className="actions u-justify-content-flex-end">
                <button type="button" className="btn" onClick={() => setImageUrlModalOpen(false)}>Cancel</button>
                <button type="submit" className="btn primary">Insert Image</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}

      {pickerOpen && (
        <ModalDialog className="modal-backdrop" ariaLabel="Insert Photo from Gallery" onClose={() => setPickerOpen(false)}>
          <div className="modal-card u-max-width-680px u-width-94vw u-max-height-85vh u-overflow-y-auto">
            <div className="between u-margin-bottom-0p65rem">
              <h3 className="u-margin-0">Insert Picture</h3>
              <button type="button" className="btn sm" onClick={() => setPickerOpen(false)}>Close</button>
            </div>

            {galleryUnavailable ? (
              <div>
                <p className="muted">Photo Gallery module is not enabled or accessible. You can still insert an image by URL:</p>
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => {
                    setPickerOpen(false);
                    setImageUrlInput('/');
                    setImageAltInput('');
                    setImageUrlErr('');
                    setImageUrlModalOpen(true);
                  }}
                >
                  Insert Image URL
                </button>
              </div>
            ) : (
              <>
                <div className="field u-margin-bottom-0p65rem">
                  <label htmlFor={`${fieldId}-gal-search`}>Search Photo Gallery</label>
                  <input
                    id={`${fieldId}-gal-search`}
                    placeholder="Filter by title, alt text, or album..."
                    value={galleryQuery}
                    onChange={(e) => setGalleryQuery(e.target.value)}
                  />
                </div>

                {pickerLoading ? (
                  <p className="muted">Loading gallery photos…</p>
                ) : (
                  <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-150px-1fr u-gap-0p5rem u-margin-bottom-1rem">
                    {galleryPhotos
                      .filter((p) => {
                        const q = galleryQuery.trim().toLowerCase();
                        if (!q) return true;
                        return (
                          (p.title || '').toLowerCase().includes(q)
                          || (p.alt_text || '').toLowerCase().includes(q)
                          || (p.album_title || '').toLowerCase().includes(q)
                        );
                      })
                      .map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          className="item-card u-text-align-left u-padding-0p4rem u-cursor-pointer"
                          onClick={() => {
                            insertImageMarkdown(p.image_url, p.alt_text, p.caption);
                            setPickerOpen(false);
                          }}
                        >
                          <img
                            src={p.image_url}
                            alt={p.alt_text}
                            className="u-width-100pct u-height-90px u-object-fit-cover u-border-radius-4px"
                          />
                          <div className="u-font-weight-600 u-font-size-0p82rem u-margin-top-0p25rem">{p.title}</div>
                          <div className="muted u-font-size-0p74rem">{p.album_title}</div>
                        </button>
                      ))}
                  </div>
                )}

                {galleryAlbums.length > 0 && (
                  <form onSubmit={handleQuickUpload} style={{ padding: '.75rem', background: 'var(--c-slate-50)', borderRadius: 6, border: '1px solid var(--c-slate-200)' }}>
                    <strong className="u-display-block u-margin-bottom-0p4rem u-font-size-0p9rem">Or Upload a New Photo to Gallery</strong>
                    <div className="row">
                      <div className="field u-flex-1">
                        <label htmlFor={`${fieldId}-gal-alb`}>Album</label>
                        <select id={`${fieldId}-gal-alb`} value={quickAlbumId} onChange={(e) => setQuickAlbumId(e.target.value)}>
                          {galleryAlbums.map((a) => (
                            <option key={a.id} value={String(a.id)}>{a.title}</option>
                          ))}
                        </select>
                      </div>
                      <div className="field u-flex-1">
                        <label htmlFor={`${fieldId}-gal-file`}>Image File</label>
                        <input
                          id={`${fieldId}-gal-file`}
                          type="file"
                          accept="image/png,image/jpeg,image/gif,image/webp"
                          onChange={(e) => setQuickUploadFile(e.target.files?.[0] || null)}
                        />
                      </div>
                    </div>
                    <div className="field">
                      <label htmlFor={`${fieldId}-gal-alt`}>Alternative (Alt) Text *</label>
                      <input aria-required="true"
                        id={`${fieldId}-gal-alt`}
                        placeholder="Describe the picture for screen readers..."
                        value={quickAlt}
                        onChange={(e) => setQuickAlt(e.target.value)}
                      />
                    </div>
                    {quickErr && <div role="alert" className="u-color-red-700 u-font-size-0p82rem u-margin-bottom-0p4rem">{quickErr}</div>}
                    <button type="submit" className="btn sm primary" disabled={quickBusy}>
                      {quickBusy ? 'Uploading…' : 'Upload & Insert'}
                    </button>
                  </form>
                )}
              </>
            )}
          </div>
        </ModalDialog>
      )}
    </div>
  );
}
