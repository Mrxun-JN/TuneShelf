# TuneShelf · 曲库助手

面向 NAS 的个人曲库管理工具。接收歌单订阅和单曲请求，核对已有文件，补齐缺少的录音，保留用户对删除和换版的选择。播放交给已有的音乐客户端。

**当前阶段为独立开发快照。** 已移除原环境中的连接信息、私人歌单与曲目编号、部署配置和运行数据。服务地址使用 `.invalid` 占位，默认歌单编号为 `0`。这份快照用于开发和回归测试，尚未提供面向新用户的安装流程。请勿直接挂载真实曲库运行。

## 代码导览

| 位置 | 职责 |
| --- | --- |
| `main.py`、`library.py` | 检查订阅、调度重试、调用 LXServer、校验音频和入库 |
| `catalog.py` | 本地曲库索引、屏蔽、换版、删除保护和恢复 |
| `web/` | Python 管理接口、React 网页、订阅名称和音源管理 |
| `commute/rotate.py` | 按周期和时长生成通勤歌单 |
| `commute/native/` | 将名单同步至飞牛音乐，保留用户手动添加的内容 |
| `suite.py` | 原 Linux 容器的进程管理，挂载关系见[说明](docs/mounts.md) |

## 本地验证

以下命令在 Windows PowerShell 中使用 Python 3.14 和 Node.js 24 验证。测试使用临时文件、模拟接口和本机回环地址，无需连接 NAS。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix web ci

.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover
.\.venv\Scripts\python.exe -B -X utf8 commute/test_rotate.py
.\.venv\Scripts\python.exe -B -X utf8 commute/native/test_music.py
node --test web/libraryOrder.test.js
npm.cmd --prefix web run build
```

## 后续工作

- 把现有固定账号、路径、用户权限和调度参数做成配置，首次安装时关闭未配置的订阅。
- 准备可复现的容器构建、音频校验工具和空目录初始化流程。飞牛原生歌单集成需能单独关闭。
- 在隔离目录测试安装、升级、恢复和误删保护，再评估正式发布。
- 发布前确定项目许可证并核对第三方分发要求。飞牛接口客户端保留了[原始许可](commute/native/LICENSE-FnMusic.txt)及来源说明。

仓库不包含音源脚本、账号凭证和音频文件。`baseline.json` 是空白样例，个人历史记录不应写入仓库。
