"""Local web app for offline copies and a user-supplied key."""
import argparse
from contextlib import closing
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "static"
SQLITE_HEADER = b"SQLite format 3\x00"
sys.path.insert(0, str(ROOT))
from pywxdump.wx_core import decryption, wx4
from src.wechat_decrypt_tool.wechat_detection import check_wechat_status


def fingerprint(path):
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns


def wal_size(path):
    wal = Path(str(path) + "-wal")
    return wal.stat().st_size if wal.exists() else 0


def inspect_db(path):
    # immutable is only used for completed offline copies with no pending WAL.
    if wal_size(path):
        raise ValueError("数据库还有 WAL 内容，请正常退出写入程序后再试。")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("数据库完整性检查未通过。")
        names = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        result = {"tables": len(names), "message_count": None, "contact_count": None}
        for table, key in (("MSG", "message_count"), ("Contact", "contact_count")):
            if table in names:
                result[key] = db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        if "contact" in names:
            result["contact_count"] = db.execute('SELECT count(*) FROM "contact"').fetchone()[0]
        message_tables = [name for name in names if re.fullmatch(r"Msg_[0-9a-fA-F]{32}", name)]
        if message_tables:
            result["message_count"] = sum(db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
                                          for name in message_tables)
        return result


def decrypt_copy(staged, partial, key):
    with staged.open("rb") as file:
        first_page = file.read(4096)
    if wx4.verify_page(bytes.fromhex(key), first_page):
        wx4.decrypt_database(bytes.fromhex(key), staged, partial)
    elif not decryption.decrypt(key, str(staged), str(partial)):
        raise ValueError("密钥不匹配或数据库格式不受支持。请核对数据库副本。")
    return inspect_db(partial)


class ScanRequest(BaseModel):
    source: str = Field(min_length=1, max_length=2048)


class DecryptRequest(BaseModel):
    scan_id: str
    files: list[str] = Field(min_length=1, max_length=500)
    key: str | None = Field(default=None, max_length=128)


