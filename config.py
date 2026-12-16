"""Settings shared by the downloader and the isolated web process."""
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

LX_USER = os.getenv('LXSERVER_USER', 'music')
LIKED_PID = os.getenv('NETEASE_LIKED_ID', '').strip()
PASSWORD_FILE = Path('/run/secrets/lx_password')


def api_base(url):
    parts = urlsplit(url)
    if (parts.scheme not in ('http','https') or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or parts.port == 0 or re.search(r'[\s\\]',url)):
        raise ValueError('LXSERVER_URL 应为不含账号密码的 HTTP(S) 服务地址')
    return url.rstrip('/')+'/api/'


BASE = api_base(os.getenv('LXSERVER_URL', 'http://lxserver:9527'))
if not re.fullmatch(r'[!-~]{1,128}', LX_USER):
    raise ValueError('LXSERVER_USER 请使用不含空格的 ASCII 账号名')
if LIKED_PID and not re.fullmatch(r'[1-9][0-9]{0,19}', LIKED_PID):
    raise ValueError('NETEASE_LIKED_ID 应留空或填写正整数歌单 ID')
