#!/usr/bin/env python3
"""
Centralized error logging for SignalBrief
All critical failures logged to /Users/jerry/logs/sigbrf_errors.log
"""
import os
from datetime import datetime

ERROR_LOG_FILE = '/Users/jerry/logs/sigbrf_errors.log'


def ensure_log_dir():
    """Ensure log directory exists"""
    log_dir = os.path.dirname(ERROR_LOG_FILE)
    os.makedirs(log_dir, exist_ok=True)


def log_error(event_type, error_message, user_email=None, additional_context=None):
    """
    Log critical error to centralized error log
    
    Args:
        event_type: Type of event (e.g., "stripe_webhook", "email_send", "sheets_write")
        error_message: The error message or exception
        user_email: User email if available
        additional_context: Dict of additional context (optional)
    """
    ensure_log_dir()
    
    timestamp = datetime.now().isoformat()
    
    log_entry = f"[{timestamp}] {event_type.upper()}"
    
    if user_email:
        log_entry += f" | User: {user_email}"
    
    log_entry += f" | Error: {error_message}"
    
    if additional_context:
        context_str = " | ".join([f"{k}={v}" for k, v in additional_context.items()])
        log_entry += f" | Context: {context_str}"
    
    log_entry += "\n"
    
    try:
        with open(ERROR_LOG_FILE, 'a') as f:
            f.write(log_entry)
    except Exception as e:
        # If logging fails, print to stderr
        print(f"ERROR LOGGING FAILED: {e}", file=__import__('sys').stderr)
        print(f"Original error: {log_entry}", file=__import__('sys').stderr)


def log_stripe_webhook_error(event_type, error, customer_email=None, event_id=None):
    """Log Stripe webhook processing error"""
    context = {}
    if event_id:
        context['event_id'] = event_id
    
    log_error(
        event_type=f"stripe_webhook_{event_type}",
        error_message=str(error),
        user_email=customer_email,
        additional_context=context
    )


def log_sheets_error(operation, error, user_email=None, sheet_name=None):
    """Log Google Sheets operation error"""
    context = {}
    if sheet_name:
        context['sheet'] = sheet_name
    
    log_error(
        event_type=f"sheets_{operation}",
        error_message=str(error),
        user_email=user_email,
        additional_context=context
    )


def log_email_error(error, recipient_email, email_type="digest"):
    """Log email send failure"""
    log_error(
        event_type=f"email_send_{email_type}",
        error_message=str(error),
        user_email=recipient_email
    )


def log_api_error(api_name, error, operation=None):
    """Log external API error (Supadata, Claude, etc.)"""
    context = {}
    if operation:
        context['operation'] = operation
    
    log_error(
        event_type=f"api_{api_name}",
        error_message=str(error),
        additional_context=context
    )


if __name__ == '__main__':
    # Test the logger
    print(f"Error log file: {ERROR_LOG_FILE}")
    
    log_error("test", "This is a test error", user_email="test@example.com")
    log_stripe_webhook_error("checkout.session.completed", "Test error", customer_email="test@example.com", event_id="evt_test_123")
    log_sheets_error("write", "Test sheets error", user_email="test@example.com", sheet_name="SB_Users")
    log_email_error("Test email error", "test@example.com")
    log_api_error("supadata", "Test API error", operation="fetch_transcript")
    
    print(f"\n✓ Test errors logged to {ERROR_LOG_FILE}")
    print("\nRecent errors:")
    os.system(f"tail -5 {ERROR_LOG_FILE}")
