# 4. Each rule has one owner

## Context

The same rule had been written in several places: what is still owed on a bill, which phone numbers are accepted, who is told when a permit changes. The copies drifted apart, and a bug fixed on one screen stayed on the next.

## Decision

A rule is written once, on the server where that is possible, and everything else calls it. The table says where.

| Rule | Owner |
| --- | --- |
| What a route answers: its fields, their types, and which may be missing | its `response_model`, built on `Answer` in `api/app/answers/`. The web app's types are made from it ([`docs/TYPESCRIPT.md`](../TYPESCRIPT.md)) |
| Which values a status or type may have | `values.py` in the folder that owns the column; `tests/rules/test_values.py` compares it with the database |
| Asking the person before going on, with or without a written reason | `api/app/saving/ask_first.py`; the web app shows the question by itself |
| Two people edit the same record: a text, amount, date or line of a list that somebody else changed is not replaced without a yes | `api/app/saving/two_editors.py`, which `update_row` calls by itself; a form passes the record as the server sent it when the person began as `opened` to `api()` (`web/src/core/openedText.ts`), and a loader that answers something else than the stored column is given as `shown` |
| A spreadsheet to download: its marks for Excel, its limit, and its line in the audit log | `csv_download` in `api/app/answers/csv_utils.py`; on screen `web/src/core/CsvLink.tsx` |
| How often staff are emailed about what the public sends in | `may_email_staff` in `api/app/limits/public_limits.py` |
| Whether a photo, notice or blog post is on show today | `on_show` in `api/app/values/civic_time.py` |
| Whether residents may see a record now | `PUBLIC_RECORDS` in `api/app/modules/records/queries.py` |
| An entry in the audit log: with the change it describes, or by itself for what changes nothing | `record_audit` and `record_event` in `api/app/audit/` |
| What a request has looked up already | `once` and `forget` in `api/app/db/request_memory.py` |
| What a thing and an action are called in the audit log | `tests/rules/audit_names.txt`; names of older entries in `api/app/audit/names.py` |
| How many wrong numbers a visitor may try | `api/app/limits/lookup_guard.py` |
| Who may open a permit | `check_permit_access` in `api/app/modules/permits/access.py` |
| Changing a contractor's registration, and who may no longer do so online | `api/app/modules/permits/contractors/changes.py` |
| A permit's history, and a permit's number | `api/app/modules/permits/activity.py`, `api/app/modules/permits/applications/queries.py` |
| The history of a section of the City Code | `insert_revision` in `api/app/modules/codification/queries.py` |
| Reading an uploaded spreadsheet: encoding, headings, extra columns, limits | `read_csv_upload` in `api/app/answers/csv_utils.py` |
| Whether a daily job still has to run today, and when a failed one is tried again | `api/app/monitoring/job_runs.py` |
| Telling the server's administrators that a backup or a health check failed | `scripts/alert.sh`, which emails through `api/app/setup/tell_admins.py` |
| Whether a saved password or key can still be read | `api/app/backup/unreadable_secrets.py` |
| Whether a piece of an address is a record's number or its name | `is_id` in `api/app/values/slugs.py` |
| Whether a stored file is still used, before it is deleted | `api/app/registry/file_use.py`, from the columns modules list in `Files.stored` |
| Which passwords people may choose | `api/app/auth/passwords.py`, `validate_password_strength` |
| What a phone number and an email address look like | `Phone`, `ListedPhone` (one the city publishes) and `Email` in `api/app/values/bounded_types.py` |
| Text that must be there is not only spaces | `RequiredText` in `api/app/values/bounded_types.py`; `REQUIRED` in `api/app/values/field_errors.py` where the need depends on something else |
| Which files an upload takes, how large they may be, and what is said about others | the kinds in `api/app/storage/file_types.py`, read by `read_upload`. They reach the browser with `/api/branding`, and `FileInput`, `FileButton` and `useFileCheck` use them |
| What the name of an old meeting file says: its day, board and kind | `api/app/modules/agendas/file_names.py` |
| Sending several files: a refused one is named with the reason, and the others still go | `web/src/core/sendEach.ts` |
| How to pay at city hall, for whoever has no other way | `pay_at_city_hall` in `api/app/site_settings/contact.py` |
| Why something was not done, and the HTTP status of each kind | `api/app/refusals.py`, with `field_error` in `api/app/values/field_errors.py` to mark the fields; `api/app/answers/refused.py` makes the answer |
| That a form needs an email address or a phone number, and the length of each | `require_contact` in `api/app/values/field_errors.py`, `Email` and `Phone` in `api/app/values/bounded_types.py`; the browser has the sentence and lengths in `web/src/core/contactLimits.ts` |
| Names and numbers of which a city has only one, whatever the capitals | an index made by a `OneOfEach` migration (`api/app/schema_changes/unique_names.py`), which a restore of an older backup repeats |
| Whether a meeting may have this day or time: a day that has passed or is far ahead is asked about, and a time must be one | `ask_about_meeting_day` and `require_clock_time` in `api/app/modules/agendas/services.py`; a year such as 0026 is refused by `TypedDay` in `api/app/values/bounded_types.py` |
| Reading a typed date or time, and an end that is before its start | `api/app/values/dates.py`; `require_day_on_show` in `api/app/values/civic_time.py` for what is shown until a day |
| What a search finds: each typed word, in any order, with % and _ as typed | `each_word` and `has_every_word` in `api/app/text/search_words.py`; `find_entries` in `api/app/audit/` for the audit log; for lists already in the browser `web/src/core/searchWords.ts` |
| How long a search may be | `Search` in `api/app/answers/paging.py`; in the browser `SEARCH_LENGTH` in `web/src/core/searchWords.ts` |
| The username of a new account: its shape, and the names nobody may have. Which username or address signs in, and whether an address is free | `api/app/auth/usernames.py` |
| The city's name in front of the subject of an email, and of a text message | `_tagged` in `api/app/messages/outbox.py` |
| The names that records carry in place of a person, such as "system", and whether a record names an account | `api/app/text/stand_ins.py` |
| A web address that staff type in for a link | `web_address` in `api/app/values/web_addresses.py` |
| What staff write for each other never reaches the public; a message to somebody has a field of its own | `tell_new_status` in `reservations/reservation_mail.py`; checked everywhere by `tests/rules/test_private_notes.py` |
| A file staff add to a complaint is confidential, and is made public only after a question | `_ask_to_publish` in `complaints/documents.py` |
| Publishing asks first and says how many people it emails; subscribers are emailed once, the first time | `api/app/subscriptions/announcements.py` |
| Whether one person is emailed: said in the question before, and in the answer after | `who_is_told` and `was_told` in `api/app/messages/told.py` |
| Whoever loses a reservation or a place in a program is told, by every route | the emails in `reservations/reservation_mail.py` and `program_mail.py` |
| What the assistant may change, and with which checks, emails and history | the function that the screen's route calls; checked by `tests/rules/test_assistant_writes.py` |
| Showing a hidden category, album or chapter asks first, with what becomes public | `ask_to_show` in `api/app/subscriptions/announcements.py` |
| Deleting for good asks first | `ask_to_delete` in `api/app/saving/ask_first.py` |
| What a request to reserve a facility needs, and who is told of it | `reservations/reservation_requests.py` |
| What status a reservation may move to, and what a restored one goes back to | `reservations/reservations.py` |
| What else changes when a complaint gets a new status: its stage, when it closed, how it ended | `api/app/modules/complaints/case_status.py` |
| What an ordinance still needs, and whether its hearing was announced in time | `steps`, `problems` and `hearing_notice_problem` in `api/app/modules/agendas/ordinance_steps.py` |
| How many ayes a motion needs, and whether the votes allow its result | `require_sound_vote` and `ayes_needed` in `api/app/modules/agendas/vote_rules.py`, for an item's own motion and for its further ones |
| Whether an agenda is final, what may still change then, and who changes approved minutes | `api/app/modules/agendas/finality.py`; for the screens, `backlog/agendaRules.ts` |
| Whose permit it is when staff typed it in, and the address for the applicant | `api/app/modules/permits/applications/whose_permit.py` |
| What a permit inspection needs before it gets a result: a reason, or a yes to open checklist items | `api/app/modules/permits/inspections/visit_rules.py`; `tabs/visitReason.ts` repeats the reason rule for work without a connection |
| What holds a permit back from approval, issue and closing, and going past it | `api/app/modules/permits/status/holds.py` |
| Whether the approval of another agency is in, expired or still awaited | `approval_state` and `outstanding` in `api/app/modules/permits/review/agencies.py` |
| Whether a condition of a permit, or a document to record with the county, is met, and before which step it must be | `api/app/modules/permits/review/conditions.py` |
| The questions an application is asked: those of its category, then those of its item | `questions_of` in `api/app/modules/permits/catalog/custom_fields.py` on the server, `questionsFor` in `web/src/modules/permits/customAnswers.ts` on screen |
| Whether a permit needs an as-built drawing, or staff have still to decide it | `as_built_need` in `api/app/modules/permits/review/as_built.py` |
| How many days the city has to decide on a permit, the last of them, and which dates staff may type for it | `api/app/modules/permits/catalog/decision_deadline.py`; the browser words the server's answer in `web/src/modules/permits/decisionDeadline.ts` |
| What an applicant is told to do next | `api/app/modules/permits/status/emails.py`, sent as `what_next` with the permit |
| Changing a permit's status, and the logs, email and webhook that go with it | `move_permit` in `api/app/modules/permits/status/changes.py` |
| Which staff may be told about a piece of work, or given it | `api/app/auth/staff.py`; permits ask it through `permits/review/reviewers.py` |
| What an inspection is called: requested, planned, scheduled or its result | `visit_state` and `state_words` in `api/app/modules/permits/inspections/visit_rules.py` |
| The address that opens one record for staff, in emails, Action Items and deadline alerts | `links.py` in each module |
| Which permits wait for review, for the city or for a decision | the `…_PERMIT_STATUSES` in `api/app/modules/permits/schema.py` |
| Nobody is emailed about their own action, or twice about one event | `actor` and `not_to` of `send_notification_email` in `api/app/messages/mail.py`; `actor` cannot be left out |
| Who may decide on an as-built drawing, and what can be renewed | the server sends `as_built_deciders` (`permits/review/reviewers.py`) and `renewable` with the permit |
| What applicants may withdraw or cancel themselves, and until when | `api/app/modules/permits/applications/holder_rules.py`; the server sends `can_withdraw` with the permit and `can_cancel` with a visit |
| A contractor's license number is used once | `unused_license_number` in `api/app/modules/permits/contractors/changes.py` |
| When a certificate needs a reason or waits for unpaid consultant costs, and asking for it | `api/app/modules/permits/inspections/certificate_rule.py` |
| The question before a bill or fee is marked paid or waived | `ask_to_mark_paid` and `ask_to_waive` in `api/app/payments/payment_receipts.py`; for late fees `_ask_to_charge` in `api/app/payments/late_fees.py` |
| What a permit charges, received, holds in escrow and still asks for, and which consultant costs the escrow does not cover | `permit_fee_totals` in `api/app/modules/permits/fees/totals.py` |
| What is spent and left of a spending approval, when it is near or over its limit, and the question before going past it | `api/app/modules/spending/totals.py`; the browser shows the server's amounts and adds up none |
| What a bill still asks for, and which statuses are open | `api/app/payments/bill_status.py`; in a query, its `IS_OPEN` |
| What only citations or only utility statements have | `api/app/payments/bill_parts.py`: tables of their own, read with the bill through `BILL_COLS` and written by `save_parts` |
| Which utility account a bill belongs to | `_with_account` in `api/app/payments/bill_queries.py`, when the bill is written, and `give_bills_their_account`, when an account is made |
| Which parcel a permit is for | `api/app/modules/permits/parcels/property_links.py` |
| What a permit, a renewal or a renewal bill costs today | `catalog_price` in `api/app/modules/permits/fees/value_fees.py`; one bill or one application asks for it, `renewal_bills.py` |
| What a permit item lists as its fee | `ListedFee` in `api/app/modules/permits/fees/totals.py`: cents, and whether it is for a year. Words have a field of their own, `fee_note` |
| Rounding a rate or a percentage to whole cents | `to_cents` and `percent_of` in `api/app/values/money.py` |
| What applying for a permit item costs, on every screen | `fee_to_apply` in `api/app/modules/permits/fees/catalog_fees.py`, sent with the catalog; `catalog_price` charges by the same rules |
| The state surcharge on a project's value | `surcharge_at_rate` in `api/app/modules/permits/reports/doli_ledger.py`. The least amount differs: the category's when charging, the report's own setting for a permit with no surcharge on its ledger |
| What an overdue bill is charged | `LateFeeRule.fee_on` in `api/app/registry/payable.py`; `late_fee_rule_of` in `utilities/rates.py` gives the city's rule for utility bills |
| Reading a fee formula that a city wrote, and working it out | `api/app/values/fee_formulas.py` |
| The price of a rental or a place in a program, and how its fee is written | `api/app/modules/reservations/booking_fees.py`; the browser asks the server for a price and computes none |
| Whether a rental or a place can be paid for, and marking it paid | `_require_payable` in `api/app/modules/reservations/online_payments.py`, and `lock_unpaid` in the module's `queries.py` and `program_queries.py` |
| That the lines of a bill add up to its total | `check_line_items` in `api/app/payments/bill_fields.py` |
| Whether a permit is paid, in words | `payment_text` in `api/app/modules/permits/fees/totals.py`, sent to the browser with the permit |
| Reading and writing a dollar amount | `api/app/values/money.py`; in the browser `web/src/core/money.ts` |
| The city's own payment page, with what is owed filled in | `api/app/payments/payment_links.py`; in the browser `web/src/core/paymentUrl.ts` |
| Billed, collected and outstanding in the accounting report | Whoever keeps the record, as a `LedgerLine` (`api/app/registry/payable.py`); the report only adds up |
| One question for one action: where the server asks, the screen does not | `tests/rules/test_questions.py` finds a screen that does |
| Asking before a saved key, password or secret is replaced or cleared | `api/app/credentials/saved_secrets.py` |
| A number with its noun: "1 bill", "2 bills" | `counted` in `api/app/text/words.py`; in the browser `web/src/core/words.ts` |
| That an address names a record that is not there | `NotFoundNote`, and `missing` from `useDetailFromUrl`, in `web/src/core/` |
| Starting the review of a permit | `review_started` in `api/app/modules/permits/status/changes.py` |
| What waits for a person, and how many | `notifications.pending_action_items`; the web app keeps one copy in `core/actionItems.ts` |
| A filter that shows a number, and the rows it leaves | `core/filterChoices.ts` and `core/FilterChips.tsx` |
| Words for a stored code, such as a status | `api/app/text/words.py`; the web app has a copy, `core/words.json`, which a test compares with it |
| How a day or a moment is written, and whose clock | `api/app/values/dates.py` and `api/app/values/civic_time.py`; in the web app `core/format.ts` and `core/cityTime.ts` |
| A moment in a CSV file | `csv_moment` in `api/app/answers/csv_utils.py` |
| Attaching a file that fails the accessibility checks | `api/app/pdf_accessibility/companions.py` |
| Logging that such a file was accepted | `record_override` in `api/app/pdf_accessibility/companions.py`, called where the file is saved |
| What the server and the web app must write alike | the samples in `tests/fixtures/written_alike.json` |
| Who may see a control | `hasPermission` and `isAdministrator` in `core/roles.ts`, and the facts that `/api/me` sends, from `api/app/auth/roles.py`. A page does not look at the name of a role |
| Who may see, publish and delete a confidential file of a complaint: whoever may see all of them, and the person who added it | `may_handle_file` in `api/app/modules/complaints/case_view.py` |
| A save that lacks something says so beside the field; it never does nothing | the server's refusal, or `missingError` in `web/src/core/http.ts` for what is not sent yet |
| What counts as the language of a document | `api/app/pdf/languages.py`; `LanguageTag` in `api/app/pdf_accessibility/language_tag.py` for what is typed |
| Who is warned that an account's email address or password was changed | `tell_email_changed` and `tell_password_changed` in `api/app/sign_in/account_writes.py` |
| A choice in a row that is not saved yet | `core/useRowDraft.ts`; a box that saves when it is left is `core/RowTextBox.tsx` |
| Asking before a dialog loses what was typed in it, however it is closed | `web/src/core/ModalDialog.tsx`, with `CloseDialogButton` and `ModalHeader` for its buttons. A dialog is drawn only while it is open, so closing it drops what was typed |
| Which tab and which record of a page are open | The address, read and changed with `useTab` and `useOpenRecord` in `web/src/core/address.ts`; `useEditAddress.ts` for a form in a row. ESLint refuses `pushState` and `replaceState` |
| Asking before Back, a link or a reload loses what was typed on a page | `web/src/core/LeaveGuard.tsx`, once for each site, asks about every move; `guardNavigation` in `web/src/core/unsavedChanges.ts` is for what is replaced without a move, such as Cancel. Every form says itself what is unsaved; what is typed outside a form is declared with `useUnsavedChanges` |
| What a person sees once a public form has arrived, with the number they need later | `web/src/core/SentConfirmation.tsx`; `tests/rules/test_public_forms.py` finds a form without it |
| The email that says a public form has arrived, and its limit for each address | `send_receipt` in `api/app/messages/receipts.py` |
| Checking on something by its number: an empty box, an error, and the status in words | `web/src/core/StatusLookup.tsx` with `useStatusLookup.ts`; the permit lookup also searches by address, so it stays a list |
| The button that sends a form, which works once until there is an answer | `web/src/core/BusyButton.tsx` with `useAppForm` in `web/src/core/form.ts` |
| The look of a status, and of any other small label | `web/src/core/StatusBadge.tsx` for the status of a record, `core/Tag.tsx` for the rest |
| The kinds of short message at the edge of the screen | `ToastKind` in `web/src/core/toast.tsx` |
| How a form says that a field must be filled in | `web/src/core/RequiredMark.tsx`, which `core/Field.tsx` puts there with `required` |
| The tabs above a page's sections | `web/src/core/TabList.tsx` |
| A menu of what else can be done | `web/src/core/ActionMenu.tsx`, or `RowActions` in a list, on React Aria |
| A button that opens a small panel | `web/src/core/Popover.tsx`, on React Aria |
| Keeping the focus in a dialog and giving it back, and hiding the page behind | React Aria, in `web/src/core/DialogShell.tsx` |
| A list or page that could not be loaded, and trying again | `web/src/core/LoadError.tsx`, and `core/OpenProblem.tsx` for the record in the address |
| Loading what a page shows, keeping it, and asking again after a change | `web/src/core/loaded.ts`, through `core/useApi.ts` (signed in) or `core/usePublicApi.ts` |
| Asking the server from a page that anyone may open | `web/src/core/publicFetch.ts` |
| A register that staff keep (contractors, rental and fire programs) | `web/src/modules/permits/useRegister.ts` |
| What an item brings to an agenda that publishes by itself, when nobody is there to ask | `require_ready_if_scheduled` in `api/app/modules/agendas/scheduled.py` |
| Which boards take proposals, and which of their meetings a proposal may ask for | `api/app/modules/agendas/preferences.py` and `submission_rules.py` |
| The form for a new to-do of the clerk | `web/src/modules/agendas/backlog/TodoFields.tsx` and `useTodoForm.ts` |
| Filling a public form when the server says who is signed in | `useLateContact` in `web/src/core/contactPrefill.ts` |
| Whether a caller is acting directly as an administrator (not via a personal access token) | `is_full_admin` in `api/app/auth/sessions.py` |
| What a caller may do because of who they are, which a personal access token may not | `in_person` in `api/app/auth/sessions.py`; for complaints and their files, `follows_own_cases` and `adds_files_as` in `api/app/modules/complaints/case_view.py`. `tests/rules/test_tokens.py` finds code that looks at who is signed in without asking |
| Which routes a personal access token may use | `tests/platform/route_access.txt`, where each route, or its whole section, says `+token` or `+no-token`; `tests/platform/test_route_access.py` asks them all |
| Ending all sign-ins and personal access tokens for a user | `end_sessions` in `api/app/auth/user_queries.py` |
| Reading a visitor's IP address behind the proxy | `get_client_ip` in `api/app/limits/rate_limit.py` |
| Making sure every publicly cacheable response varies by `Host` | `_add_cache_headers` in `api/app/middleware/request_log.py` |

