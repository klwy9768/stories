// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
import 'package:flutter_test/flutter_test.dart';
import 'package:stories/api.dart' as api;
import 'package:stories/util.dart';

void main() {
  setUp(() {
    api.apiBase = 'https://example.test';
    api.urlTicket = '';
  });

  group('fullUrl / avatarFull', () {
    test('empty and absolute URLs', () {
      expect(fullUrl(null), '');
      expect(fullUrl(''), '');
      expect(fullUrl('https://cdn.test/a.png'), 'https://cdn.test/a.png');
      expect(fullUrl('http://cdn.test/a.png'), 'http://cdn.test/a.png');
      expect(avatarFull(null), isNull);
      expect(avatarFull(''), isNull);
      expect(avatarFull('file:///tmp/a.png'), 'file:///tmp/a.png');
      expect(avatarFull('https://cdn.test/a.png'), 'https://cdn.test/a.png');
    });

    test('uses only short-lived ticket, never falls back to app token', () {
      expect(fullUrl('/uploads/a.png'), '');
      expect(fullUrl('/uploads/a.png', token: 't1'), 'https://example.test/uploads/a.png?token=t1');
      expect(fullUrl('/media/a.mp3?x=1', token: 't1'),
          'https://example.test/media/a.mp3?x=1&token=t1');
      api.urlTicket = 'global-ticket';
      expect(avatarFull('/uploads/a.png'), 'https://example.test/uploads/a.png?token=global-ticket');
    });
  });

  group('origin / external URL safety', () {
    test('isSameOrigin requires exact scheme + host + port', () {
      const base = 'https://example.test';
      expect(isSameOrigin(Uri.parse('https://example.test/miniapps/a/index.html'), base), isTrue);
      expect(isSameOrigin(Uri.parse('https://example.test:443/a'), base), isTrue);
      expect(isSameOrigin(Uri.parse('https://example.test:8022/a'), base), isFalse);
      expect(isSameOrigin(Uri.parse('http://example.test/a'), base), isFalse);
      expect(isSameOrigin(Uri.parse('https://evil.test/a'), base), isFalse);
      expect(isSameOrigin(null, base), isFalse);
      expect(isSameOrigin(Uri.parse('http://10.0.2.2:8001/a'), 'http://10.0.2.2:8001'), isTrue);
      expect(isSameOrigin(Uri.parse('http://10.0.2.2:8022/a'), 'http://10.0.2.2:8001'), isFalse);
      expect(isSameOrigin(Uri.parse('http://example.com/a'), 'http://example.com'), isFalse);
    });

    test('isSafeExternalWebUrl blocks internal and obfuscated hosts', () {
      expect(isSafeExternalWebUrl('https://example.com/news'), isTrue);
      expect(isSafeExternalWebUrl('http://example.com/a?b=1'), isTrue);
      expect(isSafeExternalWebUrl('https://8.8.8.8/'), isTrue);
      expect(isSafeExternalWebUrl('https://[2606:4700:4700::1111]/'), isTrue);
      for (final u in [
        'file:///etc/passwd',
        'javascript:alert(1)',
        'data:text/html,hi',
        'http://localhost/',
        'http://127.0.0.1/',
        'http://10.0.0.1/',
        'http://192.168.1.1/',
        'http://172.16.0.1/',
        'http://169.254.169.254/',
        'http://100.64.0.1/',
        'http://0.0.0.0/',
        'http://2130706433/',
        'http://0x7f000001/',
        'http://127.1/',
        'http://[::1]/',
        'http://[fc00::1]/',
        'http://[::ffff:127.0.0.1]/',
        'http://intranet/',
        'http://printer.local/',
      ]) {
        expect(isSafeExternalWebUrl(u), isFalse, reason: u);
      }
    });
  });

  group('cleanMetaTime', () {
    test('strips time annotations and orphan brackets', () {
      expect(cleanMetaTime(''), '');
      expect(cleanMetaTime('你好'), '你好');
      expect(cleanMetaTime('[2026-10-23 12:30] 你好'), '你好');
      expect(cleanMetaTime('（今天 12:30）你好'), '你好');
      expect(cleanMetaTime('你好（12:30）'), '你好');
      expect(cleanMetaTime('[12:30]\n你好'), '你好');
      expect(cleanMetaTime('（别忘了 12:30 开会）'), '（别忘了 12:30 开会）');
    });
  });

  group('time formatting', () {
    String hm(DateTime d) =>
        '${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';

    test('fmtTime handles null/zero and day buckets', () {
      expect(fmtTime(null), '');
      expect(fmtTime(0), '');
      final now = DateTime.now();
      final today = DateTime(now.year, now.month, now.day, 13, 5);
      expect(fmtTime(today.millisecondsSinceEpoch / 1000), '13:05');
      final yesterday = DateTime(now.year, now.month, now.day, 13, 5)
          .subtract(const Duration(days: 1));
      expect(fmtTime(yesterday.millisecondsSinceEpoch / 1000), '昨天');
      final weekAgo = DateTime(now.year, now.month, now.day, 13, 5)
          .subtract(const Duration(days: 4));
      expect(fmtTime(weekAgo.millisecondsSinceEpoch / 1000),
          ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][weekAgo.weekday - 1]);
    });

    test('wechatChatTime includes weekday and date as needed', () {
      expect(wechatChatTime(null), '');
      expect(wechatChatTime(0), '');
      final now = DateTime.now();
      final today = DateTime(now.year, now.month, now.day, 13, 5);
      expect(wechatChatTime(today.millisecondsSinceEpoch / 1000), '13:05');
      final yesterday = DateTime(now.year, now.month, now.day, 13, 5)
          .subtract(const Duration(days: 1));
      expect(wechatChatTime(yesterday.millisecondsSinceEpoch / 1000), '昨天 ${hm(yesterday)}');
      final threeDays = DateTime(now.year, now.month, now.day, 13, 5)
          .subtract(const Duration(days: 3));
      const wd = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'];
      expect(wechatChatTime(threeDays.millisecondsSinceEpoch / 1000),
          '${wd[threeDays.weekday - 1]} ${hm(threeDays)}');
      final old = DateTime(2024, 3, 5, 13, 13);
      expect(wechatChatTime(old.millisecondsSinceEpoch / 1000), '2024年3月5日 13:13');
    });

    test('fmtBytes formats B/KB/MB/GB', () {
      expect(fmtBytes(null), '0 B');
      expect(fmtBytes(0), '0 B');
      expect(fmtBytes(512), '512 B');
      expect(fmtBytes(1024), '1.0 KB');
      expect(fmtBytes(1536), '1.5 KB');
      expect(fmtBytes(1024 * 1024), '1.0 MB');
      expect(fmtBytes(1024 * 1024 * 1024), '1.00 GB');
    });
  });
}
