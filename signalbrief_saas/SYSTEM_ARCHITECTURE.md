# SignalBrief System Architecture

## Version: 1.0 | Date: 2026-02-15

---

## High-Level Overview

SignalBrief is a multi-user podcast intelligence SaaS platform that:
1. Accepts Stripe payments for subscription tiers (Starter/Pro)
2. Allows users to submit podcast URLs via Google Forms
3. Processes podcast episodes using AI (Supadata + Claude)
4. Generates daily email digests with strategic insights
5. Provides subscription management via Stripe Billing Portal

**Technology Stack:**
- Backend: Python 3.14
- Database: Google Sheets (via gspread)
- Payment: Stripe (Live mode)
- AI: Claude Sonnet 4 (Anthropic), Supadata (transcript extraction)
- Email: Gmail SMTP
- Webhook ingress: ngrok → localhost:4242

---

## System Components

```
┌─────────────────────────────────────────────────────────────────┐
│                        STRIPE (Live Mode)                        │
│  - Checkout Sessions (Payment Links)                             │
│  - Customer Management                                           │
│  - Subscription Management                                       │
│  - Billing Portal                                                │
└────────────────┬─────────────────────────────────────────────────┘
                 │ Webhooks (HTTPS)
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                            NGROK                                 │
│  https://gabriel-interlinear-uncasually.ngrok-free.dev/webhook  │
│  (Tunnels to localhost:4242)                                    │
└────────────────┬─────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                     WEBHOOK SERVER (Python)                      │
│  File: webhook_server.py                                         │
│  Port: 4242                                                      │
│  Process: Background daemon (nohup)                              │
│  Log: /tmp/webhook_idempotent.log                               │
│                                                                  │
│  Handles:                                                        │
│  - checkout.session.completed                                   │
│  - customer.subscription.created                                │
│  - customer.subscription.updated                                │
│  - customer.subscription.deleted                                │
└────────────────┬─────────────────────────────────────────────────┘
                 │ Writes to
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                    GOOGLE SHEETS (Database)                      │
│  Sheet: SignalBrief_DB                                           │
│  URL: https://docs.google.com/spreadsheets/d/                   │
│       1-8Pwrr2tlEtQxSDxcnayGWUaLRdtmH_9au7_jedi5RI/edit         │
│                                                                  │
│  Tables:                                                         │
│  - SB_Users (user accounts)                                     │
│  - SB_Subscriptions (stripe subscriptions)                      │
│  - SB_User_Podcasts (user podcast feeds)                        │
│  - SB_Podcast_Feed (master podcast catalog)                     │
│  - SB_Episode_Index (episode metadata)                          │
│  - SB_Episode_Content (AI-generated summaries)                  │
│  - SB_Send_Log (email delivery tracking)                        │
│  - SB_System_Config (app configuration)                         │
│  - SB_Intake (pending podcast submissions)                      │
│  - SB_Manage_Requests (subscription mgmt requests)              │
│  - Form Responses 1 (intake form submissions)                   │
│  - Form Responses 2 (manage form submissions)                   │
└────────────────┬─────────────────────────────────────────────────┘
                 │ Read by
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                      BACKEND SCRIPTS (Python)                    │
│                                                                  │
│  main.py                   - CLI entry point                     │
│  daily_orchestrator.py     - Cron job orchestrator             │
│  intake_processor.py       - Process podcast submissions        │
│  sync_intake_form.py       - Sync Form Responses 1 → SB_Intake │
│  sync_manage_requests.py   - Sync Form Responses 2 → SB_Manage │
│  manage_processor.py       - Send billing portal links          │
│  single_user_real_generator.py - Generate user digests         │
│  email_builder.py          - HTML email generation              │
│  email_sender.py           - SMTP email delivery                │
│  stripe_portal.py          - Billing portal creation            │
│  stripe_checkout.py        - Checkout session creation          │
└────────────────┬─────────────────────────────────────────────────┘
                 │ Calls
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                      EXTERNAL APIS                               │
│                                                                  │
│  Supadata API - YouTube transcript extraction                   │
│    - Cost: $0.035 per video                                     │
│    - Rate limit: 60 req/min                                     │
│                                                                  │
│  Claude API (Anthropic) - AI summarization                      │
│    - Model: claude-sonnet-4-20250929                            │
│    - Cost: $3/M input, $15/M output tokens                      │
│                                                                  │
│  Stripe API - Payment processing                                │
│    - Mode: Live (sk_live_...)                                   │
│    - Products: Starter ($15), Pro ($25)                         │
│                                                                  │
│  Gmail SMTP - Email delivery                                    │
│    - From: qtbotjerry@gmail.com                                 │
│    - App password authentication                                │
└─────────────────────────────────────────────────────────────────┘
```

