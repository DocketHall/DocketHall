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
import { useWatch } from 'react-hook-form';
import TimezoneSelect from '../../core/TimezoneSelect.jsx';
import FooterFields from './FooterFields.jsx';
import HeroField from './HeroField.jsx';
import LogoField from './LogoField.jsx';
import type { Loaded } from '../../core/loaded.js';
import type { BrandingOut } from '../../core/apiTypes/index.js';
import type { PrefsForm, StatusLine } from './types.js';
import { PHONE_LENGTH } from '../../core/contactLimits.js';

interface IdentityTabProps {
  form: PrefsForm;
  branding: Loaded<BrandingOut>;
  setMsg: (msg: StatusLine) => void;
}

export default function IdentityTab({ form, branding, setMsg }: IdentityTabProps) {
  const timezone = useWatch({ control: form.control, name: 'city_timezone' });
  return (
    <>
      <h2 className="sr-only">City Identity</h2>
      <p className="muted gap-below flush-top">
        Site-wide city branding, logo, and public portal footer links.
      </p>
      <div className="stack-md ruled gap-below">
        <div>
          <h2 className="block-title">City Title</h2>
          <p className="muted small-text flush">Appears before DocketHall in page headers and browser titles.</p>
        </div>
        <div className="field">
          <label htmlFor="pref-city-title">City Title (appears before DocketHall at the top of each page)</label>
          <input
            id="pref-city-title"
            placeholder="e.g. City of Northfield"
            {...form.register('city_title')}
          />
        </div>
      </div>
      <div className="stack-md ruled gap-below">
        <div>
          <h2 className="block-title">Time Zone</h2>
          <p className="muted small-text flush">Decides what counts as &quot;today&quot; for deadlines, due dates, and public postings.</p>
        </div>
        <div className="field">
          <label htmlFor="pref-city-timezone">City Time Zone</label>
          <TimezoneSelect
            id="pref-city-timezone"
            value={timezone}
            effective={branding.data?.city_timezone_effective || ''}
            onChange={(v: string) => form.set('city_timezone', v)}
          />
        </div>
      </div>
      <div className="stack-md ruled gap-below">
        <div>
          <h2 className="block-title">Office Address &amp; Phone</h2>
          <p className="muted small-text flush">Printed under the city&apos;s name on permit papers and letters.</p>
        </div>
        <div>
          <div className="field">
            <label htmlFor="pref-office-address">Office Address</label>
            <textarea
              id="pref-office-address"
              rows={2}
              maxLength={500}
              placeholder={'101 Main St\nNorthfield, ST 00000'}
              {...form.register('office_address')}
            />
          </div>
          <div className="field">
            <label htmlFor="pref-office-phone">Office Phone</label>
            <input
              id="pref-office-phone"
              type="tel"
              autoComplete="off"
              maxLength={PHONE_LENGTH}
              placeholder="555-123-4567"
              {...form.register('office_phone')}
            />
          </div>
          <div className="field">
            <label htmlFor="pref-records-law">Public Records Law Name (optional)</label>
            <input
              id="pref-records-law"
              autoComplete="off"
              maxLength={100}
              aria-describedby="pref-records-law-hint"
              {...form.register('records_law_name')}
            />
            <p id="pref-records-law-hint" className="field-hint">
              Shown on the form for requesting public records. Ask your city attorney what the law is called in your state.
            </p>
          </div>
        </div>
      </div>
      <LogoField branding={branding} setMsg={setMsg} />
      <HeroField branding={branding} setMsg={setMsg} />

      <FooterFields form={form} />
    </>
  );
}
