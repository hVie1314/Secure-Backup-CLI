"""
Backup CLI Package

Hệ thống backup và restore an toàn qua CLI với:
- Content-addressable storage (chunks theo SHA-256)
- Xác minh Merkle tree
- Bảo vệ rollback
- Crash consistency (journal/WAL)
- Thực thi policy
- Ghi log audit với hash chain
"""

__version__ = "1.0.0"
