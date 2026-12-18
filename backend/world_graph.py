# -*- coding: utf-8 -*-
"""点线世界：地点图 + 角色位置状态 + 对话计划 + 移动推进 + 上下文注入。

设计要点：
- 世界只有「点」和「线」，不渲染；位置/移动进度只注入聊天上下文。
- 移动支持从当前位置立即改道（含抄近路）：位置是连续坐标，不是"在某个点"。
- 状态落库（char_position），tick 推进；重启不丢。
- 对话空闲后由 LLM 判断"想去哪、多久后出发"；失败重试，仍失败则不动。
"""
import json
import math
import os
import re
import threading
import time as _time
import urllib.request

import db
import logger

try:
    import secrets_cfg
except Exception:  # pragma: no cover
    secrets_cfg = None


def _log(msg: str, level: str = "INFO"):
    try:
        logger.log(msg, level=level)
    except Exception:
        pass


# ============ 地点（坐标单位 = 步行分钟）============

NODES = {
    "street": {"name": "街道", "x": 0, "y": 0},
    "apartment": {"name": "家", "x": -6, "y": 4},
    "school": {"name": "学校", "x": 10, "y": 8},
    "cafe": {"name": "咖啡店", "x": 4, "y": -4},
    "park": {"name": "公园", "x": -8, "y": -6},
    "convenience": {"name": "便利店", "x": 2, "y": -8},
    "library": {"name": "图书馆", "x": 8, "y": 2},
    "cinema": {"name": "电影院", "x": 6, "y": -6},
    "mall": {"name": "商场", "x": 12, "y": -2},
    "gym": {"name": "健身房", "x": -4, "y": -8},
    "hospital": {"name": "医院", "x": 14, "y": 6},
    "riverside": {"name": "河边", "x": -12, "y": -2},
    "night_market": {"name": "夜市", "x": 0, "y": 10},
    "station": {"name": "车站", "x": 0, "y": -10},
}

EDGES = [
    ("street", "apartment"), ("street", "school"), ("street", "cafe"),
    ("street", "park"), ("street", "convenience"), ("street", "library"),
    ("street", "cinema"), ("street", "mall"), ("street", "gym"),
    ("street", "hospital"), ("street", "riverside"), ("street", "night_market"),
    ("street", "station"),
    # 捷径
    ("apartment", "park"), ("cafe", "cinema"), ("school", "library"),
    ("mall", "cinema"), ("riverside", "park"), ("convenience", "gym"),
    ("night_market", "school"),
]

# 地点名 → id（模型有时回中文名或 "咖啡店(cafe)"，统一归一，避免白白耗掉 3 次重试）
_NAME_TO_ID = {v["name"]: k for k, v in NODES.items()}
# 旧称兼容：历史对话/外部调用里仍有「公寓」，统一映射到 apartment（显示名已改为「家」）
_LEGACY_NAME_TO_ID = {"公寓": "apartment"}


def normalize_dest(raw) -> str:
    """把模型/接口给的地点写法归一成地点 id；无法识别返回空串。"""
    s = str(raw or "").strip()
    if not s:
        return ""
    low = re.sub(r"\s+", "", s).lower()
    if low in NODES:
        return low
    for table in (_NAME_TO_ID, _LEGACY_NAME_TO_ID):
        for name, nid in table.items():
            if name and (name in s or name in low):
                return nid
    for tok in re.findall(r"[a-z_]{2,}", low):
        if tok in NODES:
            return tok
    return ""

SPEED = 1.0          # 1 坐标单位 = 1 分钟步行
MIN_LEG = 1.0        # 单段最短 1 分钟
IDLE_JUDGE_SECS = 300   # 空闲 5 分钟判定一次
REJUDGE_SECS = 1800     # 没有新对话时，至少隔 30 分钟再判定一次（让角色自己也会出门）


def _cfg() -> dict:
    """可调参数（管理页 settings 可覆盖，无需重建镜像）。"""
    try:
        s = db.get_settings()
    except Exception:
        s = {}

    def _i(k, d, lo, hi):
        try:
            return max(lo, min(int(float(s.get(k, d))), hi))
        except Exception:
            return d

    idle = _i("travel_idle_secs", IDLE_JUDGE_SECS, 60, 86400)
    rejudge = _i("travel_rejudge_secs", REJUDGE_SECS, idle, 7 * 86400)
    return {"idle": idle, "rejudge": rejudge}