class OpenRequest(BaseModel):
    job_id: str


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.lock = threading.RLock()
        self.scan = None
        self.jobs = {}
        self.busy = False
        self.server = None

    def scan_source(self, source):
        path = Path(source.strip().strip('"')).expanduser().resolve()
        if not path.is_dir():
            raise HTTPException(400, "目录不存在，请填写包含 .db 文件的本机目录。")
        records = {}
        for db in sorted(path.rglob("*")):
            if not db.is_file() or db.suffix.lower() != ".db" or db.is_symlink():
                continue
            resolved = db.resolve()
            if not resolved.is_relative_to(path):
                continue
            size, modified = fingerprint(db)
            with db.open("rb") as file:
                encrypted = file.read(16) != SQLITE_HEADER
            ident = str(len(records))
            records[ident] = {"id": ident, "relative": db.relative_to(path).as_posix(),
                              "size": size, "encrypted": encrypted, "wal_bytes": wal_size(db),
                              "path": db, "stamp": (size, modified)}
        if not records:
            raise HTTPException(400, "这个目录没有 .db 数据库文件。")
        scan = {"scan_id": secrets.token_hex(12), "source": str(path), "records": records}
        with self.lock:
            self.scan = scan
        return {"scan_id": scan["scan_id"], "source": str(path), "total": len(records),
                "files": [{k: v for k, v in row.items() if k not in ("path", "stamp")}
                          for row in records.values()]}

    def start_job(self, request):
        with self.lock:
            if self.busy:
                raise HTTPException(409, "已有操作正在执行，请等待完成。")
            scan = self.scan
            if not scan or scan["scan_id"] != request.scan_id:
                raise HTTPException(400, "扫描已过期，请重新扫描目录。")
            if len(set(request.files)) != len(request.files):
                raise HTTPException(400, "选择了重复的数据库。")
            if any(ident not in scan["records"] for ident in request.files):
                raise HTTPException(400, "数据库选择无效，请重新扫描。")
            selected = [dict(scan["records"][ident]) for ident in request.files]
            if any(not row["encrypted"] for row in selected):
                raise HTTPException(400, "选中了已是明文的 SQLite 数据库，无需再次解密。")
            key = (request.key or "").strip()
            if not re.fullmatch(r"[0-9a-fA-F]{64}", key):
                raise HTTPException(400, "请填写 64 位十六进制密钥。")
            for row in selected:
                if any(part.lower() in {"wechat files", "xwechat_files"} for part in row["path"].resolve().parts):
                    raise HTTPException(409, "请使用单独存放的离线数据库副本。")
            for row in selected:
                if fingerprint(row["path"]) != row["stamp"] or wal_size(row["path"]):
                    raise HTTPException(409, "数据库仍有变化或未合并的 WAL。请重新准备稳定的离线副本。")
                if row["size"] < 4096 or row["size"] % 4096:
                    raise HTTPException(400, f"{row['relative']} 不符合支持的 4096 字节数据库页格式。")
            ident = datetime.now().strftime("%Y%m%d_%H%M%S_") + secrets.token_hex(3)
            run = self.root / "output_web" / ident
            job = {"id": ident, "state": "running", "completed": 0, "total": len(selected),
                   "phase": "准备复制", "output_dir": str(run / "decrypted"), "results": []}
            self.jobs[ident] = job
            self.busy = True
            threading.Thread(target=self.run_job, args=(job, run, selected, key),
                             daemon=True).start()
            return {"job_id": ident}

    def run_job(self, job, run, selected, key):
        try:
            (run / "decrypted").mkdir(parents=True, exist_ok=False)
            for row in selected:
                result = {"name": row["relative"], "state": "failed", "message": "解密失败。"}
                staged = run / "input" / row["relative"]
                output = run / "decrypted" / Path(row["relative"]).parent / ("de_" + row["path"].name)
                partial = output.with_suffix(".partial")
                try:
                    with self.lock:
                        job["phase"] = "复制并解密 " + row["relative"]
                    if fingerprint(row["path"]) != row["stamp"] or wal_size(row["path"]):
                        raise ValueError("源数据库发生变化，请重新准备稳定的离线副本。")
                    staged.parent.mkdir(parents=True, exist_ok=True)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(row["path"], staged)
                    if fingerprint(row["path"]) != row["stamp"] or wal_size(row["path"]):
                        raise ValueError("复制时源数据库发生变化，未发布解密结果。")
                    result.update(decrypt_copy(staged, partial, key))
                    partial.rename(output)
                    result.update(state="ok", message="解密成功，SQLite 完整性检查通过。")
                except ValueError as error:
                    result["message"] = str(error)
                except Exception:
                    result["message"] = "文件读取、解密或数据库检查失败；请检查磁盘空间和数据库是否完整。"
                finally:
                    if partial.exists():
                        partial.unlink()
                    with self.lock:
                        job["results"].append(result)
                        job["completed"] += 1
            with self.lock:
                success = sum(r["state"] == "ok" for r in job["results"])
                job["state"] = "done" if success == job["total"] else "failed"
                job["phase"] = f"完成：成功 {success}，失败 {job['total'] - success}"
        except Exception:
            with self.lock:
                job.update(state="failed", phase="操作未完成", error="无法完成任务，请检查依赖、权限和磁盘空间。")
        finally:
            key = None
            # Save only outcomes, never credentials or request bodies.
            try:
                if run.exists():
                    (run / "result.json").write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                job["error"] = "结果摘要无法保存，请按页面显示的目录查看数据库。"
            finally:
                with self.lock:
                    self.busy = False


