"""Windows client status and offline database copies."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

from pywxdump import __version__
from src.wechat_decrypt_tool.wechat_detection import check_wechat_status
from src.wechat_decrypt_tool.database_filters import should_include_in_database_count
from webapp.server import SQLITE_HEADER, decrypt_copy, fingerprint, inspect_db, wal_size


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Unknown parameters may include sensitive values.
        self.exit(2, "参数不正确。请使用 -h 或 decrypt -h 查看用法。\n")


def offline_files(source):
    if source.is_file() and source.suffix.lower() == ".db":
        return source.parent, [source]
    if not source.is_dir():
        raise ValueError("输入须为离线 .db 文件或包含副本的文件夹。")
    files = sorted(p for p in source.rglob("*")
                   if p.suffix.lower() == ".db" and p.is_file() and not p.is_symlink())
    if not files:
        raise ValueError("输入目录没有 .db 文件，请先放入离线副本。")
    return source, files


def process(path, base, output, key):
    if not path.resolve().is_relative_to(base):
        raise ValueError("输入路径超出副本目录。")
    if any(p.lower() in {"wechat files", "xwechat_files"} for p in path.resolve().parts):
        raise ValueError("请使用单独存放的离线副本。")
    stamp = fingerprint(path)
    if wal_size(path):
        raise ValueError("存在非空 WAL，请重新准备写入已完成的副本。")
    with path.open("rb") as src:
        if src.read(16) == SQLITE_HEADER:
            raise ValueError("文件已是明文 SQLite，无需解密。")
    if stamp[0] < 4096 or stamp[0] % 4096:
        raise ValueError("数据库文件大小不符合支持的页格式。")
    target = output / path.relative_to(base).parent / ("de_" + path.name)
    if not target.parent.resolve().is_relative_to(output):
        raise ValueError("结果路径超出输出目录。")
    if target.exists() or target.is_symlink():
        raise ValueError("结果已存在，请更换输出目录。")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as work:
        staged = Path(work) / "copy.db"
        partial = Path(work) / "result.partial"
        shutil.copyfile(path, staged)
        if fingerprint(path) != stamp or wal_size(path):
            raise ValueError("复制时文件发生变化，请重新准备副本。")
        result = decrypt_copy(staged, partial, key)
        if os.name == "nt":
            partial.rename(target)  # Windows refuses to replace an existing file.
        else:
            os.link(partial, target)
    print(f"OK  {target.relative_to(output)}  ({result['tables']} 张表，quick_check=ok)")


def show_info(source):
    print(f"PyWxDump {__version__} | Python {sys.version.split()[0]}")
    response = check_wechat_status()
    status = response["wx_status"]
    if response["status"]:
        version = response["errmsg"]
    elif not status["is_running"]:
        version = "未检测到运行中的微信"
    else:
        version = status["version"] or "微信正在运行，无法读取版本"

    # A folder identifies a copy, not the active login. Never guess from other accounts.
    folder = source
    if folder is None:
        chosen = os.environ.get("MSG", "").strip().strip('"')
        folder = Path(chosen) if chosen else Path("input")
    wx_dir = "未指定有效的本地副本目录"
    wxid = "无法确认当前登录账号"
    if folder.is_dir() or folder.is_file():
        directory = (folder if folder.is_dir() else folder.parent).resolve()
        wx_dir = str(directory)
        for parent in (directory, *directory.parents):
            if re.fullmatch(r"wxid_[A-Za-z0-9_-]+", parent.name, re.IGNORECASE):
                wxid = parent.name + "（目录名，非登录状态）"
                break

    print(f"version : {version}")
    print(f"wxid    : {wxid}")
    print("key     : " + ("已设置 KEY，未验证" if "KEY" in os.environ else "未读取，解密需已有密钥"))
    print(f"wx_dir  : {wx_dir}")
    if status and status["is_running"]:
        print(f"检测到 {status['name']}，共 {status['count']} 个微信进程。")
    if source is None:
        return int(bool(response["status"]))
    base, paths = offline_files(source.resolve())
    successes = 0
    total = 0
    for path in paths:
        if not should_include_in_database_count(path.name):
            continue
        total += 1
        if not path.resolve().is_relative_to(base) or any(
                part.lower() in {"wechat files", "xwechat_files"} for part in path.resolve().parts):
            print("已跳过客户端原目录或目录外链接，请指定独立副本。")
            continue
        try:
            with path.open("rb") as db:
                if db.read(16) != SQLITE_HEADER:
                    print(f"{path.name}  非明文 SQLite，未读取。")
                    continue
            counts = inspect_db(path)
        except (OSError, ValueError, sqlite3.Error):
            print(f"{path.name}  无法读取，请核查副本完整性及 WAL 状态。")
            continue
        fields = [f"{counts['tables']} 张表"]
        if counts["message_count"] is not None:
            fields.append(f"{counts['message_count']} 条消息")
        if counts["contact_count"] is not None:
            fields.append(f"{counts['contact_count']} 个联系人条目")
        print(f"{path.name}  " + "，".join(fields))
        successes += 1
    print(f"已检查 {successes}/{total} 个数据库副本，已排除索引和内部辅助库。")
    return int(not successes or successes != total)


def main():
    parser = Parser(prog="pywxdump", description="检测 Windows 微信客户端，检查或解密离线数据库副本。")
    sub = parser.add_subparsers(dest="action", required=True)
    info = sub.add_parser("info", help="显示版本、目录和密钥提供状态，可选检查明文数据库副本")
    info.add_argument("-i", "--input", type=Path, help="可选，指定明文 SQLite 副本文件或目录")
    dec = sub.add_parser("decrypt", help="使用已有密钥解密离线数据库副本")
    dec.add_argument("-i", "--input", required=True, type=Path, help="离线 .db 文件或目录")
    dec.add_argument("-o", "--output", required=True, type=Path, help="结果目录，不覆盖已有结果")
    dec.add_argument("-k", "--key", nargs="?", help="可省略，程序将提示输入密钥且不回显")
    args = parser.parse_args()
    if args.action == "info":
        return show_info(args.input)
    source, output = args.input.resolve(), args.output.resolve()
    if source.is_dir() and output.is_relative_to(source):
        raise ValueError("请把输出目录放在输入目录之外。")
    base, paths = offline_files(source)
    if args.key is None and not sys.stdin.isatty():
        raise ValueError("请在交互式 CMD 窗口运行，以便隐藏输入密钥。")
    key = (args.key if args.key is not None else getpass("请输入已有数据库密钥（不回显）> ")).strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", key):
        raise ValueError("密钥格式应为 64 个十六进制字符。")
    failures = 0
    for path in paths:
        try:
            process(path, base, output, key)
        except (OSError, ValueError, sqlite3.Error) as exc:
            failures += 1
            reason = str(exc) if isinstance(exc, ValueError) else "文件访问或数据库检查失败。"
            print(f"FAIL  {path.relative_to(base)}  {reason}", file=sys.stderr)
    print(f"完成 {len(paths) - failures}/{len(paths)}")
    return int(bool(failures))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as error:
        sys.exit(str(error))
    except (OSError, EOFError, KeyboardInterrupt):
        sys.exit("输入已取消或目录无法访问。")
