"""让 requests 信任 Windows 系统证书库（和浏览器一致）。

默认情况下 requests 只信任自带的 certifi 证书包，因此当本机开着
Charles/Fiddler 等本地抓包代理（它们用自己签发的证书做 HTTPS 中间人）
时，requests 会报 CERTIFICATE_VERIFY_FAILED。浏览器没这个问题，是因为
浏览器信任的是 Windows 证书库——本模块就是让 requests 变成浏览器同款。

用法：
  from shudong.winssl import trust_windows_ca
  session = requests.Session()
  trust_windows_ca(session)
"""

from __future__ import annotations

import ssl

from requests import Session
from requests.adapters import HTTPAdapter


class WindowsCAAdapter(HTTPAdapter):
    """用 Windows 系统证书库做 TLS 校验的适配器。"""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = ssl.create_default_context()
        super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, *args, **kwargs):
        kwargs["ssl_context"] = ssl.create_default_context()
        return super().proxy_manager_for(*args, **kwargs)


def trust_windows_ca(session: Session) -> None:
    """挂载适配器，使该 Session 的 HTTPS 请求信任 Windows 证书库。"""
    session.mount("https://", WindowsCAAdapter())
