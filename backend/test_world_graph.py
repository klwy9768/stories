# -*- coding: utf-8 -*-
"""点线世界回归测试（不调用网络）。"""
import io
import json
import os
import shutil
import sys
import time
import datetime

sys.dont_write_bytecode = True
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

_HERE = os.path.dirname(os.path.abspath(__file__))
TEST_DATA = os.path.join(_HERE, "_test_world_graph")
if os.path.exists(TEST_DATA):
    shutil.rmtree(TEST_DATA)
os.environ["STORIES_DATA_DIR"] = TEST_DATA
os.environ["STORIES_ALLOW_NO_AUTH"] = "1"
os.environ["STORIES_NO_WAKE_LOOP"] = "1"
sys.path.insert(0, _HERE)

import db          # noqa: E402
import world_graph  # noqa: E402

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


db.init_db()
cid = db.create_character({"name": "点线测试", "fields": {}, "greeting": "嗨"})

print("\n[1] 默认位置与图")
st = world_graph.debug_state(cid)
check("默认在家", st["node"] == "apartment" and st["mode"] == "idle", str(st))
check("默认位置文案用「家」", "家" in st.get("text", "") and "公寓" not in st.get("text", ""), st.get("text"))
check("地点显示名为家", world_graph.NODES["apartment"]["name"] == "家")
legs, total = world_graph.route_from_point(-6, 4, "cafe")
check("家→咖啡店有路线", bool(legs) and total > 0, "total=%.1f" % total)
check("路线是连续的（首尾相接）",
      all(abs(legs[i][2] - legs[i + 1][0]) < 1e-6 and abs(legs[i][3] - legs[i + 1][1]) < 1e-6
          for i in range(len(legs) - 1)), str(legs))

print("\n[2] 开始移动 / 注入文案")
now = time.time()
ok_move = world_graph.begin_move(cid, "cafe", now)
check("出发成功", ok_move, "")
st = world_graph.debug_state(cid)
check("状态为 moving", st["mode"] == "moving" and st["dest"] == "cafe", str(st))
check("文案包含前往", "前往" in st["text"] and "咖啡店" in st["text"], st["text"])

print("\n[3] 移动中改道（从当前位置）")
world_graph.set_plan(cid, "park", 0)
st2 = world_graph.debug_state(cid)
check("改道后仍 moving", st2["mode"] == "moving" and st2["dest"] == "park", str(st2))
check("改道文案指向公园", "公园" in st2["text"], st2["text"])
check("改道后坐标仍是连续点", isinstance(st2["x"], float), str(st2["x"]))

print("\n[4] 到达")
arrive = float(world_graph._row(cid)["arrive_ts"]) + 1
world_graph.tick(arrive)
st3 = world_graph.debug_state(cid)
check("到点回到 idle", st3["mode"] == "idle", str(st3))
check("到达目的地", st3["node"] == "park", str(st3))

print("\n[5] 计划（N 分钟后出发）")
world_graph.set_plan(cid, "cafe", 5)
st4 = world_graph.debug_state(cid)
check("计划已记录", st4["plan_dest"] == "cafe" and st4["plan_in_min"] >= 4, str(st4))
check("文案包含打算", "打算" in st4["text"], st4["text"])
world_graph.tick(time.time() + 6 * 60)
st5 = world_graph.debug_state(cid)
check("到点自动出发", st5["mode"] == "moving" and st5["dest"] == "cafe", str(st5))
world_graph.tick(float(world_graph._row(cid)["arrive_ts"]) + 1)
check("再次到达", world_graph.debug_state(cid)["node"] == "cafe")

print("\n[6] LLM 判定（假模型）")
_orig = world_graph._zen_chat
calls = {"n": 0}


def fake_ok(messages, timeout=60, max_tokens=1600):
    calls["n"] += 1
    return '{"go": true, "to": "library", "after_min": 0, "reason": "去看书"}', None


world_graph._zen_chat = fake_ok
r = world_graph.judge(cid)
check("判定返回 go", r.get("go") is True and r.get("to") == "library", str(r))
world_graph.set_plan(cid, r["to"], r.get("after_min", 0), r.get("reason", ""))
check("判定后开始移动", world_graph.debug_state(cid)["dest"] == "library")
world_graph.tick(float(world_graph._row(cid)["arrive_ts"]) + 1)

print("\n[7] 非法地点会重试，最终放弃")
calls["n"] = 0


def fake_bad(messages, timeout=60, max_tokens=1600):
    calls["n"] += 1
    return '{"go": true, "to": "moon_base", "after_min": 1}', None


world_graph._zen_chat = fake_bad
r2 = world_graph.judge(cid)
check("非法地点判定为空", r2 == {}, str(r2))
check("重试了 3 次", calls["n"] == 3, "calls=%d" % calls["n"])

world_graph._zen_chat = _orig

print("\n[8] go=false 不移动")
calls["n"] = 0


def fake_no(messages, timeout=60, max_tokens=1600):
    calls["n"] += 1
    return '{"go": false, "reason": "想睡觉"}', None


world_graph._zen_chat = fake_no
r3 = world_graph.judge(cid)
check("go=false", r3.get("go") is False, str(r3))
check("不产生计划", not world_graph._row(cid).get("plan_dest"))
world_graph._zen_chat = _orig

