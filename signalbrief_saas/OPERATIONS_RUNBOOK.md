# SignalBrief Operations Runbook

## Version: 1.0 | Date: 2026-02-15

---

## Table of Contents

1. [System Health Checks](#system-health-checks)
2. [Restart Procedures](#restart-procedures)
3. [Verification & Testing](#verification--testing)
4. [Manual Operations](#manual-operations)
5. [Emergency Procedures](#emergency-procedures)
6. [Key Rotation](#key-rotation)
7. [Troubleshooting](#troubleshooting)
8. [Monitoring](#monitoring)

---

## System Health Checks

### Quick Health Check

```bash
# 1. Check webhook server
ps aux | grep webhook_server.py | grep -v grep
# Expected: 1 process running

# 2. Check ngrok
ps aux | grep ngrok | grep -v grep
# Expected: 1 process running

# 3. Test webhook endpoint
curl -s http://localhost:4242/webhook -X POST -d '{"test":true}' -H "Content-Type: application/json"
# Expected: {"error": "Invalid signature"} (shows server responding)

# 4. Check webhook logs
tail -20 /tmp/webhook_idempotent.log
# Expected: No recent errors

# 5. Check ngrok status
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys, json; print(json.load(sys.stdin)['tunnels'][0]['public_url'])"
# Expected: https://...ngrok-free.dev
```

### Full Health Check

```bash
cd /Users/jerry/.openclaw/workspace/signalbrief_saas

# Test dry-run (no API calls, no writes)
python3 main.py --dry-run

# Check system config
python3 << 'EOF'
import gspread
from google.oauth2.service_account import Credentials
from signalbrief_config import SIGNALBRIEF_SHEET_URL

creds = Credentials.from_service_account_file(
    '/Users/jerry/google_credentials.json',
    scopes=['https://www.googleapis.com/auth/spreadsheets']
)
client = gspread.authorize(creds)
spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
config_sheet = spreadsheet.worksheet('SB_System_Config')
config = config_sheet.get_all_values()
print(f"✓ Connected to SignalBrief_DB")
print(f"  Config entries: {len(config) - 1}")
EOF
```

---

## Restart Procedures

### Restart Webhook Server

**When to restart:**
- After code changes to webhook_server.py
- If webhook server crashes
- After updating .env file
- Webhook not responding

**NEW: Persistent Webhook Scripts (Survives SSH Disconnect)**

**Stop webhook:**
```bash
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
./stop_webhook.sh
```

**Start webhook:**
```bash
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
./run_webhook.sh
```

**Features:**
- ✅ Survives SSH disconnect
- ✅ Survives terminal close
- ✅ Logs to `/Users/jerry/logs/sigbrf_webhook.log`
- ✅ Creates PID file at `/tmp/sigbrf_webhook.pid`
- ✅ Auto-kills existing processes before start

**Monitor logs:**
```bash
tail -f /Users/jerry/logs/sigbrf_webhook.log
```

**Check if running:**
```bash
curl -s http://localhost:4242/webhook -X POST -d '{"test":true}' -H "Content-Type: application/json"
# Expected: {"error": "Invalid signature"}
```

**Manual restart (legacy method):**
```bash
# Stop
ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
sleep 2

# Start
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
nohup python3 webhook_server.py >> /Users/jerry/logs/sigbrf_webhook.log 2>&1 &
```

### Restart ngrok

**When to restart:**
- ngrok tunnel expired (8 hour timeout on free tier)
- ngrok not forwarding
- Need new public URL

**Procedure:**

```bash
# 1. Find current process
ps aux | grep ngrok | grep -v grep

# 2. Kill existing process
ps aux | grep ngrok | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null

# 3. Wait for process to stop
sleep 2

# 4. Start new tunnel
ngrok http 4242 > /tmp/ngrok.log 2>&1 &

# 5. Wait for startup
sleep 3

# 6. Get new public URL
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys, json; print(json.load(sys.stdin)['tunnels'][0]['public_url'])"

# 7. Copy URL and update Stripe webhook endpoint
echo "⚠️  NEW URL - Update Stripe webhook endpoint:"
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys, json; print(json.load(sys.stdin)['tunnels'][0]['public_url'] + '/webhook')"
```

**CRITICAL:** After restarting ngrok:
1. Copy new public URL
2. Go to Stripe Dashboard → Developers → Webhooks
3. Update endpoint URL to new ngrok URL + `/webhook`
4. Test endpoint in Stripe dashboard

### Restart Both (Full Reset)

```bash
#!/bin/bash
# full_restart.sh

echo "=== FULL SYSTEM RESTART ==="
echo

echo "1. Stopping webhook server..."
ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
sleep 2

echo "2. Stopping ngrok..."
ps aux | grep ngrok | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
sleep 2

echo "3. Starting ngrok..."
ngrok http 4242 > /tmp/ngrok.log 2>&1 &
sleep 5

echo "4. Getting new ngrok URL..."
NEW_URL=$(curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys, json; print(json.load(sys.stdin)['tunnels'][0]['public_url'])")
echo "   New URL: $NEW_URL/webhook"

echo "5. Starting webhook server..."
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
nohup python3 webhook_server.py > /tmp/webhook_idempotent.log 2>&1 &
sleep 3

echo
echo "=== STATUS ==="
echo "Webhook server:"
ps aux | grep webhook_server.py | grep -v grep | awk '{print "  PID: " $2}'
echo
echo "ngrok:"
ps aux | grep ngrok | grep -v grep | awk '{print "  PID: " $2}'
echo
echo "⚠️  UPDATE STRIPE WEBHOOK ENDPOINT:"
echo "   $NEW_URL/webhook"
echo
```

---

## Verification & Testing

### Verify Webhook is Working

**Method 1: Local test (no Stripe)**

```bash
# Test that server responds
curl -s http://localhost:4242/webhook -X POST \
  -H "Content-Type: application/json" \
  -d '{"test": true}'

# Expected output:
# {"error": "Invalid signature"}
# (This is correct - shows server is responding but rejecting unsigned payload)
```

**Method 2: Stripe Dashboard Test**

1. Go to Stripe Dashboard → Developers → Webhooks
2. Click on your webhook endpoint
3. Click "Send test webhook"
4. Select event: `customer.subscription.created`
5. Click "Send test webhook"

**Expected results:**
- Stripe shows "200 OK" response
- Webhook log shows event processing:
  ```bash
  tail -f /tmp/webhook_idempotent.log
  ```
- SB_Subscriptions has new test row

**Method 3: End-to-end test**

```bash
# Generate test data
cd /Users/jerry/.openclaw/workspace/signalbrief_saas

# Dry-run mode (safe, no writes)
python3 main.py --sync-intake-form --dry-run
python3 main.py --sync-manage-requests --dry-run

# Process one intake (if any pending)
python3 main.py --process-intake --limit 1
```

### Verify ngrok Tunnel

```bash
# Check ngrok status page
curl -s http://127.0.0.1:4040/api/tunnels | python3 -m json.tool

# Expected output includes:
# {
#   "tunnels": [
#     {
#       "public_url": "https://...ngrok-free.dev",
#       "proto": "https",
#       "config": {
#         "addr": "http://localhost:4242"
#       }
#     }
#   ]
# }

# Test public URL (from external source)
curl -s https://YOUR-NGROK-URL.ngrok-free.dev/webhook -X POST \
  -d '{"test":true}' -H "Content-Type: application/json"
# Expected: {"error": "Invalid signature"}
```

---

## Health Check & Monitoring

### Run Full System Health Check

**Command:**
```bash
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
python3 main.py --health-check
```

**What it checks:**
- ✅ Stripe API connectivity (Live mode)
- ✅ Supadata API availability
- ✅ Google Sheets access
- ✅ Gmail SMTP credentials
- ✅ Webhook secret configured
- ✅ Webhook server running
- ✅ ngrok tunnel active
- ✅ Cron schedule exists

**Output:**
```
✓ PASS | Stripe API (Live Mode)
       Live mode, webhook secret configured

✓ PASS | Google Sheets
       Connected, 8 config entries

✗ FAIL | Cron Schedule
       No daily-run cron entry found

SUMMARY: 7 passed, 1 failed
```

**Exit code:**
- 0 = All checks passed
- 1 = One or more checks failed

**Use in monitoring:**
```bash
# Run hourly health check
0 * * * * cd /Users/jerry/.openclaw/workspace/signalbrief_saas && python3 main.py --health-check >> /Users/jerry/logs/health_check.log 2>&1
```

### Error Logs

**Centralized error log:**
```
/Users/jerry/logs/sigbrf_errors.log
```

**What's logged:**
- Stripe webhook failures
- Google Sheets write errors
- SMTP send failures
- API errors (Supadata, Claude)

**Log format:**
```
[2026-02-15T22:05:00] STRIPE_WEBHOOK_CHECKOUT.SESSION.COMPLETED | User: test@example.com | Error: Timeout
[2026-02-15T22:05:05] SHEETS_UPSERT_SUBSCRIPTION | Error: APIError 400
[2026-02-15T22:05:10] EMAIL_SEND_DIGEST | User: user@example.com | Error: SMTP timeout
```

**Monitor errors:**
```bash
# Tail error log
tail -f /Users/jerry/logs/sigbrf_errors.log

# Count today's errors
grep "$(date +%Y-%m-%d)" /Users/jerry/logs/sigbrf_errors.log | wc -l

# Check for specific error type
grep "STRIPE_WEBHOOK" /Users/jerry/logs/sigbrf_errors.log | tail -10
```

### Daily Run Summary Log

**Location:**
```
/Users/jerry/logs/sigbrf_daily_summary.log
```

**What's logged:**
- Users processed
- Emails sent
- Total AI cost
- Errors count

**Log format:**
```
[2026-02-15T07:30:00] Users: 5 eligible, 4 generated, 1 skipped | Emails: 4 sent | Cost: $0.52 | Errors: 0
[2026-02-16T07:30:00] Users: 6 eligible, 6 generated, 0 skipped | Emails: 6 sent | Cost: $0.78 | Errors: 0
```

**Analysis:**
```bash
# View last 7 days
tail -7 /Users/jerry/logs/sigbrf_daily_summary.log

# Calculate weekly cost
grep "$(date +%Y-%m)" /Users/jerry/logs/sigbrf_daily_summary.log | \
  grep -oP 'Cost: \$\K[0-9.]+' | \
  awk '{sum+=$1} END {print "Weekly total: $"sum}'

# Check for error spikes
grep "Errors: [1-9]" /Users/jerry/logs/sigbrf_daily_summary.log
```

### Backup System

**Manual backup:**
```bash
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
python3 backup_sheets.py
```

**Output location:**
```
/Users/jerry/backups/sigbrf/YYYY-MM-DD.json
```

**List backups:**
```bash
python3 backup_sheets.py list
```

**What's backed up:**
- All SB_* tables (Users, Subscriptions, Episodes, etc.)
- Form Responses 1 & 2
- Metadata (row counts, column headers)

**Backup retention:**
- Last 30 days kept automatically
- Older backups deleted on each run

**Set up nightly backup:**
```bash
# Add to crontab
crontab -e

# Add line (runs at 2 AM daily):
0 2 * * * cd /Users/jerry/.openclaw/workspace/signalbrief_saas && python3 backup_sheets.py >> /Users/jerry/logs/backup.log 2>&1
```

**Restore (manual process):**
```bash
# Get restore instructions
python3 backup_sheets.py restore /Users/jerry/backups/sigbrf/2026-02-15.json

# Opens backup file with manual restore steps
# Intentionally manual to prevent accidental data loss
```

---

## Manual Operations

### Run Daily-Run Manually

**Dry-run (safe, no API calls, no emails):**

```bash
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
python3 main.py --daily-run --dry-run
```

**Live run (caution: uses AI APIs, sends emails):**

```bash
python3 main.py --daily-run
```

**Output:**
- Shows eligible users
- Processes intake
- Generates digests
- Sends emails
- Reports costs and counts

### Sync Forms Manually

**Intake form:**

```bash
# Dry-run
python3 main.py --sync-intake-form --dry-run

# Live sync
python3 main.py --sync-intake-form
```

**Manage requests form:**

```bash
# Dry-run
python3 main.py --sync-manage-requests --limit 50 --dry-run

# Live sync
python3 main.py --sync-manage-requests --limit 50
```

### Process Intake Manually

```bash
# Process up to 50 submissions
python3 main.py --process-intake --limit 50

# Process just 1 (for testing)
python3 main.py --process-intake --limit 1
```

**What it does:**
- Reads SB_Intake (status blank)
- Validates subscriptions
- Checks tier limits
- Adds podcasts to SB_User_Podcasts
- Updates intake_status (accepted/rejected)

### Process Manage Requests Manually

```bash
# Process up to 25 requests
python3 main.py --process-manage-requests --limit 25

# Process just 1
python3 main.py --process-manage-requests --limit 1
```

**What it does:**
- Reads SB_Manage_Requests (status blank)
- Creates Stripe billing portal sessions
- Sends email with portal link
- Updates status (sent/rejected/error)

### Generate Digest for One User

```bash
# Generate only (no email)
python3 main.py --run-user johnn@quotetexas.com \
  --generate-only --allow-processing

# Send email (after generate)
python3 main.py --run-user johnn@quotetexas.com \
  --send-email
```

**Options:**
- `--limit-episodes N` - Max episodes to process (default: 2)
- `--max-cost-usd X.XX` - Max AI cost in dollars (default: 0.50)
- `--dry-run` - Don't process or send

### List Beta Users

```bash
python3 main.py --list-beta-users

# Output shows:
# - Total users
# - Active users
# - Beta-enabled users (eligible for digests)
```

### Clean Duplicate Subscriptions

```bash
python3 cleanup_duplicate_subscriptions.py

# What it does:
# - Scans SB_Subscriptions for duplicate subscription_ids
# - Keeps earliest occurrence
# - Marks later ones: status=paused, data_quality_status=duplicate
```

---

## Emergency Procedures

### Kill Switch (Stop All Operations)

**Stop webhook server:**

```bash
ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
```

**Stop ngrok:**

```bash
ps aux | grep ngrok | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
```

**Disable system in config:**

```bash
# Edit signalbrief_config.py
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
nano signalbrief_config.py

# Set:
SIGNALBRIEF_ENABLED = False
EMAIL_ENABLED = False

# Save and exit
```

**Remove Stripe webhook (ultimate kill switch):**

1. Go to Stripe Dashboard
2. Developers → Webhooks
3. Find SignalBrief endpoint
4. Click "..." → Disable endpoint

### Recover from Crash

**Scenario: Webhook server crashed**

```bash
# 1. Check what happened
tail -100 /tmp/webhook_idempotent.log

# 2. Check for errors in recent events
# Look for:
# - ❌ CRITICAL ERROR
# - Traceback
# - APIError

# 3. Fix code if needed (common issues):
# - Database connection lost
# - Stripe API rate limit
# - Invalid subscription data

# 4. Restart server
ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
sleep 2
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
nohup python3 webhook_server.py > /tmp/webhook_idempotent.log 2>&1 &

# 5. Verify
sleep 3
curl -s http://localhost:4242/webhook -X POST -d '{"test":true}' -H "Content-Type: application/json"
```

**Scenario: ngrok tunnel expired**

```bash
# 1. Restart ngrok
ps aux | grep ngrok | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
sleep 2
ngrok http 4242 > /tmp/ngrok.log 2>&1 &
sleep 5

# 2. Get new URL
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys, json; print(json.load(sys.stdin)['tunnels'][0]['public_url'] + '/webhook')"

# 3. Update Stripe webhook endpoint
# Go to: https://dashboard.stripe.com/webhooks
# Update endpoint URL

# 4. Test
# Send test webhook from Stripe dashboard
```

**Scenario: Database locked/unresponsive**

```bash
# 1. Check Google Sheets status
# Go to: https://www.google.com/appsstatus/dashboard/

# 2. If Sheets is down, wait for recovery

# 3. If Sheets is up, check service account access
python3 << 'EOF'
import gspread
from google.oauth2.service_account import Credentials

creds = Credentials.from_service_account_file(
    '/Users/jerry/google_credentials.json',
    scopes=['https://www.googleapis.com/auth/spreadsheets']
)
client = gspread.authorize(creds)
try:
    spreadsheet = client.open_by_url('https://docs.google.com/spreadsheets/d/1-8Pwrr2tlEtQxSDxcnayGWUaLRdtmH_9au7_jedi5RI/edit')
    print("✓ Can access SignalBrief_DB")
except Exception as e:
    print(f"✗ Cannot access: {e}")
EOF

# 4. If access failed, check service account permissions
# Go to Google Sheet → Share
# Verify: jerry-bot-289@careful-marker-379718.iam.gserviceaccount.com has Editor access
```

### Rollback Procedure

**If new code is broken:**

```bash
# 1. Stop webhook server
ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null

# 2. Navigate to repo
cd /Users/jerry/.openclaw/workspace/signalbrief_saas

# 3. Check git log for last good commit
git log --oneline -10

# 4. Rollback to previous commit
git checkout <commit-hash>

# Or revert specific file:
git checkout <commit-hash> webhook_server.py

# 5. Restart webhook server
nohup python3 webhook_server.py > /tmp/webhook_idempotent.log 2>&1 &

# 6. Verify
sleep 3
curl -s http://localhost:4242/webhook -X POST -d '{"test":true}' -H "Content-Type: application/json"

# 7. Return to main branch when safe
git checkout main
```

---

## Key Rotation

### Rotate Stripe Keys

**When to rotate:**
- Suspected key compromise
- Regular security maintenance (quarterly)
- Moving to new Stripe account

**Procedure:**

1. **Generate new keys in Stripe Dashboard**
   - Go to Developers → API keys
   - Click "Create secret key"
   - Save new key securely

2. **Update .env file**
   ```bash
   nano /Users/jerry/.openclaw/workspace/signalbrief_saas/.env
   
   # Update:
   STRIPE_SECRET_KEY=sk_live_NEW_KEY_HERE
   
   # Save and exit
   ```

3. **Restart webhook server**
   ```bash
   ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
   sleep 2
   cd /Users/jerry/.openclaw/workspace/signalbrief_saas
   nohup python3 webhook_server.py > /tmp/webhook_idempotent.log 2>&1 &
   ```

4. **Test new key**
   ```bash
   python3 << 'EOF'
   import stripe
   import os
   from dotenv import load_dotenv
   
   load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')
   stripe.api_key = os.getenv('STRIPE_SECRET_KEY')
   
   try:
       customers = stripe.Customer.list(limit=1)
       print("✓ New Stripe key works")
   except Exception as e:
       print(f"✗ Key test failed: {e}")
   EOF
   ```

5. **Revoke old key in Stripe Dashboard**
   - Go to Developers → API keys
   - Find old key
   - Click "..." → Revoke key

### Rotate Webhook Secret

**When to rotate:**
- After exposing webhook secret
- Regular security maintenance

**Procedure:**

1. **Generate new webhook secret in Stripe**
   - Go to Developers → Webhooks
   - Click on endpoint
   - Click "Roll signing secret"
   - Copy new secret (whsec_...)

2. **Update .env**
   ```bash
   nano /Users/jerry/.openclaw/workspace/signalbrief_saas/.env
   
   # Update:
   STRIPE_WEBHOOK_SECRET=whsec_NEW_SECRET_HERE
   ```

3. **Restart webhook server**
   ```bash
   ps aux | grep webhook_server.py | grep -v grep | awk '{print $2}' | xargs kill 2>/dev/null
   sleep 2
   cd /Users/jerry/.openclaw/workspace/signalbrief_saas
   nohup python3 webhook_server.py > /tmp/webhook_idempotent.log 2>&1 &
   ```

4. **Test**
   - Send test webhook from Stripe Dashboard
   - Check logs: `tail -f /tmp/webhook_idempotent.log`
   - Should see: "✅ Signature verified"

### Rotate Gmail App Password

**When to rotate:**
- Password compromised
- 2FA re-enabled/disabled

**Procedure:**

1. **Generate new app password**
   - Go to: https://myaccount.google.com/apppasswords
   - Click "Generate"
   - Copy 16-character password

2. **Update .env**
   ```bash
   nano /Users/jerry/.openclaw/workspace/signalbrief_saas/.env
   
   # Update:
   GMAIL_APP_PASSWORD=NEW_PASSWORD_HERE
   ```

3. **Test email sending**
   ```bash
   cd /Users/jerry/.openclaw/workspace/signalbrief_saas
   python3 << 'EOF'
   from email_sender import send_email
   
   success, result = send_email(
       to='johnn@quotetexas.com',
       subject='SignalBrief Test',
       html_body='<p>Test after password rotation</p>',
       text_body='Test after password rotation'
   )
   
   if success:
       print(f"✓ Email sent: {result}")
   else:
       print(f"✗ Failed: {result}")
   EOF
   ```

---

## Troubleshooting

### Problem: Webhooks not arriving

**Symptoms:**
- Stripe shows 200 OK
- But no rows in SB_Subscriptions
- No logs in webhook_idempotent.log

**Check:**

```bash
# 1. Is webhook server running?
ps aux | grep webhook_server.py | grep -v grep

# 2. Is ngrok running?
ps aux | grep ngrok | grep -v grep

# 3. Is ngrok URL in Stripe correct?
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys, json; print(json.load(sys.stdin)['tunnels'][0]['public_url'])"
# Compare with Stripe webhook endpoint URL

# 4. Check firewall
# ngrok should handle this

# 5. Check webhook logs
tail -50 /tmp/webhook_idempotent.log
```

**Solution:**
- If ngrok URL changed → Update Stripe webhook endpoint
- If server crashed → Restart webhook server
- If logs show errors → Fix code and restart

### Problem: Duplicate subscriptions

**Symptoms:**
- Same subscription_id appears multiple times
- Multiple rows with same sub_...

**Solution:**

```bash
# Run cleanup script
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
python3 cleanup_duplicate_subscriptions.py

# This will:
# - Find duplicates
# - Keep earliest row (active)
# - Mark later rows (paused, data_quality_status=duplicate)
```

### Problem: Forms not syncing

**Symptoms:**
- User submits form
- Row appears in "Form Responses 1/2"
- But not in SB_Intake / SB_Manage_Requests

**Check:**

```bash
# 1. Test sync script
cd /Users/jerry/.openclaw/workspace/signalbrief_saas
python3 main.py --sync-intake-form --dry-run
python3 main.py --sync-manage-requests --limit 50 --dry-run

# 2. Check for errors in output

# 3. Verify synced_at column exists
# Open Google Sheet → Form Responses 1/2
# Should have synced_at column (added automatically on first run)
```

**Solution:**
- If dry-run works → Run live: `python3 main.py --sync-intake-form`
- If errors → Check Google Sheets access
- If synced_at missing → Script will add it on first live run

### Problem: Email not sending

**Symptoms:**
- Digest generated (SB_Send_Log shows status=generated)
- But no email received

**Check:**

```bash
# 1. Verify Gmail credentials
python3 << 'EOF'
import os
from dotenv import load_dotenv

load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')

gmail_email = os.getenv('GMAIL_EMAIL')
gmail_password = os.getenv('GMAIL_APP_PASSWORD')

print(f"Gmail email: {gmail_email}")
print(f"Password set: {'Yes' if gmail_password else 'No'}")
print(f"Password length: {len(gmail_password) if gmail_password else 0}")
EOF

# 2. Test SMTP connection
python3 << 'EOF'
import smtplib
import os
from dotenv import load_dotenv

load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')

try:
    server = smtplib.SMTP('smtp.gmail.com', 587)
    server.starttls()
    server.login(os.getenv('GMAIL_EMAIL'), os.getenv('GMAIL_APP_PASSWORD'))
    print("✓ Gmail SMTP connection successful")
    server.quit()
except Exception as e:
    print(f"✗ Connection failed: {e}")
EOF

# 3. Check send log for errors
# Open SB_Send_Log in Google Sheets
# Look at send_error column
```

**Solution:**
- If password expired → Rotate Gmail app password
- If 2FA changed → Generate new app password
- If SMTP blocked → Check Gmail security settings

---

## Monitoring

### What to Monitor

**1. Webhook server uptime**
```bash
# Check hourly
ps aux | grep webhook_server.py | grep -v grep || echo "⚠️ Webhook server DOWN"
```

**2. ngrok tunnel status**
```bash
# Check hourly (tunnels expire after 8 hours on free tier)
curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null | grep -q public_url || echo "⚠️ ngrok DOWN"
```

**3. Stripe webhook health**
- Check Stripe Dashboard → Webhooks → Recent deliveries
- All should be 200 OK
- If failures → Check logs immediately

**4. Email delivery rate**
- Check SB_Send_Log daily
- Count: `status=sent` vs `status=generated`
- If sent < generated → Email sending failed

**5. AI costs**
```bash
# Check daily spend
tail -100 /Users/jerry/logs/ai_cost_production.log | grep "$(date +%Y-%m-%d)"

# Alert if > $20/day
```

**6. Subscription counts**
```bash
# Check active subscriptions
python3 << 'EOF'
import gspread
from google.oauth2.service_account import Credentials
from signalbrief_config import SIGNALBRIEF_SHEET_URL

creds = Credentials.from_service_account_file(
    '/Users/jerry/google_credentials.json',
    scopes=['https://www.googleapis.com/auth/spreadsheets']
)
client = gspread.authorize(creds)
spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
subs_sheet = spreadsheet.worksheet('SB_Subscriptions')
subs_data = subs_sheet.get_all_values()

active = sum(1 for row in subs_data[1:] if len(row) > 5 and row[5] in ['active', 'trialing'])
total = len(subs_data) - 1

print(f"Active subscriptions: {active}/{total}")
EOF
```

### Automated Monitoring Script

```bash
#!/bin/bash
# monitor_signalbrief.sh

echo "=== SignalBrief Health Check ==="
echo "Time: $(date)"
echo

# 1. Webhook server
if ps aux | grep webhook_server.py | grep -v grep > /dev/null; then
    echo "✓ Webhook server running"
else
    echo "✗ Webhook server DOWN"
fi

# 2. ngrok
if ps aux | grep ngrok | grep -v grep > /dev/null; then
    echo "✓ ngrok running"
else
    echo "✗ ngrok DOWN"
fi

# 3. Webhook endpoint
RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:4242/webhook -X POST -d '{"test":true}' -H "Content-Type: application/json")
if [ "$RESPONSE" == "200" ] || [ "$RESPONSE" == "400" ]; then
    echo "✓ Webhook endpoint responding"
else
    echo "✗ Webhook endpoint not responding (code: $RESPONSE)"
fi

echo
echo "=== Recent Errors ==="
grep -E "❌|✗|ERROR" /tmp/webhook_idempotent.log | tail -5

echo
echo "==================================="
```

### Set Up Monitoring Cron

```bash
# Edit crontab
crontab -e

# Add (check every hour):
0 * * * * /Users/jerry/.openclaw/workspace/signalbrief_saas/monitor_signalbrief.sh >> /tmp/signalbrief_monitor.log 2>&1
```

---

## Backup & Recovery

### Backup Google Sheets

```bash
# Download backup via gspread
python3 << 'EOF'
import gspread
from google.oauth2.service_account import Credentials
from signalbrief_config import SIGNALBRIEF_SHEET_URL
import json
from datetime import datetime

creds = Credentials.from_service_account_file(
    '/Users/jerry/google_credentials.json',
    scopes=['https://www.googleapis.com/auth/spreadsheets']
)
client = gspread.authorize(creds)
spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)

backup = {}
for sheet in spreadsheet.worksheets():
    print(f"Backing up {sheet.title}...")
    backup[sheet.title] = sheet.get_all_values()

backup_file = f"/tmp/signalbrief_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
with open(backup_file, 'w') as f:
    json.dump(backup, f)

print(f"\n✓ Backup saved to: {backup_file}")
EOF
```

### Restore from Backup

**Manual process:**
1. Open Google Sheet
2. File → Import
3. Upload backup JSON (convert to CSV first if needed)
4. Verify data integrity

---

**Last Updated:** 2026-02-15  
**Maintainer:** Johnn Hudson  
**Emergency Contact:** johnn@quotetexas.com