def _should_judge(row: dict, now: float, cfg: dict, last_msg: float) -> bool:
    """是否该给这个角色跑一次判定。

    - 必须在静止、没有待执行计划
    - 距最后一条消息 >= idle（对话结束后）
    - 距上次判定 >= rejudge（没有新对话也会隔一段时间再决定）
    """
    if (row.get("mode") or "idle") != "idle":
        return False
    if row.get("plan_dest"):
        return False
    if not last_msg or (now - last_msg) < cfg["idle"]:
        return False
    last_judge = float(row.get("last_judge_ts") or 0)
    if last_judge and (now - last_judge) < cfg["rejudge"]:
        return False
    return True


def _dist_xy(ax, ay, bx, by) -> float:
    return math.hypot(ax - bx, ay - by)


def _adj():
    adj = {k: [] for k in NODES}
    for a, b in EDGES:
        w = max(MIN_LEG, _dist_xy(NODES[a]["x"], NODES[a]["y"], NODES[b]["x"], NODES[b]["y"]) / SPEED)
        adj[a].append((b, w))
        adj[b].append((a, w))
    return adj


ADJ = _adj()


def _dijkstra(src: str, dst: str):
    """返回 (节点列表, 分钟)；不可达返回 (None, inf)。"""
    if src not in NODES or dst not in NODES:
        return None, float("inf")
    if src == dst:
        return [src], 0.0
    dist = {src: 0.0}
    prev = {}
    done = set()
    while True:
        cur, best = None, float("inf")
        for n, d in dist.items():
            if n not in done and d < best:
                cur, best = n, d
        if cur is None:
            return None, float("inf")
        if cur == dst:
            break
        done.add(cur)
        for nb, w in ADJ[cur]:
            nd = best + w
            if nd < dist.get(nb, float("inf")):
                dist[nb] = nd
                prev[nb] = cur
    path = [dst]
    while path[-1] != src:
        path.append(prev[path[-1]])
    path.reverse()
    return path, dist[dst]


def _legs_of_path(path: list):
    legs = []
    for a, b in zip(path, path[1:]):
        w = max(MIN_LEG, _dist_xy(NODES[a]["x"], NODES[a]["y"], NODES[b]["x"], NODES[b]["y"]) / SPEED)
        legs.append([NODES[a]["x"], NODES[a]["y"], NODES[b]["x"], NODES[b]["y"], w])
    return legs


def route_from_point(px: float, py: float, dest: str):
    """从任意坐标到 dest：比较"直线抄近路"和"经图中各点"两种走法，取总时间更短的。

    返回 (legs, total_minutes)；dest 非法返回 (None, inf)。
    """
    if dest not in NODES:
        return None, float("inf")
    nx, ny = NODES[dest]["x"], NODES[dest]["y"]
    direct_min = max(MIN_LEG, _dist_xy(px, py, nx, ny) / SPEED)
    best_legs = [[px, py, nx, ny, direct_min]]
    best_total = direct_min

    for n in NODES:
        if n == dest:
            continue
        sx, sy = NODES[n]["x"], NODES[n]["y"]
        seg_min = max(MIN_LEG, _dist_xy(px, py, sx, sy) / SPEED)
        path, mins = _dijkstra(n, dest)
        if not path:
            continue
        total = seg_min + mins
        if total < best_total - 1e-9:
            legs = [[px, py, sx, sy, seg_min]] + _legs_of_path(path)
            best_legs, best_total = legs, total
    return best_legs, best_total


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _route_total(legs: list) -> float:
    return sum(float(x[4]) for x in (legs or []))


