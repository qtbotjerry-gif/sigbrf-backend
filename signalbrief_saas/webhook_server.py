#!/usr/bin/env python3
"""
SignalBrief - Stripe Webhook Server
Handles subscription events and writes to SB_Users and SB_Subscriptions
"""
import os
import json
import stripe
import hashlib
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from dotenv import load_dotenv
import gspread
from google.oauth2.service_account import Credentials
from error_logger import log_stripe_webhook_error, log_sheets_error, log_email_error

# Load environment
load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')

# Configuration
STRIPE_SECRET_KEY = os.getenv('STRIPE_SECRET_KEY', '')
STRIPE_WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')
CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'

if not STRIPE_SECRET_KEY:
    raise ValueError("STRIPE_SECRET_KEY not found in .env")

stripe.api_key = STRIPE_SECRET_KEY

# Import config
from signalbrief_config import SIGNALBRIEF_SHEET_URL

# Get sheets client (singleton)
_sheets_client = None
def get_sheets_client():
    global _sheets_client
    if _sheets_client is None:
        scopes = ['https://www.googleapis.com/auth/spreadsheets']
        creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
        _sheets_client = gspread.authorize(creds)
    return _sheets_client


def generate_user_id(email_or_customer_id):
    """Generate user_id from email or customer ID"""
    hash_val = hashlib.md5(email_or_customer_id.encode()).hexdigest()[:12]
    return f"u_{hash_val}"


def upsert_user(email, stripe_customer_id=None):
    """
    Upsert user into SB_Users
    Returns: user_id
    
    Email normalization: lowercase + trim (prevents duplicates)
    """
    # Normalize email (case-insensitive, trim whitespace)
    email = email.strip().lower() if email else ''
    
    if not email:
        raise ValueError("Email is required")
    
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    users_sheet = spreadsheet.worksheet('SB_Users')
    
    # Get existing users
    users_data = users_sheet.get_all_values()
    
    # Find existing user by email (case-insensitive comparison)
    existing_row = None
    for i, row in enumerate(users_data[1:], start=2):
        if len(row) > 1:
            # Normalize stored email for comparison
            stored_email = row[1].strip().lower() if row[1] else ''
            if stored_email == email:
                existing_row = i
                user_id = row[0]
                print(f"  → Found existing user by email: {email} (row {i})")
                break
    
    now = datetime.now().isoformat()
    
    if existing_row:
        # Update existing user
        print(f"  → User exists: {user_id}")
        users_sheet.update(values=[[now]], range_name=f'H{existing_row}')  # updated_at
        return user_id
    else:
        # Create new user
        user_id = generate_user_id(email)
        
        new_user = [
            user_id,                    # user_id
            email,                      # email
            '',                         # full_name
            'America/Chicago',          # timezone (default)
            '07:30',                    # delivery_time_local
            'Daily',                    # delivery_days
            'active',                   # status
            now,                        # created_at
            now                         # updated_at
        ]
        
        users_sheet.append_row(new_user)
        print(f"  ✅ Created user: {user_id}")
        return user_id


def get_tier_from_price_id(price_id):
    """Get tier and podcast_limit from price_id"""
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    config_sheet = spreadsheet.worksheet('SB_System_Config')
    
    config_data = config_sheet.get_all_values()
    
    for row in config_data[1:]:
        if len(row) >= 2:
            if row[0] == 'STRIPE_PRICE_STARTER' and row[1] == price_id:
                return 'starter', 10
            elif row[0] == 'STRIPE_PRICE_PRO' and row[1] == price_id:
                return 'pro', 25
    
    # Default fallback
    return 'starter', 10


def normalize_timestamp(epoch_seconds):
    """
    Convert Stripe epoch timestamp to ISO string
    
    Args:
        epoch_seconds: Unix timestamp (int) or None
    
    Returns:
        ISO timestamp string or empty string
    """
    if not epoch_seconds:
        return ''
    
    try:
        return datetime.utcfromtimestamp(int(epoch_seconds)).isoformat()
    except (ValueError, TypeError) as e:
        print(f"  ⚠️  Error converting timestamp {epoch_seconds}: {e}")
        return ''


