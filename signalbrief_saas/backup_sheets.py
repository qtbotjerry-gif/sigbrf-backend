#!/usr/bin/env python3
"""
SignalBrief - Sheets Backup Script
Exports all SB_* tables to JSON files nightly
"""
import os
import json
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
from signalbrief_config import SIGNALBRIEF_SHEET_URL

CREDENTIALS_FILE = '/Users/jerry/google_credentials.json'
BACKUP_DIR = '/Users/jerry/backups/sigbrf'


def backup_all_sheets():
    """Backup all SB_* sheets to JSON files"""
    # Ensure backup directory exists
    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    # Create timestamp for this backup
    timestamp = datetime.now()
    date_str = timestamp.strftime('%Y-%m-%d')
    time_str = timestamp.strftime('%H-%M-%S')
    
    backup_file = os.path.join(BACKUP_DIR, f'{date_str}.json')
    
    print("="*70)
    print("SIGNALBRIEF SHEETS BACKUP")
    print("="*70)
    print(f"Date: {date_str} {time_str}")
    print(f"Output: {backup_file}")
    print()
    
    # Connect to sheets
    scopes = ['https://www.googleapis.com/auth/spreadsheets']
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
    client = gspread.authorize(creds)
    
    spreadsheet = client.open_by_url(SIGNALBRIEF_SHEET_URL)
    
    # Get all worksheets
    worksheets = spreadsheet.worksheets()
    
    backup_data = {
        'backup_timestamp': timestamp.isoformat(),
        'spreadsheet_id': spreadsheet.id,
        'spreadsheet_title': spreadsheet.title,
        'sheets': {}
    }
    
    # Backup each SB_* sheet
    for worksheet in worksheets:
        sheet_name = worksheet.title
        
        # Only backup SB_* tables and Form Responses
        if sheet_name.startswith('SB_') or 'Form Responses' in sheet_name:
            print(f"Backing up {sheet_name}...")
            
            try:
                # Get all data
                all_data = worksheet.get_all_values()
                
                if all_data:
                    headers = all_data[0]
                    rows = all_data[1:]
                    
                    backup_data['sheets'][sheet_name] = {
                        'headers': headers,
                        'rows': rows,
                        'row_count': len(rows),
                        'col_count': len(headers)
                    }
                    
                    print(f"  ✓ {len(rows)} rows, {len(headers)} columns")
                else:
                    backup_data['sheets'][sheet_name] = {
                        'headers': [],
                        'rows': [],
                        'row_count': 0,
                        'col_count': 0
                    }
                    print(f"  ✓ Empty sheet")
            
            except Exception as e:
                print(f"  ✗ Error: {e}")
                backup_data['sheets'][sheet_name] = {
                    'error': str(e)
                }
    
    print()
    
    # Write backup file
    print(f"Writing backup file...")
    with open(backup_file, 'w') as f:
        json.dump(backup_data, f, indent=2)
    
    file_size = os.path.getsize(backup_file)
    file_size_mb = file_size / (1024 * 1024)
    
    print(f"✓ Backup written: {backup_file}")
    print(f"  Size: {file_size_mb:.2f} MB")
    print()
    
    # Summary
    print("="*70)
    print("BACKUP COMPLETE")
    print("="*70)
    print(f"Sheets backed up: {len(backup_data['sheets'])}")
    
    total_rows = sum(
        sheet.get('row_count', 0)
        for sheet in backup_data['sheets'].values()
        if isinstance(sheet, dict)
    )
    print(f"Total rows: {total_rows}")
    print()
    
    # Cleanup old backups (keep last 30 days)
    cleanup_old_backups(days_to_keep=30)
    
    return backup_file


def cleanup_old_backups(days_to_keep=30):
    """Remove backup files older than N days"""
    import time
    
    if not os.path.exists(BACKUP_DIR):
        return
    
    print("Checking for old backups...")
    
    now = time.time()
    cutoff = now - (days_to_keep * 86400)  # days to seconds
    
    removed = 0
    for filename in os.listdir(BACKUP_DIR):
        if filename.endswith('.json'):
            filepath = os.path.join(BACKUP_DIR, filename)
            file_mtime = os.path.getmtime(filepath)
            
            if file_mtime < cutoff:
                try:
                    os.remove(filepath)
                    removed += 1
                    print(f"  Removed old backup: {filename}")
                except Exception as e:
                    print(f"  Error removing {filename}: {e}")
    
    if removed > 0:
        print(f"✓ Removed {removed} old backup(s)")
    else:
        print("✓ No old backups to remove")
    
    print()


def list_backups():
    """List available backups"""
    if not os.path.exists(BACKUP_DIR):
        print("No backups directory found")
        return
    
    backups = []
    for filename in os.listdir(BACKUP_DIR):
        if filename.endswith('.json'):
            filepath = os.path.join(BACKUP_DIR, filename)
            file_size = os.path.getsize(filepath)
            file_mtime = os.path.getmtime(filepath)
            
            backups.append({
                'filename': filename,
                'path': filepath,
                'size_mb': file_size / (1024 * 1024),
                'modified': datetime.fromtimestamp(file_mtime)
            })
    
    backups.sort(key=lambda x: x['modified'], reverse=True)
    
    print("="*70)
    print("AVAILABLE BACKUPS")
    print("="*70)
    print()
    
    if not backups:
        print("No backups found")
    else:
        for backup in backups:
            print(f"{backup['filename']}")
            print(f"  Date: {backup['modified'].strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  Size: {backup['size_mb']:.2f} MB")
            print(f"  Path: {backup['path']}")
            print()
    
    print(f"Total backups: {len(backups)}")
    print()


def restore_from_backup(backup_file):
    """
    Restore from backup (prints instructions, does not auto-restore)
    
    This is intentionally manual to prevent accidental data loss.
    """
    if not os.path.exists(backup_file):
        print(f"Backup file not found: {backup_file}")
        return False
    
    with open(backup_file, 'r') as f:
        backup_data = json.load(f)
    
    print("="*70)
    print("RESTORE FROM BACKUP")
    print("="*70)
    print(f"Backup file: {backup_file}")
    print(f"Backup date: {backup_data['backup_timestamp']}")
    print(f"Sheets: {len(backup_data['sheets'])}")
    print()
    
    print("⚠️  MANUAL RESTORE REQUIRED")
    print()
    print("To restore data:")
    print("1. Open backup file in a text editor or Python")
    print("2. Review the data to ensure it's correct")
    print("3. Manually copy/paste into Google Sheets")
    print()
    print("Or use gspread to programmatically restore:")
    print(f"  python3 -c \"import json; import gspread; ...\"")
    print()
    print("⚠️  Automatic restore is intentionally disabled to prevent accidental data loss")
    print()
    
    return True


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == 'list':
            list_backups()
        elif command == 'restore' and len(sys.argv) > 2:
            restore_from_backup(sys.argv[2])
        else:
            print("Usage:")
            print("  python3 backup_sheets.py           # Create backup")
            print("  python3 backup_sheets.py list      # List backups")
            print("  python3 backup_sheets.py restore <file>  # Restore info")
            sys.exit(1)
    else:
        # Default: create backup
        try:
            backup_file = backup_all_sheets()
            print(f"✅ Backup complete: {backup_file}")
        except Exception as e:
            print(f"❌ Backup failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
