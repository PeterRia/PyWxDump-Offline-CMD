"""Windows process metadata. Compatible with the WeChatDataAnalysis status response."""
import json
import os
from pathlib import Path
import subprocess


_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$sessionId = [Diagnostics.Process]::GetCurrentProcess().SessionId
$apps = @(Get-Process -Name Weixin,WeChat -ErrorAction SilentlyContinue |
    Where-Object { $_.SessionId -eq $sessionId } |
    ForEach-Object {
        $v = $null
        try { $v = $_.FileVersion } catch {}
        [pscustomobject]@{
            name = $_.ProcessName + '.exe'
            version = $v
            pid = $_.Id
            window = $_.MainWindowHandle -ne 0
            rss = $_.WorkingSet64
        }
    })
ConvertTo-Json -Compress -InputObject $apps
exit 0
"""


def summarize(apps):
    state = {"is_running": bool(apps), "count": len(apps), "name": None,
             "version": None, "pid": None, "exe_path": None, "memory_usage_mb": 0.0}
    if apps:
        main = max(apps, key=lambda p: (p["name"].lower() == "weixin.exe",
                                        p["window"], bool(p["version"]), p["rss"]))
        state.update(name=main["name"], version=main["version"], pid=main["pid"],
                     memory_usage_mb=round(main["rss"] / 1048576, 2))
    return {"status": 0, "errmsg": "ok", "wx_status": state}


def check_wechat_status():
    if os.name == "nt":
        exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", _QUERY],
                                    capture_output=True, timeout=10, check=True,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            return summarize(json.loads(result.stdout))
        except (OSError, subprocess.SubprocessError, ValueError):
            msg = "无法查询 Windows 进程，请确认系统 PowerShell 可用。"
    else:
        msg = "客户端检测仅支持 Windows。"
    return {"status": -1, "errmsg": msg, "wx_status": None}
