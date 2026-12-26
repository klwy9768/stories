# -*- coding: utf-8 -*-
# Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
# SPDX-License-Identifier: MIT
"""SSRF 安全网络出口：仅允许解析到公网 IP 的 http/https，并将连接固定到已校验 IP。

修复点：
- 用 addr.is_global 严格判定（拒绝 CGNAT 100.64.0.0/10、IPv4-mapped 私网地址等）；
- 拒绝 ftp:// file:// data:// 等非 http(s) scheme；
- 每一跳（含重定向）重新解析并校验，连接直接使用校验过的 IP（消除 DNS rebinding TOCTOU）；
- 证书校验仍使用原始域名（SNI / server_hostname），不会被 IP 直连绕过。
"""
import http.client
import ipaddress
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request


class SSRFError(urllib.error.URLError):
    pass


def _public_ip(ip_text: str) -> str:
    try:
        addr = ipaddress.ip_address(str(ip_text).split("%")[0])
    except Exception:
        raise SSRFError("invalid ip address")
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if (not addr.is_global or addr.is_private or addr.is_loopback or addr.is_link_local
            or addr.is_reserved or addr.is_multicast or addr.is_unspecified):
        raise SSRFError("non-public ip blocked")
    return str(addr)


def resolve_public(url: str):
    """校验 URL 并解析到公网 IP，返回 (连接 IP, 主机名, 解析结果)。失败抛 SSRFError。"""
    try:
        u = urllib.parse.urlsplit(str(url or "").strip())
    except Exception:
        raise SSRFError("bad url")
    scheme = (u.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise SSRFError("scheme not allowed")
    if u.username or u.password:
        raise SSRFError("userinfo not allowed")
    host = u.hostname or ""
    if not host:
        raise SSRFError("missing host")
    try:
        port = u.port if u.port is not None else (443 if scheme == "https" else 80)
    except Exception:
        raise SSRFError("bad port")
    if not (1 <= port <= 65535):
        raise SSRFError("bad port")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except Exception as e:
        raise SSRFError("dns failed: %s" % e)
    if not infos:
        raise SSRFError("dns empty")
    ips = []
    for info in infos:
        try:
            ip = _public_ip(str(info[4][0]))
        except SSRFError:
            raise
        except Exception:
            raise SSRFError("bad resolved address")
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise SSRFError("no public ip")
    # 优先 IPv4，兼容部分容器没有 IPv6 出口的情况
    ips.sort(key=lambda x: 0 if ":" not in x else 1)
    return ips[0], host, u


def host_public(url: str) -> bool:
    try:
        resolve_public(url)
        return True
    except Exception:
        return False


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port=None, *, ip="", **kwargs):
        self._ng_ip = ip
        super().__init__(host, port, **kwargs)

    def connect(self):
        if not self._ng_ip:
            raise OSError("netguard: no pinned ip")
        self.sock = socket.create_connection(
            (self._ng_ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port=None, *, ip="", **kwargs):
        self._ng_ip = ip
        super().__init__(host, port, **kwargs)

    def connect(self):
        if not self._ng_ip:
            raise OSError("netguard: no pinned ip")
        sock = socket.create_connection(
            (self._ng_ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self.sock = sock
            self._tunnel()
            sock = self.sock
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        ip = getattr(req, "_ng_ip", "")
        if not ip:
            raise SSRFError("unresolved request")
        return self.do_open(lambda host, **kw: _PinnedHTTPConnection(host, ip=ip, **kw), req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        ip = getattr(req, "_ng_ip", "")
        if not ip:
            raise SSRFError("unresolved request")
        return self.do_open(lambda host, **kw: _PinnedHTTPSConnection(host, ip=ip, **kw), req)


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        full = urllib.parse.urljoin(req.full_url, newurl)
        try:
            ip, _host, _u = resolve_public(full)
        except Exception:
            raise urllib.error.HTTPError(
                req.full_url, code, "redirect to private host blocked", headers, fp)
        new_req = super().redirect_request(req, fp, code, msg, headers, full)
        if new_req is not None:
            new_req._ng_ip = ip
        return new_req


_SSL_CONTEXT = ssl.create_default_context()
_SAFE_OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    _PinnedHTTPHandler(),
    _PinnedHTTPSHandler(context=_SSL_CONTEXT),
    _SafeRedirectHandler(),
)


def open_safe(req: urllib.request.Request, timeout: float = 30):
    """带 SSRF 校验的 urlopen 替代：重定向每跳校验，连接固定到通过校验的 IP。"""
    ip, _host, _u = resolve_public(req.full_url)
    req._ng_ip = ip
    return _SAFE_OPENER.open(req, timeout=timeout)
