# -*- coding: utf-8 -*-
"""离线回归测试：本轮深度审计落地的数据层/媒体/新闻/嵌入/记忆/世界并发修复。

全部使用临时目录与假响应，不访问外网、不调用真实模型。
"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
from datetime import datetime, timedelta

sys.dont_write_bytecode = True
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

_BACKEND = os.path.dirname(os.path.abspath(__file__))
TEST_DATA = tempfile.mkdtemp(prefix="stories_audit_test_")
os.environ["STORIES_DATA_DIR"] = TEST_DATA
os.environ["STORIES_ALLOW_NO_AUTH"] = "1"
os.environ["STORIES_NO_WAKE_LOOP"] = "1"
sys.path.insert(0, _BACKEND)

import db  # noqa: E402
import ai  # noqa: E402
import main  # noqa: E402
import media  # noqa: E402
import news  # noqa: E402
import knowledge  # noqa: E402
import memory_kb  # noqa: E402
import mini_balance  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

try:
    import world  # 仅私有版独立模块；公开版 world 在 main.py 内联
except Exception:
    world = None

c = TestClient(main.app)
ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [OK] {name}" + (f" | {detail}" if detail else ""))
    else:
        fail += 1
        print(f"  [FAIL] {name}" + (f" | {detail}" if detail else ""))


db.init_db()

print("\n[1] db.recent_character_moments 只返回角色本人动态")
cid = db.create_character({"name": "小测", "fields": {}, "greeting": "嗨"})
db.add_moment("character", cid, "角色自己的动态A", [], source="manual")
db.add_moment("user", 0, "用户发的动态B", [], source="manual")
own_m = db.recent_character_moments(cid, 5)
check("recent_character_moments 存在且只含角色动态",
      len(own_m) == 1 and own_m[0]["content"] == "角色自己的动态A", str(own_m)[:80])

print("\n[2] take_script_pending_and_clear 并发原子性（不重复取、不重复退语音额度）")
for i in range(30):
    db.add_pending(cid, f"SEG{i:02d}", kind="script", ts=1000.0 + i)
for i in range(20):
    db.add_pending(cid, "语音", kind="voice", ts=2000.0 + i)
for i in range(5):
    db.add_pending(cid, "表情", kind="sticker", ts=3000.0 + i)

results = []
res_lock = threading.Lock()


def _taker():
    r = db.take_script_pending_and_clear(cid)
    with res_lock:
        results.append(r)


ths = [threading.Thread(target=_taker) for _ in range(10)]
for t in ths:
    t.start()
for t in ths:
    t.join(15)
all_text = "".join(x[0] for x in results)
total_voices = sum(x[1] for x in results)
missing_seg = [f"SEG{i:02d}" for i in range(30) if all_text.count(f"SEG{i:02d}") != 1]
left_pending = [p for p in db.get_all_pending(cid) if p["kind"] in ("script", "voice", "sticker")]
check("30 段 script 每段恰好被取出一次", not missing_seg and total_voices == 20,
      "bad=%s voices=%d" % (missing_seg[:3], total_voices))
check("并发取走后队列中无残留 script/voice/sticker", len(left_pending) == 0, str(len(left_pending)))

print("\n[3] 线程连接注册表：ident 复用不误关活跃连接、死线程连接可回收")
main_conn = db.get_conn()
thread_results = []


def _short_db_user():
    conn = db.get_conn()
    thread_results.append((threading.current_thread(), conn, conn.execute("SELECT 1").fetchone()[0]))


shs = [threading.Thread(target=_short_db_user) for _ in range(40)]
for t in shs:
    t.start()
for t in shs:
    t.join(10)
time.sleep(0.05)
reaped = db.reap_dead_conns()
alive_ok = True
for owner, conn, _ in thread_results:
    if owner.is_alive():
        try:
            conn.execute("SELECT 1").fetchone()
        except Exception:
            alive_ok = False
check("短线程全部正常查询并返回", len(thread_results) == 40 and all(x[2] == 1 for x in thread_results))
check("回收器回收死线程连接且不误伤活跃/主线程连接",
      reaped >= 1 and alive_ok and main_conn.execute("SELECT 1").fetchone()[0] == 1,
      "reaped=%d" % reaped)

print("\n[4] media.cleanup_generated：fail-closed 防误删 + 全路径引用匹配")
os.makedirs(media.PHOTO_DIR, exist_ok=True)
old_keep = os.path.join(media.PHOTO_DIR, "audit_keep_old.jpg")
old_del = os.path.join(media.PHOTO_DIR, "audit_orphan_old.jpg")
for p in (old_keep, old_del):
    with open(p, "wb") as f:
        f.write(b"\xff\xd8\xff\xe0audit")
    old_ts = time.time() - 40 * 86400
    os.utime(p, (old_ts, old_ts))
# 在 messages 中引用 old_keep（带 token query 也应能识别路径）
mid_ref = db.add_message(cid, "character", "photo", "图", media_url="/media/photos/audit_keep_old.jpg?token=abc")
removed1 = media.cleanup_generated(days=30)
check("正常清理：未引用旧文件被删、带 token 引用的旧文件保留",
      removed1 >= 1 and os.path.exists(old_keep) and not os.path.exists(old_del),
      "removed=%d" % removed1)

old_keep2 = os.path.join(media.PHOTO_DIR, "audit_keep_old2.jpg")
old_unref2 = os.path.join(media.PHOTO_DIR, "audit_unref2.jpg")
for p in (old_keep2, old_unref2):
    with open(p, "wb") as f:
        f.write(b"\xff\xd8\xff\xe0audit2")
    old_ts = time.time() - 40 * 86400
    os.utime(p, (old_ts, old_ts))
db.get_conn().execute("INSERT INTO favorites (name, kind, ext, size, url, created_at) VALUES (?,?,?,?,?,?)",
                      ("fav2", "image", ".jpg", 10, "/media/photos/audit_keep_old2.jpg", time.time()))
db.get_conn().commit()


class _BrokenConn:
    in_transaction = False

    def execute(self, *a, **k):
        raise RuntimeError("simulated reference query failure")


orig_get_conn = db.get_conn
db.get_conn = lambda: _BrokenConn()
try:
    r_broken = media.cleanup_generated(days=30)
finally:
    db.get_conn = orig_get_conn
check("引用查询抛异常时返回 0 且一个文件都不删",
      r_broken == 0 and os.path.exists(old_keep2) and os.path.exists(old_unref2))

print("\n[5] 新闻未入选候选预下载媒体清理 + empty_cats 统计")
news_dir = news.NEWS_DIR
nv_dir = news.NEWS_VIDEO_DIR
os.makedirs(nv_dir, exist_ok=True)
counter = {"i": 0}


def _fake_download_img(u, referer=""):
    counter["i"] += 1
    fn = f"audit_n_{counter['i']}.jpg"
    with open(os.path.join(news_dir, fn), "wb") as f:
        f.write(b"fakeimgdata1234")
    return "/media/news/" + fn


def _fake_download_vid(html, u):
    counter["i"] += 1
    fn = f"audit_v_{counter['i']}.mp4"
    with open(os.path.join(nv_dir, fn), "wb") as f:
        f.write(b"fakeviddata12345678")
    return "/media/news/videos/" + fn


orig_news_fns = (news.search_category, news.fetch_page, news.parse_page_meta, news.extract_article_text,
                 news.download_image, news.find_and_download_video, news._trusted, news._lang_ok, news._is_index_page)
news.search_category = lambda cat, hint, dd, max_uses=4: [
    {"title": f"{cat}标题{i}", "url": f"https://news.example.com/{cat}/{i}", "page_age": ""}
    for i in range(8)
]
news.fetch_page = lambda u: "<html>body</html>"
news.parse_page_meta = lambda u, h: {
    "title": "完整标题示例" + u[-5:], "image": "https://img.example.com/x.jpg",
    "description": "摘要", "published": "2026-12-31",
}
# 不同正文长度保证排序稳定选出前 per_category 个（i=0..1 正文最长/含视频）
news.extract_article_text = lambda h: "正文内容" * 150
news.download_image = _fake_download_img
news.find_and_download_video = _fake_download_vid
news._trusted = lambda u: True
news._lang_ok = lambda t, u: True
news._is_index_page = lambda u: False
db.set_settings({"news_clean_enabled": 0})
try:
    st_news = news.fetch_and_store(local_now=datetime(2026, 12, 31, 9, 0), per_category=2, days_keep=7)
finally:
    (news.search_category, news.fetch_page, news.parse_page_meta, news.extract_article_text,
     news.download_image, news.find_and_download_video, news._trusted, news._lang_ok, news._is_index_page) = orig_news_fns

remaining_files = set()
for d in (news_dir, nv_dir):
    for fn in os.listdir(d):
        if fn.startswith("audit_"):
            remaining_files.add(os.path.join(d, fn))
referenced_files = set()
for r in db.list_news_recent(days=30, limit=500):
    for u in (r.get("image"), r.get("video")):
        if u:
            p = media.media_fs_path(u)
            if p:
                referenced_files.add(p)
check("每类入库 Top2、落选候选媒体文件全部清理干净（无孤儿泄漏）",
      st_news["added"] == 2 * len(news.CATEGORIES) and remaining_files == referenced_files,
      "remaining=%d refs=%d added=%d" % (len(remaining_files), len(referenced_files), st_news["added"]))

print("\n[6] embedding 返回校验：数量不足拒绝、乱序按 index 对齐、空向量拒绝")
orig_urlopen = knowledge.urllib.request.urlopen


class _Resp:
    def __init__(self, obj):
        self._b = json.dumps(obj).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


try:
    knowledge.urllib.request.urlopen = lambda req, timeout=0: _Resp(
        {"data": [{"embedding": [1.0, 0.0]}, {"embedding": [2.0, 0.0]}]})
    short_res = knowledge._embed(["a", "b", "c"], timeout=2)
    knowledge.urllib.request.urlopen = lambda req, timeout=0: _Resp(
        {"data": [{"index": 1, "embedding": [20.0, 0.0]}, {"index": 0, "embedding": [10.0, 0.0]}]})
    shuf_res = knowledge._embed(["a", "b"], timeout=2)
    knowledge.urllib.request.urlopen = lambda req, timeout=0: _Resp(
        {"data": [{"embedding": []}]})
    empty_vec_res = knowledge._embed(["a"], timeout=2)
finally:
    knowledge.urllib.request.urlopen = orig_urlopen
check("返回数量少于请求数量 → 返回 None（不当成功）", short_res is None)
check("带 index 乱序 → 按 index 对齐顺序", shuf_res == [[10.0, 0.0], [20.0, 0.0]])
check("空向量 → 返回 None", empty_vec_res is None)

print("\n[7] memory_kb 批次数量防御 + 临时文件清理 + remove_mids")
cid_m = db.create_character({"name": "记忆甲", "fields": {}, "greeting": "嗨"})
for t in ["第一段出差计划安排", "第二段生日聚会准备", "第三段下周去爬山看海", "第四段学习计划调整"]:
    db.add_message(cid_m, "user", "text", t)
scope_m = memory_kb.scope_of_char(cid_m)
orig_embed_mem = knowledge._embed
orig_time_mem = memory_kb._time
fake_time = types.SimpleNamespace(time=time.time, sleep=lambda s: None,
                                  strftime=time.strftime, localtime=time.localtime)
try:
    memory_kb._time = fake_time
    knowledge._embed = lambda texts, timeout=0: [[0.1, 0.2, 0.3]]  # 永远只返回 1 条（短返回）
    st_short = memory_kb.index_scope(scope_m, cid=cid_m, respect_daily=False)
    wm_short = db.mem_index_get(scope_m)

    state_emb = {"call": 0}

    def _flaky_short_embed(texts, timeout=0):
        state_emb["call"] += 1
        if state_emb["call"] == 1:
            return [[0.1, 0.2]]  # 首次短返回，触发重试
        return [[0.1, 0.2, 0.3] for _ in texts]

    knowledge._embed = _flaky_short_embed
    st_retry = memory_kb.index_scope(scope_m, cid=cid_m, respect_daily=False)
    wm_retry = db.mem_index_get(scope_m)
finally:
    knowledge._embed = orig_embed_mem
    memory_kb._time = orig_time_mem

check("嵌入持续短返回时不推进水位、不漏消息", st_short["added"] == 0 and wm_short == 0,
      "added=%d wm=%d" % (st_short["added"], wm_short))
check("首次短返回重试成功后全部入库并推进水位", st_retry["added"] == 4 and wm_retry > 0,
      "added=%d wm=%d" % (st_retry["added"], wm_retry))

# remove_mids：保留 pin、删除非 pin
ent_m = memory_kb._load(scope_m)
items_m = list(ent_m["items"])
for it in items_m[:2]:
    it["pin"] = 1
memory_kb._save(scope_m, items_m)
mids_4 = [int(it["mid"]) for it in items_m]
rm_n = memory_kb.remove_mids(scope_m, mids_4, keep_pinned=True)
left_m = memory_kb._load(scope_m)["items"]
check("remove_mids 删除非 pin 记忆且保留 pin 记忆",
      rm_n == 2 and len(left_m) == 2 and all(int(x.get("pin") or 0) for x in left_m),
      "removed=%d left=%d" % (rm_n, len(left_m)))

# 过期临时文件在下次 _save 时清理；写失败时清理本次 tmp
vdir = os.path.dirname(memory_kb._path(scope_m))
stale_tmp = memory_kb._path(scope_m) + ".99999.88888.tmp"
with open(stale_tmp, "w") as f:
    f.write("stale")
old_t = time.time() - 7200
os.utime(stale_tmp, (old_t, old_t))
memory_kb._save(scope_m, items_m)
check("超过 1 小时的孤儿 .tmp 在保存时自动清理", not os.path.exists(stale_tmp))
memory_kb._save(scope_m, [{"bad": object()}])  # object 不可 JSON 序列化触发异常
left_tmp = [fn for fn in os.listdir(vdir) if fn.endswith(".tmp")]
check("_save 序列化失败时清理本次临时文件，不残留 .tmp", not left_tmp, str(left_tmp))

print("\n[8] 回溯同步清理已删消息的非 pin 记忆；reset/admin 清空与队列锁互斥")
cid_r = db.create_character({"name": "回溯甲", "fields": {}, "greeting": "开场白"})
m1 = db.add_message(cid_r, "user", "text", "第一句保留")
m2 = db.add_message(cid_r, "user", "text", "第二句回溯删除的秘密事项")
scope_r = memory_kb.scope_of_char(cid_r)
memory_kb._save(scope_r, [
    {"mid": m1, "cid": cid_r, "content": "第一句记忆", "ts": time.time(), "pin": 0, "vec_b64": memory_kb._vec_pack([0.1, 0.2])},
    {"mid": m2, "cid": cid_r, "content": "第二句秘密记忆", "ts": time.time(), "pin": 0, "vec_b64": memory_kb._vec_pack([0.1, 0.2])},
])
db.mem_index_set(scope_r, m1)  # 标记水位：防止后台索引线程把仍保留的 m1 重复索引进来干扰断言
rw = c.post("/api/chat/rewind", json={"character_id": cid_r, "msg_id": m1}, headers={"X-App-Token": main.APP_TOKEN}).json()
left_r = memory_kb._load(scope_r)["items"]
check("回溯接口清理被回溯消息的记忆，保留目标消息记忆",
      rw.get("ok") is not False and len(left_r) == 1 and int(left_r[0]["mid"]) == m1,
      "rw=%s left=%d" % (rw.get("ok"), len(left_r)))

# 队列锁被占：chat_reset 返回 ok=False，admin clear 返回 409，消息不被清空（假锁立即失败，不空等 20s）
class _BusyLock:
    def acquire(self, timeout=-1):
        return False

    def release(self):
        pass


orig_lock_fn = main._proc_lock_for
main._proc_lock_for = lambda cid: _BusyLock()
try:
    r_rst_busy = c.post("/api/chat/reset", json={"id": cid_r}, headers={"X-App-Token": main.APP_TOKEN})
    r_clr_busy = c.post("/admin/api/messages/clear", json={"id": cid_r}, headers={"X-Admin-Token": main.ADMIN_TOKEN})
finally:
    main._proc_lock_for = orig_lock_fn
check("生成中重置对话被拒绝（409）且消息仍在",
      r_rst_busy.status_code == 409 and r_clr_busy.status_code == 409
      and db.get_message(m1) is not None,
      "reset=%s clear=%s" % (r_rst_busy.status_code, r_clr_busy.status_code))

r_rst_ok = c.post("/api/chat/reset", json={"id": cid_r}, headers={"X-App-Token": main.APP_TOKEN}).json()
check("锁释放后重置成功且清空向量记忆范围",
      r_rst_ok.get("ok") is True and not memory_kb._load(scope_r)["items"])

print("\n[9] 官方 DeepSeek Key 过滤：中转 Key 不发给 api.deepseek.com")
orig_keys = ai._deepseek_keys
orig_sg = ai.secrets_cfg.get
orig_mb_sg = mini_balance.secrets_cfg.get
orig_mb_open = mini_balance.urllib.request.urlopen


class _BalResp:
    def __init__(self):
        self._b = json.dumps({"is_available": True, "balance_infos": [{"total_balance": "12.5"}]}).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


try:
    ai._deepseek_keys = lambda: ["relay-secret-key", "official-secret-key"]
    bases_map = {"DEEPSEEK_BASES": "https://relay.example.com/v1,https://api.deepseek.com/v1"}

    def _sg_wrap(k, default=""):
        if k in bases_map:
            return bases_map[k]
        return orig_sg(k, default)

    def _mb_sg_wrap(k, default=""):
        if k in bases_map:
            return bases_map[k]
        if k == "DEEPSEEK_API_KEYS":
            return "relay-secret-key,official-secret-key"
        if k == "DEEPSEEK_API_KEY":
            return "relay-secret-key"
        return orig_mb_sg(k, default)

    ai.secrets_cfg.get = _sg_wrap
    mini_balance.secrets_cfg.get = _mb_sg_wrap
    tool_key = ai._deepseek_tool_key()

    bal_urls = []

    def _fake_bal_open(req, timeout=0):
        bal_urls.append((req.full_url, req.headers.get("Authorization")))

        # 依据 Authorization 区分：只有官方 key 允许查询成功
        if "official-secret-key" in str(req.headers.get("Authorization")):
            return _BalResp()
        raise RuntimeError("relay key leaked!")

    mini_balance.urllib.request.urlopen = _fake_bal_open
    bal_res = mini_balance.deepseek_balance()
finally:
    ai._deepseek_keys = orig_keys
    ai.secrets_cfg.get = orig_sg
    mini_balance.secrets_cfg.get = orig_mb_sg
    mini_balance.urllib.request.urlopen = orig_mb_open

check("工具搜索选用官方 Key 而非第一把中转 Key", tool_key == "official-secret-key", tool_key)
check("余额查询跳过中转 Key 且绝不把中转 Key 发往官方域名",
      bal_res.get("ok") is True and bal_urls and all("official-secret-key" in (h or "") for _, h in bal_urls),
      str(bal_urls))

if world is not None:
    print("\n[10] 周末日程生成：非阻塞并发名额、线程失败回滚、30 分钟失败冷却与窗口限制")
    far_past = "2020-01-04"  # 周六
    check("历史远古周末不触发自动生成", not world._weekend_autogen_allowed(far_past))
    check("远期未来周末不触发生成窗口", not world._weekend_autogen_allowed("2030-01-05"))

    orig_gen_day = world._generate_weekend_day
    orig_thread = world.threading.Thread
    now_w = datetime.now(world.TZ)
    sat = now_w + timedelta(days=(5 - now_w.weekday()))  # 本周六（保证是周六且落在自动窗口内）
    test_date = sat.strftime("%Y-%m-%d")

    try:
        # 占满信号量：不应创建线程也不应残留 _gen_inflight
        world._gen_inflight.clear()
        world._gen_failed.clear()
        world._gen_sem.acquire()
        world._gen_sem.acquire()
        try:
            r_full = world.ensure_weekend_async(cid, test_date)
        finally:
            world._gen_sem.release()
            world._gen_sem.release()
        check("并发名额满时直接返回且不堆积阻塞线程", r_full is False and len(world._gen_inflight) == 0)

        # Thread.start 抛异常 → 回滚 _gen_inflight 并归还信号量
        class _BadThread:
            def __init__(self, *a, **k):
                pass

            def start(self):
                raise RuntimeError("can't start new thread")

        world.threading.Thread = _BadThread
        r_badth = world.ensure_weekend_async(cid, test_date)
        world.threading.Thread = orig_thread
        check("Thread.start 失败回滚 inflight 与信号量，不卡死该日期",
              r_badth is False and all(k != (cid, test_date) for k in world._gen_inflight)
              and world._gen_sem.acquire(blocking=False))
        world._gen_inflight.clear()
        world._gen_failed.clear()

        # 生成返回 False → 进入冷却（不重复立即重试），冷却到期后允许再次触发
        world._generate_weekend_day = lambda c, d: False
        r1 = world.ensure_weekend_async(cid, test_date)
        for _ in range(30):
            if (cid, test_date) not in world._gen_inflight:
                break
            time.sleep(0.05)
        in_cd = (cid, test_date) in world._gen_failed
        r_immediate = world.ensure_weekend_async(cid, test_date)
        with world._gen_lock:
            world._gen_failed[(cid, test_date)] = time.time() - 1
        world._generate_weekend_day = lambda c, d: True
        r_after_cd = world.ensure_weekend_async(cid, test_date)
        for _ in range(30):
            if (cid, test_date) not in world._gen_inflight:
                break
            time.sleep(0.05)
        check("失败后进入冷却防重刷，冷却到期后可重试成功",
              r1 is True and in_cd and r_immediate is False and r_after_cd is True)
    finally:
        world._generate_weekend_day = orig_gen_day
        world.threading.Thread = orig_thread
        world._gen_inflight.clear()
        world._gen_failed.clear()
        while world._gen_sem._value < 2:
            world._gen_sem.release()
        while world._gen_sem._value > 2:
            world._gen_sem.acquire(blocking=False)

print("\n" + "=" * 60)
print("结果：%d 通过，%d 失败" % (ok, fail))


def _cleanup():
    try:
        for t in list(getattr(memory_kb, "_flush_timer", {}).values()):
            try:
                t.cancel()
            except Exception:
                pass
    except Exception:
        pass
    try:
        with db._conn_reg_lock:
            conns = [conn for _, conn in list(db._conn_registry.values())]
            db._conn_registry.clear()
        for conn in conns:
            try:
                conn.close()
            except Exception:
                pass
    except Exception:
        pass
    try:
        import logging
        lg = logging.getLogger("stories")
        for h in list(lg.handlers):
            try:
                h.close()
            except Exception:
                pass
            lg.removeHandler(h)
    except Exception:
        pass
    shutil.rmtree(TEST_DATA, ignore_errors=True)


_cleanup()
sys.exit(0 if fail == 0 else 1)