def _point_at(row: dict, now: float):
    """根据 state 计算当前坐标与进度。返回 dict: x,y,elapsed,total,remain,progress。"""
    legs = []
    try:
        legs = json.loads(row.get("route_json") or "[]")
    except Exception:
        legs = []
    if not legs:
        n = NODES.get(row.get("node") or "apartment") or NODES["apartment"]
        return {"x": n["x"], "y": n["y"], "elapsed": 0.0, "total": 0.0,
                "remain": 0.0, "progress": 0.0}
    total = max(0.001, _route_total(legs))
    elapsed = _clamp((now - float(row.get("depart_ts") or now)) / 60.0, 0.0, total)
    remain = max(0.0, total - elapsed)
    left = elapsed
    for x1, y1, x2, y2, m in legs:
        m = max(0.001, float(m))
        if left <= m:
            f = _clamp(left / m, 0.0, 1.0)
            return {"x": x1 + (x2 - x1) * f, "y": y1 + (y2 - y1) * f,
                    "elapsed": elapsed, "total": total, "remain": remain,
                    "progress": elapsed / total}
        left -= m
    x1, y1, x2, y2, _m = legs[-1]
    return {"x": x2, "y": y2, "elapsed": elapsed, "total": total,
            "remain": 0.0, "progress": 1.0}


def _row(cid: int) -> dict:
    row = db.get_position(cid)
    if not row:
        row = db.save_position(cid, mode="idle", node="apartment",
                               x=NODES["apartment"]["x"], y=NODES["apartment"]["y"])
    return row


def _place_name(node: str) -> str:
    return (NODES.get(node) or {}).get("name") or node or "某处"


# ============ 状态推进 ============

_judging = set()
_judge_lock = threading.Lock()
_judge_sem = threading.Semaphore(2)   # 同时最多 2 个判定请求，避免一上线 6 个角色一起打模型
_judge_cooldown = {}                  # cid -> 上次触发判定的时间（防手动/重复触发）

# 每个角色的状态锁：tick/改道/下计划并发时串行，避免"到达"覆盖"改道"
_state_locks = {}
_state_locks_guard = threading.Lock()


def _state_lock(cid: int):
    with _state_locks_guard:
        lk = _state_locks.get(int(cid))
        if lk is None:
            lk = threading.RLock()
            _state_locks[int(cid)] = lk
        return lk


def tick(now: float = None) -> int:
    """推进所有角色：到达判定 + 到点出发。返回处理条数。"""
    now = float(now or _time.time())
    n = 0
    for snap in db.list_positions():
        cid = int(snap["cid"])
        try:
            with _state_lock(cid):
                row = db.get_position(cid)
                if not row:
                    # 角色/位置行已被删除（快照之后发生）：跳过，避免把它又写回来
                    continue
                mode = row.get("mode") or "idle"
                if mode == "moving" and float(row.get("arrive_ts") or 0) <= now:
                    dest = row.get("dest") or row.get("node") or "apartment"
                    if dest not in NODES:
                        dest = row.get("node") if row.get("node") in NODES else "apartment"
                    db.save_position(cid, mode="idle", node=dest,
                                     x=NODES[dest]["x"], y=NODES[dest]["y"],
                                     route_json="", dest="", depart_ts=0, arrive_ts=0)
                    db.add_position_log(cid, "arrive", "", dest, "")
                    _log("[travel] cid=%d 到达 %s" % (cid, _place_name(dest)))
                    n += 1
                    continue
                raw_plan = row.get("plan_dest") or ""
                plan_dest = normalize_dest(raw_plan)
                plan_ts = float(row.get("plan_ts") or 0)
                if raw_plan and not plan_dest:
                    # 计划里的地点已无法识别（历史脏数据/改名）：直接清掉，避免永远卡住
                    db.save_position(cid, plan_dest="", plan_ts=0)
                    _log("[travel] cid=%d 计划地点无效，已清除: %s" % (cid, raw_plan), level="WARNING")
                    continue
                if plan_dest and plan_ts and plan_ts <= now:
                    if not begin_move(cid, plan_dest, now):
                        # 目的地非法/路线失败：清掉计划，避免每 30 秒重试一次
                        db.save_position(cid, plan_dest="", plan_ts=0)
                        _log("[travel] cid=%d 计划无效，已清除: %s" % (cid, plan_dest), level="WARNING")
                        continue
                    n += 1
        except Exception as e:
            _log("[travel] tick 异常 cid=%s: %s" % (cid, e), level="WARNING")
    return n


