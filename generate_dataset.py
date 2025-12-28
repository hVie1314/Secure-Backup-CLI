#!/usr/bin/env python3
"""
Script Sinh Dataset Test cho Backup CLI

Script này tạo dataset test theo yêu cầu của đề bài:
- Tối thiểu 200MB hoặc 2000 files
- Bao gồm nhiều loại file: text, binary, log, code, v.v.
- Có cấu trúc thư mục con phức tạp

Cách sử dụng:
    python generate_dataset.py [output_dir] [--size SIZE_MB] [--files NUM_FILES]

Ví dụ:
    python generate_dataset.py ./dataset                            # Mặc định: 200MB
    python generate_dataset.py ./dataset --size 500                 # 500MB
    python generate_dataset.py ./dataset --files 3000               # 3000 files
    python generate_dataset.py ./dataset --size 200 --files 2000    # Cả hai
"""

import os
import sys
import random
import string
import hashlib
import argparse
from pathlib import Path
from datetime import datetime

# Cấu hình mặc định
DEFAULT_OUTPUT_DIR = "./dataset"
DEFAULT_TARGET_SIZE_MB = 200
DEFAULT_MIN_FILES = 2000

# Các loại file sẽ được tạo
FILE_TYPES = {
    "text": {
        "extensions": [".txt", ".md", ".log", ".csv"],
        "weight": 30,  # % trọng số phân bổ
    },
    "code": {
        "extensions": [".py", ".js", ".html", ".css", ".json", ".yaml", ".xml"],
        "weight": 25,
    },
    "binary": {
        "extensions": [".bin", ".dat", ".db"],
        "weight": 20,
    },
    "documents": {
        "extensions": [".doc", ".pdf", ".rtf"],
        "weight": 15,
    },
    "images": {
        "extensions": [".jpg", ".png", ".bmp", ".gif"],
        "weight": 10,
    },
}

# Cấu trúc thư mục
DIRECTORY_STRUCTURE = [
    "logs",
    "logs/archive",
    "logs/daily",
    "documents",
    "documents/reports",
    "documents/templates",
    "source",
    "source/modules",
    "source/modules/core",
    "source/modules/utils",
    "source/tests",
    "data",
    "data/raw",
    "data/processed",
    "data/exports",
    "config",
    "backup",
    "temp",
    "images",
    "images/thumbnails",
]


def generate_random_text(size_bytes: int) -> bytes:

    words = [
        "backup", "restore", "snapshot", "chunk", "hash", "merkle", "verify",
        "policy", "audit", "log", "file", "data", "security", "integrity",
        "rollback", "crash", "recovery", "consistency", "storage", "content",
        "the", "and", "is", "for", "with", "this", "that", "from", "have",
        "được", "dữ liệu", "sao lưu", "phục hồi", "kiểm tra", "bảo mật",
    ]
    
    lines = []
    current_size = 0
    
    while current_size < size_bytes:
        # Tạo một dòng với 5-15 từ
        num_words = random.randint(5, 15)
        line = " ".join(random.choices(words, k=num_words))
        line += "\n"
        line_bytes = line.encode("utf-8")
        lines.append(line_bytes)
        current_size += len(line_bytes)
    
    return b"".join(lines)[:size_bytes]


