# -*- coding: utf-8 -*-
# Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
# SPDX-License-Identifier: MIT
"""Stories 媒体链路测试：默认离线（桩替换），设置 RUN_MEDIA_API=1 才打真实接口"""
import io
import json
import os
import shutil
import sys
sys.dont_write_bytecode = True
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = _HERE if os.path.exists(os.path.join(_HERE, "main.py")) else os.path.dirname(_HERE)
TEST_DATA = os.path.join(_BACKEND, "_test_media_%d" % os.getpid())
if os.path.exists(TEST_DATA):
    shutil.rmtree(TEST_DATA)
os.environ["STORIES_DATA_DIR"] = TEST_DATA
os.environ["STORIES_ALLOW_NO_AUTH"] = "1"
os.environ["STORIES_NO_WAKE_LOOP"] = "1"
sys.path.insert(0, _BACKEND)

import media
import db
import main  # 初始化目录与 DB

LIVE = os.environ.get("RUN_MEDIA_API") == "1"

ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  [OK] %s" % name + (" | %s" % detail if detail else ""))
    else:
        fail += 1
        print("  [FAIL] %s" % name + (" | %s" % detail if detail else ""))


PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d4944415478da63fcffff3f030005fe02fea72d7b2c0000000049454e44ae426082"
)


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def read(self, n=-1):
        return self._payload if n is None or n < 0 else self._payload[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


_calls = []
_payloads = []


def _fake_urlopen(req, timeout=0):
    url = getattr(req, "full_url", str(req))
    _calls.append(url)
    body = getattr(req, "data", None)
    if body:
        try:
            _payloads.append(json.loads(body.decode("utf-8")))
        except Exception:
            _payloads.append({})
    if "t2a_v2" in url:
        audio = b"ID3" + b"\x00" * 997
        return _Resp(json.dumps({
            "base_resp": {"status_code": 0},
            "data": {"audio": audio.hex()},
            "extra_info": {"audio_length": 1500, "audio_size": len(audio)},
        }).encode("utf-8"))
    if "images/generations" in url:
        return _Resp(json.dumps({"data": [{"url": "https://example.com/x.png"}]}).encode("utf-8"))
    if url.endswith("x.png"):
        return _Resp(PNG)
    raise AssertionError("unexpected url: " + url)


print("=" * 60)
if LIVE:
    print("[1] MiniMax TTS（真实接口，RUN_MEDIA_API=1）")
    t0 = time.time()
    r = media.tts_minimax("你好呀，这是媒体链路测试。")
    check("TTS 返回 url", "url" in r, str(r)[:100])
    if "url" in r:
        path = os.path.join(TEST_DATA, r["url"].replace("/media/", "media/").replace("/", os.sep))
        check("音频文件存在", os.path.exists(path), "%.1fs" % (time.time() - t0))
        check("时长 > 0", r.get("duration", 0) > 0, str(r.get("duration")))

    print("\n[2] Seedream 照片（真实接口）")
    g = media.generate_photo("一只橘猫蜷在窗台晒太阳")
    check("照片返回 url", "url" in g, str(g)[:120])
else:
    print("[1] MiniMax TTS（离线桩）")
    _orig = media.urllib.request.urlopen
    _orig_emo = media._tts_choose_emotion
    _orig_open_safe = media.netguard.open_safe
    media.urllib.request.urlopen = _fake_urlopen
    media.netguard.open_safe = _fake_urlopen
    media._tts_choose_emotion = lambda text, context="": "neutral"  # 离线：不走判定模型
    try:
        t0 = time.time()
        r = media.tts_minimax("你好呀，这是离线测试。")
        check("TTS 返回 url", "url" in r and r["url"].startswith("/media/audio/"), str(r)[:100])
        path = os.path.join(TEST_DATA, r["url"].replace("/media/", "media/").replace("/", os.sep))
        check("音频文件落盘", os.path.exists(path) and os.path.getsize(path) > 0,
              "%.2fs" % (time.time() - t0))
        check("时长取接口 extra_info", abs(float(r.get("duration") or 0) - 1.5) < 1e-6,
              str(r.get("duration")))
        check("大小取接口 extra_info", r.get("size") == 1000, str(r.get("size")))

        p = _payloads[0] if _payloads else {}
        vs = p.get("voice_setting") or {}
        check("请求带模型与音色", p.get("model") and vs.get("voice_id"), str(p)[:80])
        check("情绪在 8 种之内",
              vs.get("emotion") in ("neutral", "happy", "sad", "angry", "fearful",
                                    "disgusted", "surprised", "calm"), str(vs.get("emotion")))
        check("请求参数完整", (p.get("audio_setting") or {}).get("format") == "mp3"
              and p.get("output_format") == "hex")

        n_before = len(_calls)
        r2 = media.tts_minimax("你好呀，这是离线测试。")
        check("相同文本命中缓存", r2.get("cached") is True, str(r2)[:80])
        check("缓存命中不再请求接口", len(_calls) == n_before, "%d -> %d" % (n_before, len(_calls)))

        check("空文本直接报错", "error" in media.tts_minimax("   "))

        print("\n[2] Seedream 照片（离线桩）")
        g = media.generate_photo("一只橘猫蜷在窗台晒太阳")
        check("照片返回 url", "url" in g and g["url"].startswith("/media/photos/"), str(g)[:100])
        p_path = os.path.join(TEST_DATA, g["url"].replace("/media/", "media/").replace("/", os.sep))
        check("图片落盘", os.path.exists(p_path) and os.path.getsize(p_path) == len(PNG),
              str(os.path.getsize(p_path) if os.path.exists(p_path) else -1))
        photo_payload = _payloads[-1] if _payloads else {}
        check("照片请求带 prompt", photo_payload.get("prompt") == "一只橘猫蜷在窗台晒太阳",
              str(photo_payload)[:80])
    finally:
        media.urllib.request.urlopen = _orig
        media._tts_choose_emotion = _orig_emo

print("\n[3] 表情消息流程")
os.makedirs(os.path.join(TEST_DATA, "uploads", "stickers"), exist_ok=True)
with open(os.path.join(TEST_DATA, "uploads", "stickers", "st_test.png"), "wb") as f:
    f.write(PNG)
db.add_sticker("st_test.png", "微笑", "开心,问候")
cid = db.create_character({"name": "测试", "fields": {}, "greeting": "嗨"})
db.add_pending(cid, "微笑", kind="sticker", ts=time.time() - 1)
main._process_pending(cid)
msgs = db.get_messages(cid)
st = [m for m in msgs if m["kind"] == "sticker"]
check("表情消息已发送",
      len(st) == 1 and st[0]["media_url"] == "/uploads/stickers/st_test.png",
      str(st[-1] if st else None)[:80])

print("\n[4] 语音转写：DeepSeek ASR 优先 + 回退")
import wave as _wave
import ai as _ai

wav_path = os.path.join(TEST_DATA, "asr_test.wav")
with _wave.open(wav_path, "wb") as _wf:
    _wf.setnchannels(1)
    _wf.setsampwidth(2)
    _wf.setframerate(16000)
    _wf.writeframes(b"\x00\x00" * 16000)
_ch = media._asr_direct_wav_chunks(wav_path)
check("WAV 切片为合规 ASR 请求块",
      bool(_ch) and len(_ch) == 1 and _ch[0][:4] == b"RIFF" and len(_ch[0]) < media._ASR_MAX_BYTES,
      str((len(_ch or []), len((_ch or [b""])[0]))))

long_wav = os.path.join(TEST_DATA, "asr_long.wav")
with _wave.open(long_wav, "wb") as _wf:
    _wf.setnchannels(1)
    _wf.setsampwidth(2)
    _wf.setframerate(16000)
    _wf.writeframes(b"\x00\x00" * (16000 * 225))
_ch2 = media._asr_direct_wav_chunks(long_wav)
check("超过 120s 的 WAV 自动分块（每块 ≤110s / 8MiB）",
      bool(_ch2) and len(_ch2) == 3 and all(len(c) < media._ASR_MAX_BYTES for c in _ch2),
      str(len(_ch2 or [])))

_orig_chunks = media._asr_chunks
_orig_audio_call = media._audio_call
_orig_ds = _ai.deepseek_asr
_acalls = []
media._asr_chunks = lambda p: _ch
_ai.deepseek_asr = lambda data, filename="audio.wav", timeout=120: "  你好世界  "
media._audio_call = lambda p, m, pr: (_acalls.append(m) or "旧转述")
try:
    r = media.transcribe_audio(wav_path)
    check("优先走 DeepSeek ASR 且不回退", r == "你好世界" and not _acalls, repr(r))
    _ai.deepseek_asr = lambda *a, **k: ""
    r = media.transcribe_audio(wav_path)
    check("ASR 成功但空文本不误回退", r == "" and not _acalls, repr(r))
    _ai.deepseek_asr = lambda *a, **k: None
    r = media.transcribe_audio(wav_path)
    check("ASR 失败回退旧转述链路", r == "旧转述" and len(_acalls) == 1, repr(r))
finally:
    media._asr_chunks = _orig_chunks
    media._audio_call = _orig_audio_call
    _ai.deepseek_asr = _orig_ds
    _acalls.clear()

_orig_open = _ai.urllib.request.urlopen
_orig_keys = _ai._deepseek_keys
_orig_base = _ai._deepseek_base_of
_orig_cd = dict(_ai._key_cooldown)
_seen = {}


class _AsrResp:
    def __init__(self, payload):
        if isinstance(payload, str):
            self._b = payload.encode("utf-8")
        else:
            self._b = json.dumps(payload).encode("utf-8")

    def read(self, n=-1):
        return self._b if n is None or n < 0 else self._b[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_asr_open(req, timeout=0):
    _seen["url"] = req.full_url
    _seen["auth"] = req.get_header("Authorization")
    _seen["body"] = req.data or b""
    return _AsrResp({"request_id": "r1", "text": "识别结果", "duration_ms": 1200})


_ai._deepseek_keys = lambda: ["sk-unit-test-1"]
_ai._deepseek_base_of = lambda keys: {keys[0]: "https://api.deepseek.com/v1"}
_ai.urllib.request.urlopen = _fake_asr_open
try:
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 调用 /v1/tools/asr 的 multipart file 字段",
          r == "识别结果" and _seen.get("url") == "https://api.deepseek.com/v1/tools/asr"
          and b'name="file"' in _seen.get("body", b"")
          and b"RIFF....WAVE" in _seen.get("body", b""), str(_seen.get("url")))
    check("ASR 请求带 Bearer 鉴权", _seen.get("auth") == "Bearer sk-unit-test-1",
          str(_seen.get("auth"))[:20])
    _ai._deepseek_base_of = lambda keys: {keys[0]: "https://relay.example.com/v1"}
    _called = []
    _ai.urllib.request.urlopen = lambda req, timeout=0: (_called.append(1) or _AsrResp({}))
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("非官方 base 跳过 ASR（不误发中转）", r is None and not _called, str(r))
    r = _ai.deepseek_asr(b"x" * (8 * 1024 * 1024 + 1), "audio.wav")
    check("ASR 超过 8MiB 直接拒绝", r is None, str(r))

    # 错误状态与多 Key 故障转移
    _ai._deepseek_keys = lambda: ["sk-unit-test-1", "sk-unit-test-2"]
    _ai._deepseek_base_of = lambda keys: {k: "https://api.deepseek.com/v1" for k in keys}
    _ai._key_cooldown.clear()
    _calls = []

    def _install(status_by_key, payload_by_key=None):
        payload_by_key = payload_by_key or {}

        def _open(req, timeout=0):
            key = (req.get_header("Authorization") or "").replace("Bearer ", "")
            _calls.append(key)
            st = status_by_key.get(key, 200)
            body = payload_by_key.get(key, {"text": "OK", "duration_ms": 100})
            raw = body if isinstance(body, str) else json.dumps(body)
            if st != 200:
                raise _ai.urllib.error.HTTPError(
                    req.full_url, st, "err", {}, io.BytesIO(raw.encode("utf-8")))
            return _AsrResp(raw)
        _ai.urllib.request.urlopen = _open

    _install({"sk-unit-test-1": 402}, {"sk-unit-test-1": '{"error":"insufficient balance"}'})
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 账号余额不足时换下一把 Key",
          r == "OK" and _calls == ["sk-unit-test-1", "sk-unit-test-2"],
          str(_calls))
    check("ASR 余额不足 Key 进入长冷却（>600s）",
          _ai._key_cooldown.get("sk-unit-test-1", 0) > time.time() + 600)

    _calls.clear()
    _ai._key_cooldown.clear()
    _install({"sk-unit-test-1": 429})
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 429 限流时换下一把 Key", r == "OK" and len(_calls) == 2, str(_calls))
    _cd429 = _ai._key_cooldown.get("sk-unit-test-1", 0) - time.time()
    check("ASR 429 只短冷却（≤120s，避免拖累对话）", 0 < _cd429 <= 120, str(round(_cd429, 1)))

    _calls.clear()
    _ai._key_cooldown.clear()
    _install({"sk-unit-test-1": 400})
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 400 格式错误不换 Key、直接回退", r is None and _calls == ["sk-unit-test-1"], str(_calls))

    _calls.clear()
    _install({"sk-unit-test-1": 413})
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 413 超限直接失败、不重试", r is None and _calls == ["sk-unit-test-1"], str(_calls))

    _calls.clear()
    _install({"sk-unit-test-1": 503})
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 503 服务繁忙时换 Key", r == "OK" and len(_calls) == 2, str(_calls))

    _calls.clear()
    _ai._key_cooldown.clear()
    _install({}, {"sk-unit-test-1": "{not-json"})
    r = _ai.deepseek_asr(b"RIFF....WAVE", "audio.wav")
    check("ASR 响应非法 JSON 不抛异常且换 Key",
          r == "OK" and _calls == ["sk-unit-test-1", "sk-unit-test-2"], str(_calls))
