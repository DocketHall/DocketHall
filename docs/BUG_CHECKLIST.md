# DocketHall Bug Review Checklist

**Date:** 2026-11-29  
**Scope:** `civicdesk/api/app/` (backend API) and `dockethall-provisioner/scripts/dh` (`py_compile` clean).

---

## High — Crashes, Data Loss & Wrong Data

- [ ] **Summary Agenda PDF drops all items except the last per section**  
  - **File:** `api/app/agenda_pdf.py` (lines 564–587)  
  - **Issue:** In `_render_agenda_summary`, `for item in sec_items:` only contains `rev_html = ""`; lines 566–587 are dedented outside the loop, omitting all items except the last in each section.

- [ ] **`NameError: name 'user' is not defined` on permit workflow step delete**  
  - **File:** `api/app/permits.py` (lines 3705–3713, `delete_workflow_step`)  
  - **Issue:** Dependency parameter is `_`, but line 3713 passes `user` to `has_permission(user, "permits.manage")`.

- [ ] **`NameError: name 'user' is not defined` on permit inspection delete**  
  - **File:** `api/app/permits.py` (lines 3879–3887, `delete_inspection`)  
  - **Issue:** Dependency parameter is `_`, but line 3887 passes `user` to `has_permission(user, "permits.manage")`.

- [ ] **All permit fees silently dropped from GL Reconciliation**  
  - **File:** `api/app/payments.py` (lines 1105–1138, `_query_reconciliation_rows`)  
  - **Issue:** Queries `p.paid_at` on `permits` (which has no `paid_at` column). `UndefinedColumn` is swallowed by `except Exception: pass`, dropping all permit rows from `/api/payments/reconciliation` and `.csv`.

- [ ] **311 work order status emails never sent (wrong tuple index)**  
  - **File:** `api/app/complaints.py` (lines 1063–1070, `update_work_order`)  
  - **Issue:** Checks `row[5]` (`location`) for `"@"` instead of `row[12]` (`reporter_email`) and formats email fields using wrong indices (`row[4]`, `row[3]`, `row[10]`).

- [ ] **Private complainant phone leaked into citation bill `service_address` (wrong tuple index)**  
  - **File:** `api/app/complaints.py` (lines 1154–1162, `update_complaint`)  
  - **Issue:** Passes `row[9]` (`complainant_phone`) as `property_address` and `row[11]` (`subject_property_address`) as `ordinance_section` instead of `row[11]` and `row[13]`.

- [ ] **Draft notice edits trigger "Published" notification emails**  
  - **File:** `api/app/notices.py` (line 293, `update_notice`)  
  - **Issue:** Checks `if not was_published and row[14]:` (`created_at`, always truthy) instead of `row[12]` (`is_published`).

- [ ] **AI `get_permit_details` / `evaluate_permit_ai` fails with `UndefinedColumn`**  
  - **File:** `api/app/ai_assistant.py` (line 1698)  
  - **Issue:** Queries `doc_type` from `permit_documents` instead of `doc_category`.

- [ ] **Public AI tools leak unpublished/private FAQs, blog posts, and directory entries**  
  - **Files:** `api/app/ai_assistant.py` (lines 2088–2102 `search_portal_info`, 2496–2502 `search_directory`), `api/app/ai_tools_ext.py` (lines 1210–1222 `list_faqs`)  
  - **Issue:** All three are in `_PUBLIC_TOOL_NAMES` but omit `is_public = TRUE` / `is_published = TRUE` filters.

- [ ] **OpenGraph share cards fail silently for blog, pages, notices, and forms**  
  - **File:** `api/app/search.py` (lines 527–566, `public_share_card`)  
  - **Issue:** Queries non-existent `blog_posts.has_image`, `cms_pages`, `public_notices`, and `public_forms` (actual tables: `city_pages` with `is_public`, `city_notices`, `city_forms`); `except Exception: pass` hides all failures.

- [ ] **Multi-tenant S3 key isolation bypassed when copying/attaching agenda documents**  
  - **File:** `api/app/agendas.py` (line 2387 `_attach_submission_doc_to_item`, line 3302 `_copy_item_to_agenda`)  
  - **Issue:** Writes S3 keys directly without wrapping in `tenant_object_key(...)`.

- [ ] **User-less backup restore fails on `agenda_items.author_user_id` FK**  
  - **File:** `api/app/backup.py` (lines 547–556, `import_archive`)  
  - **Issue:** `user_id_fk_cols` nulls unknown user IDs for other FK columns, but omits `author_user_id` (`REFERENCES users(id)` on `agenda_items`).

---

## Medium — Unhandled 500s, Logic & Transaction Bugs

- [ ] **Cascading `InFailedSqlTransaction` across `try/except` blocks on shared `conn`**  
  - **Files:** `api/app/search.py` (lines 268–315, 334–430), `api/app/backup.py` (lines 928–948, 990–1062)  
  - **Issue:** Independent `try/except` queries share one connection without savepoints (`with conn.transaction():`); one failed query aborts all subsequent queries.

- [ ] **AI `update_inspection` status & `completed_at` mismatch**  
  - **File:** `api/app/ai_tools_ext.py` (lines 145, 809–814)  
  - **Issue:** Expects `'pass'`/`'fail'` instead of `permits.py`'s `'passed'`/`'failed'`, breaking `completed_at` and downstream status checks.