---

## Data Flow: Stripe → Webhook → Sheets

### Flow 1: User Completes Checkout

```
1. User clicks payment link on sigbrf.com
   ├─ Starter: https://buy.stripe.com/00weV66Cd0Naedm959fbq02
   └─ Pro: https://buy.stripe.com/00wbIUf8JdzWglu6X1fbq01

2. Stripe creates Customer + Subscription
   ├─ customer_id: cus_...
   ├─ subscription_id: sub_...
   └─ status: active/trialing

3. Stripe sends webhook: checkout.session.completed
   └─ POST https://gabriel-interlinear-uncasually.ngrok-free.dev/webhook

4. Webhook server receives event
   ├─ Resolves customer email (3-step fallback)
   │  ├─ Try session.customer_email
   │  ├─ Try Customer.retrieve(customer_id).email
   │  └─ Try Subscription.retrieve(sub_id, expand=['customer']).customer.email
   │
   ├─ Creates/updates SB_Users
   │  └─ user_id = u_{hash(email)}
   │
   └─ Creates/updates SB_Subscriptions (idempotent)
      ├─ subscription_id (PRIMARY KEY)
      ├─ user_id (FK to SB_Users)
      ├─ stripe_customer_id
      ├─ tier (starter/pro)
      ├─ status (active/trialing/paused/canceled)
      └─ current_period_start/end

5. User receives confirmation email from Stripe
   └─ Redirects to https://sigbrf.com/success.html
```

### Flow 2: Subscription Updated/Canceled

```
1. User opens Billing Portal
   └─ Via manage form or direct link

2. User changes subscription
   ├─ Update payment method
   ├─ Change plan (Starter ↔ Pro)
   └─ Cancel subscription

3. Stripe sends webhook: customer.subscription.updated
   └─ POST to webhook server

4. Webhook server updates SB_Subscriptions
   ├─ Finds existing row by subscription_id
   ├─ Updates status, tier, period dates
   └─ Preserves created_at, updates updated_at

5. SB_Users.status synced based on subscription status
   ├─ active/trialing → user status = active
   └─ paused/canceled → user status = paused
```

---

## Data Flow: Intake → Sync → Process

### Flow 3: User Submits Podcasts

```
1. User fills intake form
   └─ https://docs.google.com/forms/d/.../viewform
   
2. Google Forms writes to "Form Responses 1" sheet
   ├─ Columns: Timestamp, First Name, Email, Timezone, Delivery time, Podcast URL
   └─ Raw webhook data (not yet normalized)

3. Daily-run OR manual sync
   └─ python main.py --sync-intake-form

4. sync_intake_form.py processes responses
   ├─ Reads "Form Responses 1"
   ├─ Maps to SB_Intake schema
   │  ├─ submitted_at = Timestamp
   │  ├─ email = Email
   │  ├─ timezone = Timezone
   │  ├─ delivery_time_local = Delivery time
   │  └─ podcast_urls_raw = Podcast URL
   ├─ Marks row as synced (synced_at column)
   └─ Appends to SB_Intake

5. intake_processor.py processes submissions
   └─ python main.py --process-intake --limit 50
   
   For each SB_Intake row (status blank):
   ├─ Normalize email (lowercase, trim)
   ├─ Look up user_id from SB_Users
   ├─ Validate subscription is active
   ├─ Check tier limits (Starter=10, Pro=25)
   ├─ Parse podcast_urls_raw (one per line)
   │
   ├─ For each URL:
   │  ├─ Validate format (YouTube or RSS)
   │  ├─ Add to SB_User_Podcasts
   │  └─ Add to SB_Podcast_Feed (if not exists)
   │
   └─ Update SB_Intake:
      ├─ intake_status = accepted/rejected
      ├─ processed_at = now
      └─ intake_error = (if any)
```

---

## Data Flow: Generate → Send

### Flow 4: Daily Digest Generation

