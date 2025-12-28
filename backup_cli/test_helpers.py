#!/usr/bin/env python3
"""
Test và demo helpers cho backup CLI.

Module này cung cấp các tiện ích để:
1. Tạo test datasets
2. Mô phỏng chunk corruption
3. Mô phỏng manifest corruption
4. Mô phỏng rollback attacks
5. Mô phỏng crash during backup
6. Kiểm thử policy violations
7. Thao túng audit logs

Các helpers này được sử dụng để kiểm thử và minh họa các tính năng bảo mật của hệ thống backup.
"""

import os
import sys
import random
import shutil
import string
import time
from pathlib import Path
from typing import Optional

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from backup_cli.store import BackupStore
from backup_cli.crypto import sha256_bytes


def generate_test_dataset(
    target_path: Path,
    num_files: int = 100,
    min_size: int = 1024,
    max_size: int = 1024 * 1024,
    num_dirs: int = 10,
    seed: int = 42
) -> None:
    """
    Tạo test dataset với các file ngẫu nhiên.
    
    Args:
        target_path: Thư mục để tạo dataset
        num_files: Số lượng file cần tạo
        min_size: Kích thước file tối thiểu (bytes)
        max_size: Kích thước file tối đa (bytes)
        num_dirs: Số lượng thư mục con cần tạo
        seed: Random seed để có thể tái tạo kết quả
    """
    random.seed(seed)
    
    # Tạo thư mục đích
    target_path.mkdir(parents=True, exist_ok=True)
    
    # Tạo các thư mục con
    dirs = [target_path]
    for i in range(num_dirs):
        depth = random.randint(1, 3)
        path = target_path
        for _ in range(depth):
            name = ''.join(random.choices(string.ascii_lowercase, k=8))
            path = path / name
        path.mkdir(parents=True, exist_ok=True)
        dirs.append(path)
    
    # Tạo các file
    extensions = ['.txt', '.bin', '.log', '.dat', '.json', '.xml', '.csv']
    
    for i in range(num_files):
        # Chọn thư mục ngẫu nhiên
        dir_path = random.choice(dirs)
        
        # Tạo tên file
        name = ''.join(random.choices(string.ascii_lowercase + string.digits, k=12))
        ext = random.choice(extensions)
        file_path = dir_path / f"{name}{ext}"
        
        # Tạo nội dung
        size = random.randint(min_size, max_size)
        content = bytes(random.getrandbits(8) for _ in range(size))
        
        # Ghi file
        with open(file_path, 'wb') as f:
            f.write(content)
    
    print(f"Generated test dataset: {num_files} files in {target_path}")


def corrupt_chunk(store_path: Path, chunk_hash: Optional[str] = None) -> str:
    """
    Làm hỏng một chunk trong store bằng cách sửa đổi 1 byte.
    
    Args:
        store_path: Đường dẫn đến backup store
        chunk_hash: Chunk cụ thể cần làm hỏng (None = ngẫu nhiên)
        
    Returns:
        Hash của chunk đã bị làm hỏng
    """
    chunks_path = store_path / "chunks"
    
    if chunk_hash:
        chunk_path = chunks_path / chunk_hash[:2] / chunk_hash
    else:
        # Tìm một chunk ngẫu nhiên
        chunk_path = None
        for shard in chunks_path.iterdir():
            if shard.is_dir():
                for chunk in shard.iterdir():
                    if chunk.is_file() and not chunk.name.endswith('.tmp'):
                        chunk_path = chunk
                        chunk_hash = chunk.name
                        break
            if chunk_path:
                break
    
    if not chunk_path or not chunk_path.exists():
        raise ValueError("No chunk found to corrupt")
    
    # Đọc chunk
    with open(chunk_path, 'rb') as f:
        data = bytearray(f.read())
    
    # Làm hỏng 1 byte
    if len(data) > 0:
        pos = random.randint(0, len(data) - 1)
        original = data[pos]
        data[pos] = (original + 1) % 256  # Đổi sang giá trị khác
        
        # Ghi lại
        with open(chunk_path, 'wb') as f:
            f.write(data)
        
        print(f"Corrupted chunk {chunk_hash} at byte {pos}: {original} -> {data[pos]}")
    
    return chunk_hash


