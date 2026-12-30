---
slug: settings-reference
title: Settings reference
category: Reference
audience: admin
type: overview
sort_order: 800
routes: [preferences-general, integrations, preferences-backup, sla-rules, pdf-accessibility, resident-addresses, automatic-late-fees, preferences-agenda, preferences-permits, preferences-complaints, preferences-calendar]
---

Each settings screen, its fields, starting values and effect. "Blank" means empty until you fill it in.

## General and branding

Screen: [**General & Branding**](/app/preferences-general).

| Setting | Starts as | Effect |
| --- | --- | --- |
| City Title | Blank | Shown at the top of each page and of each email. Also the sender name on emails |
| City Time Zone | Server default | Sets today's date and due dates |
| City Logo | None | Website, emails, agenda packets, permit PDFs |
| Public Portal Hero Banner Image | None | Picture at the top of the public front page |
| Office Address | Blank | Printed under the city's name on permit papers and city letters, and at the end of emails |
| Office Phone | Blank | Printed beside the office address |
| Public Records Law Name (optional) | Blank | Shown on the public form for requesting records |
| Footer Contact / Office Hours Text | Blank | Public footer and the end of emails |
| Important Numbers (one name and phone number per line) | Blank | Public footer, after 911 |
| Main City Website URL (optional) and Website Link Label (optional) | Blank | Link back to your city's main site. Also at the end of emails |
| Contact / Directory URL and label | Blank | Link in the public header |
| Portal Welcome Heading (blank uses default) | Default | Front page heading |
| Custom Portal Page Text (blank uses default intro) | Default | Front page introduction |
| Show urgent alert banner on Public Portal | Off | Shows the banner |
| Severity | Emergency (Red) | Banner color and urgency |
| Title, message and link of the alert | Blank | Banner content |
| Color Theme colors | DocketHall blue on a light background | Website and email colors. A blank footer color matches the main color |
| Public Home Page Service Cards | All checked | Which services the front page offers |

## Outgoing email and integrations

Screen: [**Email & Integrations**](/app/integrations).

| Setting | Starts as | Effect |
| --- | --- | --- |
| SMTP Host | smtp.gmail.com | Mail server |
| SMTP Port | 587 | Mail server port |
| Sender Email (From Address), username, password | Blank | How messages are sent |
| Enable outgoing email notifications | Checked, but nothing is sent until you save a mail account | Turns sending on or off |
| Stripe Secret Key, Webhook Signing Secret | Blank | Online payments |
| Currency | USD | USD or CAD |
| External Payment Portal URL | Blank | Where residents pay if Stripe is off |
| Enable Stripe online payments | Off | Turns Stripe on |
| Mail Vendor | Lob Letters API | Who prints and mails utility bills |
| API Endpoint URL | https://api.lob.com/v1/letters | Print and mail account |
| API Key, return address | Blank | Print and mail account |
| Address Placement | Insert Blank Address Page (recommended) | Where the mailing address is printed |
| Enable automated Print & Mail dispatch for utility batches | Off | Sends batches to the vendor |
| Print in color | Off | Color printing |
| Delivery Webhook URL and Secret | Blank | Delivery status from the vendor |
| Webhook Subscribed Events | All Events | What an outbound webhook receives |
| Microsoft 365 tenant, client ID and secret | Blank | Microsoft sign-in |
| Auto-provision new accounts for verified domain logins | Off | Creates accounts at first sign-in |
| Default Role for Auto-Provisioned Users | Non-Administrative Staff | Type given to those accounts |
| Google Cloud API key and project | Blank | Saved for future use; no current effect |
| AI Model | gemini-3.8-flash | Model the assistant uses |
| Daily Spend Cap (USD, 0 = unlimited) | 1.00 | Stops AI use for the day. Residents' questions stop at half |
| AI API keys and External Websites for AI Search (optional) | Blank | AI access and extra search sites |

A saved key, password or secret is never shown again, so DocketHall asks before you replace or remove one.

## Deadline alerts

Screen: [**SLA & Escalations**](/app/sla-rules).

| Rule | Target days | Warning days |
| --- | --- | --- |
| Records requests | 10 | 3 |
| Complaint resolution | 14 | 3 |
| Stalled permit review | 14 | 3 |
| Permit Decision Deadline | Set on each permit category | 14 |

Each rule starts enabled with **Auto-escalate** on and no manager address. These numbers are not legal advice.

## PDF accessibility

Screen: [**PDF Accessibility**](/app/pdf-accessibility), tab **Policy & SLA**.

| Setting | Starts as | Effect |
| --- | --- | --- |
| Publishing guardrail for PDFs and Office files | Strict | These rules apply to files added to agendas, notices, the city code or public records. Strict refuses files that fail the checks, except PDFs saved to a draft agenda (which must be fixed or given a web version before publishing). An administrator can accept most failing files by giving a reason. Advisory accepts files that fail the checks. Both settings refuse old .doc, .xls and .ppt files. Neither setting refuses permit, complaint or records-request files for accessibility |
| Remediation request turnaround SLA (business days) | 5 (1 to 30) | Time allowed for a resident's request. Weekends and federal holidays do not count |
| Compliance date | 26 Apr 2028 | From when your documents must be accessible. The ADA rule gives this date to governments with fewer than 50,000 people and to special district governments. Larger ones have 26 Apr 2027. Ask your city attorney |
| Accessibility contact name, Contact job title, Contact phone, Contact email | Blank | Printed on violation notices, hearing letters, certificates and utility statements, to say how to get another format. Until there is a phone number or email, they give City Hall's phone number. With neither, nothing is printed. The email address also gets each new request for an accessible version |
| When older documents will be fixed (shown to residents) | Blank | Shown to residents |

## Resident addresses

