---
slug: set-up-the-ai-assistant
title: Set up the AI assistant
category: Administration
audience: admin
type: howto
sort_order: 225
routes: [integrations, modules]
---

The assistant answers questions and prepares changes for staff to confirm. It uses an outside AI service, so decide first whether your city allows that.

## Who can do this

An administrator. On managed hosting, your hosting provider holds the key.

## Before you start

- An API key from Google (Gemini) or Meta (Muse).
- Read what is sent to the provider, below.

## Steps

1. Open [**Manage Modules**](/app/modules) and enable the AI assistant module.
2. Open [**Email & Integrations**](/app/integrations) and the **AI Assistant** tab.
3. Choose the **AI Model**.
4. Set the **Daily Spend Cap (USD, 0 = unlimited)**. It starts at $1.00. Residents' questions can use at most half of it, so staff can keep working when that half is spent. Questions from one internet address can use at most half of the residents' part.
5. Enter the **Gemini API Key** or **Meta AI API Key (for Muse Spark models)**.
6. Optional: add **External Websites for AI Search (optional)**. Answers can link to these websites and to your own site. Any other web address is shown as plain text.
7. Select **Verify & Save**.
8. Under **Configure** in [**Manage Modules**](/app/modules), decide on **Public Front Page Ask City Hall** (off at first), the permit checks, and **Read Permit Attachments in AI Review** (off at first).

## What happens next

Staff see **Open Staff Assistant**. It can use only what their permissions allow. Council members, and staff who have no permissions beyond what their user type starts with, get **Ask City Hall** as residents do, if you turned that on. To let a council member ask the staff assistant, give them "Use the Staff Assistant (for Council Members)" in [**Manage Users**](/app/users): their questions then count toward the whole cap, as those of staff do, and not toward the residents' half. A section you hide from the public website is also left out of its answers, except for staff who work with that section. A proposed change shows every value that will be saved and who will see it. It is made only after the person selects **Confirm**. When several are proposed, confirm or cancel each one, starting from the top.

What is sent to Google or Meta: the question and recent messages, the city name and date, the current screen, and the records the assistant looks up to answer. Those records can hold personal information, such as permit or complaint details. A complainant's name is left out for staff without permission to see it. Attachment text is sent only if you turn that on. Check the provider's terms and your city's records and privacy rules.

## How to undo it

Disable the module, or select **Remove Keys**. Information already sent to the provider cannot be taken back.

## If something goes wrong

- "AI API key is not configured": add the key on the **AI Assistant** tab.
- "Daily AI spend limit reached" (the message shows the amount): wait until the next day or raise the cap.
- Residents see "The assistant is not available right now" while staff can still use it: residents' half of the cap is spent, the part for one internet address is spent, or many people are asking at once. Raise the cap if it happens often.
- "Too many requests": one person asked more than 60 questions in five minutes. Wait a few minutes.

## Related

- [Turn modules and features on or off](turn-modules-on-and-off.md)
- [Ask City Hall](ask-city-hall.md)
