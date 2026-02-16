#!/usr/bin/env python3
"""
SignalBrief - Daily Orchestrator
Runs intake processing, digest generation, and email sending
"""
import os
import sys
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')

from signalbrief_config import SIGNALBRIEF_SHEET_URL
from intake_processor import process_intake
from sync_intake_form import sync_intake_form
from sync_manage_requests import sync_manage_requests
from single_user_real_generator import generate_for_user_real
from email_builder import build_email_html, build_email_text
from email_sender import send_email

CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'

# Safety caps
GLOBAL_COST_CAP = 5.00
PER_USER_COST_CAP = 0.50
MAX_EPISODES_PER_USER = 2


def get_sheets_client():
    scopes = ['https://www.googleapis.com/auth/spreadsheets']
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
    return gspread.authorize(creds)


def get_eligible_users():
    """Get users with status=active AND beta_enabled=true"""
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    users_sheet = spreadsheet.worksheet('SB_Users')
    users_data = users_sheet.get_all_values()
    
    eligible = []
    for row in users_data[1:]:
        if len(row) >= 10:
            user_id = row[0]
            email = row[1]
            status = row[6]
            beta_enabled = row[9]
            
            if status == 'active' and beta_enabled.lower() == 'true':
                eligible.append({
                    'user_id': user_id,
                    'email': email
                })
    
    return eligible


def send_generated_digests(dry_run=False):
    """Send emails for digests with send_status=generated"""
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    
    send_log_sheet = spreadsheet.worksheet('SB_Send_Log')
    send_log_data = send_log_sheet.get_all_values()
    
    content_sheet = spreadsheet.worksheet('SB_Episode_Content')
    content_data = content_sheet.get_all_values()
    
    index_sheet = spreadsheet.worksheet('SB_Episode_Index')
    index_data = index_sheet.get_all_values()
    
    sent_count = 0
    
    for i, row in enumerate(send_log_data[1:], start=2):
        if len(row) >= 9 and row[8] == 'generated':
            send_id = row[0]
            email_to = row[7]
            email_subject = row[6]
            episode_ids_csv = row[5]
            
            print(f"\n  Sending: {send_id}")
            print(f"    To: {email_to}")
            print(f"    Subject: {email_subject}")
            
            if dry_run:
                print(f"    [DRY-RUN] Would send email")
                continue
            
            # Get episode data
            episode_ids = [eid.strip() for eid in episode_ids_csv.split(',') if eid.strip()]
            
            episodes_data = []
            for episode_id in episode_ids:
                # Get content
                for content_row in content_data[1:]:
                    if content_row and content_row[0] == episode_id:
                        # Get index data for title/url
                        for index_row in index_data[1:]:
                            if index_row and index_row[0] == episode_id:
                                episodes_data.append({
                                    'title': index_row[2],
                                    'source_url': index_row[5],
                                    'topics_json': content_row[2],
                                    'key_points_json': content_row[3],
                                    'strategic_takeaways_json': content_row[4]
                                })
                                break
                        break
            
            if not episodes_data:
                print(f"    ⚠️  No episode content found, skipping")
                continue
            
            # Build email
            send_date = row[2]
            html_body = build_email_html(episodes_data, send_date)
            text_body = build_email_text(episodes_data, send_date)
            
            # Send email
            success, message_id_or_error = send_email(email_to, email_subject, html_body, text_body)
            
            if success:
                print(f"    ✅ Sent (message_id: {message_id_or_error})")
                
                # Update Send_Log
                now = datetime.now().isoformat()
                send_log_sheet.update_acell(f'I{i}', 'sent')
                send_log_sheet.update_acell(f'L{i}', now)
                send_log_sheet.update_acell(f'J{i}', message_id_or_error)
                
                sent_count += 1
            else:
                print(f"    ❌ Failed: {message_id_or_error}")
                send_log_sheet.update_acell(f'M{i}', message_id_or_error)
    
    return sent_count


