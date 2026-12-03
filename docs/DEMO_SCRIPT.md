# 4-Minute Split-Screen Demo Narration Script

**Screen Layout**
- **Left half**: `claude.ai` (voice or text chat connected via `https://<backend>/mcp?key=<TOKEN>`).
- **Right half**: Shared Calendar web UI (`https://<frontend>` on Vercel, polling every 4 seconds).

---

### 0:00 – 0:35 | Setup & Live Shared Context
**Narration:**
> "This is our shared Google Calendar system for two teammates—User A (`connectwithsne@gmail.com`) and User B (`snehibare@gmail.com`). On the right is the Next.js + FullCalendar UI signed in via Google OAuth; note that the frontend intentionally has no chatbot—all natural-language scheduling happens in Claude on the left via our Railway-hosted MCP endpoint, and the UI updates automatically every 4 seconds."

---

### 0:35 – 1:15 | Act 1: Add Event by Voice (User A)
**User A voice command in Claude.ai:**
> *"Schedule a meeting called 'Architecture Sync' tomorrow from 2:00 PM to 3:00 PM IST on the shared calendar."*

**What happens:**
- Claude calls `create_event` on `/mcp?key=<MCP_TOKEN_USER_A>`.
- Backend checks live Google Calendar events, inserts `"Architecture Sync"` with `extendedProperties.private.creator = connectwithsne@gmail.com`, and logs metadata to MongoDB.
- Within 4 seconds, the **User A (indigo)** badge appears on the 14:00–15:00 IST slot on the right.

---

### 1:15 – 1:55 | Act 2: Edit Event by Voice (User A)
**User A voice command in Claude.ai:**
> *"Rename my 'Architecture Sync' tomorrow to 'Architecture & API Review' and add the description 'Review Railway deployment'."*

**What happens:**
- Claude calls `update_event` (conflict check excludes the event's own ID).
- Google Calendar and MongoDB update, and the Vercel UI refreshes automatically to show `"Architecture & API Review"`.

---

### 1:55 – 2:55 | Act 3: Cross-User Conflict Resolved with Alternative Slot (User B)
**User B voice command in Claude.ai (User B's connector with `MCP_TOKEN_USER_B`):**
> *"Book 'Frontend Walkthrough' tomorrow from 2:30 PM to 3:30 PM IST."*

**What happens:**
- Backend detects a partial overlap (`14:30–15:30` vs `14:00–15:00`) and logs the conflict in MongoDB `conflict_logs`.
- Claude receives the conflict holder (`connectwithsne@gmail.com`, `"Architecture & API Review"`) plus 15-minute aligned free slots inside 09:00–18:00 IST (e.g., `15:00–16:00` and `13:00–14:00`) and asks User B which alternative to book.

**User B follow-up voice command:**
> *"Book the 3:00 PM to 4:00 PM IST slot instead."*

**What happens:**
- Back-to-back (`14:00–15:00` and `15:00–16:00`) is allowed (`a_start < b_end and a_end > b_start` is `false`).
- Event is created with **User B (emerald)** badge and appears right below User A's block in the UI.

---

### 2:55 – 3:30 | Act 4: Manual Conflict & Chip Resolution in the Vercel UI
**Action on the right (Vercel UI):**
1. Click the `15:30–16:30` empty slot (or click **+ New event**), enter `"QA Check-in"`, `15:30–16:30 IST`, and click **Create event**.
2. Backend returns HTTP `409`. The modal stays open and shows the red conflict banner:
   `"Conflicts with snehibare@gmail.com's booking 'Frontend Walkthrough' from ..."`
3. Click the suggested free slot chip (e.g., `16:00 – 17:00`).
4. The modal fills the slot, resubmits, returns `201`, closes, and shows the newly booked block on the calendar.

---

### 3:30 – 4:00 | Act 5: Remove Event by Voice & Wrap-up
**User A voice command in Claude.ai:**
> *"Delete my 'Architecture & API Review' event tomorrow."*

**Action in UI:**
- Also delete `"QA Check-in"` via the UI modal (click event → **Delete** → **Confirm Delete**), and note that User A cannot edit or delete User B's event (shown read-only in the UI).

**Closing narration:**
> "Every change made by voice in Claude or manually in the web app stays synchronized against Google Calendar as the single source of truth, with deterministic UTC conflict enforcement and MongoDB audit logs."