Screen: [**Resident Addresses**](/app/resident-addresses), tab **Rules**.

| Setting | Starts as | Effect |
| --- | --- | --- |
| Residents can ask to have an address verified | Off | Shows **Verify this address** under My Account |
| Who counts as a resident | People who own it, people who rent it | Applies at once, also to addresses already verified |
| They must also live there | On | Leaves out owners who live elsewhere |
| Years an approval lasts for owners | 3 (1 to 10) | Applies to new approvals |
| Years an approval lasts for everyone else | 1 (1 to 10) | Applies to new approvals |

## Backup and retention

Screen: [**Backup & Restore**](/app/preferences-backup).

| Setting | Starts as | Effect |
| --- | --- | --- |
| Backup Reminder Interval (days, 0 = off) | 0 | Reminds you to download a backup |
| Enable Scheduled Offsite Backups | Off | Automatic snapshots |
| Schedule Frequency | Daily | Daily or weekly |
| Destination | Local SeaweedFS Object Bucket | Where snapshots go |
| Object Prefix | backups/ | Folder name |
| Snapshots to Retain | 30 | How many are kept |
| Encrypt Offsite Backups | On | Locks each snapshot with the archive password |
| Archive Password | Blank | Needed while encryption is on. At least 12 characters |
| Enable Automated Retention Policy Enforcement | Off | Deletes old records for good |
| Retention years for complaints, records requests and audit entries | 0, which keeps them | Age at which closed items are deleted |

## Agendas

Screen: [**Agenda Preferences**](/app/preferences-agenda).

| Setting | Starts as | Effect |
| --- | --- | --- |
| Cover sheet before each item | On | Packet PDF |
| Page numbers | On | Packet PDF |
| City name, meeting location, time, standing notes, page footer | Blank | Printed on agendas |
| Open-Meeting Posting Notice Window (hours, 0 disables) | 72 | Warns when you publish late |
| Bodies | City Council, Parks Committee, Planning Commission | Choices for a meeting |
| Sections | Opening, Consent, Old Business, New Business, Public Hearing, Closing | Suggested headings |
| Categories | In-Progress Agendas; Finalized Agendas (marked Final) | A Final category publishes and locks |

See [Agenda preferences and templates](agenda-preferences-and-templates.md).

## Permits

Screen: [**Permit Preferences**](/app/preferences-permits).

| Setting | Effect |
| --- | --- |
| General Instructions, Required Documents Checklist | Shown to applicants |
| Fee schedule label and address | Link to your fee schedule |
| Payment Instructions, External Payment URL (optional) | How applicants pay |
| Permit categories: form style, expiration, pricing mode, fees, state surcharge, automatic issue on payment, required fields, As-Built rule, days to decide | How each permit type works |
| Building Permit Valuation Fee Brackets | Used by the fee calculator, and by categories priced by project value |

Pricing modes are quote required, fixed, base plus review, and by project value. Expiration can be none, December 31, or 365 days after issue.

## 311 and code enforcement

Screen: [**311 & Code Preferences**](/app/preferences-complaints).

| Setting | Starts as | Effect |
| --- | --- | --- |
| Local Code Citation (optional) | Blank | Cited in notices |
| Public-Records Privacy Citation (optional) | Blank | Cited about privacy |
| Max NOV Compliance Days (0 = none) | 60 | Longest time allowed to comply |
| Who Hears Appeals of a Notice | City Council | Named on the notice |
| Days to Ask for a Hearing | 10 | Sets the last day printed on the notice |
| How to Ask for a Hearing (printed on the notice) | Blank | Printed on the notice. Blank prints "contact the city" |
| Ordinance / Category Presets (one per line) | Zoning, property maintenance, noise and animals, signs, other | Choices when filing |

## Calendar and reservations

Screen: [**Calendar & Rental Settings**](/app/preferences-calendar). Each facility has a name, daily fee, optional hourly fee, deposit and capacity, description, rules, and whether it is shown.

## Automatic late fees

Screen: [**Automatic Late Fees**](/app/automatic-late-fees).

| Setting | Starts as | Effect |
| --- | --- | --- |
| Charge late fees automatically every day | Off | Charges overdue bills and sends reminders once a day |
| Kind of Fee and amount | Flat dollar fee, $15 | For citations, licenses and other fees. Utility bills use their own rule |
| Grace Period (Days) | 5 (0 to 90) | Days after the due date before the fee |
| Email payers when a late fee is added, and remind them while a bill is unpaid | On | Emails payers who have an address on the bill |
| First Reminder (Days) | 15 (1 to 180) | Days after the due date. Reminders repeat every 30 days |

## Utility billing

Screen: [**Rates & City Rules**](/app/utilities-manage/rates).

| Setting | Starts as | Effect |
| --- | --- | --- |
| Utility name, address, phone numbers, payee and remit address, bill message | Blank | Printed on statements |
| Water and sewer rate and minimum | 0 | Charges on bills |
| Water and sewer unit divisor | 1000 | Units per rate step |
| Default GL Account | 4000-UTIL | Accounting code |
| Late Fee Calculation Mode | Percentage of unpaid balance | Percentage, flat, or both |
| Late Penalty (%) | 5 | Late fee percentage |
| Flat Late Fee ($), Grace Period (Days) | 0 | Flat fee and days before a fee |
| Tax Cert Minimum Balance ($), Tax Cert Admin Fee ($) | 0 | Property tax certification |
| Certification Cutoff Month (1–12) | 11 | Month used for certification |
| County Auditor / Treasurer Name | Blank | Named on certification |

Check late fee and tax certification rules against your own city's ordinances.

## Other

User accounts are under [**Manage Users**](/app/users) and module switches under [**Manage Modules**](/app/modules).
