# PyWxDump 离线分享版使用教程

适用于 Windows 和本包中的 CMD、网页入口。支持微信 3.x 和 4.1.0.34 格式的离线数据库副本。需要你已经持有对应的数据库密钥。程序不连接微信，也不会代为取得密钥。

## 1．打开 CMD

完整解压 ZIP。打开同时包含 `requirements.txt` 和 `pywxdump` 文件夹的目录，在资源管理器地址栏输入 `cmd` 并按回车。普通用户权限即可。

先运行 `uv --version`。如果命令不存在，请先按照 [uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/) 安装 uv，再打开新的 CMD 窗口。首次运行可能需要联网准备 Python 3.12 和依赖。之后的数据库处理在本机完成。

在同一个 CMD 窗口逐行执行。每次打开新窗口都要重新设置 `WX`。

```cmd
set "WX=uv run --no-project --python 3.12 --with-requirements requirements.txt python -m pywxdump.cli"
%WX% -h
%WX% decrypt -h
```

帮助中应有 `info` 和 `decrypt`。若报 `No module named pywxdump.cli`，请用 `dir pywxdump\cli.py` 确认当前目录是新分享包的根目录。

## 2．确认运行环境

```cmd
%WX% info
```

应看到 `Offline CMD`、Python 版本和支持的副本格式。这里显示的是程序支持范围，不代表检测到了当前登录的微信。原版教程中获取账号和密钥的步骤不适用于本包。没有匹配的已有密钥时，无法继续解密。

## 3．准备离线副本

```cmd
if not exist "input" mkdir "input"
if not exist "output" mkdir "output"
explorer "input"
```

把自己有权处理且写入已完成的 `.db` 副本放入 `input`。这个目录起初为空。不要使用客户端正在写入的原目录，也不要删除或遗漏非空 `-wal`。遇到未写回的数据时请重新准备一致的副本。

同一次命令使用同一密钥。不同密钥的文件请分次处理，尤其是 4.1.0.34 的不同分库。

## 4．使用已有密钥解密

推荐运行下面这条命令。看到提示后输入对应的 64 个十六进制字符，再按回车。输入时屏幕不会显示密钥，也不会显示星号。

```cmd
%WX% decrypt -i "input" -o "output"
```

只处理单个文件时可以把 `-i "input"` 换成 `-i "input\message_0.db"`，文件名按实际副本填写。请使用对应数据库的密钥，不能用微信登录密码代替。

已在 CMD 中设置过 `KEY` 的旧脚本也可以使用 `%WX% decrypt -k "%KEY%" -i "input" -o "output"`。此写法会把值传到进程命令行，日常建议使用上面的隐藏输入方式。两种方式选一种即可。

## 5．检查结果

```cmd
explorer "output"
```

成功的文件显示 `OK` 和 `quick_check=ok`，保存为 `output\de_原文件名.db`。输入有子文件夹时会保留相对目录。`FAIL` 表示该项没有生成新结果，请核对副本、已有密钥、WAL 和输出目录。已有文件不会被覆盖，再次运行时可以换用 `-o "output2"`。

## 网页入口

也可以双击 `启动解密网页.cmd`，填写已有密钥，扫描离线副本目录，选择文件，确认后点击“复制并解密”。网页默认使用 `http://127.0.0.1:5038`，结果在 `output_web` 下，使用完点击“停止服务”。

再次分享时请发送原始 ZIP。运行过的目录可能已经包含你的数据库和解密结果。