finally:
    _ai.urllib.request.urlopen = _orig_open
    _ai._deepseek_keys = _orig_keys
    _ai._deepseek_base_of = _orig_base
    _ai._key_cooldown.clear()
    _ai._key_cooldown.update(_orig_cd)

# 多分块拼接 + 非法 WAV 拒绝
_orig_chunks = media._asr_chunks
_orig_ds = _ai.deepseek_asr
try:
    media._asr_chunks = lambda p: [b"wav1", b"wav2"]
    _ai.deepseek_asr = lambda data, filename="audio.wav", timeout=120: (
        "你好" if data == b"wav1" else "世界")
    check("ASR 多分块中文结果无缝拼接", media._deepseek_asr(wav_path) == "你好世界",
          repr(media._deepseek_asr(wav_path)))
    _ai.deepseek_asr = lambda data, filename="audio.wav", timeout=120: (
        "hello" if data == b"wav1" else "world")
    check("ASR 多分块英文结果补空格", media._deepseek_asr(wav_path) == "hello world",
          repr(media._deepseek_asr(wav_path)))
    _ai.deepseek_asr = lambda *a, **k: None
    check("ASR 中途某块失败整体回退", media._deepseek_asr(wav_path) is None)
finally:
    media._asr_chunks = _orig_chunks
    _ai.deepseek_asr = _orig_ds

