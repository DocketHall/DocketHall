---
slug: create-forms-and-polls
title: Create forms and opinion polls
category: Website
audience: staff
type: howto
sort_order: 740
routes: [forms-manage]
---

Build an online form or a poll, then read and export the responses.

## Who can do this

Staff with the **Manage Custom Forms, Polls & Submissions** permission. The website and communications module must be turned on under [**Manage Modules**](/app/modules).

## Before you start

- List the questions you need. Ask only for what you will use.
- Responses can hold personal details. Follow your city's records rules.

## Steps

1. Open [**Forms & Opinion Polls**](/app/forms-manage) and select **+ Create Form / Poll**.
2. Enter **Title**, choose **Type** (**Custom Form / Application** or **Community Opinion Poll**) and write **Description / Instructions**. Set **Closes After Date** if it should end. After that day, its link says that it has closed.
3. For each question, choose a type, enter **Question / Field Label**, check **Required** if needed and select **+ Add Question**. Choice questions also need options. **Sender's Name**, **Sender's Email**, **Sender's Phone** and **Sender's Address** are filled in from what the city site already knows about the person, and the email and phone are checked. For a date that must follow another, such as an end date, choose the earlier one under **Not before**.
4. To email each response to someone, fill in **Forward Submissions To**.
5. For a form, **Allow anonymous submissions** makes name, email and phone optional. Without it, people must give their name, and an email or a phone number. For a poll, the box lets people vote without signing in, and more than once. **Show live poll results to residents** shows the totals.
6. Leave **Published on Public Portal** checked, select **Create Form** and agree to the question. A published form needs at least one question, and each choice question needs options. To save an unfinished one, clear the box.

To read answers, select **Responses** on the form's row. Set each status to **New**, **Reviewed** or **Archived** and add staff notes. **Export CSV** downloads all of them with your notes, and **PDF** opens one.

## What happens next

- The form appears on the [public forms page](/forms). Its own address is under its title in the list, and stays the same when you change the title.
- A person who gives an email address gets a confirmation, if email is set up.
- Staff chosen under the **Email Notifications** tab are told about submissions, not necessarily once for each one.
- Each response is forwarded in its own email. When more than ten arrive in five minutes, the rest wait and are sent together, at most one email every ten minutes. **Responses** marks those as "Waiting to be forwarded by email".
- "Not forwarded by email" means that email was not set up, the address was removed, or the response waited more than three days. Read it here instead.
- A response status or note saves as soon as you change it.

## How to undo it

Edit the form and clear **Published on Public Portal** to stop taking responses. **Delete**, in the row's ⋯ menu with **Edit**, removes the form and all its submissions. Export first.

## If something goes wrong

- "Please enter a Question / Field Label for your options before saving.": name the question.
- A forwarding address is refused: separate addresses with commas.
- "Submission limit reached for this form": a form holds 10,000 responses that are not **Archived**. After that, each internet connection can send only 5 more a day. Archive old ones to make room. **Export CSV** holds the newest 10,000, and says so when it leaves some out.
- "Too many requests": one internet connection can send 100 responses to a form in an hour. For an event where everyone shares a connection, spread them out or use paper.
- "Add a question before publishing" or "has no options to choose from": finish the question list, or clear **Published on Public Portal**.
- The form is not on the site: its status in the list must be **Public**, not **Hidden** or **Closed**.

## Related

- [Edit city pages and quick links](manage-city-pages-and-quick-links.md)
