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

/**
 * Shared JSDoc payload types for DocketHall API responses.
 *
 * @typedef {Object} UserPayload
 * @property {number} id
 * @property {string} username
 * @property {string} role
 * @property {string[]} [permissions]
 * @property {string} [email]
 * @property {boolean} [is_active]
 * @property {boolean} [managed_hosting]
 * @property {boolean} [does_staff_work]
 * @property {boolean} [is_platform_support]
 *
 * @typedef {Object} BrandingPayload
 * @property {string} [city_title]
 * @property {string} [theme_primary]
 * @property {string} [theme_accent]
 * @property {boolean} [alert_enabled]
 * @property {string} [alert_message]
 * @property {string[]} [enabled_modules]
 * @property {Record<string, Record<string, boolean>>} [public_features]
 *
 * @typedef {Object} ModuleStatusPayload
 * @property {string} id
 * @property {string} name
 * @property {boolean} enabled
 * @property {string} [description]
 *
 * @typedef {Object} BillPayload
 * @property {number} id
 * @property {string} reference_number
 * @property {'utility'|'citation'|'license'|'misc'} bill_type
 * @property {string} payer_name
 * @property {string} amount_due
 * @property {string} [amount_paid]
 * @property {string} payment_status
 * @property {string} [due_date]
 *
 * @typedef {Object} ComplaintPayload
 * @property {number} id
 * @property {string} complaint_number
 * @property {string} status
 * @property {string} [enforcement_stage]
 * @property {string} [subject_property_address]
 * @property {string} [ordinance_section]
 *
 * @typedef {Object} PermitPayload
 * @property {number} id
 * @property {string} permit_number
 * @property {string} status
 * @property {string} payment_status
 * @property {string} [property_address]
 * @property {string} [fee_amount]
 */

export {};
