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

import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import '../app.css';
import ErrorBoundary from './core/ErrorBoundary.jsx';
import { PublicFooter, PublicHeader, UrgentAlertBanner } from './core/PublicChrome.jsx';
import { fetchBrandingWithRetry, loadCachedBranding } from './core/theme.js';
import CodeLibraryViewer from './modules/codification/CodeLibraryViewer.jsx';

function PublicCityCode() {
  const [branding, setBranding] = useState(() => loadCachedBranding());

  useEffect(() => {
    return fetchBrandingWithRetry((b) => {
      setBranding(b);
      document.title = b.city_title ? `${b.city_title} - City Code` : 'City Code - DocketHall';
    });
  }, []);

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', background: '#f5f7fa' }}>
      <a className="skip-link" href="#code-main" onClick={(e) => { const el = document.getElementById('code-main'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <UrgentAlertBanner branding={branding} />
      <PublicHeader branding={branding} subtitle="City Code" logoHeight={56}>
        <a className="btn sm" href="/portal">Permits Portal</a>
        <a className="btn sm primary" href="/">Sign In</a>
      </PublicHeader>

      <main id="code-main" tabIndex={-1} style={{ margin: '0 auto', width: '100%', maxWidth: '1440px', padding: '1rem 1.25rem', boxSizing: 'border-box' }}>
        <CodeLibraryViewer branding={branding} standalone />
      </main>
      <PublicFooter branding={branding} />
    </div>
  );
}

createRoot(document.getElementById('code-root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <PublicCityCode />
    </ErrorBoundary>
  </React.StrictMode>,
);