def create_app(root=ROOT, port=5038):
    workspace = Workspace(root)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.workspace = workspace
    app.state.token = secrets.token_hex(32)
    app_id = hashlib.sha256(str(workspace.root).encode()).hexdigest()[:16]
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {"http://" + host for host in hosts}

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.headers.get("host") not in hosts:
            return JSONResponse({"detail": "仅允许本机访问。"}, status_code=403)
        if request.headers.get("origin") and request.headers["origin"] not in origins:
            return JSONResponse({"detail": "拒绝跨站请求。"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "请直接打开本机网页。"}, status_code=403)
        if request.url.path.startswith("/api/") and not secrets.compare_digest(
                request.headers.get("x-local-token", ""), app.state.token):
            return JSONResponse({"detail": "页面会话已失效，请刷新网页。"}, status_code=403)
        if int(request.headers.get("content-length", "0")) > 65536:
            return JSONResponse({"detail": "请求过大。"}, status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, error):
        # Pydantic errors include input values; never echo them to the client.
        return JSONResponse({"detail": "输入格式不正确，请检查路径、选择项和密钥。"}, status_code=400)

    @app.get("/health")
    def health():
        return {"app": "pywxdump-client-status-web", "project": app_id}

    @app.get("/", response_class=HTMLResponse)
    def index():
        return (STATIC / "index.html").read_text(encoding="utf-8").replace("__LOCAL_TOKEN__", app.state.token)

    @app.get("/api/status")
    def status():
        return {"version": "3.1.45", "project_dir": str(workspace.root),
                "default_source": str(workspace.root / "input"), "busy": workspace.busy}

    @app.get("/api/wechat/status")
    def client_status():
        return check_wechat_status()

    @app.post("/api/scan")
    def scan(request: ScanRequest):
        try:
            return workspace.scan_source(request.source)
        except (OSError, ValueError):
            raise HTTPException(400, "无法读取目录，请检查路径和文件访问权限。") from None

    @app.post("/api/decrypt")
    def decrypt(request: DecryptRequest):
        try:
            return workspace.start_job(request)
        except OSError:
            raise HTTPException(409, "源文件已变化或不可读，请重新扫描目录。") from None

    @app.get("/api/jobs/{ident}")
    def job_status(ident: str):
        with workspace.lock:
            if ident not in workspace.jobs:
                raise HTTPException(404, "找不到这个任务；服务重启后请到 output_web 查看结果。")
            return copy.deepcopy(workspace.jobs[ident])

    @app.post("/api/open-output")
    def open_output(request: OpenRequest):
        with workspace.lock:
            job = workspace.jobs.get(request.job_id)
            if not job or not Path(job["output_dir"]).is_dir():
                raise HTTPException(404, "结果目录尚未创建。")
            os.startfile(job["output_dir"])
        return {"ok": True}

    @app.post("/api/shutdown")
    def shutdown():
        with workspace.lock:
            if workspace.busy:
                raise HTTPException(409, "操作正在执行，请完成后再退出。")
            if workspace.server:
                workspace.server.should_exit = True
        return {"ok": True}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def main():
    parser = argparse.ArgumentParser(description="PyWxDump 本地解密网页")
    parser.add_argument("--port", type=int, default=5038)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    (ROOT / "input").mkdir(exist_ok=True)
    app = create_app(port=args.port)
    url = f"http://127.0.0.1:{args.port}"
    try:
        with urllib.request.urlopen(url + "/health", timeout=1) as response:
            existing = json.load(response)
        if existing == {"app": "pywxdump-client-status-web", "project": hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]}:
            if args.open:
                webbrowser.open(url)
            return
    except Exception:
        pass
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port,
                                           access_log=False, log_level="warning"))
    app.state.workspace.server = server
    if args.open:
        def open_when_ready():
            for _ in range(300):
                if server.started:
                    webbrowser.open(url)
                    return
                time.sleep(0.1)
        threading.Thread(target=open_when_ready, daemon=True).start()
    print(f"PyWxDump local web: {url}", flush=True)
    server.run()


if __name__ == "__main__":
    main()
