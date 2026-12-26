# -*- coding: utf-8 -*-
"""安全加固回归（2026-12-26）：鉴权前置 / body 上限 / 安全头 / 票据 / KV 配额 / 上传 / SSRF / 密钥脱敏"""
import io
import json
import os
import shutil
import sys
import time

sys.dont_write_bytecode = True
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_DATA = os.path.join(HERE, "_test_security_hardening")
shutil.rmtree(TEST_DATA, ignore_errors=True)
os.environ["STORIES_DATA_DIR"] = TEST_DATA
os.environ["STORIES_APP_TOKEN"] = "test-app-token-0123456789abcdef"
os.environ["ADMIN_PASSWORD"] = "test-admin-password-strong-123456"
os.environ["ANYSEARCH_API_KEY"] = "test-search-secret-xyz"
os.environ["STORIES_NO_WAKE_LOOP"] = "1"
sys.path.insert(0, HERE)

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.requests import Request  # noqa: E402

ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  [OK] %s" % name)
    else:
        fail += 1
        print("  [FAIL] %s | %s" % (name, detail))


def fake_req(ip):
    return Request({"type": "http", "method": "POST", "path": "/admin/login",
                    "headers": [], "client": (ip, 12345)})


c = TestClient(main.app, raise_server_exceptions=False)
TOK = {"X-App-Token": os.environ["STORIES_APP_TOKEN"]}
ADM = {"X-Admin-Token": main.ADMIN_TOKEN}
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cfc0f01f00050001ff89993d1d0000000049454e44ae426082")
JPEG = (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
        b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9")
AUDIO = b"ID3" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32

print("[1] 管理 API 鉴权先于参数校验 / 登录锁优先（锁定期含管理员一律拒绝）")
check("匿名 GET /admin/api/group/messages 缺参 -> 401 而非 422",
      c.get("/admin/api/group/messages").status_code == 401)
check("匿名 POST /admin/api/stickers 缺表单 -> 401",
      c.post("/admin/api/stickers").status_code == 401)
check("带管理令牌缺参 -> 422（handler 仍校验）",
      c.get("/admin/api/group/messages", headers=ADM).status_code == 422)
main._login_fails.clear()
for i in range(20):
    main.admin_login(main.LoginIn(password="wrong"), fake_req("10.10.%d.%d" % (i // 250, i % 250 + 1)))
r = main.admin_login(main.LoginIn(password="wrong"), fake_req("10.99.0.1"))
check("全局锁内错误口令 -> 频繁提示", "频繁" in (r or {}).get("error", ""), str((r or {}).get("error")))
r = main.admin_login(main.LoginIn(password=os.environ["ADMIN_PASSWORD"]), fake_req("10.99.0.1"))
check("全局锁内正确口令同样被拒（fail-closed）",
      r.get("ok") is not True and "频繁" in (r or {}).get("error", ""),
      str((r or {}).get("error")))
main._login_fails.clear()
r = main.admin_login(main.LoginIn(password=os.environ["ADMIN_PASSWORD"]), fake_req("10.99.0.1"))
check("锁到期/清除后正确口令可登录", r.get("ok") is True, str(r.get("ok")))
check("正确登录后全局锁与当前 IP 计数清除",
      main._LOGIN_GLOBAL_KEY not in main._login_fails and "10.99.0.1" not in main._login_fails,
      list(main._login_fails.keys())[-3:])

print("\n[2] 请求体大小预检 / password 长度")
r = c.post("/admin/login", headers={"Content-Length": "52428800", "Content-Type": "application/json"},
           content=b"")
check("声明 50MB Content-Length 直接 413", r.status_code == 413, r.status_code)
r = c.post("/admin/login", headers={"Content-Type": "application/json"}, content=b"{" + b" " * (17 * 1024) + b"}")
check("超过 16KB 的登录请求 -> 413", r.status_code == 413, r.status_code)
r = c.post("/admin/login", json={"password": "x" * 1025})
check("password 超过 1024 -> 422", r.status_code == 422, r.status_code)
chunks = (b"a" * 10000 for _ in range(3))
r = c.post("/admin/login", headers={"Content-Type": "application/json"}, content=chunks)
check("chunked 超大请求体 -> 413", r.status_code == 413, r.status_code)

print("\n[3] 安全响应头（含错误响应）")
for url, hdr in (("/admin/", {}), ("/api/bootstrap", {}), ("/api/bootstrap", TOK),
                 ("/admin/api/characters", ADM)):
    r = c.get(url, headers=hdr)
    h = r.headers
    check("响应头齐全 %s %s" % (url, "token" if hdr else "anon"),
          h.get("x-content-type-options") == "nosniff"
          and h.get("x-frame-options") == "SAMEORIGIN"
          and h.get("referrer-policy") == "no-referrer"
          and "frame-ancestors 'self'" in h.get("content-security-policy", ""),
          str(dict(h))[:200])
r = c.get("/admin/")
check("/admin HTML Cache-Control no-store", "no-store" in (r.headers.get("cache-control") or ""))
r = c.get("/api/bootstrap")
check("401 响应也带安全头", r.status_code == 401 and r.headers.get("x-content-type-options") == "nosniff")
r = c.post("/admin/login", headers={"Content-Length": "52428800", "Content-Type": "application/json"},
           content=b"")
check("413 响应也带安全头", r.status_code == 413 and r.headers.get("x-content-type-options") == "nosniff")

print("\n[4] 票据范围 / query token / 小程序 scope 收紧")
ticket = c.get("/api/ticket", headers=TOK).json().get("ticket", "")
check("App 令牌可取通用票据", bool(ticket))
scoped = c.get("/api/ticket?scope=balance", headers=TOK).json().get("ticket", "")
check("可取 balance 专用票据", bool(scoped) and scoped != ticket)
mini_todo = c.get("/api/ticket?scope=mini:todo", headers=TOK).json().get("ticket", "")
check("可取 mini:todo 专用票据", bool(mini_todo) and mini_todo != ticket)
check("非法 scope 拒绝", c.get("/api/ticket?scope=mini:evil", headers=TOK).status_code == 400)
check("管理令牌不再能经 query 访问普通 API",
      c.get("/api/bootstrap?token=" + main.ADMIN_TOKEN).status_code == 401)
check("管理令牌不再能经 X-App-Token 访问普通 API",
      c.get("/api/bootstrap", headers={"X-App-Token": main.ADMIN_TOKEN}).status_code == 401)
check("票据不能经 query 访问普通 API",
      c.get("/api/bootstrap?token=" + ticket).status_code == 401)
check("通用票据不可读小程序 chars（query/header）",
      c.get("/api/mini/chars?token=" + ticket).status_code == 401
      and c.get("/api/mini/chars", headers={"X-App-Token": ticket}).status_code == 401)
check("mini:todo 票据可读小程序 chars",
      c.get("/api/mini/chars", headers={"X-App-Token": mini_todo}).status_code == 200)
check("票据不可读事件列表", c.get("/api/mini/events?token=" + ticket).status_code == 401)
check("mini:todo 票据不可读事件列表",
      c.get("/api/mini/events?token=" + mini_todo).status_code == 401)
check("管理令牌不可读事件列表", c.get("/api/mini/events?token=" + main.ADMIN_TOKEN).status_code == 401)
check("App 令牌可读事件列表", c.get("/api/mini/events", headers=TOK).status_code == 200)
orig_providers = main.mini_balance.providers
main.mini_balance.providers = lambda force=False: []
try:
    check("通用票据不可查余额", c.get("/api/mini/balance?token=" + ticket).status_code == 401)
    check("balance 专用票据可查余额", c.get("/api/mini/balance?token=" + scoped).status_code == 200)
    check("App 令牌可查余额", c.get("/api/mini/balance", headers=TOK).status_code == 200)
finally:
    main.mini_balance.providers = orig_providers
mdir = os.path.join(TEST_DATA, "media")
os.makedirs(mdir, exist_ok=True)
with open(os.path.join(mdir, "probe.png"), "wb") as f:
    f.write(PNG)
check("App 令牌可访问媒体 query", c.get("/media/probe.png?token=" + os.environ["STORIES_APP_TOKEN"]).status_code == 200)
check("通用票据可访问媒体 query", c.get("/media/probe.png?token=" + ticket).status_code == 200)
check("管理令牌不可访问媒体 query", c.get("/media/probe.png?token=" + main.ADMIN_TOKEN).status_code == 401)
check("balance 专用票据不可访问媒体", c.get("/media/probe.png?token=" + scoped).status_code == 401)
check("mini:todo 票据不可访问媒体", c.get("/media/probe.png?token=" + mini_todo).status_code == 401)
check("未来时间戳票据无效",
      not main._ticket_valid("%d.%s" % (int(time.time()) + 3600, "0" * 32)))

print("\n[5] 小程序 KV scope/命名空间/配额/事件去重与上限")
check("通用票据读写 KV 均 401",
      c.get("/api/mini/kv?app=todo&key=items&token=" + ticket).status_code == 401
      and c.post("/api/mini/kv?token=" + ticket,
                 json={"app": "todo", "key": "items", "value": []}).status_code == 401)
check("非法 app 写入 -> 400",
      c.post("/api/mini/kv", headers={"X-App-Token": mini_todo},
             json={"app": "../etc", "key": "x", "value": []}).status_code == 400)
check("非法 key 写入 -> 400",
      c.post("/api/mini/kv", headers={"X-App-Token": mini_todo},
             json={"app": "todo", "key": "evil", "value": []}).status_code == 400)
check("错误顶层类型 -> 400",
      c.post("/api/mini/kv", headers={"X-App-Token": mini_todo},
             json={"app": "todo", "key": "items", "value": {"x": 1}}).status_code == 400)
check("深嵌套 KV 值 -> 400",
      c.post("/api/mini/kv", headers={"X-App-Token": mini_todo},
             json={"app": "todo", "key": "items", "value": [[[[[[[[[[[[[]]]]]]]]]]]]]}).status_code == 400)
check("合法 todo/items 写入 -> 200",
      c.post("/api/mini/kv", headers={"X-App-Token": mini_todo},
             json={"app": "todo", "key": "items", "value": []}).status_code == 200)
check("mini:todo 票据不可读 ledger KV（403）",
      c.get("/api/mini/kv?app=ledger&key=items", headers={"X-App-Token": mini_todo}).status_code == 403)
check("mini:todo 票据不可写 ledger KV（403）",
      c.post("/api/mini/kv", headers={"X-App-Token": mini_todo},
             json={"app": "ledger", "key": "items", "value": []}).status_code == 403)
check("mini:todo 票据可写自身事件",
      c.post("/api/mini/events", headers={"X-App-Token": mini_todo},
             json={"app": "todo", "content": "scope 事件", "cid": 0}).status_code == 200)
check("mini:todo 票据不可写 ledger 事件（403）",
      c.post("/api/mini/events", headers={"X-App-Token": mini_todo},
             json={"app": "ledger", "content": "越权事件", "cid": 0}).status_code == 403)
ad = main.db.mini_event_add
e1 = ad("todo", "A", 0)
e2 = ad("todo", "B", 0)
e3 = ad("todo", "A", 1)
check("事件 A/B/A 即使换 cid 也被 90s 窗口去重", bool(e1) and bool(e2) and e3 == 0, "%s %s %s" % (e1, e2, e3))
conn = main.db.get_conn()
conn.execute("DELETE FROM mini_events")
conn.commit()
for i in range(25):
    c.post("/api/mini/events", headers={"X-App-Token": mini_todo},
           json={"app": "todo", "content": "same-content", "cid": i})
cnt_same = int(conn.execute("SELECT COUNT(*) AS c FROM mini_events WHERE content='same-content'").fetchone()["c"])
check("相同 content 变化 cid 25 次仅入库 1 条", cnt_same == 1, cnt_same)
conn = main.db.get_conn()
conn.execute("DELETE FROM mini_kv")
conn.commit()
for i in range(main.db.MINI_KV_MAX_ROWS_PER_APP):
    main.db.mini_kv_set("x", "k%d" % i, "1")
try:
    main.db.mini_kv_set("x", "overflow", "1")
    quota_ok = False
except ValueError:
    quota_ok = True
check("单 app 超过行数配额拒绝", quota_ok)
main.db.mini_kv_set("x", "k0", "2")  # 更新已有 key 不受限
check("更新已有 key 不受配额影响", main.db.mini_kv_get("x", "k0") == "2")
conn.execute("DELETE FROM mini_kv")
conn.execute("DELETE FROM mini_events")
conn.commit()
for i in range(main.db.MINI_EVENTS_MAX_ROWS + 5):
    ad("todo", "evt-%d" % i, 0)
cnt = int(conn.execute("SELECT COUNT(*) AS c FROM mini_events").fetchone()["c"])
check("事件表行数硬上限滚动保留", cnt == main.db.MINI_EVENTS_MAX_ROWS, cnt)
conn.execute("DELETE FROM mini_events")
conn.commit()

print("\n[6] 上传魔数/结构 / 流式 / 语音生命周期 / 静态下载处置")
r = c.post("/api/character/save", headers=TOK, json={"name": "安全加固测试"})
cid = (r.json() or {}).get("id")
check("创建角色", bool(cid), str(r.json())[:80])
r = c.post("/api/character/avatar", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("evil.svg", b"<script>alert(1)</script>", "image/svg+xml")})
check("伪图片头像（<script>）-> 400", r.status_code == 400, str(r.text)[:100])
r = c.post("/api/character/avatar", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("poly.png", b"\x89PNG\r\n\x1a\n<script>alert(9)</script>", "image/png")})
check("PNG 魔数前缀 + 脚本伪图 -> 400", r.status_code == 400, str(r.text)[:100])
r = c.post("/api/character/avatar", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("good.png", PNG, "image/png")})
check("合法 PNG 头像 -> 200", r.status_code == 200 and (r.json() or {}).get("url", "").endswith(".png"), str(r.text)[:100])
r = c.post("/api/chat/send_image", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("x.jpg", b"<script>alert(2)</script>", "image/jpeg")})
check("伪聊天图片 -> 400", r.status_code == 400, str(r.text)[:100])
r = c.post("/api/chat/send_image", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("x.jpg", PNG, "image/jpeg")})
check("合法聊天图片 -> 200", r.status_code == 200 and (r.json() or {}).get("url", "").endswith(".png"), str(r.text)[:100])
r = c.post("/api/chat/send_image", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("x.jpg", JPEG, "image/jpeg")})
check("合法 JPEG 聊天图片 -> 200", r.status_code == 200 and (r.json() or {}).get("url", "").endswith(".jpg"), str(r.text)[:100])
r = c.post("/api/chat/send_video", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("v.mp4", b"\x00" * 2048, "video/mp4")})
check("伪造视频容器 -> 400", r.status_code == 400, str(r.text)[:100])
r = c.post("/api/chat/send_video", headers=TOK, data={"character_id": str(cid)},
           files={"file": ("v.mp4", MP4, "video/mp4")})
