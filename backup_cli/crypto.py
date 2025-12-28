"""
Các primitive mã hóa cho hệ thống backup.

Tất cả các thao tác mã hóa sử dụng SHA-256 theo yêu cầu của đặc tả.
"""

import hashlib
from typing import List, BinaryIO, Iterator, Tuple


# Kích thước chunk: 1 MiB (1,048,576 bytes) theo khuyến nghị trong đặc tả
CHUNK_SIZE = 1024 * 1024  # 1 MiB


def sha256_bytes(data: bytes) -> str:
    """
    Tính toán SHA-256 hash của dữ liệu bytes.
    
    Returns:
        Chuỗi hexadecimal chữ thường (64 ký tự)
    """
    return hashlib.sha256(data).hexdigest()


def sha256_str(text: str) -> str:
    """
    Tính toán SHA-256 hash của một chuỗi encode UTF-8.
    
    Returns:
        Chuỗi hexadecimal chữ thường (64 ký tự)
    """
    return sha256_bytes(text.encode('utf-8'))


def sha256_file(file_path) -> str:
    """
    Tính toán SHA-256 hash của nội dung một file.
    
    Args:
        file_path: Đường dẫn đến file
        
    Returns:
        Chuỗi hexadecimal chữ thường (64 ký tự)
    """
    h = hashlib.sha256()
    with open(file_path, 'rb') as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def chunk_file(file_path) -> Iterator[Tuple[bytes, str]]:
    """
    Chia một file thành các chunks kích thước cố định.
    
    Sử dụng fixed-size chunking với CHUNK_SIZE (1 MiB).
    Mỗi chunk được yield cùng với SHA-256 hash của nó.
    
    Args:
        file_path: Đường dẫn đến file cần chia chunk
        
    Yields:
        Tuple của (chunk_data: bytes, chunk_hash: str)
    """
    with open(file_path, 'rb') as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            chunk_hash = sha256_bytes(chunk)
            yield chunk, chunk_hash


def chunk_bytes(data: bytes) -> Iterator[Tuple[bytes, str]]:
    """
    Chia dữ liệu bytes thành các chunks kích thước cố định.
    
    Args:
        data: Bytes cần chia chunk
        
    Yields:
        Tuple của (chunk_data: bytes, chunk_hash: str)
    """
    offset = 0
    while offset < len(data):
        chunk = data[offset:offset + CHUNK_SIZE]
        chunk_hash = sha256_bytes(chunk)
        yield chunk, chunk_hash
        offset += CHUNK_SIZE


def compute_merkle_root(leaf_hashes: List[str]) -> str:
    """
    Tính toán Merkle root từ danh sách các leaf hashes.
    
    Thuật toán:
    1. Nếu danh sách rỗng, trả về hash của chuỗi rỗng
    2. Nếu một phần tử duy nhất, trả về phần tử đó
    3. Nếu không, xây dựng cây nhị phân bottom-up:
       - Nếu số lượng nodes lẻ, nhân đôi node cuối
       - Parent = SHA256(left || right)
    
    Tất cả các hash là chuỗi hex chữ thường (64 ký tự).
    Nối chuỗi được thực hiện trực tiếp trên các chuỗi hex.
    
    Args:
        leaf_hashes: Danh sách các SHA-256 hashes (chuỗi hex)
        
    Returns:
        Merkle root dạng chuỗi hex chữ thường
    """
    if not leaf_hashes:
        return sha256_str("")
    
    if len(leaf_hashes) == 1:
        return leaf_hashes[0]
    
    # Xây dựng cây theo từng level
    current_level = list(leaf_hashes)
    
    while len(current_level) > 1:
        next_level = []
        
        # Nếu số lượng lẻ, nhân đôi phần tử cuối
        if len(current_level) % 2 == 1:
            current_level.append(current_level[-1])
        
        # Kết hợp các cặp
        for i in range(0, len(current_level), 2):
            left = current_level[i]
            right = current_level[i + 1]
            # Nối các chuỗi hex và hash
            parent = sha256_str(left + right)
            next_level.append(parent)
        
        current_level = next_level
    
    return current_level[0]


def compute_file_hash_for_merkle(path: str, size: int, chunk_hashes: List[str]) -> str:
    """
    Tính toán hash của một file entry cho Merkle tree leaf.
    
    Công thức: SHA256(path || size_str || chunk_hash_1 || chunk_hash_2 || ...)
    
    Điều này đảm bảo cả path, size và nội dung (qua chunk hashes) đều được liên kết.
    
    Args:
        path: Đường dẫn file tương đối
        size: Kích thước file theo bytes
        chunk_hashes: Danh sách các chunk hashes theo thứ tự
        
    Returns:
        SHA-256 hash dạng chuỗi hex
    """
    data = path + str(size) + "".join(chunk_hashes)
    return sha256_str(data)


def compute_hash_chain_entry(
    prev_hash: str,
    unix_ms: int,
    user: str,
    command: str,
    args_hash: str,
    status: str
) -> str:
    """
    Tính toán hash cho một audit log entry.
    
    Công thức: SHA256(prev_hash || unix_ms || user || command || args_hash || status)
    
    Args:
        prev_hash: Hash của mục trước (64 số 0 cho mục đầu tiên)
        unix_ms: Unix timestamp theo milliseconds
        user: Tên người dùng hệ thống
        command: Tên lệnh
        args_hash: SHA-256 của các tham số lệnh
        status: OK, DENY, hoặc FAIL
        
    Returns:
        Entry hash dạng chuỗi hex
    """
    data = f"{prev_hash}{unix_ms}{user}{command}{args_hash}{status}"
    return sha256_str(data)


# Zero hash cho mục đầu tiên trong hash chains
ZERO_HASH = "0" * 64