When you change a rule:

1. Change the owner. If there is none, make one and move every copy to it in the same pull request.
2. Add a check to `tests/rules/` that fails on a new copy.
3. Test a case on which the copies used to disagree.

### Asking before going on

- **The main test: an action that people cannot undo themselves in the app asks first.** Undoing means a control that they may use and that puts back both the record and its effects. Hiding, disabling and archiving can be undone. A deletion, a merge, a split or a sent bulletin cannot. When only an administrator can undo it, or only part of it, it asks and says so. If you know of no control that undoes it, it asks. "This cannot be undone." is said only when that is true.
- **Also ask** when an action publishes, emails subscribers or any other group, moves or forgives money, ends something for a person (denied, withdrawn, cancelled, declined, a closed account), replaces somebody's text, or goes past a check.
- **Do not ask** about anything else: people stop reading questions they always answer with yes. An ordinary step whose only lasting effect is one email to one person says so beside its control ("Saving emails the applicant"), and afterwards says what was done and whether that person was emailed, from the server's answer.
- **The server asks** whenever the answer depends on facts it holds, such as a balance or a number of subscribers. The screen sends the request as usual. Its question names the record, the person or the number of people, and the amount. A screen asks by itself (`confirmAction`) only about what it alone knows, such as text not yet saved, or before a plain delete.
- **The title is the question** and names the record: "Delete permit PRM-12?". The text says what will happen. The button says what is done, never "OK" or "Confirm".
- **Several requests for one action ask once.** They share one `answers` object (see `ApiOptions`), and the server words the question the same for each.
- **Red** is for what destroys something or cannot be taken back.
- **A question says nothing that changes by itself**, such as the hours left until a meeting. A question that reads differently is asked again, and the reason that was typed is lost. Name the time itself.
- **Going past a check needs a reason** of at least 8 characters, which is kept in the log with the person's name.
- **`tests/rules/test_asks_first.py` checks it.** A route that deletes, merges, publishes, emails a group or moves money calls `ask_first`, or stands on a list there with the control that undoes it or the screen that asks.
- **The second press of a double click never answers a question or closes a dialog** that the first one opened (`web/src/core/DialogShell.tsx`).
- Asking is not a permission check. Check first that the person may do it at all.

## Consequences

Some things look alike and are not the same rule. A listed phone number may be 911; a resident's may not. Keep those apart, and say why where they are defined.
