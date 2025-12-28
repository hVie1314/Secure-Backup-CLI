#!/usr/bin/env python3
"""
Script demo cho backup CLI.

Script này minh họa tất cả các tính năng chính theo thứ tự:
1. Khởi tạo store
2. Tạo backup
3. Liệt kê snapshots
4. Xác minh snapshot
5. Khôi phục snapshot
6. Minh họa phát hiện corruption
7. Minh họa xác minh audit

Cách sử dụng:
    python demo.py
"""

import os
import sys
import shutil
import tempfile
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent))

from backup_cli.cli import BackupCLI
from backup_cli.test_helpers import (
    generate_test_dataset,
    corrupt_chunk,
    tamper_audit_log,
    compare_directories
)


def run_demo():
    
    # Tạo thư mục demo trong thư mục hiện tại
    demo_dir = Path(__file__).parent / 'demo_output'
    if demo_dir.exists():
        shutil.rmtree(demo_dir)
    demo_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 70)
    print("BACKUP CLI DEMO")
    print("=" * 70)
    print(f"\nDemo directory: {demo_dir}\n")
    
    # Các đường dẫn
    dataset_path = demo_dir / 'dataset'
    store_path = demo_dir / 'store'
    restore_path = demo_dir / 'restored'
    
    cli = BackupCLI()
    
    try:
        print("\n" + "-" * 70)
        print("STEP 1: Create Test Dataset")
        print("-" * 70)
        
        generate_test_dataset(dataset_path, num_files=30, seed=123)
        print(f"Created test dataset with 30 files at {dataset_path}")
        
        print("\n" + "-" * 70)
        print("STEP 2: Initialize Backup Store")
        print("-" * 70)
        
        result = cli.run(['init', str(store_path)])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 3: Create Initial Backup")
        print("-" * 70)
        
        result = cli.run([
            'backup', str(dataset_path),
            '--label', 'Initial backup v1.0',
            '--store', str(store_path)
        ])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 4: Modify Dataset and Create Second Backup")
        print("-" * 70)
        
        # Thêm file mới
        new_file = dataset_path / 'changelog.txt'
        new_file.write_text("Version 1.1 - Added new features\n" * 100)
        print(f"Added new file: {new_file}")
        
        result = cli.run([
            'backup', str(dataset_path),
            '--label', 'Updated version v1.1',
            '--store', str(store_path)
        ])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 5: List All Snapshots")
        print("-" * 70)
        
        result = cli.run(['list-snapshots', '--store', str(store_path)])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 6: Verify Snapshot Integrity")
        print("-" * 70)
        
        result = cli.run(['verify', '00000001', '--store', str(store_path)])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 7: Restore Snapshot")
        print("-" * 70)
        
        result = cli.run([
            'restore', '00000001', str(restore_path),
            '--store', str(store_path)
        ])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 8: Compare Original and Restored Directories")
        print("-" * 70)
        
        # Tạo lại dataset gốc (cùng seed)
        original_path = demo_dir / 'original'
        generate_test_dataset(original_path, num_files=30, seed=123)
        
        equal, diffs = compare_directories(original_path, restore_path)
        if equal:
            print("SUCCESS: Restored directory matches the original!")
        else:
            print("DIFFERENCES FOUND:")
            for diff in diffs[:5]:
                print(f"  {diff}")
        
        print("\n" + "-" * 70)
        print("STEP 9: Demonstrate Corruption Detection")
        print("-" * 70)
        
        print("Corrupting a chunk...")
        corrupt_chunk(store_path)
        
        print("Running verify (should fail)...")
        result = cli.run(['verify', '00000001', '--store', str(store_path)])
        print(f"Exit code: {result} (expected: 1 for failure)")
        
        print("\n" + "-" * 70)
        print("STEP 10: Verify Audit Log")
        print("-" * 70)
        
        print("Current audit log:")
        audit_path = store_path / 'audit.log'
        with open(audit_path, 'r') as f:
            lines = f.readlines()
            for i, line in enumerate(lines, 1):
                parts = line.strip().split(' ')
                if len(parts) >= 7:
                    print(f"  {i}. {parts[3]} ran '{parts[4]}' -> {parts[6]}")
        
        print("\nVerifying audit log integrity...")
        result = cli.run(['audit-verify', '--store', str(store_path)])
        print(f"Exit code: {result}")
        
        print("\n" + "-" * 70)
        print("STEP 11: Demonstrate Audit Log Tampering Detection")
        print("-" * 70)
        
        print("Tampering with audit log...")
        tamper_audit_log(store_path, mode='modify')
        
        print("Running audit-verify (should detect tampering)...")
        result = cli.run(['audit-verify', '--store', str(store_path)])
        print(f"Exit code: {result} (expected: 1 for corrupted)")
        
        # ===== Summary =====
        print("\n" + "=" * 70)
        print("DEMO COMPLETED")
        print("=" * 70)
        print(f"\nDemo files are located at: {demo_dir}")
        print("You can explore the store structure:")
        print(f"  - Chunks: {store_path / 'chunks'}")
        print(f"  - Snapshots: {store_path / 'snapshots'}")
        print(f"  - Audit log: {store_path / 'audit.log'}")
        print(f"  - Policy: {store_path / 'policy.yaml'}")
        
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == '__main__':
    sys.exit(run_demo())