- [ ] **AI `decide_facility_reservation` uses wrong status & skips conflict check**  
  - **File:** `api/app/ai_tools_ext.py` (lines 411, 1167–1181)  
  - **Issue:** Uses `'denied'` instead of `calendar_mod.py`'s `'declined'` and approves without checking existing reservations.

- [ ] **AI `update_complaint` uses invalid statuses**  
  - **File:** `api/app/ai_tools_ext.py` (lines 272, 991–992)  
  - **Issue:** Exposes `'under_review'`, `'nov_issued'`, `'closed'` which are not in `complaints.py` `VALID_STATUSES`, and sets `resolved_at` for `'closed'` instead of `'dismissed'`.

- [ ] **AI `add_permit_fee` leaves `permits.fee_amount` / `payment_status` stale**  
  - **File:** `api/app/ai_tools_ext.py` (lines 838–854)  
  - **Issue:** Inserts into `permit_fee_entries` without calling `_sync_permit_fee_totals`.

- [ ] **Unhandled `UniqueViolation` (HTTP 500) on duplicate tenant `custom_domain`**  
  - **File:** `api/app/tenancy.py` (lines 308–328, `update_tenant`)  
  - **Issue:** Does not check uniqueness or catch `UniqueViolation` on `platform_tenants_domain_idx`.

- [ ] **Unhandled `UniqueViolation` (HTTP 500) on duplicate codification chapter prefix / section number**  
  - **File:** `api/app/codification.py` (lines 635–640 `create_chapter`, lines 716–725 `create_section`)  
  - **Issue:** Neither endpoint checks for duplicates or catches `UniqueViolation`.

- [ ] **Unhandled `UniqueViolation` (HTTP 500) on 3rd same-day form/page title collision**  
  - **Files:** `api/app/forms.py` (lines 488–490), `api/app/pages.py` (lines 245–247)  
  - **Issue:** Only appends `-{MMDD}` once on slug collision.

- [ ] **FOIA creation returns `fulfilled_at` (`None`) instead of `created_at`**  
  - **File:** `api/app/records.py` (line 372, `submit_public_foia_request`)  
  - **Issue:** Reads `full[14]` (`fulfilled_at`) instead of `full[15]` (`created_at`).

- [ ] **FOIA `fulfilled_at` skipped when `status` has whitespace or uppercase**  
  - **File:** `api/app/records.py` (lines 474–476, `update_foia_request`)  
  - **Issue:** Checks `body.status == "fulfilled"` before `.strip().lower()`.

- [ ] **Calendar approval blocks non-overlapping hourly rentals on same day**  
  - **File:** `api/app/calendar_mod.py` (lines 697–707, `update_reservation`)  
  - **Issue:** Conflict query checks only `(facility_id, event_date)` without checking `rental_mode` or `start_time`/`end_time` overlap.

- [ ] **Forms CSV export header/column misalignment when fields lack `"key"`**  
  - **File:** `api/app/forms.py` (lines 605–608, `export_submissions_csv`)  
  - **Issue:** `keys` filters for truthy `"key"`, while the header row zips unfiltered `fields` with `keys`.

- [ ] **Recurring permit renewals insert invalid `bill_type` into `municipal_bills`**  
  - **File:** `api/app/permits.py` (lines 4751, 4778, 4805, 4875)  
  - **Issue:** Uses `"business_license"` and `"misc_fee"` instead of `payments.py`'s `"license"` and `"misc"`.

- [ ] **Lost-update race condition in `update_module_notifications`**  
  - **File:** `api/app/integrations.py` (lines 727–752)  
  - **Issue:** Reads and rewrites shared `email_routing` JSONB without `FOR UPDATE` locking.

---

## Low — Resource Leaks, Edge Cases & Audit Formatting

- [ ] **Orphaned S3 objects on 404 / replace / delete in `notices.py` and `records.py`**  
  - **Files:** `api/app/notices.py` (lines 305–314, 332–341), `api/app/records.py` (lines 415–424, 510–517)  
  - **Issue:** Uploads to S3 before checking row existence and never removes old objects on replace/delete.

- [ ] **S3/DB desync on inline document edit when `target_item_id` is invalid**  
  - **File:** `api/app/agendas.py` (lines 3909–3934, `update_document`)  
  - **Issue:** Overwrites S3 object before validating `target_item_id`, leaving modified S3 content when DB raises 404.

- [ ] **Unbounded `await file.read()` into memory before size check**  
  - **Files:** `api/app/notices.py` (lines 326–328), `api/app/records.py` (lines 409–411)  
  - **Issue:** Reads entire upload into RAM before enforcing size limits.

- [ ] **Unhandled `subprocess.TimeoutExpired` aborts full PDF OCR**  
  - **File:** `api/app/codification_parser.py` (lines 228–235, 336–337)  
  - **Issue:** `_ocr_single_image` timeout (45s) is uncaught, aborting the entire PDF extraction.

- [ ] **Whitespace-only title overwrites `agendas.title` with empty string**  
  - **File:** `api/app/agendas.py` (line 2896, `update_agenda`)  
  - **Issue:** `body.title.strip() if body.title else None` writes `""` for `"   "`.

- [ ] **`record_audit` 3-arg calls put summary in `target_type`**  
  - **Files:** `api/app/backup.py` (lines 706, 762, 903, 910–914, 1064), `api/app/sla.py` (lines 314, 384–388)  
  - **Issue:** Passes 3 positional args instead of `(actor, action, target_type, target_id, summary)`.