check("合法 ftyp 视频 -> 200", r.status_code == 200 and (r.json() or {}).get("url", "").endswith(".mp4"), str(r.text)[:100])
udir = os.path.join(TEST_DATA, "media", "user")
os.makedirs(udir, exist_ok=True)
before_voice = set(os.listdir(udir))
r = c.post("/api/chat/voice", headers=TOK,
           data={"character_id": str(cid), "mode": "input", "duration": "1.0"},
           files={"file": ("voice.mp3", b"<script>alert('voice')</script>", "audio/mpeg")})
check("伪语音（<script>）-> 400 且不落盘",
      r.status_code == 400 and set(os.listdir(udir)) == before_voice, str(r.text)[:100])
orig_trans = main.media.transcribe_audio
try:
    main.media.transcribe_audio = lambda p: "测试转写"
    r = c.post("/api/chat/voice", headers=TOK,
               data={"character_id": str(cid), "mode": "input", "duration": "1.0"},
               files={"file": ("voice.mp3", AUDIO, "audio/mpeg")})
    check("mode=input 转写成功返回文本且临时文件已删",
          r.status_code == 200 and r.json().get("text") == "测试转写" and set(os.listdir(udir)) == before_voice,
          str(r.json())[:100])
    main.media.transcribe_audio = lambda p: ""
    r = c.post("/api/chat/voice", headers=TOK,
               data={"character_id": str(cid), "mode": "input", "duration": "1.0"},
               files={"file": ("voice.mp3", AUDIO, "audio/mpeg")})
    check("mode=input 转写失败临时文件已删",
          r.status_code == 200 and r.json().get("ok") is False and set(os.listdir(udir)) == before_voice,
          str(r.json())[:100])
