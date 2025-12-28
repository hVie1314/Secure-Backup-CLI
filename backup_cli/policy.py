"""
Thực thi policy cho role-based access control.

Policy định nghĩa:
- Ánh xạ từ OS usernames sang roles
- Ánh xạ từ roles sang các lệnh được phép

Identity được lấy từ OS:
- Sử dụng biến môi trường SUDO_USER nếu chạy qua sudo
- Nếu không, sử dụng username hiện tại của OS
- Không bao giờ cho phép người dùng chưa xác định
"""

import os
import getpass
from pathlib import Path
from typing import Dict, List, Optional, Set
from dataclasses import dataclass

# Sử dụng PyYAML nếu có, nếu không fall back về parser đơn giản
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


@dataclass
class Policy:
    """
    Biểu diễn policy kiểm soát truy cập.
    
    Bao gồm:
    - users: ánh xạ OS username -> role
    - roles: ánh xạ tên role -> danh sách các lệnh được phép
    """
    users: Dict[str, str]  # username -> role
    roles: Dict[str, List[str]]  # role -> allowed commands
    
    @classmethod
    def load(cls, policy_path: Path) -> 'Policy':
        """
        Load policy từ một file YAML.
        
        Args:
            policy_path: Đường dẫn đến policy.yaml
            
        Returns:
            Đối tượng Policy
            
        Raises:
            FileNotFoundError: Nếu policy file không tồn tại
            ValueError: Nếu policy không hợp lệ
        """
        if not policy_path.exists():
            raise FileNotFoundError(f"Policy file not found: {policy_path}")
        
        with open(policy_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        if HAS_YAML:
            data = yaml.safe_load(content)
        else:
            # Simple YAML parser for our specific format
            data = cls._simple_yaml_parse(content)
        
        if not isinstance(data, dict):
            raise ValueError("Policy file must be a YAML dictionary")
        
        users = data.get('users', {})
        roles = data.get('roles', {})
        
        if not isinstance(users, dict):
            raise ValueError("'users' must be a dictionary")
        if not isinstance(roles, dict):
            raise ValueError("'roles' must be a dictionary")
        
        # Xác thực rằng tất cả các role của user được định nghĩa
        for username, role in users.items():
            if role not in roles:
                raise ValueError(f"User '{username}' has undefined role '{role}'")
        
        return cls(users=users, roles=roles)
    
    @staticmethod
    def _simple_yaml_parse(content: str) -> Dict:
        """
        Parser YAML đơn giản cho định dạng policy của chúng ta.
        
        Xử lý:
        - Các keys cấp đỉnh cao (users, roles)
        - Các cặp key-value lồng nhau
        - Danh sách với tiền tố -
        """
        result = {}
        current_section = None
        current_key = None
        indent_stack = []
        
        lines = content.split('\n')
        i = 0
        
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            
            # Bỏ qua các dòng rỗng và comments
            if not stripped or stripped.startswith('#'):
                i += 1
                continue
            
            # Đếm các khoảng trắng đầu dòng
            indent = len(line) - len(line.lstrip())
            
            # Kiểm tra xem đây có phải là key cấp đỉnh cao không (không indent, kết thúc bằng :)
            if indent == 0 and ':' in stripped:
                key = stripped.rstrip(':').strip()
                result[key] = {}
                current_section = key
                i += 1
                continue
            
            # Bên trong một section
            if current_section is not None:
                if ':' in stripped and not stripped.startswith('-'):
                    # Cặp key-value
                    parts = stripped.split(':', 1)
                    key = parts[0].strip()
                    value = parts[1].strip() if len(parts) > 1 else ""
                    
                    if value:
                        # Gán giá trị trực tiếp (ví dụ: "alice: admin")
                        result[current_section][key] = value
                        current_key = None
                    else:
                        # Key này có một danh sách bên dưới
                        current_key = key
                        result[current_section][key] = []
                elif stripped.startswith('-') and current_key is not None:
                    # Phần tử danh sách
                    item = stripped[1:].strip()
                    result[current_section][current_key].append(item)
            
            i += 1
        
        return result
    
    def get_user_role(self, username: str) -> Optional[str]:
        """Lấy role cho một user, hoặc None nếu không tìm thấy."""
        return self.users.get(username)
    
    def get_allowed_commands(self, role: str) -> List[str]:
        """Lấy danh sách các lệnh được phép cho một role."""
        return self.roles.get(role, [])
    
    def is_command_allowed(self, username: str, command: str) -> bool:
        """
        Kiểm tra xem một user có được phép chạy một lệnh không.
        
        Args:
            username: Tên người dùng hệ thống
            command: Tên lệnh
            
        Returns:
            True nếu được phép, False nếu không
        """
        role = self.get_user_role(username)
        if role is None:
            return False
        
        allowed = self.get_allowed_commands(role)
        return command in allowed


def get_os_user() -> Optional[str]:
    """
    Lấy username hiện tại của hệ thống.
    
    Ưu tiên:
    1. Biến môi trường SUDO_USER (nếu chạy qua sudo)
    2. Username hiện tại của hệ thống
    
    Trên Windows, sử dụng biến môi trường USERNAME hoặc getpass.
    Định dạng username:
    - Linux/macOS: username thuần (ví dụ: 'alice')
    - Windows: DOMAIN\\Username nếu có domain, nếu không thì Username
    
    Returns:
        Chuỗi username hoặc None nếu không thể xác định
    """
    # Kiểm tra SUDO_USER trước (Linux/macOS sudo)
    sudo_user = os.environ.get('SUDO_USER')
    if sudo_user:
        return sudo_user
    
    # Windows: kiểm tra domain
    if os.name == 'nt':
        # Thử USERDOMAIN + USERNAME
        domain = os.environ.get('USERDOMAIN', '')
        username = os.environ.get('USERNAME', '')
        
        if not username:
            try:
                username = getpass.getuser()
            except Exception:
                return None
        
        # Kiểm tra xem domain khác với computer name (domain thực sự)
        computername = os.environ.get('COMPUTERNAME', '')
        if domain and domain.upper() != computername.upper():
            return f"{domain}\\{username}"
        else:
            return username
    
    # Linux/macOS: sử dụng getpass
    try:
        return getpass.getuser()
    except Exception:
        pass
    
    # Fallback: thử các biến môi trường
    for var in ['USER', 'LOGNAME', 'USERNAME']:
        user = os.environ.get(var)
        if user:
            return user
    
    return None


@dataclass
class AuthorizationResult:
    """Kết quả của kiểm tra phân quyền."""
    allowed: bool
    user: str
    role: Optional[str]
    reason: str


def check_authorization(policy: Policy, command: str) -> AuthorizationResult:
    """
    Kiểm tra xem người dùng hiện tại có được phép chạy lệnh không.
    
    Args:
        policy: Policy để kiểm tra
        command: Lệnh cần chạy
        
    Returns:
        AuthorizationResult với trạng thái allowed và chi tiết
    """
    user = get_os_user()
    
    if user is None:
        return AuthorizationResult(
            allowed=False,
            user="UNKNOWN",
            role=None,
            reason="Cannot determine OS user"
        )
    
    role = policy.get_user_role(user)
    
    if role is None:
        return AuthorizationResult(
            allowed=False,
            user=user,
            role=None,
            reason=f"User '{user}' not found in policy"
        )
    
    if policy.is_command_allowed(user, command):
        return AuthorizationResult(
            allowed=True,
            user=user,
            role=role,
            reason=f"Role '{role}' allows command '{command}'"
        )
    else:
        return AuthorizationResult(
            allowed=False,
            user=user,
            role=role,
            reason=f"Role '{role}' does not allow command '{command}'"
        )


def create_default_policy() -> str:
    """
    Tạo nội dung policy.yaml mặc định.
    
    Returns:
        Nội dung YAML dạng chuỗi
    """
    return """# Cấu hình Policy Backup CLI
# Định nghĩa roles và permissions cho người dùng

users:
  # Ánh xạ OS usernames sang roles
  # Định dạng: username: role
  # Định dạng Windows: DOMAIN\\Username hoặc Username
  # Định dạng Linux/macOS: username
  admin: admin
  operator: operator
  auditor: auditor

roles:
  # Định nghĩa permissions cho mỗi role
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
"""
