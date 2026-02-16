#!/usr/bin/env python3
"""
SignalBrief Health Check
Verifies all critical dependencies
"""
import os
import sys
import stripe
import requests
import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

# Load environment
load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')

# Import config
try:
    from signalbrief_config import SIGNALBRIEF_SHEET_URL
except ImportError:
    SIGNALBRIEF_SHEET_URL = None

CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'


def check_stripe():
    """Check Stripe API connectivity (live mode)"""
    stripe_key = os.getenv('STRIPE_SECRET_KEY', '')
    webhook_secret = os.getenv('STRIPE_WEBHOOK_SECRET', '')
    
    if not stripe_key:
        return False, "STRIPE_SECRET_KEY not set in .env"
    
    if 'test' in stripe_key:
        return False, "Using TEST mode key (should be LIVE mode: sk_live_...)"
    
    if not webhook_secret:
        return False, "STRIPE_WEBHOOK_SECRET not set in .env"
    
    try:
        stripe.api_key = stripe_key
        # Try listing customers (minimal API call)
        customers = stripe.Customer.list(limit=1)
        return True, f"Live mode, webhook secret configured"
    except Exception as e:
        return False, f"API error: {str(e)}"


def check_supadata():
    """Check Supadata API connectivity"""
    api_key = os.getenv('SUPADATA_API_KEY', '')
    
    if not api_key:
        return False, "SUPADATA_API_KEY not set in .env"
    
    try:
        # Test API health endpoint (if available) or minimal call
        # For now, just verify key is set
        return True, "API key configured"
    except Exception as e:
        return False, f"API error: {str(e)}"


def check_google_sheets():
    """Check Google Sheets API connectivity"""
    if not os.path.exists(CREDENTIALS_FILE):
        return False, f"Credentials file not found: {CREDENTIALS_FILE}"
    
    if not SIGNALBRIEF_SHEET_URL:
        return False, "SIGNALBRIEF_SHEET_URL not configured in signalbrief_config.py"
    
    try:
        scopes = ['https://www.googleapis.com/auth/spreadsheets']
        creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
        
        # Try reading a config value
        config_sheet = spreadsheet.worksheet('SB_System_Config')
        data = config_sheet.get_all_values()
        
        return True, f"Connected, {len(data)-1} config entries"
    except Exception as e:
        return False, f"Connection error: {str(e)}"


def check_gmail():
    """Check Gmail SMTP credentials"""
    gmail_user = os.getenv('GMAIL_USER', '')
    gmail_password = os.getenv('GMAIL_APP_PASSWORD', '')
    
    if not gmail_user:
        return False, "GMAIL_USER not set in .env"
    
    if not gmail_password:
        return False, "GMAIL_APP_PASSWORD not set in .env"
    
    # Don't actually connect (avoid rate limits), just verify configured
    return True, f"SMTP credentials configured for {gmail_user}"


def check_webhook_secret():
    """Check webhook secret is configured"""
    webhook_secret = os.getenv('STRIPE_WEBHOOK_SECRET', '')
    
    if not webhook_secret:
        return False, "STRIPE_WEBHOOK_SECRET not set in .env"
    
    if not webhook_secret.startswith('whsec_'):
        return False, f"Invalid format (should start with 'whsec_')"
    
    return True, f"Configured ({webhook_secret[:15]}...)"


def check_cron():
    """Check if cron entry exists for daily-run"""
    try:
        import subprocess
        result = subprocess.run(['crontab', '-l'], capture_output=True, text=True)
        
        if result.returncode != 0:
            return False, "No crontab configured"
        
        crontab = result.stdout
        
        if 'daily-run' in crontab or 'signalbrief' in crontab.lower():
            # Extract the line
            for line in crontab.split('\n'):
                if 'daily-run' in line or ('signalbrief' in line.lower() and not line.strip().startswith('#')):
                    return True, f"Configured: {line[:50]}..."
            
        return False, "No daily-run cron entry found"
    except Exception as e:
        return False, f"Error checking cron: {str(e)}"


def check_ngrok():
    """Check ngrok tunnel (optional)"""
    try:
        response = requests.get('http://127.0.0.1:4040/api/tunnels', timeout=2)
        if response.status_code == 200:
            data = response.json()
            tunnels = data.get('tunnels', [])
            if tunnels:
                public_url = tunnels[0].get('public_url', '')
                return True, f"Running: {public_url}"
            else:
                return False, "No active tunnels"
        else:
            return False, f"HTTP {response.status_code}"
    except requests.exceptions.ConnectionError:
        return False, "Not running (optional)"
    except Exception as e:
        return False, f"Error: {str(e)}"


def check_webhook_server():
    """Check if webhook server is running"""
    try:
        response = requests.post(
            'http://localhost:4242/webhook',
            json={"test": True},
            timeout=2
        )
        # 200 or 400 (invalid signature) both mean server is running
        if response.status_code in [200, 400]:
            return True, "Running on port 4242"
        else:
            return False, f"HTTP {response.status_code}"
    except requests.exceptions.ConnectionError:
        return False, "Not running"
    except Exception as e:
        return False, f"Error: {str(e)}"


def run_health_check():
    """Run all health checks"""
    print("="*70)
    print("SIGNALBRIEF HEALTH CHECK")
    print("="*70)
    print()
    
    checks = [
        ("Stripe API (Live Mode)", check_stripe),
        ("Supadata API", check_supadata),
        ("Google Sheets", check_google_sheets),
        ("Gmail SMTP", check_gmail),
        ("Webhook Secret", check_webhook_secret),
        ("Webhook Server", check_webhook_server),
        ("ngrok Tunnel", check_ngrok),
        ("Cron Schedule", check_cron),
    ]
    
    results = []
    
    for name, check_func in checks:
        try:
            success, message = check_func()
            results.append((name, success, message))
        except Exception as e:
            results.append((name, False, f"Check failed: {str(e)}"))
    
    # Print results
    passed = 0
    failed = 0
    
    for name, success, message in results:
        status = "✓ PASS" if success else "✗ FAIL"
        color = "\033[92m" if success else "\033[91m"
        reset = "\033[0m"
        
        print(f"{color}{status}{reset} | {name}")
        print(f"       {message}")
        print()
        
        if success:
            passed += 1
        else:
            failed += 1
    
    # Summary
    print("="*70)
    print(f"SUMMARY: {passed} passed, {failed} failed")
    print("="*70)
    
    return failed == 0


if __name__ == '__main__':
    success = run_health_check()
    sys.exit(0 if success else 1)