print("\n[9] 移动中段改道（从半路出发）")
world_graph.begin_move(cid, "cafe")
row = world_graph._row(cid)
total_sec = float(row["arrive_ts"]) - float(row["depart_ts"])
now0 = time.time()
db.save_position(cid, depart_ts=now0 - total_sec * 0.5, arrive_ts=now0 + total_sec * 0.5)
world_graph.set_plan(cid, "park", 0)
st6 = world_graph.debug_state(cid)
check("半路改道仍然 moving", st6["mode"] == "moving" and st6["dest"] == "park", str(st6))
check("半路改道文案说明从半路", "半路" in st6["text"] and "公园" in st6["text"], st6["text"])
world_graph.tick(float(world_graph._row(cid)["arrive_ts"]) + 1)

print("\n[10] 判定提示词使用业务时区（UTC+8）")
captured = {}


def fake_cap(messages, timeout=60, max_tokens=1600):
    captured["p"] = messages[-1]["content"]
    return '{"go": false, "reason": "测试"}', None


world_graph._zen_chat = fake_cap
world_graph.judge(cid)
_now8 = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
want = _now8.strftime("%Y-%m-%d %H:")
check("提示词含本地日期与小时", want in captured.get("p", ""), want)
check("提示词含全部地点", "夜市(night_market)" in captured.get("p", "") and "家(apartment)" in captured.get("p", ""), "缺少地点列表")
world_graph._zen_chat = _orig

print("\n[11] 非法计划会被清理，不会每 30 秒重试")
db.save_position(cid, plan_dest="moon_base", plan_ts=time.time() - 1)
world_graph.tick(time.time())
check("非法计划已清除", not world_graph._row(cid).get("plan_dest"), str(world_graph._row(cid)))

print("\n[12] 没有新对话时也会按间隔重新判定")
now2 = time.time()
cfg2 = {"idle": 300, "rejudge": 1800}
row_ok = {"mode": "idle", "plan_dest": "", "last_judge_ts": now2 - 1801}
row_recent = {"mode": "idle", "plan_dest": "", "last_judge_ts": now2 - 100}
row_moving = {"mode": "moving", "plan_dest": "", "last_judge_ts": 0}
row_plan = {"mode": "idle", "plan_dest": "cafe", "last_judge_ts": 0}
check("隔了 30 分钟 → 会再判", world_graph._should_judge(row_ok, now2, cfg2, now2 - 3600))
check("刚判过 100 秒 → 不判", not world_graph._should_judge(row_recent, now2, cfg2, now2 - 3600))
check("移动中 → 不判", not world_graph._should_judge(row_moving, now2, cfg2, now2 - 3600))
check("有待执行计划 → 不判", not world_graph._should_judge(row_plan, now2, cfg2, now2 - 3600))
check("刚聊完 1 分钟 → 不判", not world_graph._should_judge(row_ok, now2, cfg2, now2 - 60))

print("\n[13] 位置日志表")
logs = db.list_position_logs(cid, 100)
events = {x.get("event") for x in logs}
check("记录了出发/到达", "depart" in events and "arrive" in events, str(events))
check("每条日志有 cid 与时间", all(int(x.get("cid") or 0) == cid and float(x.get("ts") or 0) > 0
                                for x in logs), str(logs[:1]))

print("\n[14] 地点写法归一（模型可能回中文名/带括号）")
for raw, want in [("cafe", "cafe"), ("咖啡店", "cafe"), ("咖啡店(cafe)", "cafe"),
                  ("Park", "park"), ("公园（park）", "park"), (" 街 道 ", "street"),
                  ("家", "apartment"), ("公寓", "apartment"), ("公寓(apartment)", "apartment"),
                  ("moon_base", ""), ("", "")]:
    got = world_graph.normalize_dest(raw)
    check("归一 %r -> %r" % (raw, want), got == want, got)

print("\n[15] 判定触发的信号量不会泄漏")
db.save_position(cid, mode="idle", node="park", plan_dest="", plan_ts=0,
                 depart_ts=0, arrive_ts=0, route_json="", dest="")
_orig_save = db.save_position
_orig_value = world_graph._judge_sem._value
try:
    def _boom(*a, **k):
        raise RuntimeError("simulated sqlite busy")
    db.save_position = _boom
    ok_req = world_graph.request_judge(cid, manual=True)
finally:
    db.save_position = _orig_save
check("写库失败时不返回成功", ok_req is False)
check("写库失败后信号量已归还", world_graph._judge_sem._value == _orig_value,
      "%d -> %d" % (_orig_value, world_graph._judge_sem._value))
check("写库失败后不在 _judging 里", cid not in world_graph._judging)

print("\n[16] 移动文案不再出现“0 分钟”")
db.save_position(cid, mode="moving", node="park", dest="street",
                 route_json=json.dumps([[0, 0, 10, 0, 10.0]]),
                 depart_ts=time.time() - 20, arrive_ts=time.time() + 580,
                 plan_dest="", plan_ts=0)
_db_txt = world_graph.position_text(cid)
check("显示“不到 1 分钟”", "已经走了 0 分钟" not in _db_txt and "不到 1 分钟" in _db_txt, _db_txt)

print("\n" + "=" * 60)
print("结果：%d 通过，%d 失败" % (ok, fail))

try:
    db.get_conn().close()
except Exception:
    pass
try:
    if os.path.exists(TEST_DATA):
        shutil.rmtree(TEST_DATA)
except Exception:
    pass

sys.exit(0 if fail == 0 else 1)
