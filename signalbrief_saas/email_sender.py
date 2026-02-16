#!/usr/bin/env python3
"""
SignalBrief - Email Sender
Sends digest emails via Gmail SMTP
"""
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv
from error_logger import log_email_error

# Load environment
load_dotenv('/Users/jerry/.openclaw/workspace/signalbrief_saas/.env')

GMAIL_USER = os.getenv('GMAIL_USER', '')
GMAIL_APP_PASSWORD = os.getenv('GMAIL_APP_PASSWORD', '')


def send_email(to_email, subject, html_body, text_body):
    """
    Send email via Gmail SMTP
    
    Returns: (success, message_id_or_error)
    """
    if not GMAIL_USER or not GMAIL_APP_PASSWORD:
        return (False, "Gmail credentials not configured in .env")
    
    try:
        # Create message
        msg = MIMEMultipart('alternative')
        msg['From'] = GMAIL_USER
        msg['To'] = to_email
        msg['Subject'] = subject
        
        # Attach both plain text and HTML
        part1 = MIMEText(text_body, 'plain', 'utf-8')
        part2 = MIMEText(html_body, 'html', 'utf-8')
        
        msg.attach(part1)
        msg.attach(part2)
        
        # Connect to Gmail SMTP
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(GMAIL_USER, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        
        # Generate a pseudo message ID (Gmail doesn't return one)
        import hashlib
        import time
        message_id = hashlib.md5(f"{to_email}{subject}{time.time()}".encode()).hexdigest()[:16]
        
        return (True, f"msg_{message_id}")
        
    except Exception as e:
        log_email_error(e, to_email, email_type="digest")
        return (False, str(e))


if __name__ == '__main__':
    # Test
    print("Testing email configuration...")
    print(f"Gmail user: {GMAIL_USER[:10]}..." if GMAIL_USER else "Gmail user: NOT SET")
    print(f"Gmail app password: {'SET' if GMAIL_APP_PASSWORD else 'NOT SET'}")
    
    if GMAIL_USER and GMAIL_APP_PASSWORD:
        print("\n✅ Email credentials configured")
    else:
        print("\n❌ Email credentials missing")
        print("\nAdd to .env:")
        print("GMAIL_USER=your-email@gmail.com")
        print("GMAIL_APP_PASSWORD=your-16-char-app-password")
