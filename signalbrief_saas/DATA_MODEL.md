# SignalBrief Data Model

## Version: 1.0 | Date: 2026-02-15

---

## Overview

SignalBrief uses Google Sheets as its database. All data is stored in a single spreadsheet: **SignalBrief_DB**

**Sheet URL:** https://docs.google.com/spreadsheets/d/1-8Pwrr2tlEtQxSDxcnayGWUaLRdtmH_9au7_jedi5RI/edit

**Access:**
- Service account: `jerry-bot-289@careful-marker-379718.iam.gserviceaccount.com`
- Permission: Editor
- API: gspread (Python)

---

## Table of Contents

1. [SB_Users](#sb_users)
2. [SB_Subscriptions](#sb_subscriptions)
3. [SB_User_Podcasts](#sb_user_podcasts)
4. [SB_Podcast_Feed](#sb_podcast_feed)
5. [SB_Episode_Index](#sb_episode_index)
6. [SB_Episode_Content](#sb_episode_content)
7. [SB_Send_Log](#sb_send_log)
8. [SB_System_Config](#sb_system_config)
9. [SB_Intake](#sb_intake)
10. [SB_Manage_Requests](#sb_manage_requests)
11. [Form Responses 1](#form-responses-1)
12. [Form Responses 2](#form-responses-2)

---

## SB_Users

**Purpose:** User accounts (subscribers)

**Primary Key:** `user_id`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: user_id | string | YES | Unique user identifier. Format: `u_{12-char-hash}`. Generated from email via MD5. |
| B: email | string | YES | User's email address. Lowercase, trimmed. Used for login and notifications. |
| C: full_name | string | NO | User's display name. May be blank. |
| D: timezone | string | YES | User's timezone. Format: `America/Chicago`. Default: `America/Chicago`. |
| E: delivery_time_local | string | YES | Preferred digest delivery time. Format: `07:30` (24-hour). Default: `07:30`. |
| F: delivery_days | string | YES | When to send digests. Default: `Daily`. Future: `Weekdays`, `Mon,Wed,Fri`. |
| G: status | string | YES | Account status. Values: `active`, `paused`, `canceled`. Synced with subscription status. |
| H: created_at | ISO timestamp | YES | Account creation time. Format: `2026-02-15T20:45:23`. |
| I: updated_at | ISO timestamp | YES | Last update time. Format: `2026-02-15T20:45:23`. |
| J: beta_enabled | boolean | NO | Beta program flag. Values: `true`, `false`, blank. Must be `true` for daily-run processing. |

### Who Writes

- **webhook_server.py**: Creates/updates on Stripe events
- **upsert_user()**: Creates new users, updates existing

### Who Reads

- **intake_processor.py**: Validates user exists, checks tier
- **daily_orchestrator.py**: Finds eligible users (status=active AND beta_enabled=true)
- **manage_processor.py**: Looks up user by email

### Invariants

1. **user_id is unique** - No duplicates allowed
2. **email is unique** - One account per email
3. **status syncs with subscription** - If subscription is active/trialing → user status = active. If subscription is paused/canceled → user status = paused.
4. **created_at never changes** - Preserved across updates
5. **updated_at changes on every update** - Reflects last modification

### Idempotency

**upsert_user(email):**
- If email exists → Updates updated_at, preserves user_id and created_at
- If email does not exist → Creates new row with generated user_id
- Multiple calls with same email → Same user_id returned

### Example Row

```
user_id: u_a1b2c3d4e5f6
email: johnn@quotetexas.com
full_name: Johnn Hudson
timezone: America/Chicago
delivery_time_local: 07:30
delivery_days: Daily
status: active
created_at: 2026-02-15T20:45:23
updated_at: 2026-02-15T21:30:45
beta_enabled: true
```

---

## SB_Subscriptions

**Purpose:** Stripe subscription records

**Primary Key:** `subscription_id`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: subscription_id | string | YES | Stripe subscription ID. Format: `sub_...`. Must be unique. |
| B: user_id | string | YES | FK to SB_Users.user_id. Links subscription to user account. |
| C: stripe_customer_id | string | YES | Stripe customer ID. Format: `cus_...`. Used for billing portal. |
| D: tier | string | YES | Subscription tier. Values: `starter`, `pro`. Determines podcast limit. |
| E: podcast_limit | integer | YES | Max podcasts allowed. Starter=10, Pro=25. |
| F: status | string | YES | Stripe subscription status. Values: `active`, `trialing`, `paused`, `canceled`, `incomplete`. |
| G: current_period_start | ISO timestamp | NO | Billing period start. Format: `2026-02-15T20:45:23`. May be blank if webhook incomplete. |
| H: current_period_end | ISO timestamp | NO | Billing period end. Format: `2026-03-15T20:45:23`. May be blank if webhook incomplete. |
| I: cancel_at_period_end | boolean | YES | Cancellation scheduled. Values: `true`, `false`. |
| J: created_at | ISO timestamp | YES | Subscription creation time. Never changes after initial write. |
| K: updated_at | ISO timestamp | YES | Last update time. Changes on each webhook. |
| L: data_quality_status | string | NO | Data quality flag. Values: blank, `invalid_placeholder_ids`, `duplicate`. |
| M: data_quality_notes | string | NO | Explanation of data quality issues. |

### Who Writes

- **webhook_server.py**: Creates/updates on Stripe events
  - `checkout.session.completed`
  - `customer.subscription.created`
  - `customer.subscription.updated`
  - `customer.subscription.deleted`
- **upsert_subscription()**: Idempotent upsert by subscription_id

### Who Reads

- **intake_processor.py**: Validates subscription is active, checks tier limits
- **stripe_portal.py**: Validates subscription before creating portal
- **manage_processor.py**: Looks up subscription by email

### Invariants

1. **subscription_id is unique** - Primary key, no duplicates
2. **subscription_id format** - Must start with `sub_` (not `sub_test_`)
3. **stripe_customer_id format** - Must start with `cus_` (not `cus_test_`)
4. **user_id must exist in SB_Users** - Foreign key constraint (soft)
5. **status determines user status** - When status changes, user status syncs
6. **created_at never changes** - Preserved across updates
7. **Quarantine rule** - If data_quality_status = `invalid_placeholder_ids` → status must be `paused`

### Idempotency

**upsert_subscription(subscription_id, ...):**
1. Calls `find_row_by_subscription_id(subscription_id)`
2. If found:
   - Updates existing row in-place
   - Preserves created_at
   - Updates updated_at
   - **Result:** No duplicate rows
3. If not found:
   - Appends new row
   - Sets created_at = now
   - Sets updated_at = now

**Guarantees:**
- Multiple webhook deliveries with same subscription_id → Updates same row
- Never creates duplicate rows for same subscription_id
- Safe under webhook retries

### Quarantine System

**Placeholder IDs are quarantined:**

If `stripe_customer_id` starts with `cus_test_` OR `subscription_id` starts with `sub_test_`:
- `status` → `paused`
- `data_quality_status` → `invalid_placeholder_ids`
- `data_quality_notes` → "Placeholder Stripe IDs; must be replaced by live webhook data"

**Portal generation rejects quarantined subscriptions:**
- stripe_portal.py checks data_quality_status
- If `invalid_placeholder_ids` → Raises ValueError
- User cannot access billing portal until real subscription created

### Example Row

```
subscription_id: sub_1T1IyX2Zp719a6TqVOnt9JbE
user_id: u_a1b2c3d4e5f6
stripe_customer_id: cus_RsBtT5uU6vV7wW
tier: starter
podcast_limit: 10
status: active
current_period_start: 2026-02-15T20:45:23
current_period_end: 2026-03-15T20:45:23
cancel_at_period_end: false
created_at: 2026-02-15T20:45:23
updated_at: 2026-02-15T21:00:00
data_quality_status: (blank)
data_quality_notes: (blank)
```

---

## SB_User_Podcasts

**Purpose:** User's subscribed podcast feeds

**Composite Key:** `(user_id, podcast_id)`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: user_id | string | YES | FK to SB_Users.user_id. Owner of subscription. |
| B: podcast_id | string | YES | FK to SB_Podcast_Feed.podcast_id. Which podcast. |
| C: source_url | string | YES | Original URL submitted by user. YouTube channel or RSS feed. |
| D: status | string | YES | Subscription status. Values: `active`, `paused`, `removed`. |
| E: added_at | ISO timestamp | YES | When user subscribed. |
| F: updated_at | ISO timestamp | YES | Last modification time. |
| G: last_episode_processed_at | ISO timestamp | NO | When last episode was processed for this user. |
| H: episode_count | integer | NO | Total episodes processed. Counter. |
| I: notes | string | NO | User notes or tags. |

### Who Writes

- **intake_processor.py**: Creates when processing intake submissions

### Who Reads

- **single_user_real_generator.py**: Fetches user's podcast list for digest generation
- **intake_processor.py**: Checks if user already subscribed (prevent duplicates)

### Invariants

1. **(user_id, podcast_id) is unique** - One subscription per user per podcast
2. **user_id must exist in SB_Users** - Foreign key
3. **podcast_id must exist in SB_Podcast_Feed** - Foreign key
4. **Tier limits enforced** - Count of active podcasts per user must not exceed tier limit

### Example Row

```
user_id: u_a1b2c3d4e5f6
podcast_id: pod_youtube_UCsT0YIqwnpJCM-mx7-gSA4Q
source_url: https://www.youtube.com/@lexfridman
status: active
added_at: 2026-02-15T21:00:00
updated_at: 2026-02-15T21:00:00
last_episode_processed_at: 2026-02-16T07:30:00
episode_count: 5
notes: (blank)
```

---

## SB_Podcast_Feed

**Purpose:** Master catalog of podcast feeds

**Primary Key:** `podcast_id`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: podcast_id | string | YES | Unique podcast identifier. Format: `pod_youtube_{channelid}` or `pod_rss_{hash}`. |
| B: feed_url | string | YES | Canonical feed URL. YouTube channel or RSS feed. |
| C: feed_type | string | YES | Feed source type. Values: `youtube`, `rss`. |
| D: title | string | NO | Podcast title. Extracted from feed metadata. |
| E: description | string | NO | Podcast description. |
| F: author | string | NO | Podcast author/creator. |
| G: status | string | YES | Feed health. Values: `active`, `error`, `paused`. |
| H: created_at | ISO timestamp | YES | When feed was first added. |
| I: updated_at | ISO timestamp | YES | Last metadata update. |

### Who Writes

- **intake_processor.py**: Creates new podcasts when users subscribe

### Who Reads

- **single_user_real_generator.py**: Fetches podcast metadata
- **intake_processor.py**: Checks if podcast exists before creating

### Invariants

1. **podcast_id is unique** - No duplicates
2. **feed_url is canonical** - Normalized URL format
3. **One feed_url per podcast_id** - Deduplication by URL

### Example Row

```
podcast_id: pod_youtube_UCsT0YIqwnpJCM-mx7-gSA4Q
feed_url: https://www.youtube.com/@lexfridman
feed_type: youtube
title: Lex Fridman Podcast
description: Conversations about science, technology, history...
author: Lex Fridman
status: active
created_at: 2026-02-15T21:00:00
updated_at: 2026-02-15T21:00:00
```

---

## SB_Episode_Index

**Purpose:** Episode metadata (deduplication, tracking)

**Primary Key:** `episode_id`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: episode_id | string | YES | Unique episode identifier. Format: `ep_{podcast_id}_{video_id}` or `ep_{hash}`. |
| B: podcast_id | string | YES | FK to SB_Podcast_Feed.podcast_id. Parent podcast. |
| C: title | string | YES | Episode title. |
| D: published_at | ISO timestamp | YES | Original publish date from feed. |
| E: duration_seconds | integer | NO | Episode length in seconds. |
| F: source_url | string | YES | Direct episode URL. YouTube video or RSS enclosure. |
| G: thumbnail_url | string | NO | Episode artwork URL. |
| H: status | string | YES | Processing status. Values: `pending`, `processed`, `error`. |
| I: processed_at | ISO timestamp | NO | When AI processing completed. |
| J: error | string | NO | Error message if processing failed. |
| K: transcript_length | integer | NO | Character count of transcript. |
| L: ai_cost_usd | decimal | NO | AI processing cost for this episode. |
| M: created_at | ISO timestamp | YES | When episode was discovered. |
| N: updated_at | ISO timestamp | YES | Last update time. |
| O: version | integer | YES | Content version number. Increments on reprocessing. |

### Who Writes

- **single_user_real_generator.py**: Creates/updates episodes during digest generation

### Who Reads

- **single_user_real_generator.py**: Checks if episode already processed (deduplication)

### Invariants

1. **episode_id is unique** - Primary key
2. **podcast_id must exist in SB_Podcast_Feed** - Foreign key
3. **Idempotent processing** - If episode_id exists with status=processed → Skip reprocessing
4. **Cost tracking** - ai_cost_usd must be recorded for billing/caps

### Idempotency

**Episode processing:**
1. Check if episode_id exists in SB_Episode_Index
2. If exists AND status=processed:
   - Skip transcript fetch
   - Skip AI summarization
   - Reuse existing SB_Episode_Content
   - **Cost: $0.00**
3. If not exists OR status=error:
   - Fetch transcript (Supadata API)
   - Summarize (Claude API)
   - Write to SB_Episode_Content
   - Update status=processed
   - **Cost: ~$0.10-0.15**

**Guarantees:**
- Same episode never processed twice
- Cost savings through deduplication
- Multiple users can reference same episode without reprocessing

### Example Row

```
episode_id: ep_pod_youtube_UCsT0YIqwnpJCM-mx7-gSA4Q_dQw4w9WgXcQ
podcast_id: pod_youtube_UCsT0YIqwnpJCM-mx7-gSA4Q
title: Episode #412 – Marc Andreessen
published_at: 2026-02-14T10:00:00
duration_seconds: 7800
source_url: https://www.youtube.com/watch?v=dQw4w9WgXcQ
thumbnail_url: https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg
status: processed
processed_at: 2026-02-15T21:05:00
error: (blank)
transcript_length: 45230
ai_cost_usd: 0.12
created_at: 2026-02-15T21:00:00
updated_at: 2026-02-15T21:05:00
version: 1
```

---

## SB_Episode_Content

**Purpose:** AI-generated episode summaries

**Primary Key:** `episode_id`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: episode_id | string | YES | FK to SB_Episode_Index.episode_id. One-to-one relationship. |
| B: episode_overview | text | YES | Grey box summary. High-level overview of episode. |
| C: topics_json | JSON | YES | Array of topics discussed. Format: `["AI safety", "Quantum computing"]`. |
| D: key_points_json | JSON | YES | Array of key discussion points. Bullet format. |
| E: strategic_takeaways_json | JSON | YES | Array of actionable insights. 1-2 sentences each. Blue box in email. |
| F: full_transcript_text | text | NO | Raw transcript. May be archived if >45k chars. |
| G: archive_pointer | string | NO | Path to archive file if transcript too large. Format: `archive/ep_....json`. |
| H: content_version | integer | YES | Version number. Increments on regeneration. |
| I: generated_at | ISO timestamp | YES | When AI processing completed. |
| J: updated_at | ISO timestamp | YES | Last update time. |

### Who Writes

- **single_user_real_generator.py**: Creates episode summaries via Claude API

### Who Reads

- **email_builder.py**: Builds HTML/text emails from summaries
- **daily_orchestrator.py**: Fetches content for email sending

### Invariants

1. **episode_id is unique** - One content record per episode
2. **episode_id must exist in SB_Episode_Index** - Foreign key
3. **JSON fields are valid JSON** - Must parse as arrays
4. **Archive system** - If transcript >45k chars → Write to archive file, store pointer

### Content Format

**episode_overview:** (Grey box in email)
```
This episode explores the intersection of artificial intelligence and human cognition, 
featuring insights from leading AI researcher Dr. Smith on alignment challenges and 
potential solutions for safe AGI development.
```

**topics_json:**
```json
["AI Safety", "AGI Alignment", "Neural Networks", "Ethics in AI"]
```

**key_points_json:**
```json
[
  "Current AI systems lack true understanding of human values",
  "Alignment problem becomes exponentially harder at scale",
  "International cooperation needed for AI governance"
]
```

**strategic_takeaways_json:** (Blue box in email)
```json
[
  "Organizations building AI systems must prioritize interpretability from day one, not as an afterthought.",
  "Investing in AI safety research today is orders of magnitude cheaper than fixing misaligned systems later."
]
```

### Example Row

```
episode_id: ep_pod_youtube_UCsT0YIqwnpJCM-mx7-gSA4Q_dQw4w9WgXcQ
episode_overview: This episode explores...
topics_json: ["AI Safety", "AGI Alignment", ...]
key_points_json: ["Current AI systems lack...", ...]
strategic_takeaways_json: ["Organizations building AI...", ...]
full_transcript_text: [full transcript text or blank if archived]
archive_pointer: archive/ep_pod_youtube_UCsT0YIqwnpJCM-mx7-gSA4Q_dQw4w9WgXcQ.json
content_version: 1
generated_at: 2026-02-15T21:05:00
updated_at: 2026-02-15T21:05:00
```

---

## SB_Send_Log

**Purpose:** Email delivery tracking and idempotency

**Primary Key:** `send_id`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: send_id | string | YES | Unique send identifier. Format: `{user_id}\|{date}\|{type}`. Example: `u_abc123\|2026-02-15\|daily`. |
| B: user_id | string | YES | FK to SB_Users.user_id. Recipient. |
| C: send_date | date | YES | Date of send. Format: `2026-02-15`. |
| D: send_type | string | YES | Type of email. Values: `daily`, `weekly`, `test`. |
| E: email_to | string | YES | Recipient email address. |
| F: episode_ids_csv | string | YES | Comma-separated episode IDs. Format: `ep_...,ep_...,ep_...`. |
| G: email_subject | string | YES | Email subject line. |
| H: email_body_preview | text | NO | First 200 chars of email body. For debugging. |
| I: send_status | string | YES | Delivery status. Values: `generated`, `sent`, `error`. |
| J: email_message_id | string | NO | SMTP message ID. Returned by email server. |
| K: send_error | string | NO | Error message if send failed. |
| L: sent_at | ISO timestamp | NO | When email was actually sent. Blank if status=generated. |
| M: created_at | ISO timestamp | YES | When record was created (during generate phase). |

### Who Writes

- **single_user_real_generator.py**: Creates with status=generated after digest generation
- **daily_orchestrator.py**: Updates status=sent after email delivery
- **email_sender.py**: Sets email_message_id and sent_at

### Who Reads

- **daily_orchestrator.py**: Finds emails with status=generated to send

### Invariants

1. **send_id is unique** - Primary key format ensures one email per user per day per type
2. **Idempotent email sending** - If send_id exists with status=sent → Skip resend
3. **Two-phase delivery** - Generate writes status=generated, Send updates to status=sent
4. **sent_at only set when status=sent** - Blank until actually delivered

### Idempotency

**Email generation:**
```python
send_id = f"{user_id}|{date}|daily"

# Check if already exists
if send_id in SB_Send_Log:
    if send_status == 'sent':
        # Already sent - skip
        return
    elif send_status == 'generated':
        # Generated but not sent - proceed to send phase
        send_email()
else:
    # New send - generate digest
    generate_digest()
    # Write with status='generated'
```

**Guarantees:**
- Same user cannot receive duplicate emails for same day
- If generation completes but email fails → Can retry send without regenerating
- If email already sent → No resend on retry

### Two-Phase Delivery

**Phase 1: Generate (single_user_real_generator.py)**
```
1. Process episodes
2. Build email content
3. Write to SB_Send_Log:
   - send_status = 'generated'
   - email_subject = built subject
   - episode_ids_csv = processed episodes
   - sent_at = blank
```

**Phase 2: Send (daily_orchestrator.py)**
```
1. Query SB_Send_Log WHERE send_status='generated'
2. For each:
   - Fetch episode content
   - Build HTML email
   - Send via SMTP
   - Update:
     - send_status = 'sent'
     - sent_at = now
     - email_message_id = SMTP response
```

**Benefit:** If email fails, can retry send without reprocessing AI (saves cost)

### Example Row

```
send_id: u_a1b2c3d4e5f6|2026-02-15|daily
user_id: u_a1b2c3d4e5f6
send_date: 2026-02-15
send_type: daily
email_to: johnn@quotetexas.com
episode_ids_csv: ep_pod_youtube_..._abc123,ep_pod_youtube_..._def456
email_subject: Your SignalBrief Digest - Feb 15, 2026
email_body_preview: Hi Johnn! Here are today's insights from your podcasts...
send_status: sent
email_message_id: <abc123def456@gmail.com>
send_error: (blank)
sent_at: 2026-02-15T07:30:00
created_at: 2026-02-15T07:28:00
```

---

## SB_System_Config

**Purpose:** Application configuration key-value store

**Primary Key:** `config_key`

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: config_key | string | YES | Configuration parameter name. |
| B: config_value | string | YES | Parameter value. |
| C: description | string | NO | Human-readable explanation. |
| D: value_type | string | NO | Data type hint. Values: `string`, `integer`, `decimal`, `boolean`. |
| E: updated_at | ISO timestamp | NO | Last update time. |
| F: notes | string | NO | Additional context or constraints. |

### Who Writes

- **Manual updates** via Google Sheets UI

### Who Reads

- **get_tier_from_price_id()**: Maps Stripe price IDs to tiers
- **daily_orchestrator.py**: Reads cost caps

### Key Configurations

| Key | Value | Description |
|-----|-------|-------------|
| STRIPE_PRICE_STARTER | price_... | Stripe price ID for Starter tier ($15/mo) |
| STRIPE_PRICE_PRO | price_... | Stripe price ID for Pro tier ($25/mo) |
| GLOBAL_COST_CAP | 5.00 | Max daily AI spend across all users (USD) |
| PER_USER_COST_CAP | 0.50 | Max AI spend per user per run (USD) |
| MAX_EPISODES_PER_USER | 2 | Max episodes to process per user per day |
| SYSTEM_VERSION | 1.0 | Current system version |

### Invariants

1. **config_key is unique** - No duplicate keys
2. **Stripe price IDs must match live prices** - If changed in Stripe, update here

### Example Rows

```
config_key: STRIPE_PRICE_STARTER
config_value: price_1PpQq2eZvKYlo2CAbCdEfGh
description: Stripe price ID for Starter tier ($15/month)
value_type: string
updated_at: 2026-02-14T19:00:00
notes: Live mode price ID

config_key: GLOBAL_COST_CAP
config_value: 5.00
description: Maximum daily AI spend in USD
value_type: decimal
updated_at: 2026-02-15T10:00:00
notes: Safety limit to prevent runaway costs
```

---

## SB_Intake

**Purpose:** Pending podcast submissions from users

**Primary Key:** None (processed sequentially)

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: submitted_at | ISO timestamp | YES | When form was submitted. Copied from form timestamp. |
| B: email | string | YES | User's email. Used to look up user_id. |
| C: timezone | string | YES | User's timezone. Stored in SB_Users if account created. |
| D: delivery_time_local | string | YES | Preferred delivery time. Stored in SB_Users. |
| E: podcast_urls_raw | text | YES | Raw podcast URLs. One per line. Parsed during processing. |
| F: intake_status | string | NO | Processing status. Values: blank, `accepted`, `rejected`. |
| G: intake_error | string | NO | Error message if rejected. |
| H: processed_at | ISO timestamp | NO | When processing completed. |

### Who Writes

- **sync_intake_form.py**: Copies rows from "Form Responses 1"

### Who Reads

- **intake_processor.py**: Processes pending submissions (intake_status blank)

### Processing Flow

**intake_processor.py logic:**

```
For each row WHERE intake_status is blank:
1. Normalize email (lowercase, trim)
2. Look up user_id from SB_Users
   - If not found → reject (no account)
3. Look up subscription from SB_Subscriptions
   - If not active/trialing → reject (no active sub)
4. Check tier limit
   - Count existing podcasts in SB_User_Podcasts
   - If at limit → reject (tier limit)
5. Parse podcast_urls_raw (split by newline)
6. For each URL:
   - Validate format (YouTube channel or RSS)
   - Create podcast_id
   - Add to SB_Podcast_Feed (if not exists)
   - Add to SB_User_Podcasts (if not already subscribed)
7. Update row:
   - intake_status = 'accepted' or 'rejected'
   - processed_at = now
   - intake_error = (if rejected)
```

### Invariants

1. **Email must exist in SB_Users** - User account required
2. **User must have active subscription** - Subscription validation
3. **Tier limits enforced** - Cannot exceed podcast_limit
4. **Once processed, never reprocessed** - intake_status prevents duplicates

### Example Row (Before Processing)

```
submitted_at: 2026-02-15T21:00:00
email: johnn@quotetexas.com
timezone: America/Chicago
delivery_time_local: 07:30
podcast_urls_raw: https://www.youtube.com/@lexfridman
https://www.youtube.com/@hubermanlab
intake_status: (blank)
intake_error: (blank)
processed_at: (blank)
```

### Example Row (After Processing)

```
submitted_at: 2026-02-15T21:00:00
email: johnn@quotetexas.com
timezone: America/Chicago
delivery_time_local: 07:30
podcast_urls_raw: https://www.youtube.com/@lexfridman
https://www.youtube.com/@hubermanlab
intake_status: accepted
intake_error: (blank)
processed_at: 2026-02-15T21:05:00
```

---

## SB_Manage_Requests

**Purpose:** Subscription management requests (portal link delivery)

**Primary Key:** None (processed sequentially)

### Columns

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| A: submitted_at | ISO timestamp | YES | When form was submitted. |
| B: email | string | YES | User's email. Used to look up subscription. |
| C: request_type | string | YES | What user wants. Values: `Cancel subscription`, `Update payment method`, `Change plan`. |
| D: notes | string | NO | Optional user message. |
| E: status | string | NO | Processing status. Values: blank, `sent`, `rejected`, `error`. |
| F: processed_at | ISO timestamp | NO | When processing completed. |
| G: error | string | NO | Error message if rejected/error. |

### Who Writes

- **sync_manage_requests.py**: Copies rows from "Form Responses 2"

### Who Reads

- **manage_processor.py**: Processes pending requests (status blank)

### Processing Flow

**manage_processor.py logic:**

```
For each row WHERE status is blank:
1. Normalize email (lowercase, trim)
2. Look up subscription in SB_Subscriptions
   - Match email via SB_Users.user_id
   - Check status in ['active', 'trialing']
   - Check data_quality_status != 'invalid_placeholder_ids'
   - Validate stripe_customer_id matches ^cus_
3. If no valid subscription:
   - status = 'rejected'
   - error = "No active/trialing subscription found"
   - STOP
4. If invalid stripe_customer_id:
   - status = 'rejected'
   - error = "Invalid stripe_customer_id format"
   - STOP
5. Create Stripe billing portal session
   - stripe.billing_portal.Session.create(customer=stripe_customer_id)
   - Returns portal URL (expires in 30 min)
6. Send email with portal link
   - Subject: "Sigbrf — Manage Your Subscription"
   - Body: HTML with button linking to portal
7. Update row:
   - status = 'sent'
   - processed_at = now
```

### Invariants

1. **Email must have active subscription** - Subscription validation
2. **Stripe customer ID must be valid** - Format check (^cus_)
3. **Quarantined subscriptions rejected** - data_quality_status check
4. **Once processed, never reprocessed** - status prevents duplicates
5. **Portal links expire in 30 minutes** - Stripe security

### Idempotency

**manage_processor.py:**
- If status is blank → Process request
- If status is sent → Skip (already processed)
- If status is rejected → Skip (already processed)
- If status is error → Skip (already processed)

**Guarantees:**
- User can submit multiple requests (each gets new portal link)
- Same request never processed twice
- Portal generation is safe to retry (creates new session each time)

### Example Row (Before Processing)

```
submitted_at: 2026-02-15T21:10:00
email: johnn@quotetexas.com
request_type: Update payment method
notes: Credit card expiring soon
status: (blank)
processed_at: (blank)
error: (blank)
```

### Example Row (After Processing - Success)

```
submitted_at: 2026-02-15T21:10:00
email: johnn@quotetexas.com
request_type: Update payment method
notes: Credit card expiring soon
status: sent
processed_at: 2026-02-15T21:15:00
error: (blank)
```

### Example Row (After Processing - Rejected)

```
submitted_at: 2026-02-15T21:10:00
email: user@example.com
request_type: Cancel subscription
notes: (blank)
status: rejected
processed_at: 2026-02-15T21:15:00
error: No active/trialing subscription found for: user@example.com
```

---

## Form Responses 1

**Purpose:** Raw intake form submissions (Google Forms)

**Primary Key:** None (append-only log)

### Columns

| Column | Type | Description |
|--------|------|-------------|
| A: Timestamp | timestamp | Auto-generated by Google Forms |
| B: First Name | string | Optional field in form (not used by sync) |
| C: Email | string | User's email address |
| D: Timezone | string | Selected timezone |
| E: Delivery time | string | Selected delivery time |
| F: Podcast URL | text | Podcast URLs (paragraph field, one per line) |
| G: synced_at | ISO timestamp | Added by sync_intake_form.py for idempotency |

### Who Writes

- **Google Forms**: Auto-writes on form submission
- **sync_intake_form.py**: Adds synced_at column

### Who Reads

- **sync_intake_form.py**: Reads unsynced rows (synced_at blank)

### Sync Process

**sync_intake_form.py:**
1. Read all rows
2. Filter: synced_at is blank
3. For each row:
   - Map to SB_Intake schema
   - Append to SB_Intake
   - Write current timestamp to synced_at column
4. Result: Row marked as synced, never synced again

### Invariants

1. **synced_at prevents duplicates** - Once set, row is skipped
2. **Append-only** - Old rows never deleted (audit trail)

---

## Form Responses 2

**Purpose:** Raw manage request submissions (Google Forms)

**Primary Key:** None (append-only log)

### Columns

| Column | Type | Description |
|--------|------|-------------|
| A: Timestamp | timestamp | Auto-generated by Google Forms |
| B: Email | string | User's email address |
| C: Reuest Type | string | Request type (note: typo in form) |
| D: Notes | text | Optional notes from user |
| E: synced_at | ISO timestamp | Added by sync_manage_requests.py for idempotency |

### Who Writes

- **Google Forms**: Auto-writes on form submission
- **sync_manage_requests.py**: Adds synced_at column

### Who Reads

- **sync_manage_requests.py**: Reads unsynced rows (synced_at blank)

### Sync Process

**sync_manage_requests.py:**
1. Read all rows
2. Filter: synced_at is blank
3. For each row:
   - Map to SB_Manage_Requests schema
   - Handle typo: "Reuest Type" → "Request Type"
   - Append to SB_Manage_Requests
   - Write current timestamp to synced_at column
4. Result: Row marked as synced, never synced again

### Invariants

1. **synced_at prevents duplicates** - Once set, row is skipped
2. **Append-only** - Old rows never deleted (audit trail)
3. **Typo handled** - "Reuest Type" mapped correctly

---

## Data Flow Summary

### Write Path (Stripe → Database)

```
Stripe Event
    ↓
webhook_server.py
    ↓
upsert_user() → SB_Users
upsert_subscription() → SB_Subscriptions
```

### Write Path (Forms → Database)

```
Google Form
    ↓
Form Responses 1/2
    ↓
sync_intake_form.py / sync_manage_requests.py
    ↓
SB_Intake / SB_Manage_Requests
```

### Read Path (Digest Generation)

```
daily_orchestrator.py
    ↓
Get eligible users from SB_Users
    ↓
single_user_real_generator.py
    ↓
Read SB_User_Podcasts, SB_Podcast_Feed
    ↓
Check SB_Episode_Index (dedup)
    ↓
Fetch transcripts (Supadata API)
    ↓
Summarize (Claude API)
    ↓
Write SB_Episode_Index, SB_Episode_Content
    ↓
Write SB_Send_Log (status=generated)
```

### Read Path (Email Sending)

```
daily_orchestrator.py
    ↓
Query SB_Send_Log (status=generated)
    ↓
Read SB_Episode_Content
    ↓
email_builder.py → Build HTML/text
    ↓
email_sender.py → Send via SMTP
    ↓
Update SB_Send_Log (status=sent)
```

---

## Consistency Guarantees

### Cross-Table Consistency

1. **User ↔ Subscription**
   - When subscription status changes → User status syncs
   - When subscription created → User created if not exists

2. **User ↔ Intake**
   - Intake rejected if user doesn't exist
   - Intake rejected if subscription not active

3. **Episode ↔ Content**
   - One-to-one relationship (same episode_id)
   - Episode must exist before content created

4. **Send_Log ↔ Episodes**
   - episode_ids_csv references must exist in SB_Episode_Index

### Idempotency Guarantees

**Stripe webhooks:**
- Multiple deliveries of same event → Same row updated (no duplicates)
- Key: subscription_id (primary key)

**Form syncing:**
- Multiple sync runs → Each row synced only once
- Key: synced_at column (idempotency flag)

**Email sending:**
- Multiple send attempts → Email sent only once per day
- Key: send_id format (user_id|date|type)

**Episode processing:**
- Same episode discovered by multiple users → Processed once
- Key: episode_id (primary key) + status=processed flag

---

**Last Updated:** 2026-02-15  
**Schema Version:** 1.0  
**Maintainer:** Johnn Hudson
