# -*- coding: utf-8 -*-
"""安全回归：Host 头注入绕过（VULN-01）与 XFF 伪造限速绕过（VULN-02）。"""
import io
import os
import shutil
import sys

sys.dont_write_bytecode = True
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_DATA = os.path.join(HERE, "_test_security_vulns")
shutil.rmtree(TEST_DATA, ignore_errors=True)
os.environ["STORIES_DATA_DIR"] = TEST_DATA
os.environ["STORIES_APP_TOKEN"] = "test-app-token-0123456789abcdef"
os.environ["ADMIN_PASSWORD"] = "test-admin-password-strong-123456"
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

print("[1] 正常鉴权")
check("无令牌 /api/ticket -> 401", c.get("/api/ticket").status_code == 401)
check("App 令牌 /api/ticket -> 200", c.get("/api/ticket", headers=TOK).status_code == 200)
check("Admin API 无令牌 -> 401", c.get("/admin/api/settings").status_code == 401)
check("App 令牌访问 Admin API -> 401", c.get("/admin/api/settings", headers=TOK).status_code == 401)

print("[2] VULN-01 Host 头注入（非法字符直接 400）")
for h in ("x#y", "x?y", "x/y", "x:80#y", "x#y:8001", "x@y"):
    r = c.get("/api/chat/messages?character_id=1", headers={"Host": h})
    check("Host %-10s 被拦截 -> 400" % h, r.status_code == 400, r.status_code)
r = c.get("/api/ticket", headers={"Host": "x#y"})
check("Host x#y 匿名取票 -> 400", r.status_code == 400, r.status_code)
check("Host x#y /media 匿名 -> 400", c.get("/media/nonexistent.png", headers={"Host": "x#y"}).status_code == 400)
check("Host x?y /uploads 匿名 -> 400", c.get("/uploads/nonexistent.png", headers={"Host": "x?y"}).status_code == 400)
r = c.get("/api/chat/messages?character_id=1", headers={"Host": "evil.example"})
check("Host evil.example 匿名 -> 401（路径按 scope 判定）", r.status_code == 401, r.status_code)
r = c.get("/api/bootstrap", headers={**TOK, "Host": "x#y"})
check("Host x#y 带令牌也拒绝 -> 400", r.status_code == 400, r.status_code)
r = c.get("/api/bootstrap", headers={**TOK, "Host": "127.0.0.1:8001"})
check("正常 Host + 令牌 -> 200", r.status_code == 200, r.status_code)

print("[3] VULN-02 管理员登录限速（全局 + 单 IP）")
main._login_fails.clear()
last = None
for _ in range(5):
    last = main.admin_login(main.LoginIn(password="wrong"), fake_req("1.2.3.4"))
check("同一 IP 连续失败 -> 锁定", "频繁" in (last or {}).get("error", ""), last)
main._login_fails.clear()
msgs = []
for i in range(20):
    ip = "10.9.%d.%d" % (i // 250, i % 250 + 1)
    msgs.append(main.admin_login(main.LoginIn(password="wrong"), fake_req(ip)).get("error", ""))
check("轮换 IP（模拟伪造 XFF）第 20 次内触发全局锁", any("频繁" in m for m in msgs), msgs[-3:])
main._login_fails.clear()
r = main.admin_login(main.LoginIn(password=os.environ["ADMIN_PASSWORD"]), fake_req("10.9.9.9"))
check("正确口令登录成功", r.get("ok") is True, r)
check("成功登录后计数清空", len(main._login_fails) == 0, list(main._login_fails.keys()))

print("[4] 登录计数内存上限")
main._login_fails.clear()
old_g, old_i = main._LOGIN_GLOBAL_LIMIT, main._LOGIN_IP_LIMIT
main._LOGIN_GLOBAL_LIMIT = 100000
main._LOGIN_IP_LIMIT = 100000
try:
    for i in range(700):
        main.admin_login(main.LoginIn(password="wrong"), fake_req("172.16.%d.%d" % (i // 250, i % 250 + 1)))
    check("伪造大量来源后计数条数 <= 500", len(main._login_fails) <= 500, len(main._login_fails))
finally:
    main._LOGIN_GLOBAL_LIMIT = old_g
    main._LOGIN_IP_LIMIT = old_i

print("[5] 审计路径使用 scope path（不随 Host 改变）")
src = open(os.path.join(HERE, "main.py"), encoding="utf-8").read()
check("main.py 不再使用 request.url.path", "request.url.path" not in src)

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
