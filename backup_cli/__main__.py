#!/usr/bin/env python3
"""
Main entry cho công cụ backup-cli.

Cách sử dụng:
    python -m backup_cli <command> [args...]
    
Hoặc nếu đã cài đặt:
    backup-cli <command> [args...]
"""

from .cli import main

if __name__ == '__main__':
    main()
