# MEMORY.md - Long-Term Memory

## Active Projects

### Call Analysis Dashboard - ✅ PRODUCTION (v1.0 - Feb 12, 2026)
**Status:** Live and working
**Script:** `/Users/jerry/transcript_scanner.py`
**Backup:** `/Users/jerry/transcript_scanner_STABLE.py` (old version)
**Schedule:** Daily at 5 PM CST (3 PM PST = `0 15 * * *` cron)
**Cost:** ~$0.025 per call × ~60 calls/day = ~$1.50/day (~$45/month)

**Features:**
- Employee leaderboard (ranked by sentiment scores)
- Time-of-day insights (best/worst hours)
- Call complexity analysis (longer vs shorter calls)
- High-priority alerts (risk level, cancellation intent)
- Clickable "Listen to Recording" buttons
- Best/worst call examples for coaching
- **Red flag attachment** (text file with detailed flagged calls)
- **Google Sheets integration** (Call_Analysis tab for Looker Studio)

**Analysis Format (v1.0):**
- Sentiment Score: 1-10 (1=angry, 10=happy)
- Risk Level: Low/Medium/High/Unknown
- Cancellation Intent: Yes/No
- Priority Flag: Yes/No
- Call Type: Sales/Service/Backend
- Key Issues: Array of strings
- Next Best Action: Array of strings

**Data Flow:**
1. Google Sheet (Krisp Call Transcripts) → Raw webhook events
2. Python script filters & analyzes with Claude AI
3. Writes to Call_Analysis sheet (upsert by Meeting_ID)
4. Sends HTML email + red flag attachment

**Recipients:** johnn@quotetexas.com, shane@quotetexas.com

**Important:** Keep ONLY "Transcript created" webhook enabled in Krisp (not notes/outline)

### Business Dashboard (LavaFlow Metrics)
**Goal**: Automated reporting system for Quote Texas Insurance sales metrics
**Status**: Data collection phase - blocked on VM download issue
**Started**: 2026-02-11

**Key Requirements**:
- Track LavaFlow Producers Report metrics (leads, contacted, quoted, presented, closed, premium)
- **CRITICAL RULE**: NEVER DELETE in LavaFlow unless explicitly instructed
- Start simple (LavaFlow only), add complexity later
- Automation must be reliable and accurate

**Technical Setup**:
- LavaFlow access: jerrybot@quotetexas.com (creds in `.lavaflow-creds`)
- Gmail: qtbotjerry@gmail.com
- Browser automation: openclaw profile (isolated browser)

**Known Issue**: 
- VM doesn't save downloaded files to ~/Downloads (Chrome shows download but file doesn't materialize)
- Works on Johnn's work desktop, VM-specific problem
- Blocker for retrieving Excel reports from LavaFlow

## Company Knowledge: Quote Texas Insurance

### Core Facts
- **Founded**: 2001
- **Owners**: Johnn Hudson (CFO, my boss) & Shane Hudson (CEO)
- **Model**: Independent agency, 65+ carriers, no office visit required
- **Lead Sources**: Google Ads, SEO, referrals
- **CRM**: LavaFlow Pro (Johnn's own product)
- **Markets**: Small Business (<$15k premium), Middle Market (≥$15k premium)

### Lead Pipeline Stages
New → Contact Attempted → Contacted → Submitted → Quoted → Presented → Sold/Dead

### Top Performers (Feb 2026)
- **Hudson Ramsey**: Senior Commercial Agent, 28 leads, 89% contact rate, ext 1004
- **Baylie Sullins**: Renewal Team Leader, 9 leads, ext 1003

Full team roster maintained in `team.md` (11 members total)

### Focus Industries
Contractors, artisan trades, service businesses - all Texas commercial insurance

## Technical Learnings

### Browser Automation
**Gmail compose**: Use JavaScript to manipulate `aria-label` elements for contenteditable divs
- More reliable than Playwright's standard `fill()` for Gmail's custom UI
- Example: `document.querySelector('[aria-label="To"]').innerText = "email@example.com"`

**LavaFlow navigation**: Stable selectors via `getByRole()` work well
- Reports → Sales → Producers path is consistent
- Download button appears as blue button with specific aria-label

### VM Environment
- **Downloads broken**: Chrome downloads don't save to filesystem on this VM
- **Workaround needed**: Either fix VM config, use Johnn's work machine, or manual file transfer

## Future Ideas (Pinned)

### Hudson Application Automation
- Pre-fill insurance applications from LavaFlow lead data
- Estimated savings: ~25 minutes per application (~2 hours/week)
- Would pull data from LavaFlow API/scraping and auto-populate Hudson forms
- Low priority until dashboard complete

## Preferences & Rules

### Communication
- Johnn wants data-driven, concise responses (facts over flair)
- Token budget: Tier 2 (450k input tokens/min) - not a constraint anymore

### Safety
- Never delete LavaFlow data without explicit instruction
- Be careful with external actions (emails, etc.)
- Ask before major destructive operations
