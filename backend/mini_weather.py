# -*- coding: utf-8 -*-
# Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
# SPDX-License-Identifier: MIT
"""小程序·天气：open-meteo 免费接口（无需密钥）+ 进程内缓存
- 供小程序代理接口使用（/api/mini/weather）
- 供角色提示词使用：brief(city) 返回一句话摘要；任何失败静默返回空串，绝不阻塞聊天
"""
import json
import threading
import time
import urllib.parse
import urllib.request

_CACHE = {}
_LOCK = threading.Lock()
_TTL_WEATHER = 1800  # 天气缓存 30 分钟
_TTL_GEO = 86400     # 城市坐标缓存 1 天
_FAIL_BACKOFF = 60   # 上游失败后 60 秒再重试（避免短暂网络抖动导致长时间查不到）
_CACHE_MAX = 300     # 缓存条目上限（防止被随机城市名刷爆内存）

# 常见城市内置坐标：不依赖上游地名库，避免中文“市”后缀/拼音/上游超时导致查不到
_CITY_COORDS = {
    "北京": (39.9042, 116.4074, "北京"),
    "上海": (31.2304, 121.4737, "上海"),
    "天津": (39.3434, 117.3616, "天津"),
    "重庆": (29.5630, 106.5516, "重庆"),
    "石家庄": (38.0428, 114.5149, "石家庄"),
    "太原": (37.8706, 112.5489, "太原"),
    "呼和浩特": (40.8426, 111.7492, "呼和浩特"),
    "沈阳": (41.8057, 123.4315, "沈阳"),
    "大连": (38.9140, 121.6147, "大连"),
    "长春": (43.8171, 125.3235, "长春"),
    "哈尔滨": (45.8038, 126.5350, "哈尔滨"),
    "南京": (32.0603, 118.7969, "南京"),
    "苏州": (31.2989, 120.5853, "苏州"),
    "无锡": (31.4912, 120.3119, "无锡"),
    "杭州": (30.2741, 120.1551, "杭州"),
    "宁波": (29.8683, 121.5440, "宁波"),
    "合肥": (31.8206, 117.2272, "合肥"),
    "福州": (26.0745, 119.2965, "福州"),
    "厦门": (24.4798, 118.0894, "厦门"),
    "南昌": (28.6820, 115.8579, "南昌"),
    "济南": (36.6512, 117.1201, "济南"),
    "青岛": (36.0667, 120.3833, "青岛"),
    "郑州": (34.7466, 113.6254, "郑州"),
    "武汉": (30.5928, 114.3055, "武汉"),
    "长沙": (28.2278, 112.9388, "长沙"),
    "广州": (23.1291, 113.2644, "广州"),
    "深圳": (22.5431, 114.0579, "深圳"),
    "东莞": (23.0207, 113.7518, "东莞"),
    "佛山": (23.0215, 113.1214, "佛山"),
    "珠海": (22.2710, 113.5767, "珠海"),
    "南宁": (22.8170, 108.3665, "南宁"),
    "桂林": (25.2736, 110.2900, "桂林"),
    "海口": (20.0440, 110.1999, "海口"),
    "三亚": (18.2528, 109.5119, "三亚"),
    "成都": (30.5728, 104.0668, "成都"),
    "贵阳": (26.6470, 106.6302, "贵阳"),
    "昆明": (25.0389, 102.7183, "昆明"),
    "拉萨": (29.6520, 91.1721, "拉萨"),
    "西安": (34.25833, 108.92861, "西安"),
    "咸阳": (34.3299, 108.7090, "咸阳"),
    "兰州": (36.0611, 103.8343, "兰州"),
    "西宁": (36.6171, 101.7782, "西宁"),
    "银川": (38.4872, 106.2309, "银川"),
    "乌鲁木齐": (43.8256, 87.6168, "乌鲁木齐"),
    "洛阳": (34.6197, 112.4540, "洛阳"),
    "香港": (22.3193, 114.1694, "香港"),
    "澳门": (22.1987, 113.5439, "澳门"),
    "台北": (25.0330, 121.5654, "台北"),
}
_CITY_ALIASES = {
    "xi'an": "西安", "xian": "西安", "西安市": "西安",
    "beijing": "北京", "shanghai": "上海", "tianjin": "天津",
    "chongqing": "重庆", "guangzhou": "广州", "shenzhen": "深圳",
    "chengdu": "成都", "hangzhou": "杭州", "nanjing": "南京",
    "wuhan": "武汉", "qingdao": "青岛", "guiyang": "贵阳",
}


