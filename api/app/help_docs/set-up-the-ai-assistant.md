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
4. Set the **Daily Spend Cap (USD, 0 = unlimited)**. It starts at $1.00.
5. Enter the **Gemini API Key** or **Meta AI API Key (for Muse Spark models)**.
6. Optional: add **External Websites for AI Search (optional)**.
7. Select **Verify & Save**.
8. Under **Configure** in [**Manage Modules**](/app/modules), decide on **Public Front Page Ask City Hall** (off at first), the permit checks, and **Read Permit Attachments in AI Review** (off at first).

## What happens next

Staff see **Open Staff Assistant**. It can use only what their permissions allow. A section you hide from the public website is also left out of its answers, except for staff who work with that section. A change is made only after the person selects **Confirm**.

What is sent to Google or Meta: the question and recent messages, the city name and date, the current screen, and the records the assistant looks up to answer. Those records can hold personal information, such as permit or complaint details. A complainant's name is left out for staff without permission to see it. Attachment text is sent only if you turn that on. Check the provider's terms and your city's records and privacy rules.

## How to undo it

Disable the module, or select **Remove Keys**. Information already sent to the provider cannot be taken back.

## If something goes wrong

- "AI API key is not configured": add the key on the **AI Assistant** tab.
- "Daily AI spend limit reached" (the message shows the amount): wait until the next day or raise the cap.

## Related

- [Turn modules and features on or off](turn-modules-on-and-off.md)
- [Ask City Hall](ask-city-hall.md)