def corrupt_manifest(store_path: Path, snapshot_id: str) -> None:
    """
    Làm hỏng manifest của một snapshot bằng cách sửa đổi nó.
    
    Args:
        store_path: Đường dẫn đến backup store
        snapshot_id: ID của snapshot có manifest cần làm hỏng
    """
    manifest_path = store_path / "snapshots" / snapshot_id / "manifest.json"
    
    if not manifest_path.exists():
        raise ValueError(f"Manifest not found: {manifest_path}")
    
    # Đọc manifest
    with open(manifest_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Làm hỏng bằng cách thay đổi một ký tự
    if len(content) > 10:
        pos = len(content) // 2
        corrupted = content[:pos] + 'X' + content[pos+1:]
        
        with open(manifest_path, 'w', encoding='utf-8') as f:
            f.write(corrupted)
        
        print(f"Corrupted manifest for snapshot {snapshot_id}")


def corrupt_metadata(store_path: Path, snapshot_id: str) -> None:
    """
    Làm hỏng metadata của một snapshot.
    
    Args:
        store_path: Đường dẫn đến backup store
        snapshot_id: ID của snapshot có metadata cần làm hỏng
    """
    metadata_path = store_path / "snapshots" / snapshot_id / "metadata.json"
    
    if not metadata_path.exists():
        raise ValueError(f"Metadata not found: {metadata_path}")
    
    import json
    
    # Đọc metadata
    with open(metadata_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Làm hỏng merkle_root
    original_root = data['merkle_root']
    data['merkle_root'] = 'corrupted' + original_root[9:]
    
    with open(metadata_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    
    print(f"Corrupted metadata for snapshot {snapshot_id}: merkle_root modified")


def simulate_rollback(store_path: Path, target_snapshot_id: str) -> None:
    """
    Mô phỏng tấn công rollback bằng cách thay thế snapshot mới nhất.
    
    Hàm này thay thế head hiện tại bằng một snapshot cũ hơn, mô phỏng
    kẻ tấn công cố gắng quay lại trạng thái trước đó.
    
    Args:
        store_path: Đường dẫn đến backup store
        target_snapshot_id: ID của snapshot cũ để "quay lại"
    """
    import json
    
    head_path = store_path / "head.json"
    roots_log_path = store_path / "roots.log"
    
    # Lấy metadata của snapshot đích
    target_metadata_path = store_path / "snapshots" / target_snapshot_id / "metadata.json"
    if not target_metadata_path.exists():
        raise ValueError(f"Target snapshot not found: {target_snapshot_id}")
    
    with open(target_metadata_path, 'r', encoding='utf-8') as f:
        target_data = json.load(f)
    
    # Đọc head hiện tại
    with open(head_path, 'r', encoding='utf-8') as f:
        current_head = json.load(f)
    
    print(f"Current head: {current_head['latest_snapshot_id']}")
    
    # Xóa các snapshot mới hơn
    snapshots_path = store_path / "snapshots"
    target_num = int(target_snapshot_id)
    
    for snap_dir in list(snapshots_path.iterdir()):
        if snap_dir.is_dir():
            try:
                snap_num = int(snap_dir.name)
                if snap_num > target_num:
                    shutil.rmtree(snap_dir)
                    print(f"Deleted snapshot {snap_dir.name}")
            except ValueError:
                pass
    
    # Cập nhật head về target
    new_head = {
        "latest_snapshot_id": target_snapshot_id,
        "merkle_root": target_data['merkle_root']
    }
    with open(head_path, 'w', encoding='utf-8') as f:
        json.dump(new_head, f, indent=2)
    
    # Cắt bớt roots.log để xóa các entry mới hơn
    with open(roots_log_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    with open(roots_log_path, 'w', encoding='utf-8') as f:
        for line in lines:
            parts = line.strip().split(' ', 1)
            if parts:
                try:
                    snap_num = int(parts[0])
                    if snap_num <= target_num:
                        f.write(line)
                except ValueError:
                    f.write(line)
    
    print(f"Simulated rollback to snapshot {target_snapshot_id}")


def simulate_crash_during_backup(store_path: Path, source_path: Path) -> None:
    """
    Mô phỏng sự cố trong quá trình backup bằng cách tạo WAL không hoàn chỉnh.
    
    Hàm này tạo file pending.wal không có COMMIT, mô phỏng
    tình huống hệ thống bị sự cố giữa chừng quá trình backup.
    
    Args:
        store_path: Đường dẫn đến backup store
        source_path: Đường dẫn đến dataset đang được backup
    """
    import json
    import time
    
    # Lấy ID của snapshot tiếp theo
    head_path = store_path / "head.json"
    with open(head_path, 'r', encoding='utf-8') as f:
        head = json.load(f)
    
    if head['latest_snapshot_id']:
        next_id = f"{int(head['latest_snapshot_id']) + 1:08d}"
    else:
        next_id = "00000001"
    
    # Tạo thư mục journal
    journal_path = store_path / "journal"
    journal_path.mkdir(exist_ok=True)
    
    # Tạo pending.wal với BEGIN nhưng không có COMMIT
    wal_path = journal_path / "pending.wal"
    timestamp = int(time.time() * 1000)
    
    with open(wal_path, 'w', encoding='utf-8') as f:
        f.write(f"BEGIN {next_id} {timestamp}\n")
        f.write("CHUNK abc123fake456hash789\n")
        # Không có COMMIT - mô phỏng sự cố
    
    # Tạo thư mục snapshot không hoàn chỉnh
    snapshot_dir = store_path / "snapshots" / next_id
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    
    # Tạo manifest không hoàn chỉnh
    with open(snapshot_dir / "manifest.json", 'w') as f:
        f.write('{"files": [{"path": "incomplete.txt", "size": 0, "chunks": []}]}')
    
    print(f"Simulated crash during backup of snapshot {next_id}")
    print(f"  - Created pending WAL without COMMIT")
    print(f"  - Created partial snapshot directory")
    print("  - Next operation should trigger recovery and clean up")


def tamper_audit_log(store_path: Path, mode: str = 'modify') -> None:
    """
    Thao túng audit log để test audit-verify.
    
    Args:
        store_path: Đường dẫn đến backup store
        mode: Kiểu thao túng:
            - 'modify': Thay đổi một ký tự trong entry
            - 'delete': Xóa một dòng
            - 'insert': Chèn một entry giả
    """
    audit_path = store_path / "audit.log"
    
    if not audit_path.exists():
        raise ValueError("Audit log not found")
    
    with open(audit_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    if not lines:
        raise ValueError("Audit log is empty")
    
    if mode == 'modify':
        # Sửa đổi một ký tự trong entry ở giữa
        idx = len(lines) // 2
        if idx < len(lines):
            line = lines[idx]
            if len(line) > 20:
                # Sửa đổi một ký tự trong hash
                lines[idx] = 'X' + line[1:]
                print(f"Modified audit log line {idx + 1}")
    
    elif mode == 'delete':
        # Xóa entry ở giữa
        idx = len(lines) // 2
        if idx < len(lines):
            deleted = lines.pop(idx)
            print(f"Deleted audit log line {idx + 1}: {deleted[:50]}...")
    
    elif mode == 'insert':
        # Chèn một entry giả
        from backup_cli.crypto import sha256_str, ZERO_HASH
        
        fake_entry = f"{sha256_str('fake')} {ZERO_HASH} 1234567890000 attacker fake-cmd {sha256_str('args')} OK\n"
        idx = len(lines) // 2
        lines.insert(idx, fake_entry)
        print(f"Inserted fake audit log entry at line {idx + 1}")
    
    with open(audit_path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    
    print(f"Tampered with audit log ({mode})")


def delete_source_files(source_path: Path, num_files: int = 5) -> list:
    """
    Xóa một số file từ thư mục nguồn.
    
    Sử dụng để minh họa chức năng restore.
    
    Args:
        source_path: Đường dẫn đến dataset
        num_files: Số lượng file cần xóa
        
    Returns:
        Danh sách các đường dẫn file đã xóa (tương đối)
    """
    deleted = []
    count = 0
    
    for root, dirs, files in os.walk(source_path):
        for filename in files:
            if count >= num_files:
                break
            
            file_path = Path(root) / filename
            rel_path = file_path.relative_to(source_path)
            file_path.unlink()
            deleted.append(str(rel_path))
            count += 1
            print(f"Deleted: {rel_path}")
        
        if count >= num_files:
            break
    
    return deleted


def compare_directories(dir1: Path, dir2: Path) -> tuple:
    """
    So sánh hai thư mục để kiểm tra sự bằng nhau.
    
    Args:
        dir1: Thư mục thứ nhất
        dir2: Thư mục thứ hai
        
    Returns:
        Tuple chứa (are_equal: bool, differences: list)
    """
    differences = []
    
    # Lấy tất cả file trong dir1
    files1 = set()
    for root, dirs, files in os.walk(dir1):
        for filename in files:
            file_path = Path(root) / filename
            rel_path = file_path.relative_to(dir1)
            files1.add(str(rel_path).replace('\\', '/'))
    
    # Lấy tất cả file trong dir2
    files2 = set()
    for root, dirs, files in os.walk(dir2):
        for filename in files:
            file_path = Path(root) / filename
            rel_path = file_path.relative_to(dir2)
            files2.add(str(rel_path).replace('\\', '/'))
    
    # Kiểm tra các file thiếu
    only_in_1 = files1 - files2
    only_in_2 = files2 - files1
    
    for f in only_in_1:
        differences.append(f"Only in {dir1}: {f}")
    
    for f in only_in_2:
        differences.append(f"Only in {dir2}: {f}")
    
    # Kiểm tra nội dung của các file chung
    common = files1 & files2
    for rel_path in common:
        path1 = dir1 / rel_path
        path2 = dir2 / rel_path
        
        with open(path1, 'rb') as f1, open(path2, 'rb') as f2:
            if f1.read() != f2.read():
                differences.append(f"Content differs: {rel_path}")
    
    return len(differences) == 0, differences


def create_restrictive_policy(store_path: Path, current_user: str) -> None:
    """
    Tạo một policy hạn chế để từ chối người dùng hiện tại.
    
    Args:
        store_path: Đường dẫn đến backup store
        current_user: Tên người dùng OS hiện tại
    """
    policy_content = f"""# Policy hạn chế để test DENY
users:
  {current_user}: auditor
  admin_user: admin

roles:
  admin:
    - init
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
    
    policy_path = store_path / "policy.yaml"
    with open(policy_path, 'w', encoding='utf-8') as f:
        f.write(policy_content)
    
    print(f"Created restrictive policy. User '{current_user}' is auditor (no backup/restore)")


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Các helper để test và demo cho backup CLI')
    subparsers = parser.add_subparsers(dest='action', help='Action to perform')
    
    # generate-dataset
    gen_parser = subparsers.add_parser('generate-dataset', help='Generate test dataset')
    gen_parser.add_argument('path', help='Path to create dataset')
    gen_parser.add_argument('--files', type=int, default=100, help='Number of files')
    gen_parser.add_argument('--seed', type=int, default=42, help='Random seed')
    
    # corrupt-chunk
    cc_parser = subparsers.add_parser('corrupt-chunk', help='Corrupt a chunk')
    cc_parser.add_argument('store', help='Path to backup store')
    cc_parser.add_argument('--hash', help='Specific chunk hash to corrupt')
    
    # corrupt-manifest
    cm_parser = subparsers.add_parser('corrupt-manifest', help='Corrupt a manifest')
    cm_parser.add_argument('store', help='Path to backup store')
    cm_parser.add_argument('snapshot_id', help='Snapshot ID')
    
    # simulate-rollback
    sr_parser = subparsers.add_parser('simulate-rollback', help='Simulate rollback attack')
    sr_parser.add_argument('store', help='Path to backup store')
    sr_parser.add_argument('target_id', help='Target snapshot ID to roll back to')
    
    # simulate-crash
    sc_parser = subparsers.add_parser('simulate-crash', help='Simulate crash during backup')
    sc_parser.add_argument('store', help='Path to backup store')
    sc_parser.add_argument('source', help='Path to source directory')
    
    # tamper-audit
    ta_parser = subparsers.add_parser('tamper-audit', help='Tamper with audit log')
    ta_parser.add_argument('store', help='Path to backup store')
    ta_parser.add_argument('--mode', choices=['modify', 'delete', 'insert'], default='modify')
    
    # compare-dirs
    cd_parser = subparsers.add_parser('compare-dirs', help='Compare two directories')
    cd_parser.add_argument('dir1', help='First directory')
    cd_parser.add_argument('dir2', help='Second directory')
    
    args = parser.parse_args()
    
    if args.action == 'generate-dataset':
        generate_test_dataset(Path(args.path), num_files=args.files, seed=args.seed)
    
    elif args.action == 'corrupt-chunk':
        corrupt_chunk(Path(args.store), args.hash)
    
    elif args.action == 'corrupt-manifest':
        corrupt_manifest(Path(args.store), args.snapshot_id)
    
    elif args.action == 'simulate-rollback':
        simulate_rollback(Path(args.store), args.target_id)
    
    elif args.action == 'simulate-crash':
        simulate_crash_during_backup(Path(args.store), Path(args.source))
    
    elif args.action == 'tamper-audit':
        tamper_audit_log(Path(args.store), args.mode)
    
    elif args.action == 'compare-dirs':
        equal, diffs = compare_directories(Path(args.dir1), Path(args.dir2))
        if equal:
            print("Directories are identical")
        else:
            print("Directories differ:")
            for diff in diffs:
                print(f"  {diff}")
    
    else:
        parser.print_help()