finally:
    main.media.transcribe_audio = orig_trans
main._USER_VOICE_RATE.clear()
orig_trans = main.media.transcribe_audio
main.media.transcribe_audio = lambda p: "ok"
try:
    codes = []
    for _i in range(14):
        rr = c.post("/api/chat/voice", headers=TOK,
                    data={"character_id": str(cid), "mode": "input", "duration": "1.0"},
                    files={"file": ("voice.mp3", AUDIO, "audio/mpeg")})
        codes.append(rr.status_code)
    check("语音高频触发 429（独立配额）", 429 in codes and codes.count(200) <= 12, str(codes))
finally:
    main.media.transcribe_audio = orig_trans
    main._USER_VOICE_RATE.clear()
r = c.post("/api/favorites/upload", headers=TOK,
           files=[("files", ("说明.txt", b"<script>alert(3)</script>", "text/plain"))])
fav = (r.json() or {}).get("items", [{}])[0]
fav_url = fav.get("url", "")
check("收藏文本可上传", r.status_code == 200 and bool(fav_url), str(r.json())[:100])
if fav_url:
    rr = c.get(fav_url + "?token=" + ticket)
    check("收藏文本强制 attachment + octet-stream + nosniff",
          rr.status_code == 200
          and rr.headers.get("content-disposition") == "attachment"
          and rr.headers.get("content-type", "").startswith("application/octet-stream")
          and rr.headers.get("x-content-type-options") == "nosniff",
          str(dict(rr.headers))[:200])
