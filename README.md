# 🎵 TuneShelf · 曲库助手

**用 AI 快速部署**　复制下面这句话给有服务器操作权限的 AI 助手。

> 请按 https://github.com/Mrxun-JN/TuneShelf 的 README 用 Docker Compose 部署 TuneShelf，使用独立空曲库，等我在本机填好密码后再启动，并验证登录页和 LXServer 连接。

订阅网易云或 QQ 音乐歌单，TuneShelf 自动把缺少的歌曲下载到 NAS。播放和封面、歌词等元数据管理交给飞牛音乐。

## ✨ 核心功能

- **歌单同步**　每天北京时间 03:00 检查订阅，时间可调。网易云「我喜欢的音乐」可单独开启每小时检查。
- **下载与去重**　跨歌单去重，优先下载无损音频。也可以搜索单曲，指定版本或升级音质。
- **删除保护**　手动删除的歌曲会加入黑名单，避免下次同步又下载回来。取消或删除订阅都会保留已下载的歌曲。

## 🚀 快速开始

**开发预览版** · 需要 Linux、Git、Docker Compose 和已运行的 [LXServer](https://github.com/XCQ0607/lxserver)。Docker 镜像尚未实机验证，首次请用没有收藏歌单的测试账号和空曲库。

### 1. 准备目录

用非 root 用户在 Bash 中执行。

```bash
git clone https://github.com/Mrxun-JN/TuneShelf.git && cd TuneShelf
cp -n .env.example .env
mkdir -p secrets library data/{records,panel,rotation}
chmod 700 secrets data
```

### 2. 连接 LXServer

- 编辑 `.env`，填写容器能访问的 `LXSERVER_URL`（不含 `/api`）和 `LXSERVER_USER`。将 `PUID`、`PGID` 分别设为 `id -u`、`id -g` 的输出。
- 在本机创建 `secrets/lx_password`，只写一行该账号的密码。首次保留 `MUSIC_DIR=./library`。

### 3. 启动并添加歌单

```bash
chmod 600 secrets/lx_password
docker compose config --quiet && docker compose up -d --build
```

在部署主机打开 [http://localhost:9528](http://localhost:9528)，用 LXServer 密码登录，在「歌单订阅」中粘贴歌单链接。远程访问请使用 HTTPS 反向代理或 SSH 隧道。

[详细配置与开发指南](docs/guide.md) · [配置示例](.env.example) · [提交问题](https://github.com/Mrxun-JN/TuneShelf/issues)

## 📈 Star History

[![TuneShelf Star History](https://api.star-history.com/svg?repos=Mrxun-JN/TuneShelf&type=Date)](https://www.star-history.com/#Mrxun-JN/TuneShelf&Date)