```
1. Cron triggers daily-run (6:30 AM Central)
   └─ python main.py --daily-run

2. daily_orchestrator.py orchestrates steps:

   STEP 0A: Sync intake form
   └─ sync_intake_form(dry_run=False)

   STEP 0B: Sync manage requests
   └─ sync_manage_requests(limit=50, dry_run=False)

   STEP 1: Process intake
   └─ process_intake(limit=50)

   STEP 2: Get eligible users
   ├─ Query SB_Users WHERE status=active AND beta_enabled=true
   └─ Returns list of user_id + email

   STEP 3: Generate digests
   For each eligible user:
   ├─ Call single_user_real_generator.generate_for_user_real()
   │  ├─ Get user's podcasts from SB_User_Podcasts
   │  ├─ Fetch latest episodes (limit=2, max_cost=$0.50)
   │  │  ├─ Check if already processed (SB_Episode_Index)
   │  │  ├─ Fetch transcript via Supadata API
   │  │  ├─ Summarize via Claude API
   │  │  └─ Store in SB_Episode_Index + SB_Episode_Content
   │  │
   │  ├─ Build email HTML/text
   │  ├─ Write to SB_Send_Log (status=generated)
   │  └─ Return (success, send_id, episode_count, cost)
   │
   ├─ Check cost caps
   │  ├─ Global: $5.00 per day
   │  └─ Per-user: $0.50 per run
   └─ Break if caps exceeded

   STEP 4: Send generated emails
   ├─ Query SB_Send_Log WHERE send_status=generated
   ├─ For each:
   │  ├─ Fetch episode content from SB_Episode_Content
   │  ├─ Build HTML email via email_builder.py
   │  ├─ Send via email_sender.py (Gmail SMTP)
   │  └─ Update SB_Send_Log: send_status=sent, sent_at=now
   └─ Return sent_count

3. Cost logging
   └─ Append to /Users/jerry/logs/ai_cost_production.log
```

---

## Data Flow: Manage Subscription

### Flow 5: User Requests Management Link

```
1. User visits https://sigbrf.com/manage.html
   └─ Clicks "Request Management Link"

2. Google Form opens
   └─ https://docs.google.com/forms/d/.../viewform

3. User submits:
   ├─ Email
   ├─ Request type (Cancel/Update/Change)
   └─ Notes (optional)

4. Google Forms writes to "Form Responses 2"
   └─ Columns: Timestamp, Email, Request Type, Notes

5. Daily-run OR manual sync
   └─ python main.py --sync-manage-requests --limit 50

6. sync_manage_requests.py processes
   ├─ Reads "Form Responses 2"
   ├─ Maps to SB_Manage_Requests
   ├─ Marks row as synced (synced_at column)
   └─ Appends to SB_Manage_Requests

7. manage_processor.py processes requests
   └─ python main.py --process-manage-requests --limit 25
   
   For each SB_Manage_Requests row (status blank):
   ├─ Normalize email
   ├─ Look up subscription in SB_Subscriptions
   │  ├─ Check status in [active, trialing]
   │  ├─ Validate stripe_customer_id format (^cus_)
   │  └─ Reject if data_quality_status=invalid_placeholder_ids
   │
   ├─ Call stripe.billing_portal.Session.create()
   │  └─ Returns portal URL (expires in 30 min)
   │
   ├─ Send email with portal link
   │  ├─ Subject: "Sigbrf — Manage Your Subscription"
   │  └─ Body: HTML with button to portal
   │
   └─ Update SB_Manage_Requests:
      ├─ status = sent/rejected/error
      ├─ processed_at = now
      └─ error = (if any)
```

---

## Module Locations

### Entry Points

**main.py** (CLI)
- Location: `/Users/jerry/.openclaw/workspace/signalbrief_saas/main.py`
- Purpose: Command-line interface for all operations
- Commands:
  - `--sync-intake-form`
  - `--sync-manage-requests`
  - `--process-intake`
  - `--process-manage-requests`
  - `--daily-run`
  - `--run-user <email> --generate-only --allow-processing`
  - `--send-email` (with --run-user)
  - `--dry-run` (test mode)

**webhook_server.py** (Daemon)
- Location: `/Users/jerry/.openclaw/workspace/signalbrief_saas/webhook_server.py`
- Purpose: Stripe webhook receiver (always running)
- Port: 4242
- Log: `/tmp/webhook_idempotent.log`
- Process: Background (nohup)

### Core Modules

**daily_orchestrator.py**
- Purpose: Cron job orchestrator
- Schedule: Daily 6:30 AM Central (5:30 AM PST = `30 5 * * *`)
- Steps: Sync forms → Process intake → Generate → Send
- Safety caps: $5 global, $0.50 per-user, 2 episodes max

**intake_processor.py**
- Purpose: Process podcast submissions from SB_Intake
- Validates subscriptions, tier limits
- Adds to SB_User_Podcasts + SB_Podcast_Feed
- Updates intake_status (accepted/rejected)

**sync_intake_form.py**
- Purpose: Sync "Form Responses 1" → SB_Intake
- Idempotent (uses synced_at column)
- Maps form fields to normalized schema

**sync_manage_requests.py**
- Purpose: Sync "Form Responses 2" → SB_Manage_Requests
- Idempotent (uses synced_at column)
- Handles typo in form ("Reuest Type" vs "Request Type")

**manage_processor.py**
- Purpose: Process subscription management requests
- Creates Stripe billing portal sessions
- Sends portal links via email
- Validates subscription status + customer_id format

