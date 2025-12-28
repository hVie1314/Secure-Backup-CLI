"""
Content-addressable chunk storage.

Các chunk được lưu trữ theo SHA-256 hash trong cấu trúc thư mục sharded:
  chunks/ab/abcd1234...

Sharding sử dụng 2 ký tự hex đầu tiên của hash để tạo 256 buckets,
cải thiện hiệu suất filesystem với số lượng lớn chunks.
"""

import os
import shutil
from pathlib import Path
from typing import Optional, Set

from .crypto import sha256_bytes


class ChunkStore:
    """
    Content-addressable storage cho các file chunks.
    
    Các chunks được lưu trữ theo SHA-256 hash, cho phép:
    - Tự động deduplication (nội dung giống nhau = hash giống nhau)
    - Xác minh tính toàn vẹn (hash không khớp = corruption)
    """
    
    def __init__(self, store_path: Path):
        """
        Khởi tạo chunk store.
        
        Args:
            store_path: Đường dẫn đến thư mục 'chunks'
        """
        self.store_path = store_path
    
    def initialize(self) -> None:
        """Tạo thư mục chunks nếu chưa tồn tại."""
        self.store_path.mkdir(parents=True, exist_ok=True)
    
    def _get_chunk_path(self, chunk_hash: str) -> Path:
        """
        Lấy đường dẫn filesystem cho một chunk.
        
        Sử dụng sharding: 2 ký tự hex đầu làm subdirectory.
        Ví dụ: hash "abcd1234..." -> chunks/ab/abcd1234...
        """
        prefix = chunk_hash[:2]
        return self.store_path / prefix / chunk_hash
    
    def has_chunk(self, chunk_hash: str) -> bool:
        """Kiểm tra xem một chunk có tồn tại trong store không."""
        return self._get_chunk_path(chunk_hash).exists()
    
    def store_chunk(self, data: bytes, expected_hash: Optional[str] = None) -> str:
        """
        Lưu trữ một chunk trong store.
        
        Nếu chunk đã tồn tại (cùng hash), đây là no-op (deduplication).
        
        Args:
            data: Nội dung chunk
            expected_hash: Nếu cung cấp, xác minh dữ liệu khớp với hash này
            
        Returns:
            SHA-256 hash của chunk đã lưu
            
        Raises:
            ValueError: Nếu expected_hash được cung cấp và không khớp
        """
        chunk_hash = sha256_bytes(data)
        
        if expected_hash is not None and chunk_hash != expected_hash:
            raise ValueError(f"Chunk hash mismatch: expected {expected_hash}, got {chunk_hash}")
        
        chunk_path = self._get_chunk_path(chunk_hash)
        
        # Deduplication: bỏ qua nếu đã tồn tại
        if chunk_path.exists():
            return chunk_hash
        
        # Đảm bảo thư mục shard tồn tại
        chunk_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Ghi atomic: ghi vào file tạm, sau đó đổi tên
        temp_path = chunk_path.with_suffix('.tmp')
        try:
            with open(temp_path, 'wb') as f:
                f.write(data)
            # Atomic rename (trên POSIX)
            temp_path.replace(chunk_path)
        except Exception:
            # Dọc dẹp file tạm nếu thất bại
            if temp_path.exists():
                temp_path.unlink()
            raise
        
        return chunk_hash
    
    def read_chunk(self, chunk_hash: str) -> bytes:
        """
        Đọc một chunk từ store.
        
        Args:
            chunk_hash: SHA-256 hash của chunk
            
        Returns:
            Nội dung chunk dạng bytes
            
        Raises:
            FileNotFoundError: Nếu chunk không tồn tại
            ValueError: Nếu nội dung chunk không khớp hash (corruption)
        """
        chunk_path = self._get_chunk_path(chunk_hash)
        
        if not chunk_path.exists():
            raise FileNotFoundError(f"Chunk not found: {chunk_hash}")
        
        with open(chunk_path, 'rb') as f:
            data = f.read()
        
        # Xác minh tính toàn vẹn
        actual_hash = sha256_bytes(data)
        if actual_hash != chunk_hash:
            raise ValueError(f"Chunk corruption detected: expected {chunk_hash}, got {actual_hash}")
        
        return data
    
    def verify_chunk(self, chunk_hash: str) -> bool:
        """
        Xác minh tính toàn vẹn của một chunk.
        
        Args:
            chunk_hash: Hash mong đợi
            
        Returns:
            True nếu chunk tồn tại và hợp lệ, False nếu không
        """
        try:
            self.read_chunk(chunk_hash)
            return True
        except (FileNotFoundError, ValueError):
            return False
    
    def list_all_chunks(self) -> Set[str]:
        """Liệt kê tất cả các chunk hash trong store."""
        chunks = set()
        if not self.store_path.exists():
            return chunks
        
        for shard_dir in self.store_path.iterdir():
            if shard_dir.is_dir() and len(shard_dir.name) == 2:
                for chunk_file in shard_dir.iterdir():
                    if chunk_file.is_file() and not chunk_file.name.endswith('.tmp'):
                        chunks.add(chunk_file.name)
        
        return chunks
    
    def delete_chunk(self, chunk_hash: str) -> bool:
        """
        Xóa một chunk khỏi store.
        
        Args:
            chunk_hash: Hash của chunk cần xóa
            
        Returns:
            True nếu đã xóa, False nếu không tồn tại
        """
        chunk_path = self._get_chunk_path(chunk_hash)
        if chunk_path.exists():
            chunk_path.unlink()
            return True
        return False
    
    def cleanup_temp_files(self) -> int:
        """
        Dọc dẹp các file tạm còn sót lại từ các lần ghi bị gián đoạn.
        
        Returns:
            Số lượng temp file đã dọc dẹp
        """
        count = 0
        if not self.store_path.exists():
            return count
        
        for shard_dir in self.store_path.iterdir():
            if shard_dir.is_dir():
                for temp_file in shard_dir.glob('*.tmp'):
                    temp_file.unlink()
                    count += 1
        
        return count
