#!/usr/bin/env python3
"""
SignalBrief SaaS - Main Entry Point
Multi-user podcast intelligence platform
"""
import sys
import argparse
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime

CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'

# Load configuration
try:
    from signalbrief_config import SIGNALBRIEF_SHEET_URL, SIGNALBRIEF_ENABLED, EMAIL_ENABLED
except ImportError:
    print("ERROR: signalbrief_config.py not found")
    print("Create this file with SIGNALBRIEF_SHEET_URL, SIGNALBRIEF_ENABLED, EMAIL_ENABLED")
    sys.exit(1)

def validate_schema():
    """Run schema validation"""
    from schema_validator import validate_schema as run_validation
    success = run_validation()
    sys.exit(0 if success else 1)

def get_sheets_client():
    """Get authenticated Google Sheets client"""
    scopes = ['https://www.googleapis.com/auth/spreadsheets']
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
    return gspread.authorize(creds)

def read_system_config():
    """Read SB_System_Config table"""
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    sheet = spreadsheet.worksheet('SB_System_Config')
    
    rows = sheet.get_all_values()
    config = {}
    
    for row in rows[1:]:  # Skip header
        if len(row) >= 2 and row[0]:
            config[row[0]] = row[1]
    
    return config

def list_active_users():
    """List all active users from SB_Users"""
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    sheet = spreadsheet.worksheet('SB_Users')
    
    rows = sheet.get_all_values()
    users = []
    
    for row in rows[1:]:  # Skip header
        if len(row) >= 7 and row[0]:  # Has user_id
            user = {
                'user_id': row[0],
                'email': row[1] if len(row) > 1 else '',
                'full_name': row[2] if len(row) > 2 else '',
                'timezone': row[3] if len(row) > 3 else '',
                'status': row[6] if len(row) > 6 else ''
            }
            if user['status'] == 'active':
                users.append(user)
    
    return users