def begin_move(cid: int, dest: str, now: float = None) -> bool:
    """从当前所在位置（静止或在路上）立刻出发去 dest；非法目的地返回 False。"""
    dest = normalize_dest(dest)
    if not dest:
        return False
    now = float(now or _time.time())
    with _state_lock(cid):
        row = _row(cid)
        was_moving = (row.get("mode") or "idle") == "moving"
        p = _point_at(row, now)
        if not was_moving and (row.get("node") or "") == dest:
            # 已经在那儿
            db.save_position(cid, plan_dest="", plan_ts=0)
            db.add_position_log(cid, "stay", row.get("node") or "", dest, "已经在该地点")
            return True
        legs, total = route_from_point(p["x"], p["y"], dest)
        if not legs:
            return False
        total = max(MIN_LEG, float(total))
        db.save_position(cid, mode="moving", dest=dest,
                         route_json=json.dumps(legs, ensure_ascii=False),
                         depart_ts=now, arrive_ts=now + total * 60.0,
                         plan_dest="", plan_ts=0)
        src = "半路" if was_moving else (row.get("node") or "")
        db.add_position_log(cid, "reroute" if was_moving else "depart",
                            src, dest, "约 %.1f 分钟" % total)
        _log("[travel] cid=%d %s -> %s（约 %.0f 分钟）"
             % (cid, "改道" if was_moving else "出发", _place_name(dest), total))
        return True


def set_plan(cid: int, dest: str, after_min: int = 0, reason: str = "") -> bool:
    """设定计划：after_min<=0 立刻走；否则到点走。移动中会基于当前位置改道。"""
    dest = normalize_dest(dest)
    if not dest:
        return False
    after_min = int(_clamp(int(after_min or 0), 0, 720))
    now = _time.time()
    with _state_lock(cid):
        if after_min <= 0:
            ok = begin_move(cid, dest, now)
            if ok and reason:
                _log("[travel] cid=%d 计划(立即) %s：%s" % (cid, _place_name(dest), reason[:60]))
            return ok
        db.save_position(cid, plan_dest=dest, plan_ts=now + after_min * 60.0)
        row = _row(cid)
        db.add_position_log(cid, "plan", row.get("node") or "", dest,
                            "%d 分钟后：%s" % (after_min, (reason or "")[:80]))
        _log("[travel] cid=%d 计划 %d 分钟后去 %s：%s"
             % (cid, after_min, _place_name(dest), (reason or "")[:60]))
        return True


# ============ 上下文注入 ============

def position_text(cid: int) -> str:
    """给聊天提示词的位置描述：在哪儿 / 在路上（从哪到哪、进度、剩余）。"""
    if not cid:
        return ""
    try:
        row = _row(cid)
    except Exception:
        return ""
    now = _time.time()
    mode = row.get("mode") or "idle"
    if mode == "moving":
        p = _point_at(row, now)
        dest = row.get("dest") or ""
        # 起点：取路线第一段的起点坐标；如果在半路改道，说明"从半路"而不是编一个地名
        src_name = "某处"
        mid_start = False
        try:
            legs = json.loads(row.get("route_json") or "[]")
            if legs:
                x1, y1 = float(legs[0][0]), float(legs[0][1])
                near = min(NODES.values(), key=lambda n: _dist_xy(x1, y1, n["x"], n["y"]))
                mid_start = _dist_xy(x1, y1, near["x"], near["y"]) > 0.05
                src_name = near["name"]
        except Exception:
            pass
        pct = int(round(p["progress"] * 100))
        remain = p["remain"]
        elapsed_txt = "不到 1 分钟" if p["elapsed"] < 1 else "%d 分钟" % int(p["elapsed"])
        tail = "马上就到" if remain < 0.6 else ("大概还有 %d 分钟到" % max(1, int(round(remain))))
        if mid_start:
            return ("你刚在半路改了道，现在正前往「%s」，%s。"
                    % (_place_name(dest), tail))
        return ("你现在正从「%s」前往「%s」，已经走了 %s（约 %d%%），%s。"
                % (src_name, _place_name(dest), elapsed_txt, pct, tail))
    s = "你现在在「%s」。" % _place_name(row.get("node") or "apartment")
    plan_dest = row.get("plan_dest") or ""
    plan_ts = float(row.get("plan_ts") or 0)
    if plan_dest and plan_ts > now:
        s += "你打算 %d 分钟后出门去「%s」。" % (max(1, int((plan_ts - now) / 60)), _place_name(plan_dest))
    return s


