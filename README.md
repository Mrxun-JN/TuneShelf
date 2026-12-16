# TuneShelf · 曲库助手

面向 NAS 的个人曲库管理工具。接收歌单订阅和单曲请求，核对已有文件，补齐缺少的录音，保留用户对删除和换版的选择。

## 与飞牛音乐的分工

- **TuneShelf** 负责订阅、下载、去重、版本核对、音质升级和删除保护。入库时只读核对音频格式、时长及文件中已有的歌名和歌手标签，降低下载错版的概率。
- **飞牛音乐** 负责播放和元数据管理。TuneShelf 不抓取封面、歌词或专辑资料，也不编辑或回写音频标签。换版或升级会替换音频文件，新文件保留其自带的标签。

## 开发状态

**开发预览版。** 需要单独运行的 LXServer。现阶段请使用独立的测试账号和空曲库。已在隔离的 Linux 环境中配合模拟 LXServer 检查启动、登录、音源列表、歌单订阅与重启，尚未完成 Docker 镜像实机验证。

## 首次试运行

以下命令适用于安装了 Docker Compose 的 Linux 主机。请在项目根目录执行，使用非 root 用户创建目录和密码文件。先用未收藏歌单的 LXServer 测试账号，避免自动导入已有订阅。

```bash
cp -n .env.example .env
mkdir -p secrets library data/{records,panel,rotation}
chmod 700 secrets data
id -u
id -g
```

1. 编辑 `.env`。将 `LXSERVER_URL` 填为容器能访问的服务地址，例如 `https://lx.example.org`，不含 `/api`、用户名或密码。设置 `LXSERVER_USER`，将 `PUID` 和 `PGID` 分别设为上面两条 `id` 命令的结果。远程连接请用 HTTPS。
2. 创建 `secrets/lx_password`，文件只写一行该账号的密码。文件保持私有且允许上一步指定的用户读取。不要把密码放入 Git 或镜像。
3. 首次保留 `MUSIC_DIR=./library`，目录必须存在并支持读写和硬链接。只扫描顶层文件。用独立的 `data/` 保存设置、索引、回收站和通勤名单，不能与曲库共用目录。
4. 可选填 `NETEASE_LIKED_ID` 指定网易云「我喜欢的音乐」的数字歌单 ID。留空会关闭每小时检查，其他订阅仍可单独添加，默认每天北京时间 03:00 检查。

```bash
chmod 600 secrets/lx_password
docker compose config --quiet
docker compose up -d --build
docker compose logs --tail 50
```

在部署主机上打开 [TuneShelf](http://localhost:9528)，输入配置的 LXServer 账号密码。默认端口只监听本机，远程使用请配置 HTTPS 反向代理或 SSH 隧道。若端口已占用，可在 `.env` 中修改 `TUNESHELF_PORT`。

后台会读取 LXServer 账号中收藏的外部歌单和名为「点歌」的列表，检查缺失曲目。手动添加订阅也会触发检查。音源请自行配置，只导入可信脚本。通勤模块仅生成本地名单，默认不会连接飞牛音乐。Compose 未挂载 LXServer 手动下载目录，如需导入其文件，可将对应账号包含 `music_index.json` 的目录只读挂载至 `/manual`。

执行 `docker compose down` 可停止试运行，宿主机上的曲库和数据目录会保留。

## 代码导览

| 位置 | 职责 |
| --- | --- |
| `main.py`、`library.py` | 检查订阅、调度重试、调用 LXServer、校验音频和入库 |
| `catalog.py` | 本地曲库索引、屏蔽、换版、删除保护和恢复 |
| `web/` | Python 管理接口、React 网页、订阅名称和音源管理 |
| `commute/rotate.py` | 按周期和时长生成通勤歌单 |
| `commute/native/` | 将名单同步至飞牛音乐，保留用户手动添加的内容 |
| `suite.py`、`config.py` | 进程隔离、启动检查和共享配置，挂载关系见 [Compose 文件](compose.yaml) |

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

- 实测 Docker 镜像构建、真实 LXServer 对接和音频入库。
- 在隔离目录验证升级、恢复和误删保护，将飞牛原生歌单集成做成可选项。
- 发布前确定项目许可证并核对第三方分发要求。飞牛接口客户端保留了[原始许可](commute/native/LICENSE-FnMusic.txt)及来源说明。

仓库不包含音源脚本、账号凭证和音频文件。`baseline.json` 是空白样例，个人历史记录不应写入仓库。
