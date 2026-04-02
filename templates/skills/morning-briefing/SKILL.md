---
name: morning-briefing
description: When the user asks for a morning briefing or when triggered by cron, provide a summary of today's calendar events and recent important emails.
---

# Morning Briefing

When asked for a morning briefing:

1. Fetch today's calendar events:
   ```bash
   gog calendar events primary --from $(date -u +%Y-%m-%dT00:00:00Z) --to $(date -u +%Y-%m-%dT23:59:59Z)
   ```

2. Fetch recent unread emails (last 12 hours):
   ```bash
   gog gmail search 'is:unread newer_than:12h'
   ```

3. Present a summary:
   - Calendar: list events chronologically with times
   - Email: group by urgency (action needed / FYI / skip)
   - If a meeting is in the next 2 hours, highlight it

Keep the briefing under 10 lines unless there's a lot to report.
