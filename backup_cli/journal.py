"""
Journal/WAL (Write-Ahead Log) cho crash consistency.

Journal đảm bảo rằng việc tạo snapshot là atomic:
- Hoặc toàn bộ snapshot được tạo thành công
- Hoặc không có thay đổi nào hiển thị (rollback khi crash)

Định dạng:
  BEGIN <snapshot_id> <timestamp>
  CHUNK <hash>
  CHUNK <hash>
  ...
  MANIFEST_WRITTEN
  METADATA_WRITTEN
  COMMIT

Logic khôi phục:
- Nếu pending.wal tồn tại không có COMMIT: rollback (xóa partial snapshot)
- Nếu pending.wal tồn tại có COMMIT: hoàn thành transaction
"""

import os
import shutil
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum
import time


class WalRecordType(Enum):
    """Các loại record trong WAL."""
    BEGIN = "BEGIN"
    CHUNK = "CHUNK"
    MANIFEST_WRITTEN = "MANIFEST_WRITTEN"
    METADATA_WRITTEN = "METADATA_WRITTEN"
    COMMIT = "COMMIT"


@dataclass
class WalTransaction:
    """Biểu diễn một WAL transaction đã parse."""
    snapshot_id: str
    timestamp: int
    chunks: List[str]
    manifest_written: bool
    metadata_written: bool
    committed: bool