def generate_code_content(size_bytes: int, extension: str) -> bytes:

    if extension == ".py":
        template = '''#!/usr/bin/env python3
"""
Module: {module_name}
Generated for testing purposes.
"""

import os
import sys
import random

class {class_name}:
    """A sample class for testing."""
    
    def __init__(self, name: str = "default"):
        self.name = name
        self.data = []
    
    def add_item(self, item):
        """Add an item to the data list."""
        self.data.append(item)
        return len(self.data)
    
    def process(self):
        """Process all items."""
        results = []
        for item in self.data:
            result = self._transform(item)
            results.append(result)
        return results
    
    def _transform(self, item):
        """Transform a single item."""
        return str(item).upper()


def main():
    """Main function."""
    instance = {class_name}("test")
    for i in range({num_items}):
        instance.add_item(f"item_{{i}}")
    print(instance.process())


if __name__ == "__main__":
    main()
'''
        content = template.format(
            module_name=f"module_{random.randint(1000, 9999)}",
            class_name=f"Sample{random.randint(100, 999)}",
            num_items=random.randint(10, 100),
        )
    
    elif extension == ".js":
        template = '''// JavaScript module - Generated for testing
const MODULE_NAME = "{module_name}";

class {class_name} {{
    constructor(config = {{}}) {{
        this.config = config;
        this.items = [];
    }}
    
    addItem(item) {{
        this.items.push(item);
        return this.items.length;
    }}
    
    async processAll() {{
        const results = [];
        for (const item of this.items) {{
            const result = await this.transform(item);
            results.push(result);
        }}
        return results;
    }}
    
    transform(item) {{
        return new Promise((resolve) => {{
            setTimeout(() => resolve(item.toUpperCase()), 10);
        }});
    }}
}}

module.exports = {{ {class_name} }};
'''
        content = template.format(
            module_name=f"module_{random.randint(1000, 9999)}",
            class_name=f"Handler{random.randint(100, 999)}",
        )
    
    elif extension == ".json":
        import json
        data = {
            "name": f"dataset_{random.randint(1000, 9999)}",
            "version": f"{random.randint(1,5)}.{random.randint(0,9)}.{random.randint(0,9)}",
            "timestamp": datetime.now().isoformat(),
            "config": {
                "chunk_size": 1048576,
                "hash_algorithm": "sha256",
                "compression": random.choice([True, False]),
            },
            "items": [
                {"id": i, "value": f"item_{i}", "hash": hashlib.sha256(f"item_{i}".encode()).hexdigest()[:16]}
                for i in range(random.randint(5, 20))
            ],
        }
        content = json.dumps(data, indent=2, ensure_ascii=False)
    
    elif extension == ".html":
        template = '''<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        .container {{ max-width: 800px; margin: 0 auto; }}
        h1 {{ color: #333; }}
        .content {{ line-height: 1.6; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{title}</h1>
        <div class="content">
            <p>Đây là file HTML được tạo tự động cho mục đích kiểm thử.</p>
            <p>Generated at: {timestamp}</p>
            <ul>
                {list_items}
            </ul>
        </div>
    </div>
</body>
</html>
'''
        list_items = "\n".join([f"<li>Item {i}: {random.choice(['Active', 'Pending', 'Complete'])}</li>" 
                                for i in range(random.randint(5, 15))])
        content = template.format(
            title=f"Document {random.randint(1000, 9999)}",
            timestamp=datetime.now().isoformat(),
            list_items=list_items,
        )
    
    else:
        # Generic code
        content = f"// Generated file: {extension}\n"
        content += f"// Timestamp: {datetime.now().isoformat()}\n\n"
        content += generate_random_text(size_bytes - len(content.encode())).decode("utf-8", errors="replace")
    
    encoded = content.encode("utf-8")
    
    # Điều chỉnh kích thước
    if len(encoded) < size_bytes:
        # Thêm comments/padding
        padding = b"\n// " + generate_random_text(size_bytes - len(encoded) - 4)
        encoded += padding
    
    return encoded[:size_bytes]


def generate_binary_content(size_bytes: int) -> bytes:

    # Tạo header giả lập
    header = b"BINFILE\x00\x01\x00"
    header += size_bytes.to_bytes(4, "little")
    header += hashlib.sha256(str(random.random()).encode()).digest()[:16]
    
    # Phần còn lại là random bytes
    remaining = size_bytes - len(header)
    if remaining > 0:
        content = header + os.urandom(remaining)
    else:
        content = os.urandom(size_bytes)
    
    return content[:size_bytes]


def generate_log_content(size_bytes: int) -> bytes:

    log_levels = ["INFO", "DEBUG", "WARNING", "ERROR", "CRITICAL"]
    actions = [
        "User login successful",
        "File uploaded",
        "Database query executed",
        "Cache invalidated",
        "Session created",
        "API request received",
        "Backup started",
        "Snapshot created",
        "Verification passed",
        "Connection established",
    ]
    
    lines = []
    current_size = 0
    base_time = datetime.now()
    
    while current_size < size_bytes:
        timestamp = base_time.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        level = random.choice(log_levels)
        action = random.choice(actions)
        user_id = random.randint(1000, 9999)
        
        line = f"[{timestamp}] [{level:8}] user={user_id} - {action}\n"
        line_bytes = line.encode("utf-8")
        lines.append(line_bytes)
        current_size += len(line_bytes)
    
    return b"".join(lines)[:size_bytes]