def graph_state(cid: int):
    """给其它模块用：有点线状态就返回字典（mode/node/dest/text），没有位置行返回 None。"""
    try:
        row = db.get_position(int(cid))
    except Exception:
        return None
    if not row:
        return None
    return {
        "cid": int(cid),
        "mode": row.get("mode") or "idle",
        "node": row.get("node") or "",
        "node_name": _place_name(row.get("node") or ""),
        "dest": row.get("dest") or "",
        "dest_name": _place_name(row.get("dest") or ""),
        "text": position_text(int(cid)),
    }


def debug_state(cid: int) -> dict:
    row = _row(cid)
    now = _time.time()
    p = _point_at(row, now)
    return {
        "cid": int(cid),
        "mode": row.get("mode") or "idle",
        "node": row.get("node") or "",
        "node_name": _place_name(row.get("node") or ""),
        "dest": row.get("dest") or "",
        "dest_name": _place_name(row.get("dest") or ""),
        "x": round(p["x"], 2), "y": round(p["y"], 2),
        "elapsed_min": round(p["elapsed"], 1),
        "total_min": round(p["total"], 1),
        "remain_min": round(p["remain"], 1),
        "progress": round(p["progress"], 3),
        "plan_dest": row.get("plan_dest") or "",
        "plan_in_min": max(0, int((float(row.get("plan_ts") or 0) - now) / 60)) if row.get("plan_ts") else 0,
        "text": position_text(cid),
    }


# ============ LLM 判定 ============

JUDGE_MODEL = os.environ.get("WORLD_GRAPH_MODEL") or os.environ.get("OPENCODE_GO_MODEL") or "deepseek-v4.1-flash"
DEFAULT_ZEN_BASE = "https://opencode.ai/zen/go/v1"
ZEN_SESSION = "stories-fold-world"


def _zen_cfg():
    """判定模型配置：优先 WORLD_GRAPH_*（通用），兼容 OPENCODE_GO_*。"""
    base = os.environ.get("WORLD_GRAPH_BASE") or os.environ.get("OPENCODE_GO_BASE") or ""
    key = os.environ.get("WORLD_GRAPH_KEY") or os.environ.get("OPENCODE_GO_KEY") or ""
    if secrets_cfg:
        base = (base or secrets_cfg.get("WORLD_GRAPH_BASE") or secrets_cfg.get("OPENCODE_GO_BASE") or "")
        key = (key or secrets_cfg.get("WORLD_GRAPH_KEY") or secrets_cfg.get("OPENCODE_GO_KEY") or "")
    return (base or DEFAULT_ZEN_BASE).rstrip("/"), key


def _zen_chat(messages: list, timeout: float = 60.0, max_tokens: int = 1600):
    base, key = _zen_cfg()
    if not key:
        return None, "no WORLD_GRAPH_KEY / OPENCODE_GO_KEY"
    body = {
        "model": JUDGE_MODEL,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key,
                 "User-Agent": "stories-world/1.0",
                 "x-opencode-session": ZEN_SESSION},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8"))
        return (resp["choices"][0]["message"].get("content") or ""), None
    except Exception as e:
        return None, str(e)


def _node_list_text() -> str:
    return "、".join("%s(%s)" % (v["name"], k) for k, v in NODES.items())


def _recent_dialog(cid: int, limit: int = 30) -> str:
    try:
        rows = db.get_recent_messages(cid, int(limit))
    except Exception:
        rows = []
    out = []
    for m in rows or []:
        c = (m.get("content") or "").strip()
        if not c:
            continue
        who = "他" if (m.get("role") or "") == "user" else "你"
        out.append("%s：%s" % (who, c[:200]))
    return "\n".join(out)


def _schedule_bg(cid: int) -> str:
    """日程只作为背景（她今天本来在做什么），位置以点线图为准。"""
    try:
        import world as _world
        ws = db.worlds_for_cid(int(cid))
        own = [w for w in ws if int(w.get("cid") or 0) > 0] or ws
        if not own:
            return ""
        st = _world.world_state(int(own[0]["id"]))
        ch = st.get("character") or {}
        act = (ch.get("activity_text") or "").strip()
        loc = (ch.get("location_name") or "").strip()
        if not act and not loc:
            return ""
        txt = "（%s）%s" % (loc, act) if act else "（%s）" % loc
        nxt = ch.get("next") or {}
        if nxt:
            txt += "；接下来 %s 去%s%s" % (nxt.get("start") or "", nxt.get("location_name") or "",
                                       nxt.get("activity_text") or "")
        return txt.strip("；")
    except Exception:
        return ""


