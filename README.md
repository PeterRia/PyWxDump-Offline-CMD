# PyWxDump Offline CMD

在 Windows 上，把微信数据库副本分别保存为可以用 SQLite 打开的文件。支持本机网页和 CMD 两种操作方式。微信 4.x 的四个普通消息分库还可以保留原名，逐库校验，不合并、不统计聊天内容。

**[下载源码 ZIP](https://github.com/PeterRia/PyWxDump-Offline-CMD/archive/refs/heads/main.zip)** · [安装](#安装) · [四个消息分库](#四个消息分库) · [网页操作](#网页操作) · [通用命令行](#通用命令行) · [只读查看](#只读查看) · [常见问题](#常见问题)

> [!IMPORTANT]
> 仅处理你本人持有或已获授权的数据。**加密副本需要已有的对应数据库密钥**。检测微信只显示 Windows 客户端的运行状态和版本，不会获取密钥或确认登录账号。微信登录密码不能代替数据库密钥。已有明文 SQLite 文件可以直接[只读查看](#只读查看)。

## 选一个入口

| 我想做什么 | 从这里开始 | 结果 |
| --- | --- | --- |
| 单独保留 `message_0.db` 至 `message_3.db` | [四个消息分库](#四个消息分库) | `output\wx4_messages\`，四个文件保留原名 |
| 用鼠标勾选一个或多个加密副本 | [网页操作](#网页操作) | `output_web\任务号\decrypted\`，文件名带 `de_` |
| 处理任意单库、目录或旧版 3.x 副本 | [通用命令行](#通用命令行) | 用 `-o` 指定目录，文件名带 `de_` |
| 只检查微信是否正在运行 | 双击 `检测微信.cmd` | 显示客户端状态，不生成数据库 |

**适用范围**　推荐 Windows 10 / 11、CMD 和 Python 3.12。项目面向微信 3.x 和 4.1.0.34 对应的数据库格式。其他构建版本需以实际副本的校验结果为准。旧版分析、导出模块没有随此教程逐项验证。

## 安装

### 1. 获取项目

[下载 ZIP](https://github.com/PeterRia/PyWxDump-Offline-CMD/archive/refs/heads/main.zip) 并完整解压。进入能同时看到 `extract_four.py` 和 `requirements.txt` 的那一层文件夹，在资源管理器地址栏输入 `cmd`，按回车。不要直接在压缩包里双击运行。

已经安装 Git 的用户也可以在 CMD 中执行下面两行。

```cmd
git clone https://github.com/PeterRia/PyWxDump-Offline-CMD.git
cd /d PyWxDump-Offline-CMD
```

### 2. 准备 uv

```cmd
uv --version
```

看到版本号后继续。如果 Windows 提示找不到 `uv`，可以用 [WinGet 安装 uv](https://docs.astral.sh/uv/getting-started/installation/#winget)。

```cmd
winget install --id=astral-sh.uv -e
```

安装后在项目文件夹重新打开 CMD。首次运行时，uv 可能需要联网下载 Python 和依赖。数据库处理在本机完成。后面的 `set` 只对当前 CMD 窗口生效，重新打开窗口后请再次执行对应的 `set` 命令。

### 3. 准备同一账号的稳定副本

- 如果文件还在微信目录中，请先从微信菜单正常退出，等客户端结束写入。只关聊天窗口可能仍有后台进程。已经准备好完整的静态离线副本时，可以直接使用。
- 新版普通消息通常位于 `xwechat_files\账号目录\db_storage\message`。旧版常见文件为 `Msg\MicroMsg.db` 和 `Msg\Multi\MSG0.db`。请核对实际文件名。
- **不要删除或清空 `-wal`、`-shm`、`-journal`。** 主文件旁的 WAL 可能还包含已提交的数据。遇到非空写入日志时，请先保留原文件组，重新准备一致副本。仅仅把主文件复制到空目录，不能证明数据齐全。详见 [SQLite 的 WAL 说明](https://www.sqlite.org/wal.html)。
- 分开保存不同账号和不同批次。项目目录需要可写，请为输入副本及明文结果预留空间。

## 四个消息分库

适合需要保留四个原名文件、随后自行连接 SQLite 的场景。这条流程只处理以下四个名字，忽略同目录的其他文件。

```text
message/
├── message_0.db
├── message_1.db
├── message_2.db
└── message_3.db
```

如果缺少某个编号，或者还需要 `message_4.db` 等其他分库，请改用[网页](#网页操作)或[通用命令行](#通用命令行)。`session.db`、`contact.db`、业务消息、索引和影音附件均不在上述四个文件之内。

### 1. 设置命令

在项目目录的 CMD 里运行。这个入口只需一个第三方依赖。

```cmd
set "WX4=uv run --no-project --python 3.12 --with pycryptodomex python -B extract_four.py"
%WX4% -h
```

帮助中应出现 `copy`、`extract`、`check`。后面三个步骤依次执行，前一步成功后再继续。

### 2. 复制

```cmd
%WX4% copy
```

等提示出现后，回到资源管理器，打开**直接包含上述四个文件**的文件夹。按 `Alt + D`、`Ctrl + C` 复制完整路径，粘贴回 CMD 并按回车。例如 `D:\WeChatBackup\account-A\db_storage\message`。

看到 `4/4 完成，目录为 input\wx4_messages` 表示四份副本已备好。**到这里尚未解密。** 没有对应密钥时，保留这批输入即可。

### 3. 生成独立 SQLite 文件

```cmd
%WX4% extract
```

明文分库直接复制并校验。遇到加密分库，请确认提示中的文件名，再输入该库对应的已有 64 位十六进制密钥。输入不会回显。不同分库的密钥可能不同。

四个文件全部通过校验后才生成 `output\wx4_messages`。如果中途失败，先检查报错指向的那个文件，原有 `input\wx4_messages` 可以继续使用。

### 4. 逐库验收

```cmd
%WX4% check
```

预期输出如下。

```text
message_0.db quick_check=ok
message_1.db quick_check=ok
message_2.db quick_check=ok
message_3.db quick_check=ok
4/4 SQLite 只读校验通过
```

```cmd
explorer "%CD%\output\wx4_messages"
```

脚本对输出逐个建立只读连接并执行 [PRAGMA quick_check](https://www.sqlite.org/pragma.html#pragma_quick_check)。通过表示 SQLite 快速检查未报告异常，不能证明历史记录齐全。详细的分步说明见 [四分库提取教程](0B_微信4四个消息库提取教程.md)。

## 网页操作

双击根目录下的 **`启动解密网页.cmd`**，保持命令窗口打开。默认地址为 `http://127.0.0.1:5038/`。网页只监听本机回环地址。已有独立副本时，页面显示“当前未发现微信进程”也可以继续。

1. 在“准备解密信息”中填写所选副本对应的已有密钥。一次任务只使用一个密钥。
2. 在“选择数据库”中填写独立备份目录，或把副本放在项目的 `input` 下并点击“使用项目 input 文件夹”。
3. 点击“扫描数据库”。检查文件名和状态，只勾选这次需要处理、且使用同一密钥的库。
4. 勾选“我确认选中的是离线副本”，点击“复制并解密”。等待任务结束，分别核对成功数和失败数。
5. 点击“打开结果文件夹”。用完后点击右上角“停止服务”。关闭浏览器标签页不一定会停止服务。

<details>
<summary>查看 Windows 网页操作界面</summary>

![微信数据库工作台，含密钥输入、数据库选择、复制并解密三个区域](doc/web-workspace.png)

界面示例使用演示路径、模拟的客户端关闭状态和备用端口 8765，不含真实账号或数据库内容。

</details>

如果默认端口被占用，可在项目根目录另选可用端口启动。

```cmd
uv run --no-project --python 3.12 --with-requirements requirements.txt python -B webapp\server.py --port 8765 --open
```

网页每次任务保存独立目录。下例选择了一个 `message_0.db`。

```text
output_web/
└── 任务号/
    ├── input/message_0.db          本次输入副本
    ├── decrypted/de_message_0.db  成功生成的结果
    └── result.json                状态、路径及检查摘要
```

网页任务允许逐项成功或失败。一个库报错时，已经成功生成的其他文件可能仍在目录中。明文库无需再解密。网页和通用命令行的结果检查会读取表信息及部分可识别的记录数，只想做结构校验时请使用四分库流程的 `check`。

## 通用命令行

在项目根目录打开 CMD，先检查命令是否可用。

```cmd
set "WX=uv run --no-project --python 3.12 --with-requirements requirements.txt python -B -m pywxdump.cli"
%WX% -h
%WX% info
```

| 字段 | 怎样理解 |
| --- | --- |
| `version` | 当前 Windows 微信版本或未运行提示。 |
| `wxid` | 指定副本路径中能识别的账号目录名，不能用它确认当前登录账号。 |
| `key` | 显示环境变量的设置状态，不打印密钥，也不表明密钥已验证。 |
| `wx_dir` | 优先使用 `-i` 指定的位置，然后检查 `MSG` 环境变量，最后检查项目的 `input`。 |

### 单独处理一个加密库

将独立的副本放入 `input`。以下举例使用 `input\message_0.db`。命令会提示隐藏输入，建议不要把密钥直接写入命令、批处理文件或截图。

```cmd
%WX% decrypt -i "input\message_0.db" -o "output\single"
```

成功后应看到 `OK`、`quick_check=ok` 和 `完成 1/1`。结果是 `output\single\de_message_0.db`。要处理会话或联系人库，换成对应的独立副本文件名，分别运行即可。

### 批量处理使用同一密钥的副本

例如把已准备好的旧版 `MicroMsg.db` 与 `Multi\MSG0.db` 放在 `input\legacy` 下。

```cmd
%WX% decrypt -i "input\legacy" -o "output\legacy"
```

目录模式递归处理 `.db`，保留子目录结构。上例成功后可得到 `output\legacy\de_MicroMsg.db` 和 `output\legacy\Multi\de_MSG0.db`。输出目录必须位于输入目录之外。看到 `FAIL` 时请核对具体文件，命令会保留已成功的结果。

可选执行以下命令，读取明文副本的表数及可识别的消息数、联系人条目数。部分内部库和检索索引会被过滤。详细步骤见 [通用 CMD 教程](0Atutorial.md)。

```cmd
%WX% info -i "output\legacy"
```

## 只读查看

安装 [DB Browser for SQLite](https://sqlitebrowser.org/dl/) 后，使用“只读打开”选择输出的 `.db` 文件。若使用默认安装路径，可直接在项目根目录运行以下示例。`-R` 为[只读打开参数](https://github.com/sqlitebrowser/sqlitebrowser/blob/v3.13.1/src/Application.cpp#L178-L179)。

```cmd
set "DB=C:\Program Files\DB Browser for SQLite\DB Browser for SQLite.exe"
start "" "%DB%" -R "%CD%\output\wx4_messages\message_0.db"
```

将文件名换成另外三个分库即可逐个查看。通用命令和网页的结果带 `de_` 前缀，请使用实际输出路径。打开后切换到“数据库结构 / Database Structure”，确认可以展开表。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| `%WX4%` 或 `%WX%` 无法识别 | 使用 Windows CMD，在当前窗口重新执行对应的 `set`。PowerShell 的变量语法不同。 |
| 打开页面后仍提示未检测到微信 | 版本检测可选。确认离线副本齐全后可以继续，不需要为此重新登录。 |
| 提示缺少某个分库 | 选择直接包含四个目标文件的文件夹。实际只有部分编号时使用单库命令，不要改名补齐。 |
| 原目录被拒绝、WAL 非空或文件发生变化 | 通用命令和网页要求独立副本。先停止写入，保留原有日志，重新准备一致副本。 |
| 密钥不匹配、页面认证失败 | 确认密钥对应当前文件，并核对版本和备份是否完整。不要将密钥发到 Issues。 |
| 目标已存在 | 先核对上次的结果。四分库流程更换批次前，先把旧输入和输出成对另存。通用命令可指定新的 `-o`。 |
| SQLite 提示加密或文件格式不正确 | 核对是否误选了 `input` 下的源文件，确认所选输出已通过校验。 |
| 启动网页后窗口退出 | 在 CMD 运行上面的备用端口命令，检查 uv、依赖安装及端口占用。 |

## 项目结构与反馈

| 位置 | 用途 |
| --- | --- |
| [extract_four.py](extract_four.py) | 固定四分库的复制、生成、只读检查 |
| [pywxdump/cli.py](pywxdump/cli.py) | `info` 与 `decrypt` 的命令行入口 |
| [pywxdump/wx_core](pywxdump/wx_core) | 两种数据库格式的离线处理函数 |
| [webapp](webapp) | 本机服务、页面及独立任务输出 |
| [src/wechat_decrypt_tool](src/wechat_decrypt_tool) | Windows 客户端状态和统计范围筛选 |
| [旧版数据库简述](doc/wx数据库简述.md) | 旧版库名与用途参考，4.x 需另行核对 |

**提交反馈前**请先移除账号、完整路径、数据库内容和密钥。`input`、`output`、`output_web` 以及任务摘要可能包含个人资料，不要随项目打包或上传。提交 [Issue](https://github.com/PeterRia/PyWxDump-Offline-CMD/issues) 时，附上 Windows 版本、微信版本、所用入口、操作步骤和脱敏后的错误提示即可。

## 来源与许可

本项目基于 [xaoyaoo / PyWxDump](https://github.com/xaoyaoo/PyWxDump)，保留原始版权声明及 [MIT 许可证](LICENSE)。Windows 客户端状态和数据库分类参考 [WeChatDataAnalysis](https://github.com/LifeArchiveProject/WeChatDataAnalysis) 2.10.1，其中包含该版本的数据库筛选模块。项目独立维护，与微信或腾讯无隶属关系。
