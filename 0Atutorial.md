# PyWxDump 使用步骤

需要保留四个 4.x 消息分库的原名时，请用 [四个消息库提取教程](0B_微信4四个消息库提取教程.md)。下面介绍通用命令，示例使用旧版 3.x 的两个文件。

**1．打开 CMD，进入目录**

完整解压，在包含 requirements.txt 的文件夹里点击资源管理器地址栏，输入 cmd，按回车。已打开的 CMD 可以用下面的命令切换目录。请把引号里的路径换成自己的解压位置。

```cmd
cd /d "解压位置\PyWxDump-Offline-CMD-main"
```

设置命令简写并查看帮助。请在同一个 CMD 窗口执行后面的命令。

```cmd
set "WX=uv run --no-project --python 3.12 --with-requirements requirements.txt python -m pywxdump.cli"
%WX% -h
```

帮助里应有 info 和 decrypt。需要已安装 uv，首次运行可能联网准备 Python 3.12 和依赖。

**2．核对客户端或副本信息（可选）**

```cmd
%WX% info
```

| 输出字段 | 实际含义 |
| --- | --- |
| version | Windows 当前运行的微信版本，检测不到时显示原因。 |
| wxid | 已指定的副本路径中能识别的账号文件夹名。程序无法确认当前登录账号，目录名可能带后缀。 |
| key | 只说明当前 CMD 是否设置了 KEY。不会从客户端获取密钥，也不会打印密钥值。 |
| wx_dir | 已指定的副本目录。优先使用 -i，其次使用 MSG，最后检查项目 input。没有可用目录时会明确提示。 |

只有查看版本时需要微信保持运行，处理离线副本时可以退出微信。仅检测版本不需要密钥，后续解密需要你已经持有对应的数据库密钥。微信登录密码不能用于这一步。

**3．正常退出微信，准备两个数据库副本**

等微信写入完成。原教程的两个示例文件属于 3.x。若已有完整、独立的 Msg 备份，在下面的提示处输入备份目录的实际路径，不加引号。可以再次执行 info 核对指定的目录。请用空的 input、output 目录，并确认源库没有待写回的 WAL。不要删除或遗漏非空 WAL。

```cmd
set "MSG="
set /p "MSG=Msg backup folder: "
%WX% info
if not exist "input" mkdir "input"
if not exist "output" mkdir "output"
```

确认 wx_dir 无误后，再复制这两个 3.x 示例库。

```cmd
copy /-Y /b "%MSG%\MicroMsg.db" "input\MicroMsg.db"
copy /-Y /b "%MSG%\Multi\MSG0.db" "input\MSG0.db"
```

微信 4.1.0.34 的文件名和目录不同。使用已准备好的 4.x 副本时，跳过上面的两条复制命令，把要检查的副本放到 input。不同数据库可能需要不同密钥，请分次处理。

**4．执行解密**

已有对应密钥时，可让程序在 CMD 中提示输入。输入时不会回显。

```cmd
%WX% decrypt -i "input" -o "output"
```

建议在提示出现后再输入密钥。直接传入命令行参数可能留下记录。

| 参数 | 含义 |
| --- | --- |
| -k | 已有数据库密钥，省略时交互输入 |
| -i | 输入文件或目录 |
| -o | 输出目录，已有结果不会被覆盖 |

例如单独处理一个使用独立密钥的副本时，可将输入改为 -i "input\message_0.db"。每个成功文件都会显示 OK 和 quick_check=ok。请逐项检查失败提示。

**5．查看结果**

```cmd
explorer output
```

3.x 示例成功后生成 output\de_MicroMsg.db 和 output\de_MSG0.db。可用 DB Browser for SQLite 查看 Contact、Session、ChatRoom 或 MSG 等表。4.x 结果也使用 de_ 前缀，表名可能不同。对已经是明文的副本，可跳过第 4 步，用下面的命令只读统计表数、可识别的消息数和联系人条目。

```cmd
%WX% info -i "output"
```

也可双击“检测微信.cmd”或者“启动解密网页.cmd”。网页独立输出到 output_web。分享时请提供仓库链接，运行过的文件夹可能已含私人数据。

本包沿用本地 PyWxDump 的数据库处理、导出及分析源码，并参考 WeChatDataAnalysis 2.10.1 的客户端状态和数据库分类。旧版分析源码主要面向 3.x，部分绘图、语音及分析函数需额外的可选依赖。