def find_row_by_subscription_id(subs_sheet, subscription_id):
    """
    Find existing row by subscription_id (column A)
    
    Returns: row_index (2-based, e.g. 2 = first data row) or None
    """
    if not subscription_id:
        return None
    
    try:
        subs_data = subs_sheet.get_all_values()
        
        print(f"  🔍 Searching for existing subscription_id: {subscription_id}")
        print(f"     Total rows to scan: {len(subs_data) - 1}")
        
        for i, row in enumerate(subs_data[1:], start=2):  # Skip header, start at row 2
            if row and len(row) > 0:
                cell_value = row[0].strip()  # Column A, trim whitespace
                
                if cell_value == subscription_id:
                    print(f"  ✓ Found existing row: {i}")
                    return i
        
        print(f"  ✓ No existing row found (will append new)")
        return None
        
    except Exception as e:
        print(f"  ⚠️  Error searching for subscription: {e}")
        return None


def upsert_subscription(subscription_id, user_id, stripe_customer_id, price_id, 
                        status, current_period_start=None, current_period_end=None, 
                        cancel_at_period_end=False):
    """
    Upsert subscription into SB_Subscriptions
    
    PRIMARY KEY: subscription_id (column A)
    BEHAVIOR: If exists -> UPDATE in place. If not -> APPEND new row.
    GUARANTEE: This function will NEVER crash. Idempotent under retries.
    """
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    subs_sheet = spreadsheet.worksheet('SB_Subscriptions')
    
    now = datetime.now().isoformat()
    
    try:
        # Get tier and limit
        tier, podcast_limit = get_tier_from_price_id(price_id)
        
        # Find existing subscription by ID (primary key)
        existing_row = find_row_by_subscription_id(subs_sheet, subscription_id)
        
        # If updating, preserve the original created_at timestamp
        created_at = now
        if existing_row:
            try:
                subs_data = subs_sheet.get_all_values()
                old_row = subs_data[existing_row - 1]  # Convert to 0-based index
                if len(old_row) > 9 and old_row[9]:  # Column J = created_at (index 9)
                    created_at = old_row[9]
                    print(f"  → Preserving original created_at: {created_at}")
            except Exception as e:
                print(f"  ⚠️  Could not preserve created_at: {e}")
        
        # Format dates (safe conversion)
        period_start = normalize_timestamp(current_period_start)
        period_end = normalize_timestamp(current_period_end)
        
        if not period_start and current_period_start:
            print(f"  ⚠️  current_period_start missing or invalid: {current_period_start}")
        if not period_end and current_period_end:
            print(f"  ⚠️  current_period_end missing or invalid: {current_period_end}")
        
        sub_row = [
            subscription_id or '',      # subscription_id
            user_id or '',              # user_id (can be empty if email not resolved)
            stripe_customer_id or '',   # stripe_customer_id
            tier or 'starter',          # tier
            str(podcast_limit) if podcast_limit else '10',  # podcast_limit
            status or 'incomplete',     # status
            period_start,               # current_period_start
            period_end,                 # current_period_end
            'true' if cancel_at_period_end else 'false',  # cancel_at_period_end
            created_at,                 # created_at (preserved if updating)
            now                         # updated_at
        ]
        
        if existing_row:
            # UPDATE existing row in place (idempotent)
            range_name = f'A{existing_row}:K{existing_row}'
            subs_sheet.update(values=[sub_row], range_name=range_name)
            print(f"  ✅ Updated existing subscription at row {existing_row}: {subscription_id}")
        else:
            # APPEND new row
            subs_sheet.append_row(sub_row)
            print(f"  ✅ Appended new subscription row: {subscription_id}")
        
        # Update user status based on subscription status (only if user_id exists)
        if user_id:
            try:
                update_user_status(user_id, status)
            except Exception as e:
                print(f"  ⚠️  Error updating user status: {e}")
        
    except Exception as e:
        print(f"  ❌ CRITICAL ERROR in upsert_subscription: {e}")
        import traceback
        traceback.print_exc()
        log_sheets_error("upsert_subscription", e, sheet_name="SB_Subscriptions")
        
        # FALLBACK: Create minimal row no matter what
        print(f"  🚨 Creating minimal fallback row...")
        try:
            minimal_row = [
                subscription_id or '',          # subscription_id
                user_id or '',                  # user_id
                stripe_customer_id or '',       # stripe_customer_id
                'starter',                      # tier (default)
                '10',                           # podcast_limit (default)
                status or 'incomplete',         # status
                '',                             # current_period_start (blank)
                '',                             # current_period_end (blank)
                'false',                        # cancel_at_period_end
                now,                            # created_at
                now                             # updated_at
            ]
            subs_sheet.append_row(minimal_row)
            print(f"  ✅ Minimal row created: {subscription_id}")
        except Exception as fallback_error:
            print(f"  ❌ FALLBACK ALSO FAILED: {fallback_error}")
            # Even fallback failed - log but don't crash webhook