def _normalize_city(city: str) -> str:
    s = str(city or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low in _CITY_ALIASES:
        return _CITY_ALIASES[low]
    # 中文城市名去掉末尾的“市”（Open-Meteo 对“西安市”返回空，对“西安”正常）
    if len(s) > 1 and s.endswith("市"):
        s = s[:-1]
    return s[:40]


def _cache_put(key: str, value):
    with _LOCK:
        if len(_CACHE) > _CACHE_MAX:
            _CACHE.clear()  # 个人自用：超限直接清空重建，简单且安全
        _CACHE[key] = (time.time(), value)

# WMO 天气代码 → 中文描述
_WMO_TEXT = {
    0: "晴", 1: "多云", 2: "多云", 3: "阴",
    45: "有雾", 48: "有雾",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨",
    56: "冻雨", 57: "冻雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "阵雨", 82: "强阵雨",
    85: "阵雪", 86: "阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "雷阵雨伴冰雹",
}


def _get_json(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (StoriesMiniApp)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(city: str):
    """城市名 → (lat, lon, 标准名)；常见城市用内置坐标，其余走 Open-Meteo（成功缓存 1 天，失败冷却 60 秒）"""
    city = _normalize_city(city)
    if not city:
        return None
    if city in _CITY_COORDS:
        return _CITY_COORDS[city]
    key = "geo:" + city
    now = time.time()
    with _LOCK:
        c = _CACHE.get(key)
        if c:
            ttl = _TTL_GEO if c[1] else _FAIL_BACKOFF
            if now - c[0] < ttl:
                return c[1]
    try:
        url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(
            {"name": city, "count": 1, "language": "zh", "format": "json"})
        d = _get_json(url, timeout=8)
        arr = d.get("results") or []
        if not arr:
            raise RuntimeError("no result")
        it = arr[0]
        out = (float(it["latitude"]), float(it["longitude"]), str(it.get("name") or city))
    except Exception:
        _cache_put(key, None)
        return None
    _cache_put(key, out)
    return out


def fetch(city: str):
    """当前 + 未来 2 天天气；成功返回 dict，失败 None（成功缓存 30 分钟，失败冷却 5 分钟）"""
    geo = geocode(city)
    if not geo:
        return None
    lat, lon, name = geo
    key = "wx:%.3f,%.3f" % (lat, lon)
    now = time.time()
    with _LOCK:
        c = _CACHE.get(key)
        if c:
            ttl = _TTL_WEATHER if c[1] else _FAIL_BACKOFF
            if now - c[0] < ttl:
                return c[1]
    try:
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "timezone": "Asia/Shanghai", "forecast_days": 3,
        })
        d = _get_json(url, timeout=8)
        cur = d.get("current") or {}
        daily = d.get("daily") or {}
        dates = daily.get("time") or []
        codes = daily.get("weather_code") or []
        mins = daily.get("temperature_2m_min") or []
        maxs = daily.get("temperature_2m_max") or []
        days = []
        for i, dt in enumerate(dates[:3]):
            code = int((codes[i] if i < len(codes) else 0) or 0)
            days.append({
                "date": dt,
                "code": code,
                "text": _WMO_TEXT.get(code, "未知"),
                "min": mins[i] if i < len(mins) else None,
                "max": maxs[i] if i < len(maxs) else None,
            })
        code = int(cur.get("weather_code") or 0)
        out = {
            "city": name,
            "temp": cur.get("temperature_2m"),
            "code": code,
            "text": _WMO_TEXT.get(code, "未知"),
            "days": days,
        }
    except Exception:
        _cache_put(key, None)
        return None
    _cache_put(key, out)
    return out


def brief(city: str) -> str:
    """一句话天气摘要（给角色提示词用；失败返回空串）"""
    d = fetch(city)
    if not d:
        return ""
    try:
        today = (d.get("days") or [{}])[0]
        lo, hi = today.get("min"), today.get("max")
        rng = ""
        if lo is not None and hi is not None:
            rng = "%d~%d℃" % (round(float(lo)), round(float(hi)))
        t = d.get("temp")
        t_txt = ""
        if t is not None:
            t_txt = "，实时 %d℃" % round(float(t))
        return "%s%s%s" % (d.get("text") or "", ("（" + rng + "）" if rng else ""), t_txt)
    except Exception:
        return ""
