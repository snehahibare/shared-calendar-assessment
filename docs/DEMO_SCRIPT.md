# 4-Minute Split-Screen Demo Narration Script

**Screen Layout**
- **Left half**: `claude.ai` (voice or text chat connected via `https://shared-calendar-assessment-production-7ab24d48.up.railway.app/mcp?key=<TOKEN>`).
- **Right half**: Shared Calendar web UI (`https://shared-calendar-assessment.vercel.app`, polling `GET /events` every 4 seconds).

---

### 0:00 – 0:30 | Setup & Live Shared Context
**Narration:**
> "This is our shared Google Calendar system for two teammates—User A (`connectwithsne@gmail.com`) and User B (`snehibare@gmail.com`). On the right is the Next.js + FullCalendar UI signed in via Google OAuth; note that the frontend intentionally has no AI chatbot—all natural-language voice scheduling happens in Claude on the left via our Railway-hosted `/mcp` connector, and the web UI stays in sync every 4 seconds."

---

### 0:30 – 0:55 | Act 1: List Events by Voice (User A)
**User A voice command in Claude.ai:**
> *"What events are on our shared calendar for tomorrow?"*

**What happens:**
- Claude invokes `list_events` on `https://shared-calendar-assessment-production-7ab24d48.up.railway.app/mcp?key=<MCP_TOKEN_USER_A>`.
- Backend reads live events from Google Calendar (`SHARED_CALENDAR_ID`) merged with MongoDB creator metadata and returns them in IST (`Asia/Kolkata`).

---

### 0:55 – 1:30 | Act 2: Schedule Event by Voice (User A)
**User A voice command in Claude.ai:**
> *"Schedule 'Architecture Sync' tomorrow from 2:00 PM to 3:00 PM IST on the shared calendar."*

**What happens:**
- Claude calls `create_event` on `/mcp?key=<MCP_TOKEN_USER_A>`.
- Backend checks live Google Calendar events for conflicts, inserts `"Architecture Sync"` with `extendedProperties.private.creator = connectwithsne@gmail.com`, and persists metadata to MongoDB.
- Within 4 seconds, the **User A (indigo)** event block appears at `14:00–15:00` IST on the Vercel UI.

- _Screenshot placeholder:_ `docs/screenshots/week-view.png`

---

### 1:30 – 2:30 | Act 3: Conflict with Alternatives & Book Alternative (User B)
**User B voice command in Claude.ai (User B's connector with `MCP_TOKEN_USER_B`):**
> *"Schedule 'Frontend Walkthrough' tomorrow from 2:30 PM to 3:30 PM IST on the shared calendar."*

**What happens:**
- Backend detects the overlap (`14:30–15:30` vs User A's `14:00–15:00`), logs the conflict in MongoDB `conflict_logs`, and returns the conflict holder (`connectwithsne@gmail.com`, `"Architecture Sync"`) plus 15-minute aligned free slots inside `09:00–18:00` IST (e.g., `15:00–16:00`, `13:00–14:00`, `15:15–16:15`).
- Claude explains the conflict and reads out the suggested free slots.

**User B follow-up voice command (book alternative):**
> *"Book the 3:00 PM to 4:00 PM IST alternative slot instead."*

**What happens:**
- Back-to-back (`14:00–15:00` and `15:00–16:00`) is allowed (`a_start < b_end and a_end > b_start` is `false`).
- `"Frontend Walkthrough"` is created with the **User B (emerald)** badge and appears immediately below User A's block on the right.

- _Screenshot placeholder:_ `docs/screenshots/claude-connector.png`

---

### 2:30 – 3:15 | Act 4: Manual Conflict & Chip Resolution in the Vercel UI
**Action on the right (`https://shared-calendar-assessment.vercel.app`):**
1. Click the `15:30–16:30` slot (or **+ New event**), enter `"QA Check-in"`, `15:30–16:30` IST, and click **Create event**.
2. Backend returns HTTP `409`. The modal stays open with the red conflict banner showing `"Conflicts with snehibare@gmail.com's booking 'Frontend Walkthrough'..."` and clickable 15-minute suggestion chips.
3. Click the `16:00 – 17:00` suggestion chip—the modal updates the range, resubmits, returns `201`, and closes.
4. Click User B's `"Frontend Walkthrough"` event to show that User A sees it as **read-only** (only the creator can edit or delete).

- _Screenshot placeholder:_ `docs/screenshots/conflict-modal.png`

---

### 3:15 – 4:00 | Act 5: Cancel Event by Voice & Wrap-up
**User A voice command in Claude.ai:**
> *"Cancel my 'Architecture Sync' meeting tomorrow."*

**What happens:**
- Claude invokes `delete_event`, removing `"Architecture Sync"` from Google Calendar and marking it deleted in MongoDB.
- Within 4 seconds, `"Architecture Sync"` disappears from `https://shared-calendar-assessment.vercel.app`.
- Clean up `"QA Check-in"` via the UI modal (click event → **Delete** → **Confirm Delete**).

**Closing narration:**
> "Every change made by voice in Claude or manually in the Vercel web app stays synchronized against Google Calendar as the single source of truth, with deterministic UTC conflict enforcement and MongoDB audit logs."

---

### Author Notes (TODO)
- **TODO (Author Notes):** Add any personal talking points, timing adjustments, or live demo reminders here.