r = c.post("/api/moments/post", headers=TOK, data={"content": ""},
           files=[("files", ("a.jpg", b"not an image", "image/jpeg"))])
check("朋友圈伪图被忽略，无图无文不创建", (r.json() or {}).get("ok") is False, str(r.json())[:100])
r = c.post("/api/moments/post", headers=TOK, data={"content": "合法图测试"},
           files=[("files", ("a.jpg", PNG, "image/jpeg"))])
check("朋友圈合法图可发", (r.json() or {}).get("ok") is True, str(r.json())[:100])

print("\n[7] SSRF 地址判定")
for u in ("http://100.64.0.1/", "http://[::ffff:100.64.0.1]/", "ftp://example.com/",
          "http://127.0.0.1/", "http://169.254.169.254/", "http://[::ffff:127.0.0.1]/",
          "file:///etc/passwd", "http://10.0.0.1/", "http://1.1.1.1:0/"):
    check("拒绝 %s" % u, main.news._host_public(u) is False)
check("允许公网字面 IP", main.news._host_public("http://1.1.1.1/") is True)
check("西安城市名/‘市’后缀/拼音规范化",
      main.mini_weather.geocode("西安") == (34.25833, 108.92861, "西安")
      and main.mini_weather.geocode("西安市") == (34.25833, 108.92861, "西安")
      and main.mini_weather.geocode("Xi'an") == (34.25833, 108.92861, "西安"))