def dry_run(user_filter=None):
    """Dry run - no processing, no email, just read data"""
    print("="*70)
    print("SignalBrief Dry Run")
    print("="*70)
    print(f"\nSheet: {SIGNALBRIEF_SHEET_URL}")
    print(f"Email enabled: {EMAIL_ENABLED}")
    print(f"System enabled: {SIGNALBRIEF_ENABLED}")
    print()
    
    # Read system config
    print("Reading SB_System_Config...")
    try:
        config = read_system_config()
        print(f"  ✓ Found {len(config)} config entries")
        for key, value in list(config.items())[:5]:
            print(f"    {key} = {value}")
        if len(config) > 5:
            print(f"    ... and {len(config) - 5} more")
    except Exception as e:
        print(f"  ⚠️  Error: {e}")
    
    print()
    
    # List active users
    print("Listing active users from SB_Users...")
    try:
        users = list_active_users()
        print(f"  ✓ Found {len(users)} active user(s)")
        
        if len(users) == 0:
            print("    (No active users - this is expected for new deployment)")
        else:
            for user in users[:5]:
                print(f"    • {user['email']} ({user['user_id'][:8]}...)")
            if len(users) > 5:
                print(f"    ... and {len(users) - 5} more")
        
        # Filter by user if requested
        if user_filter:
            print(f"\n  Filtering for user: {user_filter}")
            filtered = [u for u in users if user_filter in u['email'] or user_filter in u['user_id']]
            print(f"  ✓ Matched {len(filtered)} user(s)")
            
    except Exception as e:
        print(f"  ⚠️  Error: {e}")
    
    print()
    print("="*70)
    print("✅ DRY RUN COMPLETE")
    print("="*70)
    print("\nNo API calls made (Supadata/Claude)")
    print("No emails sent")
    print("No data written")
    print()

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='SignalBrief SaaS')
    parser.add_argument('--validate-schema', action='store_true',
                        help='Validate database schema')
    parser.add_argument('--dry-run', action='store_true',
                        help='Dry run - read data only, no processing/email')
    parser.add_argument('--generate-only', action='store_true',
                        help='Generate digest (no email sending)')
    parser.add_argument('--allow-processing', action='store_true',
                        help='Allow API calls for processing episodes (Supadata/Claude)')
    parser.add_argument('--limit-episodes', type=int, default=2,
                        help='Limit number of episodes to process (default: 2)')
    parser.add_argument('--max-cost-usd', type=float, default=0.25,
                        help='Maximum cost in USD for API calls (default: 0.25)')
    parser.add_argument('--user', type=str,
                        help='Filter to specific user (email or user_id)')
    parser.add_argument('--run-user', type=str,
                        help='Run digest generation for specific user (email or user_id)')
    parser.add_argument('--send-email', action='store_true',
                        help='Send email (looks up today\'s generated digest)')
    parser.add_argument('--list-beta-users', action='store_true',
                        help='List beta user statistics')
    parser.add_argument('--daily-run', action='store_true',
                        help='Run daily orchestrator (intake + generate + send)')
    parser.add_argument('--healthcheck', type=str,
                        help='Run healthcheck for service (e.g., supadata)')
    parser.add_argument('--health-check', action='store_true',
                        help='Run full system health check (all dependencies)')
    parser.add_argument('--create-checkout', type=str,
                        help='Create Stripe checkout session (tier: starter or pro)')
    parser.add_argument('--email', type=str,
                        help='Customer email for checkout (optional)')
    parser.add_argument('--webhook-test', action='store_true',
                        help='Test webhook configuration')
    parser.add_argument('--process-intake', action='store_true',
                        help='Process pending intake submissions')
    parser.add_argument('--create-portal-session', action='store_true',
                        help='Create Stripe billing portal session for user')
    parser.add_argument('--process-manage-requests', action='store_true',
                        help='Process pending manage requests from SB_Manage_Requests')
    parser.add_argument('--sync-intake-form', action='store_true',
                        help='Sync form responses from "Form Responses 1" to SB_Intake')
    parser.add_argument('--sync-manage-requests', action='store_true',
                        help='Sync manage form responses from "Form Responses 2" to SB_Manage_Requests')
    parser.add_argument('--limit', type=int, default=25,
                        help='Limit for processing (default: 25)')
    
    args = parser.parse_args()
    
    # Daily run mode
    if args.daily_run:
        from daily_orchestrator import daily_run
        
        dry_run = args.dry_run
        
        success, stats, error = daily_run(dry_run=dry_run)
        
        if not success:
            print(f"\n❌ Daily run failed: {error}")
            sys.exit(1)
        
        sys.exit(0)
    
    # List beta users mode
    if args.list_beta_users:
        import gspread
        from google.oauth2.service_account import Credentials
        from signalbrief_config import SIGNALBRIEF_SHEET_URL
        
        CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'
        
        print("="*70)
        print("BETA USER STATISTICS")
        print("="*70)
        
        scopes = ['https://www.googleapis.com/auth/spreadsheets']
        creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
        client = gspread.authorize(creds)
        
        spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
        users_sheet = spreadsheet.worksheet('SB_Users')
        users_data = users_sheet.get_all_values()
        
        total_users = len(users_data) - 1  # Exclude header
        active_users = 0
        beta_enabled_users = 0
        
        print(f"\nUser Breakdown:")
        for row in users_data[1:]:
            if len(row) > 6:
                status = row[6]
                beta_enabled = row[9] if len(row) > 9 else 'false'
                
                if status == 'active':
                    active_users += 1
                
                if beta_enabled.lower() == 'true':
                    beta_enabled_users += 1
                    print(f"  ✅ {row[1]} (status={status}, beta=true)")
        
        print(f"\n{'─'*70}")
        print(f"Total users:          {total_users}")
        print(f"Active users:         {active_users}")
        print(f"Beta enabled users:   {beta_enabled_users}")
        print(f"{'─'*70}")
        
        if beta_enabled_users == 0:
            print("\n⚠️  No users have beta enabled")
        else:
            print(f"\n✅ {beta_enabled_users} user(s) eligible for digest generation")
        
        print("="*70)
        sys.exit(0)
    
    # Run user mode (generate + optional send)
    if args.run_user:
        from datetime import datetime
        import gspread
        from google.oauth2.service_account import Credentials
        from signalbrief_config import SIGNALBRIEF_SHEET_URL
        from email_builder import build_email_subject, build_email_html, build_email_text
        from email_sender import send_email
        
        CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'
        
        print("="*70)
        print(f"RUN USER: {args.run_user}")
        print("="*70)
        
        # Connect to sheets
        scopes = ['https://www.googleapis.com/auth/spreadsheets']
        creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
        
        # Find user
        users_sheet = spreadsheet.worksheet('SB_Users')
        users_data = users_sheet.get_all_values()
        
        user_row = None
        for row in users_data[1:]:
            if len(row) > 1 and (row[0] == args.run_user or row[1] == args.run_user):
                user_row = row
                break
        
        if not user_row:
            print(f"❌ User not found: {args.run_user}")
            sys.exit(1)
        
        user_id = user_row[0]
        user_email = user_row[1]
        
        print(f"User ID: {user_id}")
        print(f"Email: {user_email}")
        
        send_date = datetime.now().strftime('%Y-%m-%d')
        send_id = f"{user_id}|{send_date}|daily"
        
        # Check if we should send email
        if args.send_email:
            print("\n" + "="*70)
            print("SEND EMAIL MODE")
            print("="*70)
            
            # Look up Send_Log
            send_log_sheet = spreadsheet.worksheet('SB_Send_Log')
            send_log_data = send_log_sheet.get_all_values()
            
            log_row_index = None
            log_row_data = None
            
            for i, row in enumerate(send_log_data[1:], start=2):
                if row and row[0] == send_id:
                    log_row_index = i
                    log_row_data = row
                    break
            
            if not log_row_data:
                print(f"❌ No generated digest found for today")
                print(f"   send_id: {send_id}")
                print(f"\n   Run generate first:")
                print(f"   python main.py --run-user {args.run_user} --generate-only --allow-processing")
                sys.exit(1)
            
            send_status = log_row_data[8] if len(log_row_data) > 8 else ''
            
            if send_status == 'sent':
                print(f"✅ Email already sent (idempotent - skipping)")
                print(f"   send_id: {send_id}")
                print(f"   sent_at: {log_row_data[11] if len(log_row_data) > 11 else 'N/A'}")
                sys.exit(0)
            
            if send_status != 'generated':
                print(f"❌ Unexpected send_status: {send_status}")
                print(f"   Expected: 'generated'")
                sys.exit(1)
            
            # Extract email data
            email_subject = log_row_data[6] if len(log_row_data) > 6 else ''
            email_to = log_row_data[7] if len(log_row_data) > 7 else ''
            
            # Get email HTML + text from Episode_Content
            episode_ids_csv = log_row_data[5] if len(log_row_data) > 5 else ''
            episode_ids = [eid.strip() for eid in episode_ids_csv.split(',') if eid.strip()]
            
            print(f"\nEmail subject: {email_subject}")
            print(f"Email to: {email_to}")
            print(f"Episode count: {len(episode_ids)}")
            
            # Fetch episode content
            content_sheet = spreadsheet.worksheet('SB_Episode_Content')
            content_data = content_sheet.get_all_values()
            
            episodes_data = []
            for episode_id in episode_ids:
                for row in content_data[1:]:
                    if row and row[0] == episode_id:
                        # Get episode title and source_url from Episode_Index
                        index_sheet = spreadsheet.worksheet('SB_Episode_Index')
                        index_data = index_sheet.get_all_values()
                        
                        for idx_row in index_data[1:]:
                            if idx_row and idx_row[0] == episode_id:
                                episodes_data.append({
                                    'title': idx_row[1],
                                    'source_url': idx_row[5],
                                    'topics_json': row[2],
                                    'key_points_json': row[3],
                                    'strategic_takeaways_json': row[4]
                                })
                                break
                        break
            
            if not episodes_data:
                print(f"❌ No episode content found")
                sys.exit(1)
            
            # Build email
            html_body = build_email_html(episodes_data, send_date)
            text_body = build_email_text(episodes_data, send_date)
            
            # Send email
            print(f"\nSending email...")
            success, message_id_or_error = send_email(email_to, email_subject, html_body, text_body)
            
            if not success:
                print(f"❌ Email send failed: {message_id_or_error}")
                sys.exit(1)
            
            print(f"✅ Email sent successfully")
            print(f"   Message ID: {message_id_or_error}")
            
            # Update Send_Log
            now = datetime.now().isoformat()
            send_log_sheet.update(f'I{log_row_index}', [['sent']])
            send_log_sheet.update(f'L{log_row_index}', [[now]])
            send_log_sheet.update(f'J{log_row_index}', [[message_id_or_error]])
            
            print(f"\n✅ Send_Log updated: {send_status} → sent")
            print("="*70)
            
            sys.exit(0)
        
        # Generate mode
        if not args.generate_only:
            print(f"❌ Must specify --generate-only or --send-email")
            sys.exit(1)
        
        if not args.allow_processing:
            print(f"❌ Must specify --allow-processing to generate digest")
            sys.exit(1)
        
        print("\n" + "="*70)
        print("GENERATE MODE")
        print("="*70)
        print(f"Limit episodes: {args.limit_episodes}")
        print(f"Max cost: ${args.max_cost_usd}")
        
        # Generate digest (REAL processing)
        from single_user_real_generator import generate_for_user_real
        
        # Skip beta check for manual --run-user invocations
        success, send_id, episode_count, cost, error = generate_for_user_real(
            user_id, 
            user_email, 
            limit_episodes=args.limit_episodes,
            max_cost_usd=args.max_cost_usd,
            skip_beta_check=True  # Manual runs bypass beta gate
        )
        
        if not success:
            print(f"\n❌ Generation failed: {error}")
            sys.exit(1)
        
        print(f"\n✅ Generation complete")
        print(f"   send_id: {send_id}")
        print(f"   episode_count: {episode_count}")
        print(f"   cost: ${cost:.4f}")
        
        sys.exit(0)
    
    # Intake processor mode
    if args.process_intake:
        from intake_processor import process_intake
        
        limit = args.limit_episodes if args.limit_episodes else 20
        
        print("="*70)
        print("INTAKE PROCESSOR")
        print("="*70)
        print(f"\nLimit: {limit}")
        print()
        
        try:
            process_intake(limit)
            sys.exit(0)
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    # Manage request processor mode
    if args.process_manage_requests:
        from manage_processor import process_manage_requests
        
        limit = args.limit
        
        try:
            process_manage_requests(limit)
            sys.exit(0)
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    # Sync intake form mode
    if args.sync_intake_form:
        from sync_intake_form import sync_intake_form
        
        dry_run = args.dry_run
        
        try:
            sync_intake_form(dry_run=dry_run)
            sys.exit(0)
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    # Sync manage requests mode
    if args.sync_manage_requests:
        from sync_manage_requests import sync_manage_requests
        
        limit = args.limit if args.limit else 50
        dry_run = args.dry_run
        
        try:
            sync_manage_requests(limit=limit, dry_run=dry_run)
            sys.exit(0)
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    # Webhook test mode
    if args.webhook_test:
        import os
        from dotenv import load_dotenv
        
        load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')
        
        webhook_secret = os.getenv('STRIPE_WEBHOOK_SECRET', '')
        
        print("="*70)
        print("WEBHOOK CONFIGURATION TEST")
        print("="*70)
        print()
        print(f"Webhook secret configured: {'✅ YES' if webhook_secret else '❌ NO'}")
        if webhook_secret:
            print(f"  Value: whsec_...{webhook_secret[-8:]}")
        print()
        print("Server listening URL:")
        print("  http://localhost:4242/webhook")
        print()
        print("Supported events:")
        print("  • checkout.session.completed")
        print("  • customer.subscription.created")
        print("  • customer.subscription.updated")
        print("  • customer.subscription.deleted")
        print()
        print("To start the webhook server:")
        print("  python webhook_server.py")
        print()
        print("To forward Stripe events (in separate terminal):")
        print("  stripe listen --forward-to localhost:4242/webhook")
        print()
        print("="*70)
        sys.exit(0)
    
    # Full system health check
    if args.health_check:
        from healthcheck import run_health_check
        success = run_health_check()
        sys.exit(0 if success else 1)
    
    # Healthcheck mode
    if args.healthcheck:
        if args.healthcheck.lower() == 'supadata':
            from healthcheck import healthcheck_supadata
            success = healthcheck_supadata()
            sys.exit(0 if success else 1)
        else:
            print(f"Unknown healthcheck: {args.healthcheck}")
            print("Available: supadata")
            sys.exit(1)
    
    # Stripe checkout mode
    if args.create_checkout:
        from stripe_checkout import create_checkout_session, get_price_id_for_tier
        
        tier = args.create_checkout.lower()
        if tier not in ['starter', 'pro']:
            print(f"❌ Invalid tier: {tier}")
            print("Valid tiers: starter, pro")
            sys.exit(1)
        
        print("="*70)
        print(f"Creating Stripe Checkout Session - {tier.upper()} tier")
        print("="*70)
        
        try:
            # Get price ID from config
            price_id = get_price_id_for_tier(tier)
            print(f"\nPrice ID: {price_id}")
            
            # Create checkout session
            if args.email:
                print(f"Customer email: {args.email}")
            else:
                print("Customer email: (not specified)")
            
            result = create_checkout_session(price_id, args.email)
            
            print(f"\n✅ Checkout session created:")
            print(f"   Session ID: {result['session_id']}")
            print(f"   Mode: {result['mode']}")
            print(f"   Price ID: {result['price_id']}")
            print(f"\n🔗 Checkout URL:")
            print(f"   {result['checkout_url']}")
            print()
            
            sys.exit(0)
            
        except Exception as e:
            print(f"\n❌ Error: {e}")
            sys.exit(1)
    
    # Stripe billing portal mode
    if args.create_portal_session:
        from stripe_portal import create_portal_session_for_email
        
        if not args.email:
            print("❌ --email required for portal session creation")
            print("Usage: python main.py --create-portal-session --email user@example.com")
            sys.exit(1)
        
        print("="*70)
        print("Creating Stripe Billing Portal Session")
        print("="*70)
        print(f"\nEmail: {args.email}")
        print()
        
        try:
            # Create portal session
            result = create_portal_session_for_email(args.email)
            
            print(f"✅ Portal session created:")
            print(f"   Session ID: {result['session_id']}")
            print(f"   User ID: {result['user_id']}")
            print(f"   Status: {result['status']}")
            print(f"\n🔗 Portal URL:")
            print(f"   {result['portal_url']}")
            print()
            
            sys.exit(0)
            
        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    # Schema validation mode
    if args.validate_schema:
        validate_schema()
        return
    
    # Dry run mode
    if args.dry_run:
        dry_run(user_filter=args.user)
        return
    
    # Generate-only mode
    if args.generate_only:
        from generate_pipeline_v2 import generate_digest
        
        if not args.user:
            print("ERROR: --generate-only requires --user")
            sys.exit(1)
        
        success = generate_digest(
            user_id=args.user,
            sheet_url=SIGNALBRIEF_SHEET_URL,
            limit_episodes=args.limit_episodes,
            allow_processing=args.allow_processing
        )
        
        sys.exit(0 if success else 1)
    
    # Normal processing mode
    from generate_pipeline_v2 import generate_digest
    
    print("="*70)
    print("SignalBrief SaaS - Normal Processing Mode")
    print("="*70)
    print()
    
    # Determine target users
    target_users = []
    
    if args.user:
        # Specific user requested
        print(f"Target: {args.user}")
        target_users = [{'user_id': args.user, 'email': args.user}]
    else:
        # All active users
        print("Target: All active users")
        try:
            active_users = list_active_users()
            target_users = active_users
            print(f"Found {len(target_users)} active user(s)")
        except Exception as e:
            print(f"❌ Error listing users: {e}")
            sys.exit(1)
    
    if not target_users:
        print("\n⚠️  No users to process")
        sys.exit(0)
    
    print()
    print("Settings:")
    print(f"  allow_processing: {args.allow_processing}")
    print(f"  limit_episodes: {args.limit_episodes if args.limit_episodes else 'None'}")
    print(f"  email_enabled: {EMAIL_ENABLED}")
    print()
    
    # Process each user
    results = []
    for i, user in enumerate(target_users, 1):
        user_id = user['user_id']
        user_email = user.get('email', user_id)
        
        print(f"\n{'='*70}")
        print(f"Processing user {i}/{len(target_users)}: {user_email}")
        print(f"{'='*70}")
        
        try:
            success = generate_digest(
                user_id=user_id,
                sheet_url=SIGNALBRIEF_SHEET_URL,
                limit_episodes=args.limit_episodes,
                allow_processing=args.allow_processing
            )
            results.append({'user_id': user_id, 'success': success})
        except Exception as e:
            print(f"\n❌ Error processing {user_email}: {e}")
            results.append({'user_id': user_id, 'success': False, 'error': str(e)})
    
    # Summary
    print(f"\n{'='*70}")
    print("PROCESSING SUMMARY")
    print(f"{'='*70}")
    print(f"Total users: {len(results)}")
    print(f"Successful: {sum(1 for r in results if r['success'])}")
    print(f"Failed: {sum(1 for r in results if not r['success'])}")
    print()
    
    # Exit with error if any failed
    if any(not r['success'] for r in results):
        sys.exit(1)
    else:
        sys.exit(0)

if __name__ == '__main__':
    main()