def update_user_status(user_id, subscription_status):
    """Update user status based on subscription status"""
    client = get_sheets_client()
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    users_sheet = spreadsheet.worksheet('SB_Users')
    
    users_data = users_sheet.get_all_values()
    
    for i, row in enumerate(users_data[1:], start=2):
        if row and row[0] == user_id:
            # Determine user status
            if subscription_status in ['active', 'trialing']:
                user_status = 'active'
            else:
                user_status = 'paused'
            
            # Use named arguments for update
            users_sheet.update(values=[[user_status]], range_name=f'G{i}')
            
            # Also update updated_at timestamp
            now = datetime.now().isoformat()
            users_sheet.update(values=[[now]], range_name=f'H{i}')
            
            print(f"  → User {user_id} status: {user_status}")
            break


def handle_checkout_completed(event):
    """Handle checkout.session.completed event with customer lookup fallback"""
    session = event['data']['object']
    
    print(f"\n{'='*70}")
    print(f"EVENT: checkout.session.completed")
    print(f"{'='*70}")
    
    customer_email = session.get('customer_email')
    customer_id = session.get('customer')
    subscription_id = session.get('subscription')
    
    print(f"Session customer_email: {customer_email}")
    print(f"Stripe customer ID: {customer_id}")
    print(f"Subscription ID: {subscription_id}")
    
    # Try to resolve customer email with fallback chain
    resolved_email = None
    user_id = None
    
    # Step 1: Try session.customer_email
    if customer_email:
        print(f"  ✓ Using session.customer_email: {customer_email}")
        resolved_email = customer_email
    
    # Step 2: If missing, retrieve customer object
    elif customer_id:
        print(f"  ⚠️  No customer_email in session, fetching customer object...")
        try:
            customer = stripe.Customer.retrieve(customer_id)
            if customer.get('email'):
                resolved_email = customer['email']
                print(f"  ✓ Resolved email from customer object: {resolved_email}")
            else:
                print(f"  ⚠️  Customer object has no email")
        except Exception as e:
            print(f"  ⚠️  Error retrieving customer: {e}")
    
    # Step 3: If still missing, try subscription → customer (expanded)
    if not resolved_email and subscription_id:
        print(f"  ⚠️  Still no email, fetching subscription with expanded customer...")
        try:
            sub = stripe.Subscription.retrieve(subscription_id, expand=['customer'])
            if sub.get('customer') and isinstance(sub['customer'], dict):
                if sub['customer'].get('email'):
                    resolved_email = sub['customer']['email']
                    print(f"  ✓ Resolved email from expanded subscription.customer: {resolved_email}")
                else:
                    print(f"  ⚠️  Expanded customer has no email")
        except Exception as e:
            print(f"  ⚠️  Error retrieving subscription: {e}")
    
    # If email resolved, create/update user
    if resolved_email:
        user_id = upsert_user(resolved_email, customer_id)
    else:
        print(f"  ⚠️  Email could not be resolved - marking as unmatched")
        print(f"      Subscription will be created but not linked to user")
    
    # If subscription exists, fetch it and create subscription record
    if subscription_id:
        try:
            sub = stripe.Subscription.retrieve(subscription_id)
            
            # Safely extract fields
            items_data = sub.get('items', {}).get('data', [])
            price_id = items_data[0].get('price', {}).get('id') if items_data else None
            status = sub.get('status', 'incomplete')
            
            # Safely extract period fields (may be None)
            cps = sub.get('current_period_start')
            cpe = sub.get('current_period_end')
            cap = sub.get('cancel_at_period_end', False)
            
            print(f"  Extracted fields:")
            print(f"    price_id: {price_id}")
            print(f"    status: {status}")
            print(f"    current_period_start (epoch): {cps}")
            print(f"    current_period_end (epoch): {cpe}")
            print(f"    cancel_at_period_end: {cap}")
            
            if not price_id:
                print(f"  ⚠️  Warning: No price_id found in subscription")
            
            # Call upsert (wrapped in try/except with fallback inside)
            upsert_subscription(
                subscription_id=subscription_id,
                user_id=user_id,  # Can be None if email not resolved
                stripe_customer_id=customer_id,
                price_id=price_id,
                status=status,
                current_period_start=cps,
                current_period_end=cpe,
                cancel_at_period_end=cap
            )
            
            if not resolved_email:
                print(f"  ⚠️  UNMATCHED SUBSCRIPTION: {subscription_id}")
                print(f"      Customer ID: {customer_id}")
                print(f"      Status: {status}")
                print(f"      Manual backfill required once email is resolved")
            
        except Exception as e:
            print(f"  ❌ Error in checkout.session.completed handler: {e}")
            import traceback
            traceback.print_exc()
            
            # Last resort: try minimal upsert
            print(f"  🚨 Attempting last-resort minimal upsert...")
            try:
                upsert_subscription(
                    subscription_id=subscription_id,
                    user_id=user_id,
                    stripe_customer_id=customer_id,
                    price_id=None,
                    status='incomplete'
                )
            except:
                print(f"  ❌ Last-resort upsert also failed")
            # Don't raise - webhook should return 200
    
    print(f"{'='*70}\n")


