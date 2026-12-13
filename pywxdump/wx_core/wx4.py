"""Offline 4.1.0.34 database copies. No client access."""
import hashlib
import hmac
from pathlib import Path
import struct

from Cryptodome.Cipher import AES

PAGE_SIZE = 4096
RESERVE = 80
HEADER = b"SQLite format 3\x00"


def mac_key(key, salt):
    return hashlib.pbkdf2_hmac("sha512", key, bytes(x ^ 0x3A for x in salt), 2, 32)


def verify_page(key, page, page_number=1, salt=None):
    if len(key) != 32 or len(page) != PAGE_SIZE or page_number < 1:
        return False
    salt = page[:16] if salt is None and page_number == 1 else salt
    if salt is None or len(salt) != 16:
        return False
    start = 16 if page_number == 1 else 0
    expected = hmac.new(mac_key(key, salt), page[start:-64] + struct.pack("<I", page_number), hashlib.sha512).digest()
    return hmac.compare_digest(expected, page[-64:])


def decrypt_database(key, source, output):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError("不能覆盖原数据库。")
    if len(key) != 32 or source.stat().st_size < PAGE_SIZE or source.stat().st_size % PAGE_SIZE:
        raise ValueError("密钥或数据库页格式不正确。")
    created = False
    try:
        with source.open("rb") as src, output.open("xb") as dst:
            created = True
            salt = None
            number = 0
            while page := src.read(PAGE_SIZE):
                number += 1
                if salt is None:
                    salt = page[:16]
                if not verify_page(key, page, number, salt):
                    raise ValueError(f"第 {number} 页认证失败：密钥不匹配或副本不完整。")
                start = 16 if number == 1 else 0
                plain = AES.new(key, AES.MODE_CBC, page[-80:-64]).decrypt(page[start:-80])
                if number == 1:
                    dst.write(HEADER)
                dst.write(plain)
                dst.write(bytes(RESERVE))
    except Exception:
        if created:
            output.unlink(missing_ok=True)
        raise