bad_wav = os.path.join(TEST_DATA, "asr_bad_rate.wav")
with _wave.open(bad_wav, "wb") as _wf:
    _wf.setnchannels(1)
    _wf.setsampwidth(2)
    _wf.setframerate(11025)
    _wf.writeframes(b"\x00\x00" * 1000)
check("非白名单采样率 WAV 不送 ASR（交回旧链路）",
      media._asr_direct_wav_chunks(bad_wav) is None)
_8bit_wav = os.path.join(TEST_DATA, "asr_8bit.wav")
with _wave.open(_8bit_wav, "wb") as _wf:
    _wf.setnchannels(1)
    _wf.setsampwidth(1)
    _wf.setframerate(16000)
    _wf.writeframes(b"\x00" * 1000)
check("8-bit WAV 不送 ASR", media._asr_direct_wav_chunks(_8bit_wav) is None)

print("\n[ffmpeg 实测] 真实 ffmpeg 编码 m4a → _asr_chunks 转码 16k/16bit/单声道")
import math as _math
import struct as _struct
import subprocess as _sp

_ff = media._asr_ffmpeg_bin()
check("ffmpeg 二进制可用（ffmpeg 或 imageio-ffmpeg wheel 自带二进制）", bool(_ff), str(_ff))
if _ff:
    _src44 = os.path.join(TEST_DATA, "tone_44k_stereo.wav")
    _m4a = os.path.join(TEST_DATA, "tone.m4a")
    _sr = 44100
    _frames = bytearray()
    for _i in range(int(_sr * 1.2)):
        _v = int(12000 * _math.sin(2 * _math.pi * 440 * _i / _sr))
        _frames += _struct.pack("<hh", _v, _v)  # 立体声 44.1kHz → 验证重采样与混单声道
    with _wave.open(_src44, "wb") as _wf:
        _wf.setnchannels(2)
        _wf.setsampwidth(2)
        _wf.setframerate(_sr)
        _wf.writeframes(bytes(_frames))
    _enc = _sp.run([_ff, "-hide_banner", "-loglevel", "error", "-y", "-i", _src44, "-c:a", "aac", _m4a],
                   capture_output=True, timeout=30)
    check("ffmpeg 生成测试 m4a 成功", _enc.returncode == 0 and os.path.getsize(_m4a) > 0)
    _chunks = media._asr_chunks(_m4a)
    _params_ok = False
    if _chunks:
        _params_ok = True
        for _cb in _chunks:
            try:
                with _wave.open(io.BytesIO(_cb), "rb") as _wf2:
                    if (_wf2.getframerate(), _wf2.getsampwidth(), _wf2.getnchannels()) != (16000, 2, 1):
                        _params_ok = False
            except Exception:
                _params_ok = False
    check("m4a 经 _asr_chunks 产出 16kHz/16bit/单声道 WAV 块", bool(_chunks) and _params_ok)