print("\n[7b] 深嵌套 JSON 健壮性（422 而非 500）")
deep_body = '{"password":' + '[' * 1200 + ']' * 1200 + '}'
r = c.post("/admin/login", headers={"Content-Type": "application/json"}, content=deep_body)
check("登录深嵌套 JSON -> 400/422 而非 500", r.status_code in (400, 422), r.status_code)
main.db.mini_kv_set("todo", "items", "[" * 1500 + "]" * 1500)
r = c.get("/api/mini/kv?app=todo&key=items", headers=TOK)
check("读取历史深嵌套 KV 不 500（降级 null）", r.status_code == 200 and r.json().get("value") is None,
      "%s %s" % (r.status_code, str(r.text)[:60]))
main.db.mini_kv_set("todo", "items", "[]")

print("\n[8] search_api_key 不回显/不入库")
r = c.get("/admin/api/settings", headers=ADM)
raw = r.text
check("settings 响应不含 ANYSEARCH_API_KEY 明文", r.status_code == 200 and "test-search-secret-xyz" not in raw)
js = r.json()
check("defaults.search_api_key 为空", js.get("defaults", {}).get("search_api_key") == "")
check("settings.search_api_key_set=1 且 from=env",
      js.get("settings", {}).get("search_api_key_set") == 1
      and js.get("settings", {}).get("search_api_key_from") == "env", str(js.get("settings", {}))[:120])
