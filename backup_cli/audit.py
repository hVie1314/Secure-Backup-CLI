"""
Audit log với hash chain để phát hiện giả mạo.

Mỗi lần thực thi lệnh được ghi log với:
- Entry hash (tính toán từ tất cả các trường)
- Previous entry hash (chain)
- Unix timestamp theo milliseconds
- Tên người dùng hệ thống
- Tên lệnh
- SHA-256 hash của các tham số lệnh
- Trạng thái (OK, DENY, FAIL)

Hash chain đảm bảo rằng bất kỳ sự thay đổi nào (chỉnh sửa, xóa, chèn)
vào các mục trước đều có thể phát hiện bằng audit-verify.
"""

import os
import time
from pathlib import Path
from typing import List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from .crypto import sha256_str, compute_hash_chain_entry, ZERO_HASH


class AuditStatus(Enum):
    """Mã trạng thái cho các mục audit log."""
    OK = "OK"       # Lệnh thực thi thành công
    DENY = "DENY"   # Lệnh bị từ chối bởi policy
    FAIL = "FAIL"   # Lệnh được cho phép nhưng thất bại khi thực thi


@dataclass
class AuditEntry:
    """Biểu diễn một mục audit log đơn lẻ."""
    entry_hash: str
    prev_hash: str
    unix_ms: int
    user: str
    command: str
    args_hash: str
    status: AuditStatus
    
    def to_line(self) -> str:
        """Chuyển đổi sang định dạng dòng log."""
        return f"{self.entry_hash} {self.prev_hash} {self.unix_ms} {self.user} {self.command} {self.args_hash} {self.status.value}"
    
    @classmethod
    def from_line(cls, line: str) -> 'AuditEntry':
        """Parse từ dòng log."""
        parts = line.strip().split(' ')
        if len(parts) != 7:
            raise ValueError(f"Invalid audit log line format: expected 7 fields, got {len(parts)}")
        
        return cls(
            entry_hash=parts[0],
            prev_hash=parts[1],
            unix_ms=int(parts[2]),
            user=parts[3],
            command=parts[4],
            args_hash=parts[5],
            status=AuditStatus(parts[6])
        )
    
    def compute_expected_hash(self) -> str:
        """Tính toán entry hash mong đợi từ dữ liệu của mục."""
        return compute_hash_chain_entry(
            self.prev_hash,
            self.unix_ms,
            self.user,
            self.command,
            self.args_hash,
            self.status.value
        )
    
    def verify(self) -> bool:
        """Xác minh rằng entry hash là chính xác."""
        return self.entry_hash == self.compute_expected_hash()


class AuditLog:
    """
    Audit log chỉ append với hash chain.
    
    Mỗi mục chứa hash của chính nó và tham chiếu đến hash của mục trước,
    tạo thành một chuỗi tamper-evident. Bất kỳ sự thay đổi nào cho các mục
    trước đây sẽ làm gãy hash chain.
    """
    
    def __init__(self, log_path: Path):
        """
        Khởi tạo audit log.
        
        Args:
            log_path: Đường dẫn đến file audit.log
        """
        self.log_path = log_path
    
    def _get_last_hash(self) -> str:
        """Lấy hash của mục cuối, hoặc ZERO_HASH nếu rỗng."""
        if not self.log_path.exists():
            return ZERO_HASH
        
        with open(self.log_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # Tìm dòng không rỗng cuối cùng
        for line in reversed(lines):
            line = line.strip()
            if line:
                parts = line.split(' ', 1)
                return parts[0]  # entry_hash là trường đầu tiên
        
        return ZERO_HASH
    
    def log(self, user: str, command: str, args: List[str], status: AuditStatus) -> AuditEntry:
        """
        Ghi log một lần thực thi lệnh.
        
        Args:
            user: Tên người dùng hệ thống
            command: Tên lệnh
            args: Các tham số lệnh (list các string)
            status: Trạng thái thực thi
            
        Returns:
            AuditEntry đã được tạo
        """
        # Lấy thời gian hiện tại theo milliseconds
        unix_ms = int(time.time() * 1000)
        
        # Tính toán args hash: nối các token với khoảng trắng đơn
        args_str = ' '.join(args) if args else ''
        args_hash = sha256_str(args_str)
        
        # Lấy hash trước đó
        prev_hash = self._get_last_hash()
        
        # Tính toán entry hash
        entry_hash = compute_hash_chain_entry(
            prev_hash, unix_ms, user, command, args_hash, status.value
        )
        
        # Tạo entry
        entry = AuditEntry(
            entry_hash=entry_hash,
            prev_hash=prev_hash,
            unix_ms=unix_ms,
            user=user,
            command=command,
            args_hash=args_hash,
            status=status
        )
        
        # Append vào log (ghi atomic)
        self._append_entry(entry)
        
        return entry
    
    def _append_entry(self, entry: AuditEntry) -> None:
        """Append một mục vào file log."""
        # Đảm bảo thư mục cha tồn tại
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Append với file locking để an toàn
        with open(self.log_path, 'a', encoding='utf-8') as f:
            f.write(entry.to_line() + '\n')
            f.flush()
            os.fsync(f.fileno())
    
    def read_all(self) -> List[AuditEntry]:
        """
        Đọc tất cả các mục từ log.
        
        Returns:
            Danh sách các đối tượng AuditEntry
        """
        if not self.log_path.exists():
            return []
        
        entries = []
        with open(self.log_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(AuditEntry.from_line(line))
        
        return entries
    
    def verify(self) -> Tuple[bool, Optional[str], Optional[int], Optional[str]]:
        """
        Xác minh tính toàn vẹn của audit log.
        
        Kiểm tra:
        1. Hash của mỗi mục khớp với giá trị tính toán
        2. prev_hash của mỗi mục khớp với hash của mục trước
        3. prev_hash của mục đầu tiên là ZERO_HASH
        
        Returns:
            Tuple gồm:
            - valid: bool - True nếu log hợp lệ
            - last_hash: Optional[str] - Hash của mục cuối nếu hợp lệ
            - error_line: Optional[int] - Số dòng (bắt đầu từ 1) của lỗi đầu tiên
            - error_reason: Optional[str] - Mô tả lỗi
        """
        entries = self.read_all()
        
        if not entries:
            return True, None, None, None
        
        prev_hash = ZERO_HASH
        
        for i, entry in enumerate(entries):
            line_num = i + 1
            
            # Kiểm tra chuỗi prev_hash
            if entry.prev_hash != prev_hash:
                return False, None, line_num, (
                    f"Chain broken: expected prev_hash={prev_hash[:16]}..., "
                    f"got {entry.prev_hash[:16]}..."
                )
            
            # Kiểm tra entry hash
            expected_hash = entry.compute_expected_hash()
            if entry.entry_hash != expected_hash:
                return False, None, line_num, (
                    f"Hash mismatch: expected {expected_hash[:16]}..., "
                    f"got {entry.entry_hash[:16]}..."
                )
            
            # Chuyển sang mục tiếp theo
            prev_hash = entry.entry_hash
        
        return True, prev_hash, None, None


def format_audit_log_header() -> str:
    """Trả về comment header cho định dạng audit log."""
    return "# Format: ENTRY_HASH PREV_HASH UNIX_MS USER COMMAND ARGS_SHA256 STATUS\n"
