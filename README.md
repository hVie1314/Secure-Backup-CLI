# Backup CLI - Hệ Thống Backup & Restore An Toàn

Công cụ dòng lệnh cho backup và restore an toàn với xác minh tính toàn vẹn, bảo vệ rollback, crash consistency, thực thi policy và ghi nhật ký audit.

---

### Thông Tin Dự Án

**Môn học:** An toàn và phục hồi dữ liệu - CSC15104_CQ2022/22

**Sinh viên thực hiện:**
- 22120160 - Bùi Lê Anh Khoa
- 22120293 - Võ Hoàng Anh Quân
- 22120306 - Trần Doãn Thanh Quý
- 22120429 - Hoàng Quốc Việt

**Giảng viên hướng dẫn:**
- Thầy Đặng Trần Minh Hậu
- Thầy Nguyễn Văn Quang Huy
- Thầy Ngô Đình Hy

**Trường:** Đại học Khoa học Tự nhiên, ĐHQG-HCM

---

## Mục Lục

1. [Tổng Quan](#tổng-quan)
2. [Tính Năng](#tính-năng)
3. [Cài Đặt](#cài-đặt)
4. [Bắt Đầu Nhanh](#bắt-đầu-nhanh)
5. [Lệnh CLI](#lệnh-cli)
6. [Cấu Trúc Thư Mục](#cấu-trúc-thư-mục)
7. [Thiết Kế Kỹ Thuật](#thiết-kế-kỹ-thuật)
8. [Cấu Hình Policy](#cấu-hình-policy)
9. [Nhật Ký Audit](#nhật-ký-audit)
10. [Kiểm Thử](#kiểm-thử)
11. [Xử Lý Sự Cố](#xử-lý-sự-cố)

## Tổng Quan

Backup CLI này tạo các **snapshot** của thư mục với các đảm bảo sau:

- **Restore Chính Xác**: Khôi phục cấu trúc thư mục và nội dung file chính xác như tại thời điểm snapshot
- **Xác Minh Tính Toàn Vẹn**: Phát hiện mọi sửa đổi hoặc hỏng hóc của dữ liệu backup
- **Bảo Vệ Rollback**: Phát hiện nếu các snapshot mới bị thay thế bằng snapshot cũ
- **Crash Consistency**: Nếu bị gián đoạn trong quá trình backup, store vẫn nhất quán
- **Kiểm Soát Truy Cập**: Kiểm soát dựa trên policy về ai có thể chạy lệnh nào
- **Dấu Vết Audit**: Log chống giả mạo của tất cả các thao tác

## Tính Năng

| Tính Năng | Cài Đặt |
|---------|---------------|
| Content-addressable storage | Chunks được lưu theo hash SHA-256 |
| Deduplication | Tự động thông qua content-addressing |
| Xác minh Merkle tree | Full tree cho mỗi snapshot |
| Bảo vệ rollback | Hash chain liên kết các snapshot |
| Crash consistency | Write-ahead log (WAL) |
| Thực thi policy | Role-based access control |
| Ghi log audit | Append-only log với hash chain |

## Cài Đặt

### ⚠️ Lưu Ý Quan Trọng Về Môi Trường

Chương trình được thiết kế theo mô hình hệ thống tập tin và quản lý người dùng của các hệ điều hành chuẩn **POSIX**. Nhóm phát triển và kiểm thử chính trên môi trường **Linux**, nơi các cơ chế như OS user, `sudo`/`SUDO_USER`, kill process và filesystem semantics phù hợp trực tiếp với yêu cầu của đề bài.

Hệ thống có thể chạy trên **Windows** ở mức best-effort, do phần lõi (chunking, hashing, Merkle root, chống rollback, journal/WAL và audit log) là độc lập với hệ điều hành. Tuy nhiên, do khác biệt về cách xác định user và quản lý tiến trình, **Linux/macOS được khuyến nghị** để demo và đánh giá đầy đủ tất cả chức năng theo đúng tinh thần của đề bài.

### Yêu Cầu Hệ Thống

- **Python:** 3.11 trở lên
- **Hệ điều hành khuyến nghị:** Linux (Ubuntu 20.04+, Debian, Fedora) hoặc macOS
- **Hệ điều hành hỗ trợ hạn chế:** Windows 10/11 (với lưu ý về user management)
- **Dependencies:** Chỉ dùng thư viện chuẩn Python (không cần cài thêm package)
- **Tùy chọn:** PyYAML để parse YAML (nếu không có sẽ tự động fallback về parser built-in)

### Hướng Dẫn Setup Môi Trường

#### Trên Linux (Ubuntu/Debian)

```bash
# 1. Kiểm tra phiên bản Python
python3 --version  # Cần >= 3.11

# 2. Nếu chưa có Python 3.11+, cài đặt:
sudo apt update
sudo apt install python3.11 python3.11-venv

# 3. Clone hoặc giải nén project
cd /path/to/project

# 4. (Tùy chọn) Tạo virtual environment
python3.11 -m venv venv
source venv/bin/activate

# 5. (Tùy chọn) Cài PyYAML cho tốc độ parse tốt hơn
pip install pyyaml

# 6. Kiểm tra hoạt động
python -m backup_cli --help
```

#### Trên macOS

```bash
# 1. Cài đặt Python 3.11+ qua Homebrew
brew install python@3.11

# 2. Clone hoặc giải nén project
cd /path/to/project

# 3. (Tùy chọn) Tạo virtual environment
python3.11 -m venv venv
source venv/bin/activate

# 4. (Tùy chọn) Cài PyYAML
pip install pyyaml

# 5. Kiểm tra hoạt động
python -m backup_cli --help
```

#### Trên Windows (Best-effort)

```powershell
# 1. Tải và cài Python 3.11+ từ python.org
# Đảm bảo chọn "Add Python to PATH" khi cài đặt

# 2. Mở PowerShell/Command Prompt
cd C:\path\to\project

# 3. (Tùy chọn) Tạo virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1  # PowerShell
# hoặc: .\venv\Scripts\activate.bat  # CMD

# 4. (Tùy chọn) Cài PyYAML
pip install pyyaml

# 5. Kiểm tra hoạt động
python -m backup_cli --help
```

**Lưu ý Windows:**
- User identification có thể khác với Linux (dùng `USERNAME` thay vì `USER`)
- Một số test về process management có thể không hoạt động đầy đủ
- Khuyến nghị dùng WSL2 (Windows Subsystem for Linux) để có trải nghiệm đầy đủ

### Cài Đặt Package (Tùy chọn)

Để sử dụng như một package có thể gọi từ mọi nơi:

```bash
# Cài đặt ở chế độ development (editable)
pip install -e .

# Sau đó có thể gọi trực tiếp
backup-cli --help
```

### Xác Nhận Cài Đặt Thành Công

```bash
# Kiểm tra phiên bản và các lệnh có sẵn
python -m backup_cli --help

# Khởi tạo một test store
python -m backup_cli init ./test_store

# Xem danh sách snapshots (sẽ rỗng)
python -m backup_cli list-snapshots --store ./test_store
```

Nếu các lệnh trên chạy không có lỗi, bạn đã cài đặt thành công!

## Bắt Đầu Nhanh

```bash
# 0. Tạo dataset test (nếu chưa có dữ liệu)
python generate_dataset.py ./dataset --size 200 --files 2000

# 1. Khởi tạo một backup store mới
python -m backup_cli init ./store

# 2. Mở và chỉnh sửa file policy.yaml
# Thêm username của bạn vào phần users (nếu chưa có)
# Ví dụ: nano ./store/policy.yaml hoặc notepad ./store/policy.yaml
#
# Thêm dòng sau vào phần users:
#   your_username: admin
#
# Ví dụ cụ thể trong policy.yaml:
# users:
#   alice: admin           # User mẫu
#   your_username: admin   # <-- Thêm username của bạn ở đây
#   bob: operator

# 3. Tạo backup cho thư mục dữ liệu của bạn
python -m backup_cli backup ./dataset --label "Initial backup" --store ./store

# 4. Liệt kê tất cả các snapshot
python -m backup_cli list-snapshots --store ./store

# 5. Xác minh tính toàn vẹn của snapshot
python -m backup_cli verify 00000001 --store ./store

# 6. Khôi phục một snapshot
python -m backup_cli restore 00000001 ./restored --store ./store

# 7. Xác minh tính toàn vẹn của audit log
python -m backup_cli audit-verify --store ./store
```

### ⚠️ Lưu Ý Quan Trọng Về Policy

**Nếu bạn gặp lỗi "User not found in policy" hoặc "DENIED":**

1. **Xác định username của bạn:**
   ```bash
   # Linux/macOS
   whoami
   
   # Windows
   echo %USERNAME%    # CMD
   $env:USERNAME      # PowerShell
   ```

2. **Mở file policy.yaml:**
   ```bash
   # Linux/macOS
   nano ./store/policy.yaml
   
   # Windows
   notepad ./store/policy.yaml
   ```

3. **Thêm username vào phần users:**
   ```yaml
   users:
     # Ánh xạ OS usernames sang roles
     # Thêm các system users tại đây
     alice: admin           # User mẫu
     your_username: admin  # <-- Thay your_username bằng username thực của bạn
     bob: operator
   ```

4. **Lưu file và thử lại lệnh**

**Lưu ý cho Windows:**
- Nếu máy trong domain: Dùng `DOMAIN\Username` (ví dụ: `CORP\john: admin`)
- Nếu không trong domain: Chỉ dùng `Username` (ví dụ: `john: admin`)

**Các role có sẵn:**
- `admin`: Toàn quyền (init, backup, verify, restore, audit-verify)
- `operator`: Có thể backup, restore, verify nhưng không init
- `auditor`: Chỉ đọc (list-snapshots, verify, audit-verify)
```

## Lệnh CLI

### `init <backup_store_path>`

Khởi tạo một backup store mới tại đường dẫn được chỉ định.

```bash
python -m backup_cli init /path/to/store
```

- Tạo cấu trúc thư mục store
- Tạo file policy.yaml mặc định với user hiện tại là admin
- Tạo các file roots.log và audit.log rỗng

### `backup <source_path> --label "<text>" --store <store_path>`

Tạo một snapshot mới của thư mục nguồn.

```bash
python -m backup_cli backup ./dataset --label "Daily backup" --store ./store
```

- Chia nhỏ tất cả các file sử dụng fixed-size chunking (1 MiB)
- Lưu trữ các chunk theo hash SHA-256 (deduplication tự động)
- Tạo canonical manifest và tính toán Merkle root
- Liên kết với snapshot trước đó qua prev_root
- Sử dụng WAL cho crash consistency

### `list-snapshots --store <store_path>`

Liệt kê tất cả các snapshot đã commit.

```bash
python -m backup_cli list-snapshots --store ./store
```

Kết quả:
```
ID         Timestamp               Label                          Merkle Root
--------------------------------------------------------------------------------
00000001   2024-12-28 10:00:00    Initial backup                 a1b2c3d4e5f6g7..
00000002   2024-12-28 12:00:00    After updates                  h8i9j0k1l2m3n4..
```

### `verify <snapshot_id> --store <store_path>`

Xác minh tính toàn vẹn của snapshot.

```bash
python -m backup_cli verify 00000001 --store ./store
```

Kiểm tra:
- Tất cả các chunk tồn tại và có hash đúng
- Manifest có thể được parse
- Merkle root khớp với giá trị đã lưu
- Chain prev_root còn nguyên vẹn (phát hiện rollback)
- Snapshot xuất hiện trong roots.log

### `restore <snapshot_id> <target_path> --store <store_path>`

Khôi phục snapshot vào thư mục đích.

```bash
python -m backup_cli restore 00000001 ./restored --store ./store
```

- Xác minh tính toàn vẹn trước khi khôi phục
- Hủy bỏ nếu có bất kỳ lỗi xác minh nào
- Tái tạo lại chính xác cấu trúc thư mục và nội dung file
- Không khôi phục metadata cấp OS (permissions, mtime)

### `audit-verify --store <store_path>`

Xác minh tính toàn vẹn của audit log.

```bash
python -m backup_cli audit-verify --store ./store
```

- Xác minh tính liên tục của hash chain
- Phát hiện bất kỳ entry nào bị sửa đổi, xóa hoặc chèn
- Báo cáo số dòng và lý do nếu bị hỏng

## Cấu Trúc Thư Mục

### Cấu Trúc Backup Store

```
store/
├── chunks/                 # Content-addressable chunk storage
│   ├── a1/                 # Chia nhỏ theo 2 ký tự hex đầu tiên
│   │   └── a1b2c3...       # File chunk (tên theo full hash)
│   └── ...
├── snapshots/              # Metadata của snapshot
│   ├── 00000001/           # Thư mục snapshot
│   │   ├── manifest.json   # Canonical manifest
│   │   └── metadata.json   # Metadata snapshot
│   └── ...
├── journal/                # Write-ahead log
│   └── pending.wal         # Transaction hiện tại (nếu có)
├── head.json               # Head hiện tại (snapshot mới nhất)
├── roots.log               # Log Merkle root chỉ append
├── audit.log               # Audit log với hash chain
└── policy.yaml             # Policy kiểm soát truy cập
```

## Thiết Kế Kỹ Thuật

### Kích Thước Chunk

**Fixed-size chunking với các chunk 1 MiB (1,048,576 bytes).**

Lý do:
- Đơn giản và xác định
- Cân bằng tốt giữa deduplication và overhead
- Hiệu quả cho các file có kích thước khác nhau

### Định Dạng Canonical Manifest

Manifest sử dụng JSON với các quy tắc nghiêm ngặt để hash xác định:

```json
{"files":[{"chunks":["abc123...","def456..."],"path":"dir/file.txt","size":1234567}]}
```

Quy tắc:
- Các file được sắp xếp theo path (lexicographic, tăng dần)
- Các key được sắp xếp theo alphabet trong mỗi object
- Không có whitespace thừa (compact JSON)
- Mã hóa UTF-8

### Thuật Toán Merkle Root

1. Với mỗi file theo thứ tự đã sắp xếp, tính leaf hash:
   ```
   leaf_hash = SHA256(path || size || chunk_hash_1 || chunk_hash_2 || ...)
   ```

2. Xây dựng cây Merkle nhị phân từ dưới lên:
   - Nếu số node lẻ, nhân đôi node cuối cùng
   - Parent hash = SHA256(left_child_hash || right_child_hash)
   
3. Tiếp tục cho đến khi chỉ còn một root duy nhất

Nối chuỗi sử dụng trực tiếp các chuỗi hex.

### Bảo Vệ Rollback

**Cơ chế: Hash chain của các Merkle root**

Metadata của mỗi snapshot chứa `prev_root`:
- Snapshot đầu tiên: `prev_root = null`
- Các snapshot tiếp theo: `prev_root = merkle_root của snapshot trước`

Thêm vào đó:
- `roots.log` duy trì danh sách append-only của `snapshot_id merkle_root`
- `head.json` theo dõi snapshot đã commit mới nhất

Phát hiện:
- Verify kiểm tra `prev_root` khớp với snapshot trước thực sự
- Các entry thiếu trong `roots.log` chỉ ra rollback tiềm năng
- Merkle root không khớp chỉ ra tampering

### Journal/WAL và Khôi Phục Crash

**Giao thức Write-Ahead Log (WAL):**

1. Trước bất kỳ thay đổi nào: ghi `BEGIN snapshot_id timestamp` vào `pending.wal`
2. Log mỗi chunk được ghi: `CHUNK hash`
3. Sau khi ghi manifest: `MANIFEST_WRITTEN`
4. Sau khi ghi metadata: `METADATA_WRITTEN`
5. Sau khi tất cả cập nhật hoàn thành: `COMMIT`
6. Xóa file WAL

**Khôi phục khi khởi động:**

Nếu `pending.wal` tồn tại:
- Không có `COMMIT`: Transaction chưa hoàn thành → rollback (xóa snapshot chưa hoàn chỉnh)
- Có `COMMIT`: Transaction đã hoàn thành → finalize và xóa WAL

Các chunk không bị xóa trong quá trình rollback (content-addressed, vô hại).

## Cấu Hình Policy

### Vị Trí File Policy

File policy được tìm kiếm theo thứ tự:
1. `<store>/policy.yaml`
2. `./policy.yaml` (thư mục hiện tại)
3. `<script_dir>/policy.yaml`

### Schema Policy

```yaml
users:
  # Tên user OS -> ánh xạ role
  alice: admin
  bob: operator
  eve: auditor
  # Windows: DOMAIN\Username
  CORP\john: admin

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
```

### Xác Định User OS

User hiện tại được xác định như sau:

1. **Nếu SUDO_USER tồn tại**: Dùng `$SUDO_USER` (user gốc chạy sudo)
2. **Ngược lại trên Windows**: Dùng `USERDOMAIN\USERNAME` nếu trong domain, không thì `USERNAME`
3. **Ngược lại trên Linux/macOS**: Dùng `getpass.getuser()` hoặc `$USER`
4. **Nếu không xác định được**: Từ chối chạy, log với STATUS=FAIL

## Nhật Ký Audit

### Định Dạng Log

Mỗi dòng trong `audit.log`:

```
ENTRY_HASH PREV_HASH UNIX_MS USER COMMAND ARGS_SHA256 STATUS
```

Ví dụ:
```
a1b2c3...64chars 0000000000...64zeros 1703750400000 alice backup 9c8d7e...64chars OK
```

### Các Trường

| Trường | Mô Tả |
|-------|----------|
| ENTRY_HASH | SHA256 của dữ liệu entry này |
| PREV_HASH | Hash của entry trước (64 số 0 cho entry đầu tiên) |
| UNIX_MS | Timestamp tính bằng milliseconds |
| USER | Tên user OS |
| COMMAND | Tên lệnh |
| ARGS_SHA256 | SHA256 của các argument nối bằng khoảng trắng |
| STATUS | OK, DENY, hoặc FAIL |

### Tính Toán Hash Chain

```
ENTRY_HASH = SHA256(PREV_HASH || UNIX_MS || USER || COMMAND || ARGS_SHA256 || STATUS)
```

Nối chuỗi được thực hiện trên biểu diễn chuỗi.

### Ý Nghĩa Status

- **OK**: Policy cho phép lệnh và nó thành công
- **DENY**: Policy từ chối lệnh (hoặc không tìm thấy user)
- **FAIL**: Policy cho phép nhưng lệnh thất bại (lỗi I/O, lỗi xác minh, v.v.)

## Kiểm Thử

### Tạo Dataset Test

Sử dụng script `generate_dataset.py` để tạo dataset test theo yêu cầu đề bài (tối thiểu 200MB hoặc 2000 files):

```bash
# Tạo dataset mặc định (200MB, 2000 files)
python generate_dataset.py ./dataset

# Tạo dataset với kích thước tùy chỉnh
python generate_dataset.py ./dataset --size 500          # 500MB
python generate_dataset.py ./dataset --files 3000        # 3000 files
python generate_dataset.py ./dataset --size 100 --files 1500

# Tạo dataset nhỏ để test nhanh
python generate_dataset.py ./test_data --size 50 --files 500

# Chế độ im lặng (không in chi tiết)
python generate_dataset.py ./dataset --quiet
```

**Tính năng của script:**
- Tạo nhiều loại file: text, code (`.py`, `.js`, `.html`), binary, log, CSV
- Cấu trúc thư mục con phức tạp (logs, documents, source, data, config, ...)
- Nội dung file thực tế (không phải random bytes thuần túy)
- Kích thước file đa dạng từ vài KB đến vài MB
- Tự động xóa thư mục cũ nếu tồn tại

**Ví dụ output:**

```
============================================================
   BACKUP CLI - SCRIPT SINH DATASET TEST
============================================================

📁 Creating directory structure...
📊 Configuration:
   - Output directory: /path/to/dataset
   - Target size: 200 MB
   - Minimum files: 2000
   - File size range: 10485 - 524285 bytes

📝 Creating files...
   [ 10.0%] 200 files, 20.5 MB
   [ 20.0%] 400 files, 41.2 MB
   ...

✅ Completed!
   📁 Directory: /path/to/dataset
   📄 Total files: 2,000
   💾 Total size: 200.27 MB
```

### Chạy Tất Cả Các Test

```bash
python run_tests.py
```

Lệnh này chạy tất cả 7 kịch bản test yêu cầu.

### Các Kịch Bản Test Riêng Lẻ

#### Test 1: Restore và So Sánh

```bash
# Tạo dataset test
python generate_dataset.py ./dataset --size 50 --files 500

# Tạo và backup dataset
python -m backup_cli init ./store
python -m backup_cli backup ./dataset --label "Test" --store ./store

# Xóa một số file nguồn
rm ./dataset/some_file.txt

# Restore và so sánh
python -m backup_cli restore 00000001 ./restored --store ./store

# Xác minh các thư mục khớp nhau
python -m backup_cli.test_helpers compare-dirs ./original ./restored
```

#### Test 2: Phát Hiện Chunk Bị Hỏng

```bash
# Tạo backup
python -m backup_cli backup ./dataset --label "Test" --store ./store

# Làm hỏng một chunk
python -m backup_cli.test_helpers corrupt-chunk ./store

# Verify sẽ thất bại
python -m backup_cli verify 00000001 --store ./store
# Kỳ vọng: VERIFY FAILED
```

#### Test 3: Phát Hiện Manifest Bị Hỏng

```bash
# Làm hỏng manifest
python -m backup_cli.test_helpers corrupt-manifest ./store 00000001

# Verify sẽ thất bại
python -m backup_cli verify 00000001 --store ./store
# Kỳ vọng: VERIFY FAILED
```

#### Test 4: Phát Hiện Tấn Công Rollback

```bash
# Tạo hai snapshot
python -m backup_cli backup ./dataset --label "V1" --store ./store
echo "new content" > ./dataset/new.txt
python -m backup_cli backup ./dataset --label "V2" --store ./store

# Mô phỏng rollback
python -m backup_cli.test_helpers simulate-rollback ./store 00000001

# Xác minh phát hiện rollback
python -m backup_cli list-snapshots --store ./store
```

#### Test 5: Khôi Phục Crash

```bash
# Mô phỏng crash trong quá trình backup
python -m backup_cli.test_helpers simulate-crash ./store ./dataset

# Chạy bất kỳ lệnh nào - kích hoạt recovery
python -m backup_cli list-snapshots --store ./store
# Kỳ vọng: Thông báo recovery, snapshot chưa hoàn chỉnh bị xóa
```

#### Test 6: Vi Phạm Policy

```bash
# Chỉnh sửa policy.yaml để đặt user hiện tại là auditor
# Sau đó thử backup:
python -m backup_cli backup ./dataset --label "Test" --store ./store
# Kỳ vọng: Thông báo DENIED

# Kiểm tra audit log
cat ./store/audit.log
# Kỳ vọng: Entry với STATUS=DENY
```

#### Test 7: Giả Mạo Audit Log

```bash
# Giả mạo audit log
python -m backup_cli.test_helpers tamper-audit ./store --mode modify

# Xác minh audit log
python -m backup_cli audit-verify --store ./store
# Kỳ vọng: AUDIT CORRUPTED
```

## Xử Lý Sự Cố

### "Store not initialized"

Chạy `init` trước:
```bash
python -m backup_cli init ./store
```

### "User not found in policy"

Thêm tên user OS của bạn vào `policy.yaml`:
```yaml
users:
  your_username: admin
```

### Thông báo "DENIED"

Kiểm tra rằng role của bạn cho phép lệnh trong `policy.yaml`.

### Thông báo recovery khi khởi động

Điều này bình thường nếu thao tác trước đó bị gian đoạn. Hệ thống tự động khôi phục.

### Không thể xác định user OS

Đảm bảo biến môi trường `$USER` hoặc `$USERNAME` được thiết lập.

## License

Dự án này được tạo ra cho mục đích giáo dục như một phần của bài lab môn An Toàn và Phục Hồi Dữ Liệu - Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM.