def generate_csv_content(size_bytes: int) -> bytes:

    headers = "id,name,email,department,salary,hire_date,status\n"
    
    departments = ["Engineering", "Sales", "Marketing", "HR", "Finance", "IT"]
    statuses = ["Active", "On Leave", "Probation", "Terminated"]
    
    lines = [headers.encode("utf-8")]
    current_size = len(headers)
    id_counter = 1
    
    while current_size < size_bytes:
        row = f"{id_counter},"
        row += f"Employee_{id_counter:04d},"
        row += f"emp{id_counter}@company.com,"
        row += f"{random.choice(departments)},"
        row += f"{random.randint(30000, 150000)},"
        row += f"2020-{random.randint(1,12):02d}-{random.randint(1,28):02d},"
        row += f"{random.choice(statuses)}\n"
        
        row_bytes = row.encode("utf-8")
        lines.append(row_bytes)
        current_size += len(row_bytes)
        id_counter += 1
    
    return b"".join(lines)[:size_bytes]


def get_file_content(size_bytes: int, extension: str) -> bytes:

    if extension == ".log":
        return generate_log_content(size_bytes)
    elif extension == ".csv":
        return generate_csv_content(size_bytes)
    elif extension in [".bin", ".dat", ".db", ".jpg", ".png", ".bmp", ".gif", ".pdf", ".doc"]:
        return generate_binary_content(size_bytes)
    elif extension in [".py", ".js", ".html", ".json"]:
        return generate_code_content(size_bytes, extension)
    else:
        return generate_random_text(size_bytes)


def generate_filename(extension: str, index: int) -> str:

    prefixes = [
        "data", "report", "log", "config", "module", "test", "backup",
        "export", "import", "cache", "temp", "archive", "snapshot",
    ]
    
    prefix = random.choice(prefixes)
    suffix = f"_{index:04d}"
    
    # Đôi khi thêm timestamp hoặc hash
    if random.random() < 0.3:
        suffix += f"_{random.randint(1000, 9999)}"
    
    return f"{prefix}{suffix}{extension}"