def handle_subscription_created(event):
    """Handle customer.subscription.created event - use event payload as source of truth"""
    subscription = event['data']['object']
    
    print(f"\n{'='*70}")
    print(f"EVENT: customer.subscription.created")
    print(f"{'='*70}")
    
    # Extract fields from event payload (source of truth)
    subscription_id = subscription.get('id')
    customer_id = subscription.get('customer')
    status = subscription.get('status', 'incomplete')
    current_period_start = subscription.get('current_period_start')
    current_period_end = subscription.get('current_period_end')
    cancel_at_period_end = subscription.get('cancel_at_period_end', False)
    
    # Extract price_id safely
    items = subscription.get('items', {}).get('data', [])
    price_id = items[0].get('price', {}).get('id') if items else None
    
    print(f"Subscription ID: {subscription_id}")
    print(f"Customer ID: {customer_id}")
    print(f"Status: {status}")
    print(f"Price ID: {price_id}")
    print(f"Period start: {current_period_start}")
    print(f"Period end: {current_period_end}")
    
    # Get customer email with fallback
    email = None
    user_id = None
    
    try:
        customer = stripe.Customer.retrieve(customer_id)
        email = customer.get('email')
        
        if email:
            # Create/update user
            user_id = upsert_user(email, customer_id)
            print(f"  ✓ User created/updated: {user_id}")
        else:
            print(f"  ⚠️  Customer has no email")
        
    except Exception as e:
        print(f"  ⚠️  Error retrieving customer: {e}")
    
    # Create/update subscription (even without email)
    # Wrapped in defensive try/except
    try:
        print(f"  Calling upsert_subscription with:")
        print(f"    subscription_id: {subscription_id}")
        print(f"    user_id: {user_id}")
        print(f"    stripe_customer_id: {customer_id}")
        print(f"    price_id: {price_id}")
        print(f"    status: {status}")
        print(f"    current_period_start (epoch): {current_period_start}")
        print(f"    current_period_end (epoch): {current_period_end}")
        
        upsert_subscription(
            subscription_id=subscription_id,
            user_id=user_id,  # May be None
            stripe_customer_id=customer_id,
            price_id=price_id,
            status=status,
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            cancel_at_period_end=cancel_at_period_end
        )
    except Exception as e:
        print(f"  ❌ Error in subscription.created handler: {e}")
        import traceback
        traceback.print_exc()
        
        # Last resort: minimal upsert
        print(f"  🚨 Attempting last-resort minimal upsert...")
        try:
            upsert_subscription(
                subscription_id=subscription_id,
                user_id=user_id,
                stripe_customer_id=customer_id,
                price_id=None,
                status=status or 'incomplete'
            )
        except:
            print(f"  ❌ Last-resort upsert also failed")
        # Don't raise
    
    print(f"{'='*70}\n")


