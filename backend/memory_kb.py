# Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""记忆库：把聊天记录自动索引为「可检索记忆」，并在回复前检索注入。

与 knowledge.py 的分工：
- knowledge.py  用户上传的知识库（角色库/公共库），保持独立
- memory_kb.py  聊天记录记忆：入库管道 + 混合检索 + 群隔离 + 时间衰减 + 遗忘 + 主动回忆选材

设计要点（与使用方约定）：
1) 高召回入库：只有判定模型"高置信无长期价值"的消息才丢弃，判定失败一律保留（失败安全）。
2) 检索是「叠加」不是「替换」：调用方仍保留完整的近期上下文，本模块只补充相关往事。
3) 群聊记忆按群隔离，只有该群成员角色才能检索到，且注入时标注来源，避免串味。
4) 向量以 base64(float32) 存储（体积约为 JSON 数字数组的 1/25），numpy 加速余弦。
"""
import base64
import json
import os
import re
import threading
import time as _time

import db
import logger

try:
    import numpy as _np
except Exception:  # 无 numpy 时退化为纯 Python 路径（慢但可用）
    _np = None

DATA_DIR = os.environ.get("STORIES_DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))
MEM_DIR = os.path.join(DATA_DIR, "vectors")

_lock = threading.Lock()
_cache = {}          # scope -> {"stamp":..., "items": [...], "mat": ndarray|None, "grams": [set,...]}
_dirty = {}          # scope -> bool（召回统计有更新待落盘）
_flush_timer = {}

MAX_ITEMS_PER_SCOPE = 20000   # 单范围上限（防膨胀；超出按"最旧且召回最少"淘汰）
EMBED_BATCH = 20


def _log(msg: str, level: str = "INFO"):
    logger.log(msg, level=level)


# ============ 配置 ============

def _cfg() -> dict:
    try:
        s = db.get_settings()
    except Exception:
        s = {}

    def _f(k, d, lo, hi):
        try:
            return min(max(float(s.get(k, d)), lo), hi)
        except Exception:
            return d

    def _i(k, d, lo, hi):
        try:
            return min(max(int(float(s.get(k, d))), lo), hi)
        except Exception:
            return d

    def _b(k, d):
        v = s.get(k, d)
        return str(v).strip().lower() not in ("0", "false", "no", "off", "")

    return {
        "enabled": _b("memory_enabled", 1),
        # 阈值按决策模型实测标尺标定：无用消息 p≈0.15~0.58，有用消息 p≤0.07。
        # 取 0.55 / 0.45 时，只有"最像纯寒暄无信息"的才会被丢，且对有用消息保留 ~7 倍安全边际。
        # （实测：0.9 在实际标尺上不可达 = 永不丢弃；可在管理页按需调低）
        "judge_p_single": _f("memory_judge_p_single", 0.55, 0.30, 0.999),
        "judge_p_group": _f("memory_judge_p_group", 0.45, 0.30, 0.999),
        "daily_max": _i("memory_daily_max", 500, 0, 5000),
        "topn": _i("memory_topn", 3, 0, 10),
        "group_topn": _i("memory_group_topn", 1, 0, 5),
        "group_topn_relax": _i("memory_group_relax_topn", 2, 0, 5),
        "threshold": _f("memory_threshold", 0.30, -1.0, 1.0),
        "group_threshold": _f("memory_group_threshold", 0.45, -1.0, 1.0),
        "decay_days": _f("memory_decay_days", 30.0, 1.0, 3650.0),
        "query_expand": _b("memory_query_expand", 0),
        "rerank_min": _i("memory_rerank_min", 7, 0, 50),
        "rerank_timeout": _i("memory_rerank_timeout", 4, 1, 60),
        "proactive_enabled": _b("memory_proactive_enabled", 1),
        "proactive_daily": _i("memory_proactive_daily", 1, 0, 5),
        "proactive_cool_days": _i("memory_proactive_cool_days", 7, 1, 365),
        "forget_enabled": _b("memory_forget_enabled", 1),
        "forget_days": _i("memory_forget_days", 180, 7, 3650),
        "timeout_ms": _i("memory_timeout_ms", 3000, 300, 15000),
    }


# ============ 向量编解码（base64 float32，兼容旧的 JSON 数组）============

def _vec_pack(vec) -> str:
    try:
        if _np is not None:
            arr = _np.asarray(vec, dtype=_np.float32)
            return base64.b64encode(arr.tobytes()).decode("ascii")
        import array
        a = array.array("f", [float(x) for x in vec])
        return base64.b64encode(a.tobytes()).decode("ascii")
    except Exception:
        return ""


def _vec_unpack(s: str):
    try:
        # validate=True：拒绝夹杂非法字符的损坏 base64（默认 b64decode 会静默忽略 '!' 等字符）
        raw = base64.b64decode(str(s or ""), validate=True)
        if not raw or len(raw) % 4 != 0:
            return None
        if _np is not None:
            return _np.frombuffer(raw, dtype=_np.float32)
        import array
        a = array.array("f")
        a.frombytes(raw)
        return list(a)
    except Exception:
        return None


def _item_vec(it: dict):
    """取条目向量：优先 vec_b64，兼容旧的 vector（JSON 数组）"""
    v = it.get("vec_b64")
    if v:
        return _vec_unpack(v)
    raw = it.get("vector")
    if isinstance(raw, list) and raw:
        if _np is not None:
            try:
                return _np.asarray(raw, dtype=_np.float32)
            except Exception:
                return None
        return raw
    return None


# ============ 存储 ============

def scope_of_char(cid: int) -> str:
    return "char_%d" % int(cid)


def scope_of_group(gid: int) -> str:
    return "group_%d" % int(gid)


def _path(scope: str) -> str:
    return os.path.join(MEM_DIR, "mem_%s.json" % re.sub(r"[^A-Za-z0-9_]", "", scope))


def _bigrams(text: str) -> set:
    t = re.sub(r"\s+", "", str(text or ""))
    if len(t) < 2:
        return {t} if t else set()
    return {t[i:i + 2] for i in range(len(t) - 1)}


_TERM_SPLIT = re.compile(r"[\s,，。.!！?？、;；:：/\\|]+")


def _term_grams(text: str) -> list:
    """把查询拆成词，再各自切 bigram。用于"按词平均覆盖率"打分。"""
    terms = [x for x in _TERM_SPLIT.split(str(text or "")) if x]
    if not terms:
        terms = [str(text or "")]
    out = []
    for x in terms:
        g = _bigrams(x)
        if g:
            out.append(g)
    return out


def _kw_score_terms(q_terms: list, g: set) -> float:
    """按词平均覆盖率（0~1）：每个词各算覆盖率再取平均。

    - 单词查询："小林" → 1.0
    - 多词查询："小林 生日" → 只命中人名 0.5，两者都中 1.0（能区分相关度）
    """
    if not q_terms or not g:
        return 0.0
    best = 0.0
    for terms in q_terms:
        if not terms:
            continue
        total = 0.0
        for tg in terms:
            inter = len(tg & g)
            if inter:
                total += inter / float(len(tg))
        avg = total / float(len(terms))
        if avg > best:
            best = avg
    return best


def _kw_score(q_grams: list, g: set) -> float:
    """关键词查询覆盖率（0~1）：只看查询被覆盖多少，不因记忆变长而被稀释。

    旧实现除以 sqrt(len(q)*len(mem))：1200 字记忆里命中人名只有 0.01，
    导致"长记忆 + 专名"这条最该起作用的兜底路径形同不存在。
    """
    if not q_grams or not g:
        return 0.0
    best = 0.0
    for qg in q_grams:
        if not qg:
            continue
        inter = len(qg & g)
        if inter:
            cov = inter / float(len(qg))
            if cov > best:
                best = cov
    return best


_index_locks = {}
_index_locks_guard = threading.Lock()


def _index_lock(scope: str):
    with _index_locks_guard:
        lk = _index_locks.get(scope)
        if lk is None:
            lk = threading.Lock()
            _index_locks[scope] = lk
        return lk


def _build_entry(scope: str, items: list) -> dict:
    """构造缓存条目：条目列表 + 归一化矩阵 + bigram 索引"""
    mat = None
    if _np is not None and items:
        rows = []
        keep = []
        for it in items:
            v = _item_vec(it)
            if v is None or len(v) == 0:
                continue
            rows.append(v)
            keep.append(it)
        if rows:
            try:
                M = _np.vstack([_np.asarray(r, dtype=_np.float32) for r in rows])
                n = _np.linalg.norm(M, axis=1, keepdims=True)
                n[n == 0] = 1.0
                mat = M / n
                items = keep
            except Exception:
                mat = None
    return {
        "stamp": None,
        "items": items,
        "mat": mat,
        "grams": [_bigrams(it.get("content")) for it in items],
    }


def _load(scope: str) -> dict:
    """加载某范围记忆（带 mtime+size 缓存；损坏条目自动丢弃）"""
    path = _path(scope)
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        ent = _build_entry(scope, [])
        with _lock:
            _cache[scope] = ent
        return ent
    with _lock:
        c = _cache.get(scope)
        if c and c.get("stamp") == stamp:
            return c
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        raw = []
    if not isinstance(raw, list):
        raw = []
    items = [it for it in raw if isinstance(it, dict) and it.get("content")]
    ent = _build_entry(scope, items)
    ent["stamp"] = stamp
    with _lock:
        _cache[scope] = ent
    return ent


def _cleanup_stale_tmp(path: str):
    """清理超过 1 小时的历史临时文件（正常写入瞬间完成，超 1 小时说明写入进程已中断）"""
    try:
        cutoff = _time.time() - 3600
        for fn in os.listdir(os.path.dirname(path) or "."):
            if fn.startswith(os.path.basename(path) + ".") and fn.endswith(".tmp"):
                fp = os.path.join(os.path.dirname(path), fn)
                try:
                    if os.path.getmtime(fp) < cutoff:
                        os.remove(fp)
                except Exception:
                    pass
    except Exception:
        pass


def _save(scope: str, items: list):
    """原子落盘（tmp → rename），并失效缓存"""
    tmp = ""
    try:
        os.makedirs(MEM_DIR, exist_ok=True)
        path = _path(scope)
        _cleanup_stale_tmp(path)
        tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False)
        os.replace(tmp, path)
        tmp = ""
        with _lock:
            _cache.pop(scope, None)
        return True
    except Exception as e:
        if tmp:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
        _log("[memory] 落盘失败 %s: %s" % (scope, e), level="WARNING")
        return False


def _schedule_flush(scope: str, delay: float = 3.0):
    """召回统计更新后延迟落盘（合并多次写，避免频繁重写整文件）"""
    with _lock:
        _dirty[scope] = True
        t = _flush_timer.get(scope)
        if t:
            t.cancel()
        timer = threading.Timer(delay, lambda: flush_scope(scope))
        timer.daemon = True
        _flush_timer[scope] = timer
        timer.start()


def flush_scope(scope: str):
    """把内存里的召回统计写回磁盘（仅在确有待写入时）。

    必须和索引共用同一把范围锁：否则定时器可能用旧快照覆盖索引刚写入的新记忆，
    而水位已经前移，导致这些记忆永远丢失。
    """
    with _index_lock(scope):
        with _lock:
            if not _dirty.get(scope):
                return
            ent = _cache.get(scope)
            if not ent:
                _dirty[scope] = False
                return
            items = list(ent["items"])
            _dirty[scope] = False
        _save(scope, items)


def clear_scope(scope: str) -> bool:
    """清空某个范围的记忆（删文件 + 失效缓存 + 取消待落盘）。"""
    scope = str(scope)
    with _index_lock(scope):
        with _lock:
            t = _flush_timer.pop(scope, None)
            if t:
                try:
                    t.cancel()
                except Exception:
                    pass
            _dirty.pop(scope, None)
            _cache.pop(scope, None)
        path = _path(scope)
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception as e:
            _log("[memory] 清空失败 %s: %s" % (scope, e), level="WARNING")
            return False
        return True


def remove_mids(scope: str, mids, keep_pinned: bool = True) -> int:
    """按原消息 mid 删除对应记忆（默认保留 pin 条目），用于回溯/删消息后同步清理已索引记忆。"""
    ids = {int(x) for x in (mids or []) if int(x) > 0}
    if not ids:
        return 0
    scope = str(scope)
    with _index_lock(scope):
        with _lock:
            t = _flush_timer.pop(scope, None)
            if t:
                try:
                    t.cancel()
                except Exception:
                    pass
            _dirty.pop(scope, None)
        ent = _load(scope)
        old_items = list(ent["items"])
        new_items = [
            it for it in old_items
            if not (int(it.get("mid") or 0) in ids and (not keep_pinned or not int(it.get("pin") or 0)))
        ]
        removed = len(old_items) - len(new_items)
        if removed and not _save(scope, new_items):
            return 0
        return removed


# ============ 入库管道 ============

_FILLER_WORDS = (
    "在吗", "在么", "在不在", "好的", "可以", "收到", "没事", "笑死", "那个", "这个",
    "谢谢", "晚安", "早安", "中午好", "晚上好", "emmm", "ok", "OK",
)
_FILLER_CHARS = set("嗯哦喔啊哈呵嘿喂行哇呀吧呢6")
_FILLER_PUNCT = re.compile(r"[\s，。！？~～、,.!?…:：;；（）()\[\]【】\-—__]")


def _is_filler(text: str) -> bool:
    """纯寒暄/语气词/数字 6/单字重复 → 不值得入库。用线性字符串判断代替带嵌套量词的正则，避免 ReDoS。"""
    t = _FILLER_PUNCT.sub("", str(text or ""))
    if not t:
        return True
    if all(ch in _FILLER_CHARS for ch in t):
        return True
    rest = t
    for w in _FILLER_WORDS:
        rest = rest.replace(w, "")
    return all(ch in _FILLER_CHARS for ch in rest)
_SKIP_KINDS = ("photo", "video", "sticker", "voice")


def worth_indexing(m: dict) -> bool:
    """预过滤：不值得索引的消息直接跳过（不消耗判定调用）"""
    try:
        kind = str(m.get("kind") or "text")
        if kind in _SKIP_KINDS:
            return False
        text = str(m.get("content") or "").strip()
        if len(text) < 4:
            return False
        if _is_filler(text):
            return False
        # 纯符号/纯数字
        if re.sub(r"[\W_]+", "", text, flags=re.UNICODE) == "":
            return False
        return True
    except Exception:
        return False


def judge_drop(text: str, is_group: bool, cfg: dict) -> bool:
    """判定模型：是否"高置信完全无长期价值"。失败/异常一律返回 False（保留）。"""
    try:
        import ai  # 延迟导入，避免模块循环依赖
        p = ai.decision_probs(
            ("下面这条是群聊里的一条消息：\n" if is_group else "下面这条是私聊里的一条消息：\n") + text[:300],
            {"drop": "这条消息是否【完全没有任何】值得长期记住的信息？"
                     "（纯寒暄、语气词、表情、无关紧要的闲聊 = 是；"
                     "包含事实、约定、偏好、经历、情绪事件、人物关系 = 否）"},
            timeout=6,
        ).get("drop")
        if p is None:
            return False  # 判定不可用 → 保留（失败安全）
        thr = cfg["judge_p_group"] if is_group else cfg["judge_p_single"]
        return float(p) >= thr
    except Exception:
        return False


def _items_of_scope(scope: str) -> list:
    return list(_load(scope)["items"])


def _evict(items: list) -> list:
    """容量收敛：按「最旧且召回最少」淘汰到上限；pin 永不淘汰。"""
    if len(items) <= MAX_ITEMS_PER_SCOPE:
        return items
    pinned = [it for it in items if int(it.get("pin") or 0)]
    rest = [it for it in items if not int(it.get("pin") or 0)]
    drop = len(items) - MAX_ITEMS_PER_SCOPE
    if drop > 0:
        rest.sort(key=lambda x: (int(x.get("recall_n") or 0), float(x.get("ts") or 0)))
        rest = rest[drop:]
    return sorted(pinned + rest, key=lambda x: (float(x.get("ts") or 0), int(x.get("mid") or 0)))


def index_scope(scope: str, cid: int = 0, gid: int = 0, is_group: bool = False,
                max_batch: int = 200, respect_daily: bool = True) -> dict:
    """增量索引（同 scope 串行）：避免"读条目→加新→落盘"并发时后写覆盖先写。"""
    with _index_lock(scope):
        return _index_scope_locked(scope, cid=cid, gid=gid, is_group=is_group,
                                   max_batch=max_batch, respect_daily=respect_daily)


def _index_scope_locked(scope: str, cid: int = 0, gid: int = 0, is_group: bool = False,
                        max_batch: int = 200, respect_daily: bool = True) -> dict:
    """增量索引：处理水位之后的新消息。

    respect_daily=True 时受 memory_daily_max 限制（日常 tick 用）；
    全量回填传 False（否则历史消息会被每日上限卡住）。
    返回 {"scanned":n, "added":n, "dropped":n, "skipped":n, "last_id":n, "capped":bool}
    """
    cfg = _cfg()
    stat = {"scanned": 0, "added": 0, "dropped": 0, "skipped": 0, "last_id": 0, "capped": False}
    if not cfg["enabled"]:
        return stat
    day_key = "mem_index_day_%s" % re.sub(r"[^A-Za-z0-9_]", "", scope)
    used_today = 0
    if respect_daily:
        try:
            raw = str(db.get_settings().get(day_key) or "")
            d, _, c = raw.partition(":")
            if d == _time.strftime("%Y%m%d", _time.localtime()):
                used_today = int(float(c or 0))
            if used_today >= cfg["daily_max"]:
                stat["capped"] = True
                return stat
            max_batch = min(int(max_batch), max(1, cfg["daily_max"] - used_today))
        except Exception:
            pass
    conn = db.get_conn()
    last = db.mem_index_get(scope)
    if is_group:
        rows = conn.execute(
            "SELECT id, role, kind, content, created_at, cid FROM group_messages "
            "WHERE group_id=? AND id>? AND content<>'' ORDER BY id LIMIT ?",
            (int(gid), int(last), int(max_batch))).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, role, kind, content, created_at, 0 AS cid FROM messages "
            "WHERE character_id=? AND id>? AND content<>'' ORDER BY id LIMIT ?",
            (int(cid), int(last), int(max_batch))).fetchall()
    if not rows:
        # 没有新消息：顺便做一次容量收敛（上限可能被调小，或历史已超限）
        items = _items_of_scope(scope)
        if len(items) > MAX_ITEMS_PER_SCOPE:
            if _save(scope, _evict(items)):
                _log("[memory] 容量收敛 %s：%d → %d 条" % (scope, len(items), MAX_ITEMS_PER_SCOPE))
        return stat
    items = _items_of_scope(scope)
    seen_mid = {int(it.get("mid") or 0) for it in items}
    new_items = []
    prev_text = ""
    for r in rows:
        m = dict(r)
        mid = int(m["id"])
        stat["scanned"] += 1
        stat["last_id"] = mid
        text = str(m.get("content") or "").strip()
        if mid in seen_mid:
            continue
        if not worth_indexing(m):
            stat["skipped"] += 1
            prev_text = text
            continue
        # 高置信无用 → 丢弃；判定失败保留
        if judge_drop(text, is_group, cfg):
            stat["dropped"] += 1
            prev_text = text
            continue
        new_items.append({
            "mid": mid,
            "cid": int(cid or 0),
            "gid": int(gid or 0),
            "ts": float(m.get("created_at") or 0),
            "role": str(m.get("role") or ""),
            "content": text[:1200],
            "ctx": prev_text[:60],
            "pin": 0,
            "recall_n": 0,
            "recall_ts": 0.0,
            "dormant": 0,
        })
        prev_text = text
    if not new_items:
        if stat["last_id"]:
            db.mem_index_set(scope, stat["last_id"])
        return stat

    fail_mid = 0
    try:
        import knowledge
        for i in range(0, len(new_items), EMBED_BATCH):
            batch = new_items[i:i + EMBED_BATCH]
            got = None
            for attempt in range(3):
                got = knowledge._embed([it["content"] for it in batch])
                if got is not None and len(got) == len(batch):
                    break
                _time.sleep(1.2 * (attempt + 1))
            if not got or len(got) != len(batch):
                # 关键：失败或返回数量不足时不能推进水位，否则缺失消息永久漏索引
                fail_mid = int(batch[0].get("mid") or 0)
                _log("[memory] 嵌入批次失败/数量不足（%d 条返回 %s，自 mid=%d 起），本轮不推进水位，下轮重试"
                     % (len(batch), len(got) if isinstance(got, list) else None, fail_mid), level="WARNING")
                break
            for it, v in zip(batch, got):
                it["vec_b64"] = _vec_pack(v)
    except Exception as e:
        if new_items:
            fail_mid = int(new_items[0].get("mid") or 0)
        _log("[memory] 嵌入异常: %s" % e, level="WARNING")

    merged = [it for it in items if it.get("vec_b64") or it.get("vector")] + \
             [it for it in new_items if it.get("vec_b64")]
    merged.sort(key=lambda x: (float(x.get("ts") or 0), int(x.get("mid") or 0)))
    merged = _evict(merged)
    if _save(scope, merged):
        stat["added"] = sum(1 for it in new_items if it.get("vec_b64"))
        if fail_mid:
            # 水位只推进到失败点之前：失败消息及之后的重扫（已成功的不会重复入库）
            ok_last = last
            for r in rows:
                if int(r["id"]) >= fail_mid:
                    break
                ok_last = int(r["id"])
            stat["last_id"] = ok_last
        db.mem_index_set(scope, stat["last_id"])
        if respect_daily and stat["added"]:
            try:
                db.set_settings({day_key: "%s:%d" % (
                    _time.strftime("%Y%m%d", _time.localtime()), used_today + stat["added"])})
            except Exception:
                pass
    return stat


# ============ 混合检索 ============

_GROUP_HINT = ("群里", "群聊", "大家都在", "大家说", "你们说", "他们", "群友", "家族群", "同学群",
               "昨天群里", "群里说", "群里聊", "去群里")


def _group_hint(text: str) -> bool:
    t = str(text or "")
    return any(k in t for k in _GROUP_HINT)


def _expand_queries(text: str, recent: list, cfg: dict) -> list:
    """多查询：默认用"当前消息 + 最近两条"本地构造（0 延迟、0 成本）。

    可选开启 flash 扩展（memory_query_expand=1）：能提高召回，但每次要多花 ~1.5s，
    对"逐条回复"的实时链路代价太大，因此默认关闭。
    """
    text = str(text or "").strip()
    local = [text]
    for x in reversed(list(recent or [])[-2:]):
        s = str(x or "").strip()
        if s and s != text and s not in local:
            local.append(s)
    local = [q[:80] for q in local if q][:3]
    if not cfg["query_expand"]:
        return local or [text or ""]
    try:
        import ai
        ctx = "\n".join(str(x)[:120] for x in (recent or [])[-3:])
        prompt = (
            "下面是一段聊天。请生成 2~3 条用于【检索历史记忆】的查询语句，"
            "要求：覆盖当前最可能想回忆的事实/人名/地点/事件；每条不超过 20 字；"
            "只输出 JSON 数组，例如 [\"咖啡店\",\"他说过的周末安排\"]。\n\n"
            "最近对话：\n" + (ctx or "（无）") + "\n\n当前消息：" + str(text or "")[:300]
        )
        content, err = ai._call_model([{"role": "user", "content": prompt}],
                                      model=ai.MODEL_FLASH, temperature=0.2, max_tokens=220,
                                      timeout=8)
        if not err and content:
            s = content.strip()
            i, j = s.find("["), s.rfind("]")
            if i >= 0 and j > i:
                arr = json.loads(s[i:j + 1])
                qs = [str(x).strip()[:40] for x in arr if str(x).strip()]
                if qs:
                    merged = local + [q for q in qs if q not in local]
                    return merged[:4]
    except Exception:
        pass
    return local or [text or ""]


def _decay(ts: float, half_life_days: float) -> float:
    try:
        age_days = max(0.0, (_time.time() - float(ts or 0)) / 86400.0)
        return 0.5 ** (age_days / max(1.0, half_life_days))
    except Exception:
        return 1.0


def _score_scope(ent: dict, q_vecs: list, q_grams: list, cfg: dict, q_terms: list = None) -> list:
    """对单个范围打分：向量余弦（numpy 优先）与关键词分数取较大者。

    返回的每个候选带 rel（原始相关度）、decay（时间衰减系数）、score（rel×(0.7+0.3d)）。
    时间衰减只在这里乘一次，final 排序阶段不再重复乘。
    """
    out = []
    items = ent["items"]
    if not items:
        return out
    mat = ent["mat"]
    scores = [0.0] * len(items)
    if mat is not None and _np is not None and q_vecs:
        qn = []
        for qv in q_vecs:
            try:
                a = _np.asarray(qv, dtype=_np.float32)
                n = float(_np.linalg.norm(a)) or 1.0
                qn.append(a / n)
            except Exception:
                pass
        for a in qn:
            try:
                s = mat @ a
                for i in range(len(scores)):
                    if s[i] > scores[i]:
                        scores[i] = float(s[i])
            except Exception:
                pass
    elif q_vecs:
        # 纯 Python 回退
        for i, it in enumerate(items):
            v = _item_vec(it)
            if v is None:
                continue
            best = 0.0
            for qv in q_vecs:
                num = sum(x * y for x, y in zip(v, qv))
                na = sum(x * x for x in v) ** 0.5
                nb = sum(x * x for x in qv) ** 0.5
                if na and nb:
                    best = max(best, num / (na * nb))
            scores[i] = best
    # 关键词（bigram）：专名/人名兜底。
    # 用「查询覆盖率」归一（_kw_score），不再除以 sqrt(len(mem))，长记忆里命中人名也能拿到高分。
    grams = ent["grams"]
    kws = [0.0] * len(items)
    for i in range(len(items)):
        g = grams[i] if i < len(grams) else set()
        kw = _kw_score_terms(q_terms, g) if q_terms else 0.0
        if kw > 0:
            kws[i] = kw
            kw *= 0.55  # 与向量分量级对齐：强命中可压过弱向量，但不会无脑压过强向量
        if kw > scores[i]:
            scores[i] = kw
    for i, it in enumerate(items):
        if int(it.get("dormant") or 0):
            continue
        d = _decay(it.get("ts") or 0, cfg["decay_days"])
        rel = scores[i]
        eff = rel * (0.7 + 0.3 * d)
        if eff <= 0:
            continue
        out.append({"item": it, "rel": rel, "kw": kws[i], "score": eff, "decay": d})
    out.sort(key=lambda x: -x["score"])
    return out

def _kw_threshold_for(query: str) -> float:
    """关键词模式的自适应阈值：长句按「命中 2 个 bigram」放宽，短句保持精度。"""
    n = len(_bigrams(query))
    if n <= 0:
        return 0.5
    return max(0.12, min(0.5, 2.0 / n))


def retrieve(cid: int, query_text: str, recent_texts: list = None,
             gids: list = None, same_group_only: bool = True) -> dict:
    """检索相关往事。

    返回 {"items":[{...}], "latency_ms":n, "queries":[...], "ok":bool}
    - items 已按"私聊/知识库 Top3 + 群聊 ≤1（群语境时 ≤2）"配额裁剪，并带 source 标注
    - 任何环节失败都返回 ok=False（调用方据此保持原有上下文行为）
    """
    t0 = _time.time()
    cfg = _cfg()
    # 时间预算从入口开始算：embedding 也必须在这笔预算里，而不是先花 12s 再开始计时
    deadline = t0 + (cfg["timeout_ms"] / 1000.0)
    out = {"items": [], "latency_ms": 0, "queries": [], "ok": False, "mode": ""}
    if not cfg["enabled"]:
        return out
    text = str(query_text or "").strip()
    if len(text) < 2:
        return out
    try:
        queries = _expand_queries(text, recent_texts or [], cfg)
        out["queries"] = queries
        q_grams = [_bigrams(q) for q in queries]
        q_terms = [_term_grams(q) for q in queries]
        budget = max(0.8, deadline - _time.time())
        q_vecs = None
        try:
            import knowledge
            # 走带失败冷却的入口：服务挂掉时立刻降级，不再每条回复白等 12 秒
            q_vecs = knowledge.embed_queries(queries, timeout=min(12.0, budget))
        except Exception:
            q_vecs = None
        out["mode"] = "vector" if q_vecs else "keyword"
        if not q_vecs:
            _log("[memory] embedding 不可用（冷却中或失败），本轮回退关键词检索", level="WARNING")

        kw_mode = q_vecs is None
        if kw_mode:
            # 关键词模式按查询长度自适应，并在未乘时间衰减的关键词覆盖率上判断阈值
            kw_thr = _kw_threshold_for(queries[0] if queries else text)
            char_thr = kw_thr
            group_thr = min(0.5, kw_thr + 0.1)
        else:
            char_thr = cfg["threshold"]
            group_thr = cfg["group_threshold"]

        def _pass(c, thr):
            if kw_mode:
                return float(c.get("kw") or 0.0) >= thr
            return c["score"] >= thr

        char_ent = _load(scope_of_char(cid))
        cands = _score_scope(char_ent, q_vecs, q_grams, cfg, q_terms)
        cands = [c for c in cands if _pass(c, char_thr)][:12]
        for c in cands:
            c["source"] = "character"

        group_cands = []
        if same_group_only:
            for gid in (gids or [])[:5]:
                ge = _load(scope_of_group(gid))
                gs = _score_scope(ge, q_vecs, q_grams, cfg, q_terms)
                gs = [c for c in gs if _pass(c, group_thr)][:4]
                for c in gs:
                    c["source"] = "group"
                    c["gid"] = int(gid)
                group_cands.extend(gs)
        group_cands.sort(key=lambda x: -x["score"])

        pool = cands + group_cands[:4]
        if not pool:
            out["latency_ms"] = int((_time.time() - t0) * 1000)
            out["ok"] = True
            db.recall_log_add(cid, text, [], out["latency_ms"])
            return out

        # 重排（候选太少时跳过：本地余弦已够准，省一次网络往返）
        # 同时受"整体时间预算"约束：剩余时间不足 1.2s 就跳过重排，保证不拖慢整条回复
        docs = [c["item"].get("content") or "" for c in pool]
        ranked = None
        if len(pool) >= int(cfg["rerank_min"]) and (_time.time() + 1.2) < deadline:
            try:
                import knowledge
                ranked = knowledge._rerank(text, docs, timeout=cfg["rerank_timeout"])
            except Exception:
                ranked = None
        if ranked:
            for r in ranked:
                try:
                    idx = int(r.get("index", -1))
                    if 0 <= idx < len(pool):
                        pool[idx]["rr"] = float(r.get("relevance_score") or 0)
                except Exception:
                    continue
        for c in pool:
            base = c.get("rr")
            # 只乘一次衰减：rerank 分或原始相关度二选一；score 已含衰减，不能再乘
            c["final"] = (base if base is not None else c.get("rel", c["score"])) * (0.7 + 0.3 * c["decay"])

        pool.sort(key=lambda x: -x["final"])
        pick, group_used = [], 0
        relax = _group_hint(text) or _group_hint(" ".join(str(x) for x in (recent_texts or [])[-6:]))
        g_cap = cfg["group_topn_relax"] if relax else cfg["group_topn"]
        for c in pool:
            if len(pick) >= cfg["topn"] + g_cap:
                break
            if c["source"] == "group":
                if group_used >= g_cap:
                    continue
                group_used += 1
            else:
                if len([p for p in pick if p["source"] != "group"]) >= cfg["topn"]:
                    continue
            pick.append(c)

        # 冲突消解：同主题（bigram 重叠）只保留最新，并标注
        picked_items = []
        used_grams = []
        for c in pick:
            it = dict(c["item"])
            g = _bigrams(it.get("content"))
            dup_idx = -1
            for i, ug in enumerate(used_grams):
                if not g or not ug:
                    continue
                inter = len(g & ug)
                if inter / (min(len(g), len(ug)) + 1e-9) >= 0.5:
                    dup_idx = i
                    break
            if dup_idx >= 0:
                old = picked_items[dup_idx]
                if float(it.get("ts") or 0) > float(old.get("ts") or 0):
                    it["updated"] = 1
                    picked_items[dup_idx] = it
                    used_grams[dup_idx] = g
                continue
            picked_items.append(it)
            used_grams.append(g)

        for it in picked_items:
            it["source"] = "group" if int(it.get("gid") or 0) else "character"
            it["date"] = _time.strftime("%m-%d", _time.localtime(float(it.get("ts") or 0)))
            # 召回统计（延迟落盘）
            try:
                for real in _load(scope_of_group(it["gid"]) if it["source"] == "group"
                                  else scope_of_char(cid))["items"]:
                    if int(real.get("mid") or 0) == int(it.get("mid") or 0):
                        real["recall_n"] = int(real.get("recall_n") or 0) + 1
                        real["recall_ts"] = _time.time()
                        _schedule_flush(scope_of_group(it["gid"]) if it["source"] == "group"
                                        else scope_of_char(cid))
                        break
            except Exception:
                pass

        out["items"] = picked_items
        out["ok"] = True
        out["latency_ms"] = int((_time.time() - t0) * 1000)
        try:
            db.recall_log_add(cid, text, [
                {"mid": it.get("mid"), "source": it.get("source"), "date": it.get("date"),
                 "content": (it.get("content") or "")[:120], "updated": it.get("updated", 0)}
                for it in picked_items], out["latency_ms"])
        except Exception:
            pass
        return out
    except Exception as e:
        _log("[memory] 检索异常: %s" % e, level="WARNING")
        out["latency_ms"] = int((_time.time() - t0) * 1000)
        return out


# ============ 遗忘曲线 ============

def apply_forgetting(scope: str) -> int:
    """把"长期未被召回且召回次数极少"的非 pin 记忆标记为 dormant（不删除，可恢复）"""
    cfg = _cfg()
    if not cfg["forget_enabled"]:
        return 0
    with _index_lock(scope):
        ent = _load(scope)
        items = [dict(it) for it in ent["items"]]
        if not items:
            return 0
        now = _time.time()
        limit = now - cfg["forget_days"] * 86400
        n = 0
        for it in items:
            if int(it.get("pin") or 0) or int(it.get("dormant") or 0):
                continue
            last = float(it.get("recall_ts") or 0) or float(it.get("ts") or 0)
            if last < limit and int(it.get("recall_n") or 0) <= 1:
                it["dormant"] = 1
                n += 1
        if n and _save(scope, items):
            _log("[memory] 遗忘处理 %s：%d 条转入 dormant" % (scope, n))
        return n


# ============ 主动回忆 ============

def _day_key() -> str:
    return _time.strftime("%Y%m%d", _time.localtime())


def pick_proactive(cid: int) -> dict:
    """挑一条"高价值且久未提及"的私聊记忆用于主动开场；没有则返回 {}"""
    cfg = _cfg()
    if not cfg["enabled"] or not cfg["proactive_enabled"]:
        return {}
    try:
        # 每角色每日上限
        s = db.get_settings()
        key = "mem_proactive_%d_%s" % (int(cid), _day_key())
        used = int(float(s.get(key) or 0))
        if used >= cfg["proactive_daily"]:
            return {}
    except Exception:
        used = 0
    ent = _load(scope_of_char(cid))
    now = _time.time()
    cool = cfg["proactive_cool_days"] * 86400
    best = None
    for it in ent["items"]:
        if int(it.get("dormant") or 0):
            continue
        if str(it.get("role") or "") != "character":
            continue  # 用"她说过的话"主动开场最自然
        c = str(it.get("content") or "").strip()
        if len(c) < 12:
            continue
        try:
            import main as _m
            if _m._world_is_secret(c):
                continue
        except Exception:
            pass
        last = float(it.get("recall_ts") or 0)
        if last and (now - last) < cool:
            continue
        age = now - float(it.get("ts") or 0)
        if age < 86400:  # 24 小时内的内容不算"往事"
            continue
        score = (1 + int(it.get("recall_n") or 0)) * min(1.0, age / (30 * 86400))
        if best is None or score > best[0]:
            best = (score, it)
    if not best:
        return {}
    it = dict(best[1])
    try:
        db.set_settings({key: used + 1})
    except Exception:
        pass
    return it


def stats() -> dict:
    """记忆库规模统计（管理页展示）"""
    out = {}
    try:
        import glob
        for p in glob.glob(os.path.join(MEM_DIR, "mem_*.json")):
            name = os.path.basename(p)[4:-5]
            try:
                size = os.path.getsize(p)
            except OSError:
                size = 0
            out[name] = {"bytes": size, "mb": round(size / 1048576.0, 2)}
    except Exception:
        pass
    return out
