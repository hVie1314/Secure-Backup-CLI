#!/usr/bin/env python3
"""
Backup CLI - Backup và restore an toàn với xác minh tính toàn vẹn.

Đây là giao diện dòng lệnh chính kết nối tất cả các thành phần:
- Content-addressable chunk storage
- Xác minh Merkle tree
- Bảo vệ rollback
- Crash consistency (journal/WAL)
- Thực thi policy
- Ghi log audit với hash chain

Cách sử dụng:
    backup-cli init <backup_store_path>
    backup-cli backup <source_path> --label "<text>" --store <store_path>
    backup-cli list-snapshots --store <store_path>
    backup-cli verify <snapshot_id> --store <store_path>
    backup-cli restore <snapshot_id> <target_path> --store <store_path>
    backup-cli audit-verify --store <store_path>
"""

import argparse
import sys
import os
from pathlib import Path
from typing import List, Optional, Tuple

# Fix UTF-8 encoding cho Windows console
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from .store import BackupStore
from .policy import Policy, check_authorization, get_os_user, create_default_policy
from .audit import AuditLog, AuditStatus


# Các lệnh được định nghĩa trong đặc tả
COMMANDS = ['init', 'backup', 'list-snapshots', 'verify', 'restore', 'audit-verify']


class BackupCLI:
    """
    Ứng dụng CLI chính.
    
    Xử lý:
    - Parse lệnh
    - Thực thi policy
    - Ghi log audit
    - Khôi phục crash
    - Thực thi lệnh
    """
    
    def __init__(self):
        self.store: Optional[BackupStore] = None
        self.policy: Optional[Policy] = None
        self.audit_log: Optional[AuditLog] = None
    
    def run(self, args: List[str] = None) -> int:
        """
        Chạy CLI với các tham số đã cho.
        
        Args:
            args: Các tham số dòng lệnh (mặc định là sys.argv[1:])
            
        Returns:
            Mã thoát (0 cho thành công, khác 0 cho thất bại)
        """
        if args is None:
            args = sys.argv[1:]
        
        parser = self._create_parser()
        
        try:
            parsed = parser.parse_args(args)
        except SystemExit as e:
            return e.code if e.code else 1
        
        if not hasattr(parsed, 'command') or parsed.command is None:
            parser.print_help()
            return 1
        
        command = parsed.command
        
        # Xác định đường dẫn store
        if command == 'init':
            store_path = Path(parsed.backup_store_path).resolve()
        else:
            if not parsed.store:
                print("ERROR: --store is required for this command", file=sys.stderr)
                return 1
            store_path = Path(parsed.store).resolve()
        
        # Xác định đường dẫn policy (tìm trong store hoặc thư mục hiện tại)
        policy_path = self._find_policy(store_path)
        
        # Với init, ta tạo policy mặc định nếu chưa có
        if command == 'init':
            # Tạo thư mục store trước nếu cần
            store_path.mkdir(parents=True, exist_ok=True)
            
            # Tạo policy mặc định nếu chưa có
            default_policy_path = store_path / 'policy.yaml'
            if not default_policy_path.exists() and policy_path is None:
                # Thêm user hiện tại vào policy như admin
                current_user = get_os_user()
                if current_user:
                    policy_content = self._create_policy_with_user(current_user)
                else:
                    policy_content = create_default_policy()
                
                with open(default_policy_path, 'w', encoding='utf-8') as f:
                    f.write(policy_content)
                
                policy_path = default_policy_path
                print(f"Created default policy at {default_policy_path}")
        
        # Load policy
        if policy_path is None:
            # Tạo policy cho phép tạm thời cho init nếu không có policy
            if command == 'init':
                policy_path = store_path / 'policy.yaml'
            else:
                print(f"ERROR: Policy file not found. Expected at {store_path / 'policy.yaml'}", 
                      file=sys.stderr)
                return 1
        
        try:
            self.policy = Policy.load(policy_path)
        except FileNotFoundError:
            print(f"ERROR: Policy file not found: {policy_path}", file=sys.stderr)
            return 1
        except Exception as e:
            print(f"ERROR: Failed to load policy: {e}", file=sys.stderr)
            return 1
        
        # Khởi tạo audit log
        audit_log_path = store_path / 'audit.log'
        self.audit_log = AuditLog(audit_log_path)
        
        # Lấy các tham số lệnh cho audit
        cmd_args = self._get_command_args(parsed, command)
        
        # Kiểm tra phân quyền
        auth_result = check_authorization(self.policy, command)
        
        if not auth_result.allowed:
            # Ghi log DENY
            self.audit_log.log(auth_result.user, command, cmd_args, AuditStatus.DENY)
            print(f"DENIED: {auth_result.reason}", file=sys.stderr)
            return 1
        
        # Khởi tạo store
        self.store = BackupStore(store_path)
        
        # Chạy khôi phục crash (trừ init)
        if command != 'init' and self.store.is_initialized():
            recovered, msg = self.store.run_recovery()
            if recovered:
                print(f"Recovery: {msg}")
        
        # Thực thi lệnh
        try:
            exit_code = self._execute_command(parsed, command)
            
            # Ghi log thành công
            if exit_code == 0:
                self.audit_log.log(auth_result.user, command, cmd_args, AuditStatus.OK)
            else:
                self.audit_log.log(auth_result.user, command, cmd_args, AuditStatus.FAIL)
            
            return exit_code
            
        except Exception as e:
            # Ghi log thất bại
            self.audit_log.log(auth_result.user, command, cmd_args, AuditStatus.FAIL)
            print(f"ERROR: {e}", file=sys.stderr)
            return 1
    
    def _create_parser(self) -> argparse.ArgumentParser:
        """Tạo argument parser."""
        parser = argparse.ArgumentParser(
            prog='backup-cli',
            description='Backup and restore tool with integrity verification'
        )
        
        subparsers = parser.add_subparsers(dest='command', help='Available commands')
        
        # init
        init_parser = subparsers.add_parser('init', help='Initialize a new backup store')
        init_parser.add_argument('backup_store_path', help='Path to create the backup store')
        
        # backup
        backup_parser = subparsers.add_parser('backup', help='Create a new snapshot')
        backup_parser.add_argument('source_path', help='Directory to backup')
        backup_parser.add_argument('--label', required=True, help='Description for the snapshot')
        backup_parser.add_argument('--store', required=True, help='Path to the backup store')
        
        # list-snapshots
        list_parser = subparsers.add_parser('list-snapshots', help='List all snapshots')
        list_parser.add_argument('--store', required=True, help='Path to the backup store')
        
        # verify
        verify_parser = subparsers.add_parser('verify', help='Verify a snapshot')
        verify_parser.add_argument('snapshot_id', help='ID of the snapshot to verify')
        verify_parser.add_argument('--store', required=True, help='Path to the backup store')
        
        # restore
        restore_parser = subparsers.add_parser('restore', help='Restore a snapshot')
        restore_parser.add_argument('snapshot_id', help='ID of the snapshot to restore')
        restore_parser.add_argument('target_path', help='Directory to restore to')
        restore_parser.add_argument('--store', required=True, help='Path to the backup store')
        
        # audit-verify
        audit_parser = subparsers.add_parser('audit-verify', help='Verify the integrity of the audit log')
        audit_parser.add_argument('--store', required=True, help='Path to the backup store')
        
        return parser
    
    def _find_policy(self, store_path: Path) -> Optional[Path]:
        """Tìm file policy."""
        # Kiểm tra trong store trước
        store_policy = store_path / 'policy.yaml'
        if store_policy.exists():
            return store_policy
        
        # Sau đó kiểm tra thư mục hiện tại
        cwd_policy = Path.cwd() / 'policy.yaml'
        if cwd_policy.exists():
            return cwd_policy
        
        # Sau đó kiểm tra bên cạnh script
        script_dir = Path(__file__).parent
        script_policy = script_dir / 'policy.yaml'
        if script_policy.exists():
            return script_policy
        
        return None
    
    def _get_command_args(self, parsed, command: str) -> List[str]:
        """Trích xuất các tham số lệnh cho ghi log audit."""
        args = []
        
        if command == 'init':
            args.append(parsed.backup_store_path)
        elif command == 'backup':
            args.extend([parsed.source_path, '--label', parsed.label])
        elif command == 'verify':
            args.append(parsed.snapshot_id)
        elif command == 'restore':
            args.extend([parsed.snapshot_id, parsed.target_path])
        # list-snapshots và audit-verify không có args
        
        return args
    
    def _create_policy_with_user(self, username: str) -> str:
        """Tạo policy bao gồm user đã chỉ định làm admin."""
        # Escape backslash cho tên domain Windows
        safe_username = username.replace('\\', '\\\\')
        
        return f"""# Cấu hình Policy Backup CLI
# Tự động tạo với user hiện tại là admin

users:
  {safe_username}: admin

roles:
  admin:
    - init
    - backup
    - list-snapshots
    - verify
    - restore
    - audit-verify
  operator:
    - backup
    - list-snapshots
    - verify
    - restore
    - audit-verify
  auditor:
    - list-snapshots
    - verify
    - audit-verify
"""
    
    def _execute_command(self, parsed, command: str) -> int:
        """Thực thi lệnh đã parse."""
        if command == 'init':
            return self._cmd_init(parsed)
        elif command == 'backup':
            return self._cmd_backup(parsed)
        elif command == 'list-snapshots':
            return self._cmd_list_snapshots(parsed)
        elif command == 'verify':
            return self._cmd_verify(parsed)
        elif command == 'restore':
            return self._cmd_restore(parsed)
        elif command == 'audit-verify':
            return self._cmd_audit_verify(parsed)
        else:
            print(f"Unknown command: {command}", file=sys.stderr)
            return 1
    
    def _cmd_init(self, parsed) -> int:
        """Khởi tạo backup store mới."""
        try:
            self.store.initialize()
            print(f"Initialized backup store at {self.store.store_path}")
            return 0
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 1
    
    def _cmd_backup(self, parsed) -> int:
        """Tạo snapshot mới."""
        if not self.store.is_initialized():
            print("ERROR: Store not initialized. Run 'init' first.", file=sys.stderr)
            return 1
        
        source_path = Path(parsed.source_path).resolve()
        
        if not source_path.exists():
            print(f"ERROR: Source path not found: {source_path}", file=sys.stderr)
            return 1
        
        if not source_path.is_dir():
            print(f"ERROR: Source path must be a directory: {source_path}", file=sys.stderr)
            return 1
        
        print(f"Creating snapshot of {source_path}...")
        
        metadata = self.store.create_snapshot(source_path, parsed.label)
        
        print(f"Snapshot created successfully:")
        print(f"  ID:          {metadata.snapshot_id}")
        print(f"  Label:       {metadata.label}")
        print(f"  Merkle Root: {metadata.merkle_root[:16]}...")
        
        return 0
    
    def _cmd_list_snapshots(self, parsed) -> int:
        """Liệt kê tất cả các snapshot."""
        if not self.store.is_initialized():
            print("ERROR: Store not initialized.", file=sys.stderr)
            return 1
        
        snapshots = self.store.list_snapshots()
        
        if not snapshots:
            print("No snapshots found.")
            return 0
        
        print(f"{'ID':<10} {'Timestamp':<24} {'Label':<30} {'Merkle Root':<18}")
        print("-" * 84)
        
        for snap in snapshots:
            # Convert timestamp to readable format
            from datetime import datetime
            dt = datetime.fromtimestamp(snap.timestamp / 1000)
            ts_str = dt.strftime('%Y-%m-%d %H:%M:%S')
            
            label = snap.label[:28] + '..' if len(snap.label) > 30 else snap.label
            root = snap.merkle_root[:16] + '..'
            
            print(f"{snap.snapshot_id:<10} {ts_str:<24} {label:<30} {root:<18}")
        
        print(f"\nTotal: {len(snapshots)} snapshot(s)")
        
        return 0
    
    def _cmd_verify(self, parsed) -> int:
        """Xác minh một snapshot."""
        if not self.store.is_initialized():
            print("ERROR: Store not initialized.", file=sys.stderr)
            return 1
        
        snapshot_id = parsed.snapshot_id
        
        print(f"Verifying snapshot {snapshot_id}...")
        
        valid, errors = self.store.verify_snapshot(snapshot_id)
        
        if valid:
            print(f"VERIFY OK: Snapshot {snapshot_id} is valid.")
            return 0
        else:
            print(f"VERIFY FAILED: Snapshot {snapshot_id} has errors:")
            for error in errors:
                print(f"  - {error}")
            return 1
    
    def _cmd_restore(self, parsed) -> int:
        """Khôi phục một snapshot."""
        if not self.store.is_initialized():
            print("ERROR: Store not initialized.", file=sys.stderr)
            return 1
        
        snapshot_id = parsed.snapshot_id
        target_path = Path(parsed.target_path).resolve()
        
        print(f"Restoring snapshot {snapshot_id} to {target_path}...")
        
        try:
            self.store.restore_snapshot(snapshot_id, target_path)
            print(f"RESTORE OK: Snapshot {snapshot_id} restored to {target_path}")
            return 0
        except ValueError as e:
            print(f"RESTORE FAILED: {e}", file=sys.stderr)
            return 1
        except RuntimeError as e:
            print(f"RESTORE FAILED: {e}", file=sys.stderr)
            return 1
    
    def _cmd_audit_verify(self, parsed) -> int:
        """Xác minh tính toàn vẹn audit log."""
        if not self.store.is_initialized():
            print("ERROR: Store not initialized.", file=sys.stderr)
            return 1
        
        print("Verifying audit log...")
        
        valid, last_hash, error_line, error_reason = self.audit_log.verify()
        
        if valid:
            if last_hash:
                print(f"AUDIT OK - Head hash: {last_hash}")
            else:
                print("AUDIT OK - Log is empty")
            return 0
        else:
            print(f"AUDIT CORRUPTED at line {error_line}: {error_reason}")
            return 1


def main():
    cli = BackupCLI()
    sys.exit(cli.run())


if __name__ == '__main__':
    main()