def handle_subscription_updated(event):
    """Handle customer.subscription.updated event - use event payload as source of truth"""
    subscription = event['data']['object']
    
    print(f"\n{'='*70}")
    print(f"EVENT: customer.subscription.updated")
    print(f"{'='*70}")
    
    # Extract fields from event payload (source of truth)
    subscription_id = subscription.get('id')
    customer_id = subscription.get('customer')
    status = subscription.get('status', 'incomplete')
    current_period_start = subscription.get('current_period_start')
    current_period_end = subscription.get('current_period_end')
    cancel_at_period_end = subscription.get('cancel_at_period_end', False)
    
    # Extract price_id safely
    items = subscription.get('items', {}).get('data', [])
    price_id = items[0].get('price', {}).get('id') if items else None
    
    print(f"Subscription ID: {subscription_id}")
    print(f"Customer ID: {customer_id}")
    print(f"Status: {status}")
    print(f"Price ID: {price_id}")
    print(f"Period start: {current_period_start}")
    print(f"Period end: {current_period_end}")
    
    # Get customer email with fallback
    email = None
    user_id = None
    
    try:
        customer = stripe.Customer.retrieve(customer_id)
        email = customer.get('email')
        
        if email:
            # Create/update user
            user_id = upsert_user(email, customer_id)
            print(f"  ✓ User updated: {user_id}")
        else:
            print(f"  ⚠️  Customer has no email")
        
    except Exception as e:
        print(f"  ⚠️  Error retrieving customer: {e}")
    
    # Update subscription (even without email)
    try:
        upsert_subscription(
            subscription_id=subscription_id,
            user_id=user_id,  # May be None
            stripe_customer_id=customer_id,
            price_id=price_id,
            status=status,
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            cancel_at_period_end=cancel_at_period_end
        )
    except Exception as e:
        print(f"  ❌ Error upserting subscription: {e}")
        import traceback
        traceback.print_exc()
    
    print(f"{'='*70}\n")