def judge(cid: int, now: float = None) -> dict:
    """调 LLM 判断要不要出门、去哪、多久后走。失败返回 {}。"""
    now = float(now or _time.time())
    row = _row(cid)
    # 用业务时区固定 UTC+8（不依赖容器 TZ，也不依赖 world 模块）
    try:
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz
        local = _dt.fromtimestamp(now, _tz(_td(hours=8)))
        when = local.strftime("%Y-%m-%d %H:%M") + "（周%s）" % "一二三四五六日"[local.weekday()]
    except Exception:
        local = _time.localtime(now)
        when = _time.strftime("%Y-%m-%d %H:%M", local)
    pos = position_text(cid)
    bg = _schedule_bg(cid)
    dialog = _recent_dialog(cid, 30)
    _log("[travel] judge cid=%d when=%s pos=%s" % (cid, when, pos[:60]))
    prompt = (
        "你是一个角色行程判定器。根据下面的对话和当前状态，判断这个角色接下来想去哪里。\n"
        "只输出 JSON，不要解释。\n\n"
        "【现在】%s\n"
        "【她的位置】%s\n"
        "【她今天的日程（仅背景，位置以她的实际状态为准）】%s\n"
        "【全部地点（只能从这里选）】%s\n"
        "【最近的对话】\n%s\n\n"
        "输出格式（二选一）：\n"
        '{"go": true, "to": "地点id", "after_min": 整数, "reason": "一句理由"}\n'
        '{"go": false, "reason": "一句理由"}\n'
        "规则：to 必须填【全部地点】里括号内的英文 id（如 cafe、park），不要填中文名；"
        "after_min 是「多少分钟后出发」，0~720；不想出门就 go=false；"
        "不要选不存在的地点；她已经在的地方可以选（等于不动）；理由要短。"
        % (when, pos, bg or "（无）", _node_list_text(), dialog or "（还没有对话）")
    )
    messages = [
        {"role": "system", "content": "你是行程判定器，只输出 JSON 对象。"},
        {"role": "user", "content": prompt},
    ]
    last_err = ""
    for attempt in range(3):
        content, err = _zen_chat(messages, timeout=60)
        if err:
            last_err = err
            _log("[travel] cid=%d 判定失败(%d/3): %s" % (cid, attempt + 1, err), level="WARNING")
            _time.sleep(1.5 * (attempt + 1))
            continue
        txt = (content or "").strip()
        # 去掉可能的 ```json 包裹
        txt = re.sub(r"^```[a-zA-Z]*\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
        try:
            data = json.loads(txt)
        except Exception:
            m = re.search(r"\{.*\}", txt, re.S)
            try:
                data = json.loads(m.group(0)) if m else None
            except Exception:
                data = None
        if not isinstance(data, dict):
            last_err = "invalid json"
            if txt:
                messages.append({"role": "assistant", "content": txt})
            messages.append({"role": "user", "content": "上面不是合法 JSON。请只重新输出 JSON 对象，不要其他文字。"})
            continue
        if not data.get("go"):
            return {"go": False, "reason": str(data.get("reason") or "")[:100]}
        dest = normalize_dest(data.get("to"))
        if not dest:
            last_err = "bad dest %r" % data.get("to")
            messages.append({"role": "assistant", "content": txt})
            messages.append({"role": "user", "content":
                             "地点无效。请只填英文 id（例如 cafe、park），重新只输出 JSON。"})
            continue
        try:
            after = int(float(data.get("after_min") or 0))
        except Exception:
            after = 0
        after = int(_clamp(after, 0, 720))
        return {"go": True, "to": dest, "after_min": after,
                "reason": str(data.get("reason") or "")[:100]}
    _log("[travel] cid=%d 判定放弃：%s" % (cid, last_err), level="WARNING")
    return {}


def _last_msg_ts(cid: int) -> float:
    try:
        rows = db.get_recent_messages(int(cid), 1)
        if rows:
            return float(rows[-1].get("created_at") or 0)
    except Exception:
        pass
    return 0.0


def request_judge(cid: int, now: float = None, manual: bool = False) -> bool:
    """触发一次判定（后台线程）。返回是否真的排上了。

    - 同一角色同时只允许一个判定
    - 全局并发上限 _judge_sem（2）
    - 非手动触发有 30 秒冷却，避免 tick 与接口重复触发
    - 任何一步失败都会归还信号量，不会把自动出行永久卡死
    """
    cid = int(cid)
    now = float(now or _time.time())
    with _judge_lock:
        if cid in _judging:
            return False
        if not manual and (now - float(_judge_cooldown.get(cid) or 0)) < 30:
            return False
        if not _judge_sem.acquire(blocking=False):
            return False
        _judging.add(cid)
    started = False
    try:
        db.save_position(cid, last_judge_ts=now)
        t = threading.Thread(target=_judge_worker, args=(cid,), daemon=True)
        t.start()
        started = True
        with _judge_lock:
            _judge_cooldown[cid] = now
        return True
    except Exception as e:
        _log("[travel] 判定线程启动失败 cid=%d: %s" % (cid, e), level="WARNING")
        return False
    finally:
        if not started:
            with _judge_lock:
                _judging.discard(cid)
            try:
                _judge_sem.release()
            except Exception:
                pass


def maybe_judge_all(now: float = None) -> int:
    """空闲角色逐个判定（异步，避免阻塞 tick）。返回触发数。"""
    now = float(now or _time.time())
    cfg = _cfg()
    n = 0
    try:
        chars = db.list_characters()
    except Exception:
        chars = []
    for c in chars:
        if not int(c.get("enabled") or 0):
            continue
        cid = int(c.get("id") or 0)
        if not cid:
            continue
        try:
            row = _row(cid)
            last = _last_msg_ts(cid)
            if not _should_judge(row, now, cfg, last):
                continue
            prev_judge = float(row.get("last_judge_ts") or 0)
            if not request_judge(cid, now):
                continue
            _log("[travel] 自动判定触发 cid=%d（空闲 %d 分钟，距上次判定 %d 分钟）"
                 % (cid, int((now - last) / 60),
                    int((now - prev_judge) / 60) if prev_judge else -1))
            n += 1
        except Exception as e:
            _log("[travel] 判定调度异常 cid=%s: %s" % (c.get("id"), e), level="WARNING")
    return n


def _judge_worker(cid: int):
    t0 = _time.time()
    try:
        r = judge(cid)
        ms = int((_time.time() - t0) * 1000)
        if not r:
            db.add_position_log(cid, "judge_fail", "", "",
                                "无有效结果（重试后仍失败）(%dms)" % ms)
            _log("[travel] cid=%d 判定失败：重试后仍无有效结果，本次不动（%dms）"
                 % (cid, ms), level="WARNING")
        elif r.get("go"):
            db.add_position_log(cid, "judge", "", r.get("to") or "",
                                "go after=%s reason=%s (%dms)"
                                % (r.get("after_min", 0), (r.get("reason") or "")[:60], ms))
            _log("[travel] cid=%d 判定：去 %s（%d 分钟后）%s（%dms）"
                 % (cid, _place_name(r.get("to") or ""), int(r.get("after_min") or 0),
                    (r.get("reason") or "")[:50], ms))
            set_plan(cid, r["to"], r.get("after_min", 0), r.get("reason", ""))
        else:
            db.add_position_log(cid, "judge", "", "",
                                "stay reason=%s (%dms)" % ((r.get("reason") or "")[:60], ms))
            _log("[travel] cid=%d 判定：不出门 %s（%dms）"
                 % (cid, (r.get("reason") or "")[:50], ms))
    except Exception as e:
        db.add_position_log(cid, "judge_fail", "", "", str(e)[:200])
        _log("[travel] 判定线程异常 cid=%d: %s" % (cid, e), level="WARNING")
    finally:
        with _judge_lock:
            _judging.discard(cid)
        try:
            _judge_sem.release()
        except Exception:
            pass
