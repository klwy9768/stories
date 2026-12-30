// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import 'secrets.dart';

/// App 端日志：本地打印 + 批量上报到服务器（后台服务/主进程通用）
class Log {
  static String baseUrl = 'https://your-server.example.com';
  static final List<Map<String, dynamic>> _buf = [];
  static Timer? _flushTimer;
  static Timer? _heartbeatTimer;
  static String _device = '';
  static bool enabled = true;

  /// 防泄露兜底：即使某处误把带 token 的 URL 写入日志，也要先抹掉票据值
  static String _redact(String s) {
    try {
      return s.replaceAllMapped(
          RegExp(r'([?&]token=)[^&\s]+'), (m) => '${m.group(1)}***');
    } catch (_) {
      return s;
    }
  }

  static void init() {
    try {
      _device = '${Platform.operatingSystem} ${Platform.operatingSystemVersion}';
    } catch (_) {
      _device = 'unknown';
    }
    // 心跳：每 5 分钟一次即可，避免频繁唤醒；写入后由非空缓冲触发一次合并上报
    _heartbeatTimer ??= Timer.periodic(const Duration(minutes: 5), (_) {
      if (enabled) log('heartbeat', 'alive');
    });
    _loadPref();
    log('lifecycle', '===== app start =====');
    log('lifecycle', 'Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>');
  }

  static Future<void> _loadPref() async {
    try {
      final p = await SharedPreferences.getInstance();
      enabled = p.getBool('log_enabled') ?? true;
    } catch (_) {}
  }

  static void _scheduleFlush() {
    if (_flushTimer != null) return;
    _flushTimer = Timer(const Duration(seconds: 8), () {
      _flushTimer = null;
      flush();
    });
  }

  static void log(String tag, String message, {String level = 'INFO'}) {
    final safe = _redact(message);
    try {
      debugPrint('[$level][$tag] $safe');
    } catch (_) {}
    if (!enabled) return;
    try {
      if (_buf.length >= 300) _buf.removeAt(0);
      _buf.add({
        'level': level,
        'tag': tag,
        'message': safe.length > 1800 ? safe.substring(0, 1800) : safe,
        'ts': DateTime.now().millisecondsSinceEpoch / 1000.0,
        'device': _device,
      });
      _scheduleFlush();
    } catch (_) {}
  }

  static void error(String tag, Object e, [StackTrace? st]) {
    final msg = st != null ? '$e\n$st' : '$e';
    log(tag, msg, level: 'ERROR');
  }

  static Future<void> flush() async {
    _flushTimer?.cancel();
    _flushTimer = null;
    if (_buf.isEmpty) return;
    final batch = List<Map<String, dynamic>>.from(_buf);
    _buf.clear();
    try {
      await http
          .post(Uri.parse('$baseUrl/api/app_log'),
              headers: {'Content-Type': 'application/json', 'X-App-Token': appToken},
              body: json.encode({'logs': batch}))
          .timeout(const Duration(seconds: 15));
    } catch (_) {
      // 上报失败直接丢弃，避免堆积拖慢 App
    }
  }
}