def daily_run(dry_run=False):
    """
    Daily orchestrator: process intake, generate digests, send emails
    
    Returns: (success, stats_dict, error)
    """
    print("="*70)
    print(f"SIGNALBRIEF DAILY RUN")
    print(f"{'DRY-RUN MODE' if dry_run else 'LIVE MODE'}")
    print("="*70)
    print(f"Started: {datetime.now().isoformat()}")
    
    stats = {
        'intake_synced': 0,
        'manage_synced': 0,
        'intake_processed': 0,
        'intake_accepted': 0,
        'intake_rejected': 0,
        'users_eligible': 0,
        'users_generated': 0,
        'users_skipped': 0,
        'emails_sent': 0,
        'total_cost': 0.0,
        'errors': []
    }
    
    # Step 0A: Sync intake form
    print(f"\n{'='*70}")
    print("STEP 0A: SYNC INTAKE FORM")
    print(f"{'='*70}")
    
    try:
        if dry_run:
            print("[DRY-RUN] Would sync intake form responses")
        else:
            sync_intake_form(dry_run=False)
            print("✅ Intake form synced")
    except Exception as e:
        print(f"⚠️  Intake form sync error: {e}")
        stats['errors'].append(f"Intake sync: {e}")
    
    # Step 0B: Sync manage requests form
    print(f"\n{'='*70}")
    print("STEP 0B: SYNC MANAGE REQUESTS FORM")
    print(f"{'='*70}")
    
    try:
        if dry_run:
            print("[DRY-RUN] Would sync manage requests form responses")
        else:
            sync_manage_requests(limit=50, dry_run=False)
            print("✅ Manage requests form synced")
    except Exception as e:
        print(f"⚠️  Manage requests sync error: {e}")
        stats['errors'].append(f"Manage sync: {e}")
    
    # Step 1: Process intake
    print(f"\n{'='*70}")
    print("STEP 1: PROCESS INTAKE")
    print(f"{'='*70}")
    
    try:
        if dry_run:
            print("[DRY-RUN] Would process up to 50 intake submissions")
        else:
            # Note: process_intake prints its own output
            process_intake(limit=50)
    except Exception as e:
        print(f"⚠️  Intake processing error: {e}")
        stats['errors'].append(f"Intake: {e}")
    
    # Step 2: Get eligible users
    print(f"\n{'='*70}")
    print("STEP 2: GET ELIGIBLE USERS")
    print(f"{'='*70}")
    
    try:
        eligible_users = get_eligible_users()
        stats['users_eligible'] = len(eligible_users)
        
        print(f"\nEligible users (status=active AND beta_enabled=true): {len(eligible_users)}")
        for user in eligible_users:
            print(f"  • {user['email']}")
        
        if len(eligible_users) == 0:
            print("\n⚠️  No eligible users found")
    except Exception as e:
        print(f"❌ Error getting eligible users: {e}")
        stats['errors'].append(f"Get users: {e}")
        return (False, stats, str(e))
    
    # Step 3: Generate digests
    print(f"\n{'='*70}")
    print("STEP 3: GENERATE DIGESTS")
    print(f"{'='*70}")
    print(f"Global cost cap: ${GLOBAL_COST_CAP:.2f}")
    print(f"Per-user cost cap: ${PER_USER_COST_CAP:.2f}")
    print(f"Max episodes per user: {MAX_EPISODES_PER_USER}")
    
    for user in eligible_users:
        print(f"\n{'─'*70}")
        print(f"User: {user['email']}")
        print(f"{'─'*70}")
        
        # Check global cost cap
        if stats['total_cost'] >= GLOBAL_COST_CAP:
            print(f"⚠️  Global cost cap reached (${GLOBAL_COST_CAP:.2f}), stopping")
            break
        
        if dry_run:
            print(f"[DRY-RUN] Would generate digest:")
            print(f"  --limit-episodes {MAX_EPISODES_PER_USER}")
            print(f"  --max-cost-usd {PER_USER_COST_CAP}")
            stats['users_generated'] += 1
            continue
        
        try:
            success, send_id, episode_count, cost, error = generate_for_user_real(
                user['user_id'],
                user['email'],
                limit_episodes=MAX_EPISODES_PER_USER,
                max_cost_usd=PER_USER_COST_CAP,
                skip_beta_check=False  # Enforce beta check
            )
            
            if success:
                stats['users_generated'] += 1
                stats['total_cost'] += cost
                print(f"✅ Generated: {send_id}")
                print(f"   Episodes: {episode_count}")
                print(f"   Cost: ${cost:.4f}")
                print(f"   Running total: ${stats['total_cost']:.4f}")
            else:
                stats['users_skipped'] += 1
                print(f"⚠️  Skipped: {error}")
                
                # Check for billing errors
                if 'insufficient' in error.lower() or 'billing' in error.lower():
                    print(f"\n❌ BILLING ERROR DETECTED - ABORTING DAILY RUN")
                    print(f"   Error: {error}")
                    stats['errors'].append(f"BILLING: {error}")
                    return (False, stats, f"Billing error: {error}")
        
        except Exception as e:
            stats['users_skipped'] += 1
            stats['errors'].append(f"{user['email']}: {e}")
            print(f"❌ Error: {e}")
            
            # Check for billing errors in exceptions
            error_str = str(e)
            if 'insufficient' in error_str.lower() or 'billing' in error_str.lower():
                print(f"\n❌ BILLING ERROR DETECTED - ABORTING DAILY RUN")
                print(f"   Error: {error_str}")
                return (False, stats, f"Billing error: {error_str}")
    
    # Step 4: Send generated emails
    print(f"\n{'='*70}")
    print("STEP 4: SEND GENERATED EMAILS")
    print(f"{'='*70}")
    
    try:
        sent_count = send_generated_digests(dry_run=dry_run)
        stats['emails_sent'] = sent_count
        
        if dry_run:
            print(f"\n[DRY-RUN] Would send emails for generated digests")
        else:
            print(f"\n✅ Sent {sent_count} emails")
    
    except Exception as e:
        print(f"❌ Error sending emails: {e}")
        stats['errors'].append(f"Send emails: {e}")
    
    # Summary
    print(f"\n{'='*70}")
    print("DAILY RUN SUMMARY")
    print(f"{'='*70}")
    print(f"Eligible users:       {stats['users_eligible']}")
    print(f"Digests generated:    {stats['users_generated']}")
    print(f"Users skipped:        {stats['users_skipped']}")
    print(f"Emails sent:          {stats['emails_sent']}")
    print(f"Total cost:           ${stats['total_cost']:.4f}")
    
    if stats['errors']:
        print(f"\nErrors encountered: {len(stats['errors'])}")
        for error in stats['errors']:
            print(f"  • {error}")
    
    print(f"\nCompleted: {datetime.now().isoformat()}")
    print("="*70)
    
    # Log summary to file
    try:
        import os
        log_dir = '/Users/jerry/logs'
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, 'sigbrf_daily_summary.log')
        
        timestamp = datetime.now().isoformat()
        log_entry = (
            f"[{timestamp}] "
            f"Users: {stats['users_eligible']} eligible, {stats['users_generated']} generated, {stats['users_skipped']} skipped | "
            f"Emails: {stats['emails_sent']} sent | "
            f"Cost: ${stats['total_cost']:.4f} | "
            f"Errors: {len(stats['errors'])}\n"
        )
        
        with open(log_file, 'a') as f:
            f.write(log_entry)
    except Exception as e:
        print(f"⚠️  Failed to log summary: {e}")
    
    return (True, stats, None)


if __name__ == '__main__':
    import sys
    
    dry_run = '--dry-run' in sys.argv
    
    success, stats, error = daily_run(dry_run=dry_run)
    
    if not success:
        print(f"\n❌ Daily run failed: {error}")
        sys.exit(1)
    
    sys.exit(0)