# 验证无 PATH ffmpeg 时的 imageio-ffmpeg 回退（非 Docker pip install 场景）
_orig_env_ff = os.environ.pop("STORIES_FFMPEG", None)
_orig_which = media.shutil.which
try:
    media.shutil.which = lambda name: None
    _ff_fallback = media._asr_ffmpeg_bin()
finally:
    media.shutil.which = _orig_which
    if _orig_env_ff is not None:
        os.environ["STORIES_FFMPEG"] = _orig_env_ff
check("PATH 无 ffmpeg 时回退到 imageio_ffmpeg.get_ffmpeg_exe()",
      bool(_ff_fallback) and os.path.exists(_ff_fallback), str(_ff_fallback))

print("\n" + "=" * 60)
print("结果：%d 通过，%d 失败" % (ok, fail))

import time as _wait_time
_wait_time.sleep(1.2)  # 等待后台线程（摘要/向量化）收尾
try:
    db.get_conn().close()
except Exception:
    pass
try:
    import logging
    _lg = logging.getLogger("stories")
    for _h in list(_lg.handlers):
        try:
            _h.close()
        except Exception:
            pass
        _lg.removeHandler(_h)
    logging.shutdown()
except Exception:
    pass
try:
    if os.path.exists(TEST_DATA):
        shutil.rmtree(TEST_DATA)
except Exception:
    pass
if os.path.exists(TEST_DATA):
    import subprocess
    subprocess.Popen(
        [sys.executable, "-c",
         "import shutil,time; time.sleep(2); shutil.rmtree(r'%s', ignore_errors=True)" % TEST_DATA],
        creationflags=0x08000000 if os.name == "nt" else 0,
    )

sys.exit(0 if fail == 0 else 1)