def create_dataset(
    output_dir: str,
    target_size_mb: int = DEFAULT_TARGET_SIZE_MB,
    min_files: int = DEFAULT_MIN_FILES,
    verbose: bool = True
):

    output_path = Path(output_dir)
    target_size_bytes = target_size_mb * 1024 * 1024
    
    # Xóa thư mục cũ nếu tồn tại
    if output_path.exists():
        if verbose:
            print(f"⚠️  Folder '{output_dir}' already exists. Deleting...")
        import shutil
        shutil.rmtree(output_path)
    
    # Tạo cấu trúc thư mục
    if verbose:
        print(f"📁 Creating directory structure...")
    
    output_path.mkdir(parents=True, exist_ok=True)
    for subdir in DIRECTORY_STRUCTURE:
        (output_path / subdir).mkdir(parents=True, exist_ok=True)
    
    # Tính toán phân bổ
    all_dirs = ["."] + DIRECTORY_STRUCTURE
    
    # Tính số file và kích thước trung bình
    avg_file_size = target_size_bytes // min_files
    
    # Điều chỉnh để có variation
    min_size = max(100, avg_file_size // 10)  # Tối thiểu 100 bytes
    max_size = avg_file_size * 5  # Tối đa gấp 5 lần trung bình
    
    if verbose:
        print(f"📊 Configuration:")
        print(f"   - Output directory: {output_path.absolute()}")
        print(f"   - Target size: {target_size_mb} MB")
        print(f"   - Minimum files: {min_files}")
        print(f"   - File size range: {min_size} - {max_size} bytes")
        print()
    
    # Sinh files
    total_size = 0
    file_count = 0
    type_counts = {t: 0 for t in FILE_TYPES}
    
    if verbose:
        print(f"📝 Creating files...")
    
    # Tạo weighted list của extensions
    weighted_extensions = []
    for file_type, config in FILE_TYPES.items():
        for ext in config["extensions"]:
            weighted_extensions.extend([(ext, file_type)] * config["weight"])
    
    while file_count < min_files or total_size < target_size_bytes:
        # Chọn extension ngẫu nhiên
        extension, file_type = random.choice(weighted_extensions)
        
        # Chọn thư mục ngẫu nhiên
        target_dir = random.choice(all_dirs)
        if target_dir == ".":
            file_dir = output_path
        else:
            file_dir = output_path / target_dir
        
        # Sinh tên file
        filename = generate_filename(extension, file_count)
        filepath = file_dir / filename
        
        # Đảm bảo tên file duy nhất
        while filepath.exists():
            filename = generate_filename(extension, file_count + random.randint(1, 1000))
            filepath = file_dir / filename
        
        # Tính kích thước file
        # Điều chỉnh để đạt mục tiêu
        remaining_size = target_size_bytes - total_size
        remaining_files = max(1, min_files - file_count)
        
        if remaining_files > 0 and remaining_size > 0:
            avg_remaining = remaining_size // remaining_files
            size_low = max(min_size, avg_remaining // 3)
            size_high = min(max_size, avg_remaining * 3)
            
            # Đảm bảo size_low <= size_high
            if size_low > size_high:
                size_low, size_high = size_high, size_low
            if size_low == size_high:
                file_size = size_low
            else:
                file_size = random.randint(size_low, size_high)
        else:
            file_size = random.randint(min_size, min(max_size, min_size * 2))
        
        # Đảm bảo không vượt quá mục tiêu quá nhiều
        if total_size >= target_size_bytes and file_count >= min_files:
            break
        
        # Sinh và ghi nội dung
        content = get_file_content(file_size, extension)
        filepath.write_bytes(content)
        
        total_size += len(content)
        file_count += 1
        type_counts[file_type] += 1
        
        # Progress
        if verbose and file_count % 200 == 0:
            progress_size = total_size / (1024 * 1024)
            progress_pct = min(100, (file_count / min_files) * 100)
            print(f"   [{progress_pct:5.1f}%] {file_count} files, {progress_size:.1f} MB")
    
    # Tổng kết
    if verbose:
        print()
        print(f"✅ Completed!")
        print(f"   📁 Directory: {output_path.absolute()}")
        print(f"   📄 Total files: {file_count:,}")
        print(f"   💾 Total size: {total_size / (1024*1024):.2f} MB")
        print()
        print(f"   📊 Distribution by type:")
        for file_type, count in sorted(type_counts.items(), key=lambda x: -x[1]):
            pct = (count / file_count) * 100
            print(f"      - {file_type:12}: {count:5} files ({pct:.1f}%)")
        print()
        print(f"   📂 Number of subdirectories: {len(DIRECTORY_STRUCTURE)}")
    
    return {
        "path": str(output_path.absolute()),
        "total_files": file_count,
        "total_size_bytes": total_size,
        "total_size_mb": total_size / (1024 * 1024),
        "type_distribution": type_counts,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Generate test dataset for Backup CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python generate_dataset.py ./dataset                          # Default: 200MB, 2000 files
  python generate_dataset.py ./dataset --size 500               # 500MB
  python generate_dataset.py ./dataset --files 3000             # 3000 files
  python generate_dataset.py ./dataset --size 100 --files 1000
  python generate_dataset.py ./test_data --size 50 --quiet      # No detailed output
        """
    )
    
    parser.add_argument(
        "output_dir",
        nargs="?",
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})"
    )
    
    parser.add_argument(
        "--size", "-s",
        type=int,
        default=DEFAULT_TARGET_SIZE_MB,
        metavar="MB",
        help=f"Target size in MB (default: {DEFAULT_TARGET_SIZE_MB})"
    )
    
    parser.add_argument(
        "--files", "-f",
        type=int,
        default=DEFAULT_MIN_FILES,
        metavar="NUM",
        help=f"Minimum number of files (default: {DEFAULT_MIN_FILES})"
    )
    
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="No detailed output"
    )
    
    args = parser.parse_args()
    
    if not args.quiet:
        print("=" * 60)
        print("   BACKUP CLI - SCRIPT SINH DATASET TEST")
        print("=" * 60)
        print()
    
    result = create_dataset(
        output_dir=args.output_dir,
        target_size_mb=args.size,
        min_files=args.files,
        verbose=not args.quiet,
    )
    
    if not args.quiet:
        print("=" * 60)
        print("   Using dataset with Backup CLI:")
        print("=" * 60)
        print()
        print(f"   python -m backup_cli init ./store")
        print(f"   python -m backup_cli backup {args.output_dir} --label \"Test\" --store ./store")
        print()


if __name__ == "__main__":
    main()
