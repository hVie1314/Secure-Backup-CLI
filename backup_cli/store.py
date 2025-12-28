"""
Backup Store - Main storage abstraction.

The backup store manages:
- Chunk storage (content-addressable)
- Snapshot metadata and manifests
- Rollback protection (hash chain + roots log)
- Journal/WAL for crash consistency
- Recovery on startup
"""

import json
import os
import shutil
import time
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

from .crypto import sha256_bytes, sha256_str, chunk_file, CHUNK_SIZE
from .manifest import Manifest, FileEntry, SnapshotMetadata
from .chunk_store import ChunkStore
from .journal import Journal, RecoveryManager


class BackupStore:
    """
    Main interface cho backup store.
    
    Directory structure:
        store/
        ├── chunks/           # Content-addressable chunk storage
        ├── snapshots/        # Committed snapshot metadata
        │   └── 00000001/     # Snapshot directory
        │       ├── manifest.json
        │       └── metadata.json
        ├── journal/          # WAL for crash consistency
        ├── roots.log         # Append-only log of Merkle roots
        ├── head.json         # Current head snapshot info
        └── audit.log         # Audit log
    """
    
    def __init__(self, store_path: Path):
        """
        Khởi tạo backup store interface.
        
        Args:
            store_path: Root path của backup store
        """
        self.store_path = store_path
        self.chunks_path = store_path / "chunks"
        self.snapshots_path = store_path / "snapshots"
        self.journal_path = store_path / "journal"
        self.head_file = store_path / "head.json"
        self.roots_log = store_path / "roots.log"
        self.audit_log = store_path / "audit.log"
        
        self.chunk_store = ChunkStore(self.chunks_path)
        self.journal = Journal(self.journal_path)
        self.recovery_manager = RecoveryManager(store_path)
    
    def is_initialized(self) -> bool:
        return self.store_path.exists() and self.head_file.exists()
    
    def initialize(self) -> None:
        """
        Khởi tạo một kho sao lưu mới.
        
        Tạo tất cả các thư mục cần thiết và các tệp trạng thái ban đầu.
        
        Raises:
            RuntimeError: Nếu store đã được khởi tạo
        """
        if self.is_initialized():
            raise RuntimeError(f"Store already initialized at {self.store_path}")
        
        # Tạo directories
        self.store_path.mkdir(parents=True, exist_ok=True)
        self.chunks_path.mkdir(exist_ok=True)
        self.snapshots_path.mkdir(exist_ok=True)
        self.journal_path.mkdir(exist_ok=True)
        
        # Tạo init head.json
        head_data = {
            "latest_snapshot_id": None,
            "merkle_root": None
        }
        with open(self.head_file, 'w', encoding='utf-8') as f:
            json.dump(head_data, f, indent=2)
        
        # Tạo file roots.log rỗng
        self.roots_log.touch()
        
        # Tạo file audit.log rỗng
        self.audit_log.touch()
    
    def run_recovery(self) -> Tuple[bool, str]:
        """
        Chạy phục hồi sau sự cố.
        
        Nên được gọi khi bắt đầu bất kỳ thao tác nào.
        
        Returns:
            Tuple of (recovery_performed, message)
        """
        # Cleanup temporary files in chunk store
        self.chunk_store.cleanup_temp_files()
        
        return self.recovery_manager.recover()
    
    def get_head(self) -> Dict[str, Any]:
        """Lấy thông tin head hiện tại từ head.json (latest snapshot info)"""
        if not self.head_file.exists():
            return {"latest_snapshot_id": None, "merkle_root": None}
        
        with open(self.head_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def _get_next_snapshot_id(self) -> str:
        """Tạo ID snapshot tiếp theo (số 8 chữ số, có số 0 đệm)."""
        head = self.get_head()
        if head["latest_snapshot_id"] is None:
            return "00000001"
        
        current = int(head["latest_snapshot_id"])
        return f"{current + 1:08d}"
    
    def _update_head(self, snapshot_id: str, merkle_root: str) -> None:
        """Cập nhật head.json với thông tin snapshot mới."""
        head_data = {
            "latest_snapshot_id": snapshot_id,
            "merkle_root": merkle_root
        }
        with open(self.head_file, 'w', encoding='utf-8') as f:
            json.dump(head_data, f, indent=2)
    
    def _append_to_roots_log(self, snapshot_id: str, merkle_root: str) -> None:
        """Thêm một mục mới vào roots.log."""
        with open(self.roots_log, 'a', encoding='utf-8') as f:
            f.write(f"{snapshot_id} {merkle_root}\n")
    
    def create_snapshot(self, source_path: Path, label: str) -> SnapshotMetadata:
        """
        Tạo một snapshot mới của thư mục nguồn.
        
        Args:
            source_path: đường dẫn đến thư mục cần backup
            label: Mô tả do người dùng cung cấp
            
        Returns:
            SnapshotMetadata cho snapshot đã tạo
            
        Raises:
            FileNotFoundError: Nếu source_path không tồn tại
            RuntimeError: Nếu store chưa được khởi tạo hoặc lỗi khác
        """
        if not self.is_initialized():
            raise RuntimeError("Store not initialized")
        
        if not source_path.exists():
            raise FileNotFoundError(f"Source path not found: {source_path}")
        
        if not source_path.is_dir():
            raise ValueError(f"Source path must be a directory: {source_path}")
        
        # Lấy thông tin snapshot
        snapshot_id = self._get_next_snapshot_id()
        head = self.get_head()
        prev_root = head["merkle_root"]  # None for first snapshot
        timestamp = int(time.time() * 1000)
        
        # Tạo thư mục snapshot
        snapshot_dir = self.snapshots_path / snapshot_id
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        
        # Bắt đầu transaction
        self.journal.begin_transaction(snapshot_id)
        
        try:
            # Build manifest
            manifest = Manifest()
            
            for root, dirs, files in os.walk(source_path):
                # Sắp xếp để duyệt có thứ tự xác định
                dirs.sort()
                files.sort()
                
                for filename in files:
                    file_path = Path(root) / filename
                    
                    # Tính đường dẫn tương đối 
                    rel_path = file_path.relative_to(source_path)
                    rel_path_str = str(rel_path).replace('\\', '/')
                    
                    # Lấy file size
                    file_size = file_path.stat().st_size
                    
                    # Chia file thành các chunk và lưu các chunk
                    chunk_hashes = []
                    for chunk_data, chunk_hash in chunk_file(file_path):
                        # Lưu chunk (tự động loại bỏ trùng lặp)
                        self.chunk_store.store_chunk(chunk_data, chunk_hash)
                        self.journal.log_chunk(chunk_hash)
                        chunk_hashes.append(chunk_hash)
                    
                    # Thêm vào manifest
                    manifest.add_file(rel_path_str, file_size, chunk_hashes)
            
            # Sắp xếp manifest (đảm bảo thứ tự chuẩn)
            manifest.sort()
            
            # Tính Merkle root
            merkle_root = manifest.compute_merkle_root()
            
            # Ghi manifest
            manifest.save(snapshot_dir / "manifest.json")
            self.journal.log_manifest_written()
            
            # Tạo và ghi metadata
            metadata = SnapshotMetadata(
                snapshot_id=snapshot_id,
                label=label,
                timestamp=timestamp,
                merkle_root=merkle_root,
                prev_root=prev_root
            )
            metadata.save(snapshot_dir / "metadata.json")
            self.journal.log_metadata_written()
            
            # Cập nhật head và roots log
            self._update_head(snapshot_id, merkle_root)
            self._append_to_roots_log(snapshot_id, merkle_root)
            
            # Commit transaction
            self.journal.commit()
            
            # Clean up WAL
            self.journal.clear_wal()
            
            return metadata
            
        except Exception as e:
            # Abort transaction và clean up
            self.journal.abort()
            
            if snapshot_dir.exists():
                shutil.rmtree(snapshot_dir)
            
            raise RuntimeError(f"Snapshot creation failed: {e}") from e
    
    def list_snapshots(self) -> List[SnapshotMetadata]:
        """
        Liệt kê tất cả các snapshot trong store.
        
        Returns:
            Danh sách SnapshotMetadata, sắp xếp theo snapshot_id
        """
        if not self.is_initialized():
            return []
        
        snapshots = []
        
        if not self.snapshots_path.exists():
            return snapshots
        
        for snapshot_dir in sorted(self.snapshots_path.iterdir()):
            if snapshot_dir.is_dir():
                metadata_file = snapshot_dir / "metadata.json"
                if metadata_file.exists():
                    try:
                        metadata = SnapshotMetadata.from_file(metadata_file)
                        snapshots.append(metadata)
                    except Exception:
                        # Bỏ qua các snapshot không hợp lệ
                        pass
        
        return snapshots
    
    def get_snapshot(self, snapshot_id: str) -> Optional[SnapshotMetadata]:
        """Lấy metadata cho một snapshot cụ thể."""
        snapshot_dir = self.snapshots_path / snapshot_id
        metadata_file = snapshot_dir / "metadata.json"
        
        if not metadata_file.exists():
            return None
        
        return SnapshotMetadata.from_file(metadata_file)
    
    def get_manifest(self, snapshot_id: str) -> Optional[Manifest]:
        """Lấy manifest cho một snapshot cụ thể."""
        snapshot_dir = self.snapshots_path / snapshot_id
        manifest_file = snapshot_dir / "manifest.json"
        
        if not manifest_file.exists():
            return None
        
        return Manifest.from_file(manifest_file)
    
    def get_roots_log(self) -> List[Tuple[str, str]]:
        """
        Đọc roots log.
        
        Returns:
            Danh sách các tuple (snapshot_id, merkle_root)
        """
        if not self.roots_log.exists():
            return []
        
        entries = []
        with open(self.roots_log, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    parts = line.split(' ', 1)
                    if len(parts) == 2:
                        entries.append((parts[0], parts[1]))
        
        return entries
    
    def verify_snapshot(self, snapshot_id: str) -> Tuple[bool, List[str]]:
        """
        Verify snapshot's integrity.
        
        Checks:
        1. Snapshot tồn tại với manifest và metadata hợp lệ
        2. Merkle root khớp với giá trị tính toán
        3. Tất cả các chunk tồn tại và hợp lệ
        4. Bảo vệ rollback (chuỗi prev_root)
        5. Snapshot có trong roots.log
        
        Args:
            snapshot_id: ID of snapshot to verify
            
        Returns:
            Tuple of (is_valid: bool, errors: List[str])
        """
        errors = []
        
        # Check snapshot tồn tại
        metadata = self.get_snapshot(snapshot_id)
        if metadata is None:
            errors.append(f"Snapshot {snapshot_id} not found")
            return False, errors
        
        manifest = self.get_manifest(snapshot_id)
        if manifest is None:
            errors.append(f"Manifest for snapshot {snapshot_id} not found")
            return False, errors
        
        # Verify Merkle root
        computed_root = manifest.compute_merkle_root()
        if computed_root != metadata.merkle_root:
            errors.append(f"Merkle root mismatch: stored={metadata.merkle_root}, computed={computed_root}")
        
        # Verify all chunks tồn tại và hợp lệ
        for file_entry in manifest.files:
            for chunk_hash in file_entry.chunks:
                if not self.chunk_store.has_chunk(chunk_hash):
                    errors.append(f"Missing chunk: {chunk_hash} (file: {file_entry.path})")
                elif not self.chunk_store.verify_chunk(chunk_hash):
                    errors.append(f"Corrupted chunk: {chunk_hash} (file: {file_entry.path})")
        
        # Verify rollback protection - check prev_root chain
        if snapshot_id != "00000001":
            prev_id = f"{int(snapshot_id) - 1:08d}"
            prev_metadata = self.get_snapshot(prev_id)
            if prev_metadata is None:
                errors.append(f"Previous snapshot {prev_id} not found (chain broken)")
            elif metadata.prev_root != prev_metadata.merkle_root:
                errors.append(f"Rollback detected: prev_root mismatch. "
                            f"Expected {prev_metadata.merkle_root}, got {metadata.prev_root}")
        else:
            # snapshot đầu tiên nên có prev_root = None
            if metadata.prev_root is not None:
                errors.append(f"First snapshot has non-null prev_root: {metadata.prev_root}")
        
        # Verify snapshot có trong roots.log
        roots = self.get_roots_log()
        roots_dict = dict(roots)
        if snapshot_id not in roots_dict:
            errors.append(f"Snapshot {snapshot_id} not found in roots.log (possible rollback)")
        elif roots_dict[snapshot_id] != metadata.merkle_root:
            errors.append(f"Merkle root in roots.log doesn't match metadata")
        
        return len(errors) == 0, errors
    
    def verify_all_snapshots(self) -> Tuple[bool, Dict[str, List[str]]]:
        """
        Verify all snapshots.
        
        Returns:
            Tuple of (all_valid: bool, errors_by_snapshot: Dict)
        """
        all_errors = {}
        all_valid = True
        
        for metadata in self.list_snapshots():
            valid, errors = self.verify_snapshot(metadata.snapshot_id)
            if not valid:
                all_valid = False
                all_errors[metadata.snapshot_id] = errors
        
        return all_valid, all_errors
    
    def restore_snapshot(self, snapshot_id: str, target_path: Path) -> None:
        """
        Khôi phục một snapshot vào thư mục đích.
        
        Xác minh tính toàn vẹn trước khi khôi phục. Hủy bỏ nếu có bất kỳ lỗi xác minh nào.
        
        Args:
            snapshot_id: ID của snapshot cần khôi phục
            target_path: Thư mục đích để khôi phục
            
        Raises:
            ValueError: Nếu xác minh thất bại
            RuntimeError: Nếu khôi phục thất bại
        """
        # Verify first
        valid, errors = self.verify_snapshot(snapshot_id)
        if not valid:
            error_msg = "Verification failed:\n" + "\n".join(f"  - {e}" for e in errors)
            raise ValueError(error_msg)
        
        manifest = self.get_manifest(snapshot_id)
        
        # Tạo target directory
        target_path.mkdir(parents=True, exist_ok=True)
        
        # Restore each file
        for file_entry in manifest.files:
            file_path = target_path / file_entry.path
            
            # Tạo thư mục cha
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Ghép file từ các chunk
            with open(file_path, 'wb') as f:
                for chunk_hash in file_entry.chunks:
                    chunk_data = self.chunk_store.read_chunk(chunk_hash)
                    f.write(chunk_data)
            
            # Verify file size
            if file_path.stat().st_size != file_entry.size:
                raise RuntimeError(f"Restored file size mismatch: {file_entry.path}")
