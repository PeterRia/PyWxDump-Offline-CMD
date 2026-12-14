"""从已停止写入的本机副本分别提取四个消息分库，仅做 SQLite 校验。"""
import argparse
from contextlib import closing
import getpass
import importlib.util
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
import warnings

ROOT = Path(__file__).resolve().parent
NAMES = tuple(f"message_{i}.db" for i in range(4))
SOURCE = ROOT / "input" / "wx4_messages"
RESULT = ROOT / "output" / "wx4_messages"
HEADER = b"SQLite format 3\x00"


class Stop(Exception):
    pass


def regular(path):
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise Stop("请使用本地普通目录和文件，不要使用链接。")
    return info


def snapshot(folder):
    if not folder.is_dir():
        raise Stop("找不到输入目录。请检查路径及前一步是否完成。")
    regular(folder)
    state = []
    for name in NAMES:
        path = folder / name
        if not path.is_file():
            raise Stop(f"缺少 {name}。请选择直接包含四个分库的文件夹。")
        info = regular(path)
        if not stat.S_ISREG(info.st_mode) or info.st_size < 100:
            raise Stop(f"{name} 过小或不是普通文件。")
        for ext in ("-wal", "-journal"):
            log = folder / (name + ext)
            if log.exists() and regular(log).st_size:
                raise Stop(f"{name}{ext} 非空。请正常退出写入程序，重新准备一致副本。请保留日志。")
        state.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    return state


def plain(path):
    with path.open("rb") as stream:
        return stream.read(16) == HEADER


def verify(path):
    if not plain(path):
        raise Stop(f"{path.name} 没有标准 SQLite 文件头。")
    try:
        uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise Stop(f"{path.name} 未通过 SQLite quick_check。")
    except sqlite3.Error:
        raise Stop(f"{path.name} 无法只读打开或校验未通过。") from None


def offline_adapter():
    # 直接加载项目内的 4.x 模块，避开旧版 CLI 和包初始化逻辑。
    spec = importlib.util.spec_from_file_location(
        "offline_wx4", ROOT / "pywxdump" / "wx_core" / "wx4.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.decrypt_database


def read_key(name):
    if not sys.stdin.isatty():
        raise Stop("请直接在交互式 CMD 中运行，不能重定向输入。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        value = getpass.getpass(f"{name} 对应的已有密钥（输入隐藏，回车确认）> ").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise Stop(f"{name} 需要对应的 64 位十六进制值。没有时请停在副本步骤。")
    return bytes.fromhex(value)


def publish(folder, target, convert):
    parent = target.parent
    if parent.exists():
        regular(parent)
    parent.mkdir(exist_ok=True)
    if parent.resolve() != ROOT / parent.name or target.exists() or target.is_symlink():
        raise Stop(f"{target.relative_to(ROOT)} 已存在或路径异常。未覆盖，请先核对原有结果。")
    before = snapshot(folder)
    decrypt = None
    with tempfile.TemporaryDirectory(prefix=".four_", dir=parent) as tmp:
        work = Path(tmp) / "pending"
        work.mkdir()
        for name in NAMES:
            src, dst = folder / name, work / name
            if convert and not plain(src):
                if src.stat().st_size % 4096:
                    raise Stop(f"{name} 大小不符合项目的 4.x 输入条件。")
                decrypt = decrypt or offline_adapter()
                try:
                    decrypt(read_key(name), src, dst)
                except ValueError:
                    raise Stop(f"{name} 验证失败。请核对该库对应的密钥、文件格式和副本完整性。") from None
            else:
                shutil.copyfile(src, dst)
            if dst.stat().st_size != src.stat().st_size:
                raise Stop(f"{name} 输出大小异常。")
            if convert:
                verify(dst)
            print(name, "quick_check=ok" if convert else "副本已暂存")
        if snapshot(folder) != before:
            raise Stop("操作期间源文件发生变化。请停止写入后重新准备。")
        if target.exists() or work.resolve().parent.parent != parent.resolve():
            raise Stop("目标目录发生变化，已停止。")
        work.rename(target)  # Windows 目标已存在时失败。全部通过才发布本批文件。
    print(f"4/4 完成，目录为 {target.relative_to(ROOT)}")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("copy", "extract", "check"),
                        help="copy 只复制四个库，extract 生成 SQLite，check 只读校验")
    task = parser.parse_args().task
    if task == "copy":
        value = input("粘贴直接包含四个分库的目录路径 > ").strip().strip('"')
        if not value or not Path(value).is_absolute():
            raise Stop("请粘贴完整的文件夹路径。")
        publish(Path(value), SOURCE, False)
    elif task == "extract":
        publish(SOURCE, RESULT, True)
    else:
        before = snapshot(RESULT)
        for name in NAMES:
            verify(RESULT / name)
            print(name, "quick_check=ok")
        if before != snapshot(RESULT):
            raise Stop("校验期间文件发生变化。")
        print("4/4 SQLite 只读校验通过")


if __name__ == "__main__":
    try:
        run()
    except Stop as exc:
        sys.exit(f"已停止。{exc}")
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("已取消或无法隐藏输入。请在交互式 CMD 运行。")
    except (OSError, ValueError, ImportError):
        sys.exit("未完成。请检查当前项目文件、依赖、可用空间、文件占用和路径权限。")