class Journal:
    """
    Write-Ahead Log cho việc tạo snapshot crash-consistent.
    
    Tất cả các thay đổi metadata trong quá trình backup được ghi vào WAL trước.
    Snapshot chỉ hiển thị sau khi COMMIT được ghi.
    """
    
    def __init__(self, journal_path: Path):
        """
        Khởi tạo journal.
        
        Args:
            journal_path: Đường dẫn đến thư mục 'journal'
        """
        self.journal_path = journal_path
        self.wal_file = journal_path / "pending.wal"
        self._file_handle = None
    
    def initialize(self) -> None:
        """Tạo thư mục journal nếu chưa tồn tại."""
        self.journal_path.mkdir(parents=True, exist_ok=True)
    
    def has_pending_transaction(self) -> bool:
        """Kiểm tra xem có transaction pending (chưa commit) không."""
        return self.wal_file.exists()
    
    def parse_pending_transaction(self) -> Optional[WalTransaction]:
        """
        Parse transaction pending từ file WAL.
        
        Returns:
            Đối tượng WalTransaction hoặc None nếu không có transaction pending
        """
        if not self.wal_file.exists():
            return None
        
        snapshot_id = None
        timestamp = None
        chunks = []
        manifest_written = False
        metadata_written = False
        committed = False
        
        with open(self.wal_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                
                parts = line.split(' ', 2)
                record_type = parts[0]
                
                if record_type == WalRecordType.BEGIN.value:
                    snapshot_id = parts[1]
                    timestamp = int(parts[2])
                elif record_type == WalRecordType.CHUNK.value:
                    chunks.append(parts[1])
                elif record_type == WalRecordType.MANIFEST_WRITTEN.value:
                    manifest_written = True
                elif record_type == WalRecordType.METADATA_WRITTEN.value:
                    metadata_written = True
                elif record_type == WalRecordType.COMMIT.value:
                    committed = True
        
        if snapshot_id is None:
            return None
        
        return WalTransaction(
            snapshot_id=snapshot_id,
            timestamp=timestamp,
            chunks=chunks,
            manifest_written=manifest_written,
            metadata_written=metadata_written,
            committed=committed
        )
    
    def begin_transaction(self, snapshot_id: str) -> None:
        """
        Bắt đầu một transaction mới.
        
        Args:
            snapshot_id: Snapshot đang được tạo
            
        Raises:
            RuntimeError: Nếu đã có transaction pending
        """
        if self.has_pending_transaction():
            raise RuntimeError("Cannot begin transaction: pending transaction exists. "
                             "Run recovery first.")
        
        self.initialize()
        timestamp = int(time.time() * 1000)  # Unix milliseconds
        
        self._file_handle = open(self.wal_file, 'w', encoding='utf-8')
        self._write_record(f"{WalRecordType.BEGIN.value} {snapshot_id} {timestamp}")
    
    def _write_record(self, record: str) -> None:
        """Ghi một record vào WAL và flush."""
        if self._file_handle is None:
            raise RuntimeError("No active transaction")
        
        self._file_handle.write(record + '\n')
        self._file_handle.flush()
        os.fsync(self._file_handle.fileno())  # Đảm bảo durability
    
    def log_chunk(self, chunk_hash: str) -> None:
        """Ghi log rằng một chunk đã được ghi."""
        self._write_record(f"{WalRecordType.CHUNK.value} {chunk_hash}")
    
    def log_manifest_written(self) -> None:
        """Ghi log rằng manifest đã được ghi."""
        self._write_record(WalRecordType.MANIFEST_WRITTEN.value)
    
    def log_metadata_written(self) -> None:
        """Ghi log rằng metadata đã được ghi."""
        self._write_record(WalRecordType.METADATA_WRITTEN.value)
    
    def commit(self) -> None:
        """
        Commit transaction.
        
        Sau lời gọi này, snapshot được coi là hoàn thành và hiển thị.
        """
        self._write_record(WalRecordType.COMMIT.value)
        
        if self._file_handle:
            self._file_handle.close()
            self._file_handle = None
    
    def abort(self) -> None:
        """Hủy bỏ transaction hiện tại (nếu có)."""
        if self._file_handle:
            self._file_handle.close()
            self._file_handle = None
        
        if self.wal_file.exists():
            self.wal_file.unlink()
    
    def clear_wal(self) -> None:
        """Xóa file WAL sau khi khôi phục/commit thành công."""
        if self.wal_file.exists():
            self.wal_file.unlink()


class RecoveryManager:
    """
    Xử lý khôi phục crash cho backup store.
    
    Khi khởi động, kiểm tra các transaction pending và:
    - Rollback các transaction chưa hoàn thành
    - Hoàn thành các transaction đã commit
    """
    
    def __init__(self, store_path: Path):
        """
        Khởi tạo recovery manager.
        
        Args:
            store_path: Đường dẫn gốc của backup store
        """
        self.store_path = store_path
        self.journal = Journal(store_path / "journal")
        self.snapshots_path = store_path / "snapshots"
        self.head_file = store_path / "head.json"
        self.roots_log = store_path / "roots.log"
    
    def recover(self) -> Tuple[bool, str]:
        """
        Thực hiện khôi phục crash nếu cần.
        
        Returns:
            Tuple của (recovery_performed: bool, message: str)
        """
        if not self.journal.has_pending_transaction():
            return False, "No recovery needed"
        
        txn = self.journal.parse_pending_transaction()
        
        if txn is None:
            # WAL rỗng hoặc bị hỏng - chỉ cần dọc dẹp
            self.journal.clear_wal()
            return True, "Cleaned up empty WAL"
        
        if txn.committed:
            # Transaction đã commit nhưng WAL chưa dọc dẹp
            # Hoàn tất transaction
            return self._complete_transaction(txn)
        else:
            # Transaction chưa commit - rollback
            return self._rollback_transaction(txn)
    
    def _rollback_transaction(self, txn: WalTransaction) -> Tuple[bool, str]:
        """
        Rollback một transaction chưa hoàn thành.
        
        Xóa thư mục snapshot chưa hoàn chỉnh.
        Lưu ý: Không xóa chunks vì chúng có thể được chia sẻ với các snapshot khác
        và không gây hại (content-addressed).
        """
        snapshot_dir = self.snapshots_path / txn.snapshot_id
        
        if snapshot_dir.exists():
            shutil.rmtree(snapshot_dir)
        
        self.journal.clear_wal()
        
        return True, f"Rolled back incomplete snapshot {txn.snapshot_id}"
    
    def _complete_transaction(self, txn: WalTransaction) -> Tuple[bool, str]:
        """
        Hoàn thành một transaction đã commit.
        
        Transaction đã được commit trong WAL, vì vậy chúng ta cần đảm bảo:
        - Thư mục snapshot tồn tại với manifest và metadata
        - head.json được cập nhật
        - roots.log có mục tương ứng
        """
        import json
        from .manifest import SnapshotMetadata
        
        snapshot_dir = self.snapshots_path / txn.snapshot_id
        metadata_file = snapshot_dir / "metadata.json"
        
        if not metadata_file.exists():
            # Điều này không nên xảy ra với committed txn, nhưng xử lý nó
            self.journal.clear_wal()
            return True, f"Warning: Committed transaction {txn.snapshot_id} has no metadata, cleaned up WAL"
        
        # Load metadata để lấy merkle_root
        metadata = SnapshotMetadata.from_file(metadata_file)
        
        # Cập nhật head.json
        head_data = {
            "latest_snapshot_id": txn.snapshot_id,
            "merkle_root": metadata.merkle_root
        }
        with open(self.head_file, 'w', encoding='utf-8') as f:
            json.dump(head_data, f, indent=2)
        
        # Append vào roots.log
        with open(self.roots_log, 'a', encoding='utf-8') as f:
            f.write(f"{txn.snapshot_id} {metadata.merkle_root}\n")
        
        self.journal.clear_wal()
        
        return True, f"Completed committed transaction {txn.snapshot_id}"