r = c.post("/admin/api/settings", headers=ADM, json={"settings": {"search_api_key": "attacker-key", "reply_delay": 1.5}})
check("保存设置成功且丢弃 search_api_key",
      r.status_code == 200 and not (main.db.get_settings().get("search_api_key")),
      "status=%s present=%s" % (r.status_code, bool(main.db.get_settings().get("search_api_key"))))
main.db.set_settings({"search_api_key": "db-leak-key"})
check("ai._search_cfg 忽略数据库里的 search_api_key",
      main.ai._search_cfg().get("key") == "test-search-secret-xyz",
      "uses_env=%s" % (main.ai._search_cfg().get("key") == "test-search-secret-xyz"))

print("\n[9] 前端加固静态检查")
admin_html = open(os.path.join(HERE, "admin", "index.html"), encoding="utf-8").read()
check("admin 不再 localStorage.setItem('stories_token')", "localStorage.setItem('stories_token'" not in admin_html)
check("admin 使用 sessionStorage 存管理令牌", "sessionStorage.setItem('stories_token'" in admin_html)
check("admin like_names 整段 esc 转义",
      "esc((m.liked_by_user ? '我 ' : '') + ((m.like_names || []).join('、')" in admin_html)
check("admin tokUrl 不再拼接 TOKEN", "'?token=' + TOKEN" not in admin_html and "MEDIA_TICKET" in admin_html)
check("admin memOpen 使用 data-scope 而非字符串 onclick",
      "memOpen('${k}')" not in admin_html and 'data-scope="${esc(k)}"' in admin_html)
sdk_js = open(os.path.join(HERE, "miniapps", "common", "sdk.js"), encoding="utf-8").read()
check("sdk 不再向 API URL 追加 query token", "'token=' + encodeURIComponent(TOKEN)" not in sdk_js)
check("sdk 不暴露 window.MINI.token", "token: TOKEN" not in sdk_js and "replaceState" in sdk_js)
for name in ("todo", "ledger", "anniversary"):
    html = open(os.path.join(HERE, "miniapps", name, "index.html"), encoding="utf-8").read()
    check("%s 不再把 it.id 拼进 onclick" % name, "onclick=\"del(' + it.id" not in html and "' + it.id + '" not in html)
    check("%s 使用 data-idx 事件委托" % name, 'data-idx="' in html and "addEventListener" in html)

print("\n" + "=" * 60)
print("结果：%d 通过，%d 失败" % (ok, fail))
try:
    main.db.get_conn().close()
except Exception:
    pass
try:
    shutil.rmtree(TEST_DATA, ignore_errors=True)
except Exception:
    pass
sys.exit(0 if fail == 0 else 1)
