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

export default function DemoGuide({ me, openAuth }) {
  return (
    <div
      role="region"
      aria-label="Interactive Demo Guide"
      className="u-background-linear-gradient-135deg-blue-50-0pct-slate-50-100pct u-border-2px-solid-blue-600 u-border-radius-12px u-padding-1rem-1p25rem u-margin-bottom-1p1rem u-display-flex u-align-items-center u-justify-content-space-between u-gap-1rem u-flex-wrap-wrap u-box-shadow-0-4px-14px-rgba-37-99-235-0p10"
    >
      <div className="u-flex-1-1-320px">
        <div className="u-font-weight-800 u-font-size-1p02rem u-color-0f2942 u-margin-bottom-0p25rem">
          Explore the Full Staff &amp; Resident Experience
        </div>
        <div className="u-font-size-0p92rem u-color-slate-700 u-line-height-1p5">
          Want to see behind the scenes? Click <strong>Sign In</strong> in the top-right corner to try DocketHall with one click as a <strong>City Clerk</strong>, <strong>Field Inspector</strong>, <strong>Resident</strong>, or <strong>Administrator</strong>—no credentials required.
        </div>
      </div>
      <div className="u-display-flex u-align-items-center u-gap-0p75rem u-flex-shrink-0">
        {me ? (
          <a className="btn primary" href="/app">Go to Workspace <span aria-hidden="true">&rarr;</span></a>
        ) : (
          <button
            type="button"
            className="btn primary"
            onClick={() => openAuth('/app', false, 'Choose any role below to explore DocketHall instantly—no credentials required.')}
          >
            Try One-Click Sign In <span aria-hidden="true">&rarr;</span>
          </button>
        )}
      </div>
    </div>
  );
}