**single_user_real_generator.py**
- Purpose: Generate digest for one user
- Fetches episodes → Transcripts → AI summaries
- Writes to SB_Episode_Index + SB_Episode_Content
- Writes to SB_Send_Log (status=generated)
- Tracks AI costs (Supadata + Claude)

**email_builder.py**
- Purpose: Build HTML/text email bodies
- Grey box: Episode Overview
- Blue box: Strategic Takeaways
- Includes episode links

**email_sender.py**
- Purpose: Send emails via Gmail SMTP
- Server: smtp.gmail.com:587
- Auth: App password (qtbotjerry@gmail.com)

**stripe_portal.py**
- Purpose: Create Stripe billing portal sessions
- Validates subscription status + customer_id
- Rejects quarantined/placeholder subscriptions
- Returns portal URL (30 min expiry)

### Helper Modules

**signalbrief_config.py**
- Purpose: Configuration (sheet URL, flags)
- Contains: SIGNALBRIEF_SHEET_URL, SIGNALBRIEF_ENABLED, EMAIL_ENABLED

**.env**
- Purpose: Environment secrets
- Contains: Stripe keys, API keys, Gmail credentials
- **CRITICAL:** Never commit to git

**cleanup_duplicate_subscriptions.py**
- Purpose: One-time cleanup script
- Finds duplicate subscription_ids
- Marks later duplicates (status=paused, data_quality_status=duplicate)

---

## Configuration Files

### .env (Environment Variables)
```
STRIPE_MODE=live
STRIPE_SECRET_KEY=sk_live_...
STRIPE_WEBHOOK_SECRET=whsec_...
SUPADATA_API_KEY=sd_...
CLAUDE_API_KEY=sk-ant-api03-...
GMAIL_EMAIL=qtbotjerry@gmail.com
GMAIL_APP_PASSWORD=...
RECIPIENT_EMAIL=johnn@quotetexas.com
```

### signalbrief_config.py
```python
SIGNALBRIEF_SHEET_URL = 'https://docs.google.com/spreadsheets/d/1-8Pwrr2tlEtQxSDxcnayGWUaLRdtmH_9au7_jedi5RI/edit'
SIGNALBRIEF_ENABLED = True
EMAIL_ENABLED = True
```

### SB_System_Config (Google Sheets)
- STRIPE_PRICE_STARTER = price_...
- STRIPE_PRICE_PRO = price_...
- GLOBAL_COST_CAP = 5.00
- PER_USER_COST_CAP = 0.50
- MAX_EPISODES_PER_USER = 2

---

## Security & Access

### Google Sheets API
- Service account: `jerry-bot-289@careful-marker-379718.iam.gserviceaccount.com`
- Credentials: `/Users/jerry/google_credentials.json`
- Scopes: `https://www.googleapis.com/auth/spreadsheets`
- Access: Editor on SignalBrief_DB

### Stripe API
- Mode: Live (production)
- Secret key: sk_live_... (in .env)
- Webhook secret: whsec_... (in .env)
- Products configured in Stripe Dashboard

### Gmail SMTP
- Account: qtbotjerry@gmail.com
- Authentication: App password (not regular password)
- 2FA: Enabled on Gmail account

### ngrok
- Auth token: Configured via `ngrok config add-authtoken`
- Public URL: https://gabriel-interlinear-uncasually.ngrok-free.dev
- Target: http://localhost:4242/webhook

---

## Deployment Environment

**Location:** `/Users/jerry/.openclaw/workspace/signalbrief_saas/`

**Python:** 3.14 (Homebrew)
- Path: `/opt/homebrew/Cellar/python@3.14/3.14.3_1/Frameworks/Python.framework/Versions/3.14/Resources/Python.app/Contents/MacOS/Python`

**Dependencies:**
- gspread (Google Sheets)
- stripe (Stripe API)
- anthropic (Claude API)
- requests (HTTP)
- python-dotenv (Environment variables)

**Logs:**
- Webhook: `/tmp/webhook_idempotent.log`
- AI cost tracking: `/Users/jerry/logs/ai_cost_production.log`

**Process Management:**
- Webhook server: nohup background process
- ngrok: Background process
- Daily-run: Cron job (not yet installed for beta)

---

## Version History

**v1.0 - 2026-02-15**
- Initial production deployment
- Live Stripe integration
- Webhook server with idempotent upsert
- Intake + manage form syncing
- Daily orchestrator (not yet scheduled)
- Beta gating enabled

---

**Last Updated:** 2026-02-15  
**Maintainer:** Johnn Hudson (johnn@quotetexas.com)  
**Support:** OpenClaw AI Assistant (Jerry)
