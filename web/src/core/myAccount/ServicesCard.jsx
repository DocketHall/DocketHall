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

export default function ServicesCard({ enabled, contractorsOn, permits, complaints, onNavigate }) {
  return (
    <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.75rem' }}>
      <div>
        <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Permits, Licensing &amp; 311</h2>
        <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
          Manage permit applications{contractorsOn ? ', contractor credentials,' : ''} and 311 requests from their dedicated workspace views.
        </p>
      </div>
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
        {enabled.has('permits') && (
          <>
            <button type="button" className="btn sm" onClick={() => onNavigate('my-permits')}>
              My Permits ({permits.length}) →
            </button>
            {contractorsOn && (
              <button type="button" className="btn sm" onClick={() => onNavigate('my-account/contractor')}>
                Contractor Registration →
              </button>
            )}
          </>
        )}
        {enabled.has('complaints') && (
          <button type="button" className="btn sm" onClick={() => onNavigate('my-complaints')}>
            My Reports ({complaints.length}) →
          </button>
        )}
      </div>
    </div>
  );
}
