"""
Canonical manifest encoding và parsing.

Manifest mô tả cấu trúc hoàn chỉnh của một snapshot:
- Tất cả các files với đường dẫn tương đối (được sắp xếp theo thứ tự lexicographic)
- Kích thước files
- Danh sách các chunk hashes theo thứ tự cho mỗi file

Canonical encoding đảm bảo serialization deterministic:
- Định dạng JSON với các keys được sắp xếp
- Không có khoảng trắng thừa
- Encoding UTF-8
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field, asdict

from .crypto import sha256_str, compute_file_hash_for_merkle, compute_merkle_root


@dataclass
class FileEntry:
    """Biểu diễn một file đơn lẻ trong manifest."""
    path: str          # Đường dẫn tương đối sử dụng forward slashes
    size: int          # Kích thước file theo bytes
    chunks: List[str]  # Danh sách các chunk hashes theo thứ tự
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "size": self.size,
            "chunks": self.chunks
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FileEntry':
        return cls(
            path=data["path"],
            size=data["size"],
            chunks=data["chunks"]
        )


@dataclass
class Manifest:
    """
    Biểu diễn manifest hoàn chỉnh cho một snapshot.
    
    Các files luôn được lưu trữ theo thứ tự đã sắp xếp theo path.
    """
    files: List[FileEntry] = field(default_factory=list)
    
    def add_file(self, path: str, size: int, chunks: List[str]) -> None:
        """Thêm một file entry. Path nên sử dụng forward slashes."""
        self.files.append(FileEntry(path=path, size=size, chunks=chunks))
    
    def sort(self) -> None:
        """Sắp xếp các files theo path (lexicographic, tăng dần)."""
        self.files.sort(key=lambda f: f.path)
    
    def to_canonical_json(self) -> str:
        """
        Chuyển đổi sang chuỗi JSON canonical.
        
        Định dạng canonical:
        - Các keys được sắp xếp theo thứ tự alphabet
        - Không có khoảng trắng thừa (separators là ',' và ':')
        - Encoding UTF-8 ngụ ý
        """
        self.sort()  # Ensure sorted
        data = {
            "files": [f.to_dict() for f in self.files]
        }
        return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    
    def compute_merkle_root(self) -> str:
        """
        Tính toán Merkle root cho manifest này.
        
        Thuật toán:
        1. Với mỗi file, tính toán leaf hash: SHA256(path || size || chunks_concatenated)
        2. Xây dựng Merkle tree từ các leaf hashes
        3. Trả về root
        """
        self.sort()  # Đảm bảo đã sắp xếp
        
        leaf_hashes = []
        for file_entry in self.files:
            leaf_hash = compute_file_hash_for_merkle(
                file_entry.path,
                file_entry.size,
                file_entry.chunks
            )
            leaf_hashes.append(leaf_hash)
        
        return compute_merkle_root(leaf_hashes)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'Manifest':
        """Parse manifest từ chuỗi JSON."""
        data = json.loads(json_str)
        manifest = cls()
        for f in data.get("files", []):
            manifest.files.append(FileEntry.from_dict(f))
        manifest.sort()
        return manifest
    
    @classmethod
    def from_file(cls, path: Path) -> 'Manifest':
        """Load manifest từ một file."""
        with open(path, 'r', encoding='utf-8') as f:
            return cls.from_json(f.read())
    
    def save(self, path: Path) -> None:
        """Lưu manifest vào một file theo định dạng canonical."""
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.to_canonical_json())
    
    def get_all_chunk_hashes(self) -> List[str]:
        """Lấy tất cả các chunk hashes duy nhất được tham chiếu trong manifest."""
        seen = set()
        result = []
        for file_entry in self.files:
            for chunk_hash in file_entry.chunks:
                if chunk_hash not in seen:
                    seen.add(chunk_hash)
                    result.append(chunk_hash)
        return result


@dataclass
class SnapshotMetadata:
    """
    Metadata cho một snapshot.
    
    Bao gồm:
    - snapshot_id: Định danh duy nhất (số 8 chữ số zero-padded)
    - label: Mô tả do người dùng cung cấp
    - timestamp: Unix timestamp theo milliseconds
    - merkle_root: SHA-256 hash biểu diễn toàn bộ nội dung snapshot
    - prev_root: Merkle root của snapshot trước (null/None cho snapshot đầu tiên)
    """
    snapshot_id: str
    label: str
    timestamp: int  # Unix milliseconds
    merkle_root: str
    prev_root: Optional[str]  # None cho snapshot đầu tiên
    
    def to_json(self) -> str:
        """Chuyển đổi sang chuỗi JSON."""
        data = {
            "snapshot_id": self.snapshot_id,
            "label": self.label,
            "timestamp": self.timestamp,
            "merkle_root": self.merkle_root,
            "prev_root": self.prev_root
        }
        return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'SnapshotMetadata':
        """Parse từ chuỗi JSON."""
        data = json.loads(json_str)
        return cls(
            snapshot_id=data["snapshot_id"],
            label=data["label"],
            timestamp=data["timestamp"],
            merkle_root=data["merkle_root"],
            prev_root=data.get("prev_root")
        )
    
    @classmethod
    def from_file(cls, path: Path) -> 'SnapshotMetadata':
        """Load từ một file."""
        with open(path, 'r', encoding='utf-8') as f:
            return cls.from_json(f.read())
    
    def save(self, path: Path) -> None:
        """Lưu vào một file."""
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.to_json())