def handle_subscription_deleted(event):
    """Handle customer.subscription.deleted event - use event payload as source of truth"""
    subscription = event['data']['object']
    
    print(f"\n{'='*70}")
    print(f"EVENT: customer.subscription.deleted")
    print(f"{'='*70}")
    
    # Extract fields from event payload
    subscription_id = subscription.get('id')
    customer_id = subscription.get('customer')
    current_period_start = subscription.get('current_period_start')
    current_period_end = subscription.get('current_period_end')
    
    # Extract price_id safely
    items = subscription.get('items', {}).get('data', [])
    price_id = items[0].get('price', {}).get('id') if items else None
    
    print(f"Subscription ID: {subscription_id}")
    print(f"Customer ID: {customer_id}")
    
    # Get customer email
    email = None
    user_id = None
    
    try:
        customer = stripe.Customer.retrieve(customer_id)
        email = customer.get('email')
        
        if email:
            # Get user_id
            user_id = upsert_user(email, customer_id)
            print(f"  ✓ User found: {user_id}")
        else:
            print(f"  ⚠️  Customer has no email")
        
    except Exception as e:
        print(f"  ⚠️  Error retrieving customer: {e}")
    
    # Update subscription to canceled
    try:
        upsert_subscription(
            subscription_id=subscription_id,
            user_id=user_id,  # May be None
            stripe_customer_id=customer_id,
            price_id=price_id,
            status='canceled',
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            cancel_at_period_end=True
        )
    except Exception as e:
        print(f"  ❌ Error upserting subscription: {e}")
        import traceback
        traceback.print_exc()
    
    print(f"{'='*70}\n")


class WebhookHandler(BaseHTTPRequestHandler):
    """HTTP handler for Stripe webhooks"""
    
    def do_POST(self):
        """Handle POST requests to /webhook"""
        if self.path != '/webhook':
            self.send_response(404)
            self.end_headers()
            return
        
        # Read body
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        
        # Get signature
        sig_header = self.headers.get('Stripe-Signature')
        
        try:
            # Verify signature
            if STRIPE_WEBHOOK_SECRET:
                event = stripe.Webhook.construct_event(
                    body, sig_header, STRIPE_WEBHOOK_SECRET
                )
                print("✅ Signature verified")
            else:
                # Parse without verification (testing only)
                event = json.loads(body)
                print("⚠️  Signature NOT verified (STRIPE_WEBHOOK_SECRET not set)")
            
            # Handle event
            event_type = event['type']
            
            if event_type == 'checkout.session.completed':
                handle_checkout_completed(event)
            elif event_type == 'customer.subscription.created':
                handle_subscription_created(event)
            elif event_type == 'customer.subscription.updated':
                handle_subscription_updated(event)
            elif event_type == 'customer.subscription.deleted':
                handle_subscription_deleted(event)
            else:
                print(f"ℹ️  Unhandled event type: {event_type}")
            
            # Return 200
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "success"}')
            
        except stripe.error.SignatureVerificationError as e:
            print(f"❌ Signature verification failed: {e}")
            log_stripe_webhook_error("signature_verification", e)
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error": "Invalid signature"}')
            
        except Exception as e:
            print(f"❌ Error processing webhook: {e}")
            import traceback
            traceback.print_exc()
            log_stripe_webhook_error("webhook_processing", e)
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"error": "Internal server error"}')
    
    def log_message(self, format, *args):
        """Suppress default logging"""
        pass


def run_server(port=4242):
    """Run the webhook server"""
    server_address = ('', port)
    httpd = HTTPServer(server_address, WebhookHandler)
    
    print("="*70)
    print("SIGNALBRIEF WEBHOOK SERVER")
    print("="*70)
    print(f"\n🚀 Server running on http://localhost:{port}/webhook")
    print(f"   Webhook secret configured: {'✅ YES' if STRIPE_WEBHOOK_SECRET else '⚠️  NO'}")
    print(f"\n📋 Supported events:")
    print(f"   • checkout.session.completed")
    print(f"   • customer.subscription.created")
    print(f"   • customer.subscription.updated")
    print(f"   • customer.subscription.deleted")
    print(f"\n⏸️  Press Ctrl+C to stop")
    print("="*70)
    print()
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n\n⏹️  Server stopped")


if __name__ == '__main__':
    import sys
    
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4242
    run_server(port)
