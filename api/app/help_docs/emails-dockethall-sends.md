---
slug: emails-dockethall-sends
title: Emails DocketHall sends
category: Reference
audience: staff
type: overview
sort_order: 810
routes: [integrations]
---

No email is sent until [outgoing email is set up](set-up-outgoing-email.md). A demo site sends none.

Every email comes from your city's name, and its subject begins with it. It shows your city's logo and colors. Your office address, phone number, footer text and website link are at the end. Set all of these in [**General & Branding**](/app/preferences-general).

Until email is set up, the screens that send notices or reminders say that email is not set up: contractors, compliance programs, renewals, the permit reports digest, bill import, late fees, and reservation cancellations. The counts they show afterward include only messages that are really waiting to be sent.

The daily compliance summary is also not sent while nobody is chosen for it, and **Send Daily Digest Now** says so.

## Staff notices

Staff notices go only to the people chosen for that notice. With no one chosen, no email is sent. There are four exceptions, so that nothing sent in for an answer goes unseen: **New Complaint Filed**, **New 311 / Public Works Order Submitted**, **Citation Contested / Hearing Requested** and **New Council Submission** are emailed to everyone with permission for them while no user is ticked and no address is entered. Choose recipients where the table says, then select **Save Notification Routing**.

Staff notices leave out the person whose own action they report.

A new permit application is one email for each person. It lists the documents that came with it. The first reviewer gets the message that asks for a review in its place. A document added later is a separate email.

| Notice | Choose recipients on |
| --- | --- |
| New Council Submission, New Public Comment on Agenda, New Public Speaker Sign-Up, Agenda Published | [**Agenda Preferences**](/app/preferences-agenda) |
| New Permit Application Submitted (also renewals and contractor registrations to review), Permit Status or Details Updated (also the daily compliance summary), Documentation Added or Updated, Inspections, Workflow & Messages | [**Permit Preferences**](/app/preferences-permits) |
| New Complaint Filed (also resident replies), New 311 / Public Works Order Submitted, Notice of Violation Issued | [**311 & Code Preferences**](/app/preferences-complaints) |
| New FOIA / Public Records Request | [**FOIA / Public Records**](/app/records-repo/foia) |
| New form response | [**Forms & Opinion Polls**](/app/forms-manage) |
| New Facility Reservation Request, New Program Registration | [**Calendar & Rental Settings**](/app/preferences-calendar) |
| New Job Application or Bid Plan-Holder Response, published notice | [**News, Notices, Bids & Jobs**](/app/notices-manage) |
| Published blog post, comment waiting | [**Blog & Articles**](/app/blog-manage) |
| Contested citation | [**Contested & Hearings**](/app/citations-manage/contests) |
| Daily escalation digest | [**SLA & Escalations**](/app/sla-rules) |

Staff who watch a permit also get its updates.

Each complaint, 311 request, records request, form response, agenda comment, speaker sign-up, blog comment that waits for approval, response to a job or bid, and accessibility request from the public sends its own email. At most 20 emails of each kind are sent in an hour, and 5 for one internet connection. The rest are saved without an email. They wait under the bell and in their own list, so check the list itself after a busy day.

Many emails have a button that opens a page. The same link is written out below it, in case the button does not work. The email says that sign-in is required when it opens a page that only signed-in people can see. The pages that an emailed confirmation or unsubscribe link opens show your city's name and logo, as set in your city's branding.

So that nobody's mailbox can be flooded, one address gets at most 3 confirmation emails an hour of each kind, such as complaints, 311 requests, rentals, programs, forms, alert sign-ups and spots, and 10 in all. Emails about buying a spot have only their own 3, so sending in a report never stops a payment. When a receipt is held back this way, the screen says so beside the person's reference number.

Each new request for an accessible version of a document is emailed to the **Contact email** on the **Policy & SLA** tab of [**PDF Accessibility**](/app/pdf-accessibility). It names the document, or the page of your site the person asked from. With none entered, no email is sent.

## Messages to residents and users

| When | Who gets it |
| --- | --- |
| Account created, or verification resent | The account owner |
| Password changed | The account owner |
| Email address of an account changed | The address it had before, if that one was verified |
| Request for an accessible version received, fulfilled or declined | The person who asked, if they gave an email address |
| Password reset requested | The account owner. The link lasts 30 minutes |
| Alert signup | The person, to confirm |
| Request to verify an address approved or declined, or a verification ended | The resident, if the account has an email address |
| Agenda item proposed, and the clerk's decision | The person who proposed it, if their account has an email address |
| Public speaker sign-up | The person, with a link to cancel |
| Agenda published for the first time, or withdrawn before its meeting; late item added; meeting cancelled, or held after all; public record published | Confirmed subscribers |
| City Code section published for the first time, or changed while public, unless its email box is unticked | Confirmed subscribers |
| Notice or blog post published, while its email box is ticked | Confirmed subscribers |
| Contractor registration received, or approved. The second says what is missing when permits still cannot be issued | The contractor |
| Bulletin sent | Confirmed subscribers |
| Permit received, status changed, revisions required, inspection, message, payment request, renewal, As-Built decision | The applicant |
| Review requested | The reviewer |
| As-Built submitted | The approvers |
| Contractor or program reminder (sent by staff) | The contractor, owner or agent |
| Compliance program inspection not passed | The property's local agent, if there is an email address |
| Items late or close to late (daily) | The **Manager Escalation Emails** of that rule on [**SLA & Escalations**](/app/sla-rules) |
| Recurring renewal coming due (daily) | The payer |
| Records request received, ready, fulfilled or denied | The requester, if they gave an email address |
| Card payment received | The address on what was paid for, else the one given to Stripe. Spots send their own confirmation |
| Payment receipt, when staff record a payment on a bill, permit fee, rental or program | The payer's address on that record, if there is one. For permits, the applicant |
| Bill or citation waived | The payer, when the bill has an email address and they had been told of the bill |
| Citation contest received, and the city's decision | The person who contested it, at the address given with the contest, or else the payer |
| Complaint or work order update, staff message | The person who reported it |
| Reservation request, confirmation or status change | The person booking |
| Program registration, a waitlist opening, or a program cancelled by the city or taking place after all | The person registered |
| Spot reservation payment due, received, confirmed, cancelled or released | The buyer |
| Job application or plan-holder registration received, with its number | The person who sent it, if they gave an email address |
| Form sent | The submitter, and anyone the form forwards to |
| New bill entered or utility statement made, late fee or overdue notice. A late fee notice counts as the overdue notice, so one bill does not get both on the same day | The payer, when the bill has an email address |
| Accessibility request received and answered | The requester |

Each message says in plain words what happened and what the reader can do next. An email about a new citation also says how to contest it: online, when your city allows that, or through City Hall, with the address and phone number from your city's branding.

## When a message does not arrive

An administrator can check **Unsent Messages** on [**Email & Integrations**](/app/integrations). Ask the person to check their junk folder.
