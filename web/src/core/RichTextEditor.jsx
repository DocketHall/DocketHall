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
import { api } from './api.js';
import { getLinkTextWarnings } from './a11y.js';
import ModalDialog from './ModalDialog.jsx';
import RichTextContent from './RichTextContent.jsx';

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
  const taRef = useRef(null);
  const colorWrapRef = useRef(null);
  const current = String(value || '');

  useEffect(() => {
    if (!colorMenuOpen) return undefined;
    const onPointerDown = (e) => {
      if (colorWrapRef.current && !colorWrapRef.current.contains(e.target)) {
        setColorMenuOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setColorMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [colorMenuOpen]);

  const applyEdit = (buildNext) => {
    const el = taRef.current;
    const start = el ? el.selectionStart : current.length;
    const end = el ? el.selectionEnd : current.length;
    const selected = current.slice(start, end);
    const { text, selStart, selEnd } = buildNext(current, start, end, selected);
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
      const lineStart = src.lastIndexOf('\n', Math.max(0, start - 1)) + 1;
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

  const insertLink = () => {
    const url = window.prompt('Enter link URL (https://..., /#..., or mailto:...):', 'https://');
    if (!url || !url.trim()) return;
    const cleanUrl = url.trim();
    applyEdit((src, start, end, selected) => {
      const labelText = selected || 'Descriptive Link Text';
      const snippet = `[${labelText}](${cleanUrl})`;
      const next = `${src.slice(0, start)}${snippet}${src.slice(end)}`;
      return {
        text: next,
        selStart: start + 1,
        selEnd: start + 1 + labelText.length,
      };
    });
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
    const cleanAlt = (alt || 'Photo').replace(/[[\]]/g, '').trim() || 'Photo';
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

  const warnings = getLinkTextWarnings(current);

  return (
    <div className="field">
      <div className="between" style={{ gap: '.5rem', marginBottom: '.2rem' }}>
        {label ? <label htmlFor={id}>{label}{required ? ' *' : ''}</label> : <span />}
        <div className="actions" style={{ gap: '.3rem' }}>
          <button
            type="button"
            className={`btn sm${mode === 'write' ? ' primary' : ''}`}
            onClick={() => setMode('write')}
          >
            Write
          </button>
          <button
            type="button"
            className={`btn sm${mode === 'preview' ? ' primary' : ''}`}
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
          <div className="rte-toolbar" role="toolbar" aria-label="Text formatting tools">
            <button type="button" className="rte-btn" title="Heading 2" onClick={() => prefixLine('## ', 'Section Heading')}>H2</button>
            <button type="button" className="rte-btn" title="Heading 3" onClick={() => prefixLine('### ', 'Subheading')}>H3</button>
            <button type="button" className="rte-btn" title="Bold" onClick={() => wrapSelection('**', '**', 'bold text')}><strong>B</strong></button>
            <button type="button" className="rte-btn" title="Italic" onClick={() => wrapSelection('*', '*', 'italic text')}><em>I</em></button>
            <div ref={colorWrapRef} className="rte-color-wrap">
              <button
                type="button"
                className="rte-btn"
                title="Text Color"
                aria-label="Text Color"
                aria-expanded={colorMenuOpen}
                onClick={() => setColorMenuOpen((o) => !o)}
              >
                <span style={{ borderBottom: `3px solid ${selectedColor}`, paddingBottom: '1px' }}>A</span>
                {' ▾'}
              </button>
              {colorMenuOpen && (
                <div className="rte-color-popover" role="dialog" aria-label="Choose text color">
                  <div className="rte-color-swatches">
                    {TEXT_COLOR_PRESETS.map((c) => (
                      <button
                        key={c.value}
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
                    <label htmlFor={`${id}-custom-color`} style={{ fontSize: '.76rem', color: '#334e68', fontWeight: 600 }}>Custom:</label>
                    <input
                      id={`${id}-custom-color`}
                      type="color"
                      value={selectedColor}
                      onChange={(e) => setSelectedColor(e.target.value)}
                      style={{ width: 28, height: 24, padding: 0, border: '1px solid #cbd5e1', borderRadius: 4, cursor: 'pointer' }}
                    />
                    <button type="button" className="rte-btn" onClick={() => applyTextColor(selectedColor)}>Apply</button>
                  </div>
                </div>
              )}
            </div>
            <button type="button" className="rte-btn" title="Bullet List" onClick={() => prefixLine('- ', 'List item')}>• List</button>
            <button type="button" className="rte-btn" title="Numbered List" onClick={() => prefixLine('1. ', 'Step one')}>1. List</button>
            <button type="button" className="rte-btn" title="Callout / Quote" onClick={() => prefixLine('> ', 'Callout note')}>Quote</button>
            <button type="button" className="rte-btn" title="Insert Link" onClick={insertLink}>Link</button>
            <button type="button" className="rte-btn" title="Insert Photo from Gallery" onClick={openPhotoPicker}>Photo</button>
            <button type="button" className="rte-btn" title="Insert Divider" onClick={insertDivider}>Divider</button>
          </div>
          <textarea
            ref={taRef}
            id={id}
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
            : <p className="muted" style={{ margin: 0 }}>Nothing to preview yet.</p>}
        </div>
      )}

      {helpText && (
        <div className="muted" style={{ fontSize: '.78rem', marginTop: '.2rem' }}>{helpText}</div>
      )}
      {warnings.map((w) => (
        <div key={w} className="muted" role="status" style={{ color: '#92400e', fontSize: '.82rem', marginTop: '.25rem' }}>
          {w}
        </div>
      ))}

      {pickerOpen && (
        <ModalDialog className="modal-backdrop" ariaLabel="Insert Photo from Gallery" onClose={() => setPickerOpen(false)}>
          <div className="modal-card" style={{ maxWidth: 680, width: '94vw', maxHeight: '85vh', overflowY: 'auto' }}>
            <div className="between" style={{ marginBottom: '.65rem' }}>
              <h3 style={{ margin: 0 }}>Insert Picture</h3>
              <button type="button" className="btn sm" onClick={() => setPickerOpen(false)}>Close</button>
            </div>

            {galleryUnavailable ? (
              <div>
                <p className="muted">Photo Gallery module is not enabled or accessible. You can still insert an image by URL:</p>
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => {
                    const url = window.prompt('Image URL (https://... or /...):', 'https://');
                    if (!url || !url.trim()) return;
                    const alt = window.prompt('Alternative (Alt) Text describing the image:', '') || 'Image';
                    insertImageMarkdown(url.trim(), alt);
                    setPickerOpen(false);
                  }}
                >
                  Insert Image URL
                </button>
              </div>
            ) : (
              <>
                <div className="field" style={{ marginBottom: '.65rem' }}>
                  <label htmlFor={`${id}-gal-search`}>Search Photo Gallery</label>
                  <input
                    id={`${id}-gal-search`}
                    placeholder="Filter by title, alt text, or album..."
                    value={galleryQuery}
                    onChange={(e) => setGalleryQuery(e.target.value)}
                  />
                </div>

                {pickerLoading ? (
                  <p className="muted">Loading gallery photos…</p>
                ) : (
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '.5rem', marginBottom: '1rem' }}>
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
                          className="item-card"
                          style={{ textAlign: 'left', padding: '.4rem', cursor: 'pointer' }}
                          onClick={() => {
                            insertImageMarkdown(p.image_url, p.alt_text, p.caption);
                            setPickerOpen(false);
                          }}
                        >
                          <img
                            src={p.image_url}
                            alt={p.alt_text}
                            style={{ width: '100%', height: 90, objectFit: 'cover', borderRadius: 4 }}
                          />
                          <div style={{ fontWeight: 600, fontSize: '.82rem', marginTop: '.25rem' }}>{p.title}</div>
                          <div className="muted" style={{ fontSize: '.74rem' }}>{p.album_title}</div>
                        </button>
                      ))}
                  </div>
                )}

                {galleryAlbums.length > 0 && (
                  <form onSubmit={handleQuickUpload} style={{ padding: '.75rem', background: '#f8fafc', borderRadius: 6, border: '1px solid #e2e8f0' }}>
                    <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.9rem' }}>Or Upload a New Photo to Gallery</strong>
                    <div className="row">
                      <div className="field" style={{ flex: 1 }}>
                        <label htmlFor={`${id}-gal-alb`}>Album</label>
                        <select id={`${id}-gal-alb`} value={quickAlbumId} onChange={(e) => setQuickAlbumId(e.target.value)}>
                          {galleryAlbums.map((a) => (
                            <option key={a.id} value={String(a.id)}>{a.title}</option>
                          ))}
                        </select>
                      </div>
                      <div className="field" style={{ flex: 1 }}>
                        <label htmlFor={`${id}-gal-file`}>Image File</label>
                        <input
                          id={`${id}-gal-file`}
                          type="file"
                          accept="image/png,image/jpeg,image/gif,image/webp"
                          onChange={(e) => setQuickUploadFile(e.target.files?.[0] || null)}
                        />
                      </div>
                    </div>
                    <div className="field">
                      <label htmlFor={`${id}-gal-alt`}>Alternative (Alt) Text *</label>
                      <input
                        id={`${id}-gal-alt`}
                        placeholder="Describe the picture for screen readers..."
                        value={quickAlt}
                        onChange={(e) => setQuickAlt(e.target.value)}
                      />
                    </div>
                    {quickErr && <div role="alert" style={{ color: '#b91c1c', fontSize: '.82rem', marginBottom: '.4rem' }}>{quickErr}</div>}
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
