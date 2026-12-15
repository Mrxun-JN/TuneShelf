# 原版服务挂载关系

仅用于后续梳理进程和目录。以下已改用示意路径、容器名及本机端口，不是部署配置。原版依赖预置的程序目录、凭证、音频工具和运行数据。原生飞牛歌单写入服务独立于下列容器。

```yaml
services:
  tuneshelf-snapshot:
    image: python:3.13-slim
    container_name: tuneshelf-snapshot
    restart: always
    mem_limit: 704m
    network_mode: bridge
    command: ["python", "/suite/suite.py"]
    environment:
      TZ: Asia/Shanghai
      PYTHONDONTWRITEBYTECODE: "1"
      PYTHONUNBUFFERED: "1"
    ports:
      - "127.0.0.1:19528:9528"
    volumes:
      - ./example/add-only/suite:/suite:ro
      - ./example/add-only/app:/app:ro
      - ./example/add-only/state:/state:rw
      - ./example/music/music:/manual:ro
      - ./example/library:/library:rw
      - ./example/add-only/web:/webroot/app:ro
      - ./example/add-only/state/records:/webroot/records:ro
      - ./example/add-only/state/panel:/webroot/panel:rw
      - ./example/commute/app:/triproot/app:ro
      - ./example/commute/state:/triproot/state:rw
      - ./example/library:/triproot/music:ro

```
