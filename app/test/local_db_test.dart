// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stories/local_db.dart';
import 'package:stories/util.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('plugins.flutter.io/path_provider');
  late Directory docDir;
  late Directory tmpDir;

  setUpAll(() async {
    docDir = await Directory.systemTemp.createTemp('stories_localdb_doc_');
    tmpDir = await Directory.systemTemp.createTemp('stories_localdb_tmp_');
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
      if (call.method == 'getApplicationDocumentsDirectory') return docDir.path;
      if (call.method == 'getTemporaryDirectory') return tmpDir.path;
      return null;
    });
    await LocalDb.init();
  });

  tearDownAll(() async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
    try {
      await docDir.delete(recursive: true);
    } catch (_) {}
    try {
      await tmpDir.delete(recursive: true);
    } catch (_) {}
  });

  Map<String, dynamic> sampleChar(int id, String name) => {
        'id': id,
        'name': name,
        'avatar': '',
        'description': '',
        'greeting': '',
        'enabled': 1,
        'chat': {'photo_enabled': true},
        'last': {'content': '你好', 'ts': 1700000000},
      };

  test('LocalDb upsertChar/setLastRead 脏检查：无变化不重写文件，allChars 不污染缓存', () async {
    const cid = 9101;
    await LocalDb.upsertChar(sampleChar(cid, '小甲'));
    await LocalDb.flush();

    // allChars 返回带 draft 的副本，不应往内部缓存塞入 draft 字段
    final list = await LocalDb.allChars();
    expect(list.any((c) => c['id'] == cid && c.containsKey('draft')), isTrue);
    final one = await LocalDb.getChar(cid);
    expect(one, isNotNull);

    final cacheFile = File('${docDir.path}${Platform.pathSeparator}stories_cache.json');
    final st1 = await cacheFile.stat();

    // 字段完全没变：upsertChar / setLastRead / updateChatJson 均不应触发全量重写
    await LocalDb.upsertChar(sampleChar(cid, '小甲'));
    await LocalDb.setLastRead(cid, 0);
    await LocalDb.updateChatJson(cid, {'photo_enabled': true});
    await LocalDb.flush();
    final st2 = await cacheFile.stat();
    expect(st2.modified, st1.modified, reason: '无脏数据时不应重写缓存文件');

    // 改变字段则应触发写入
    await LocalDb.setLastRead(cid, 12345);
    await LocalDb.flush();
    expect(await LocalDb.lastRead(cid), 12345);
    final st3 = await cacheFile.stat();
    expect(st3.modified.isAfter(st2.modified), isTrue);
    // 缓存文件仍是合法 JSON
    final decoded = jsonDecode(await cacheFile.readAsString()) as Map<String, dynamic>;
    expect(decoded['chars'], isA<Map<String, dynamic>>());
  });

  test('LocalDb 消息统计不复制列表且结果正确，并发 flush 不丢草稿', () async {
    const cid = 9102;
    await LocalDb.upsertChar(sampleChar(cid, '小乙'));
    await LocalDb.setLastRead(cid, 10);
    await LocalDb.insertMessages(cid, [
      {'id': 9, 'role': 'character', 'content': '旧', 'ts': 1},
      {'id': 11, 'role': 'character', 'content': '新1', 'ts': 2},
      {'id': 12, 'role': 'user', 'content': '我', 'ts': 3},
      {'id': 13, 'role': 'character', 'content': '新2', 'ts': 4},
    ]);
    expect(await LocalDb.maxId(cid), 13);
    expect(await LocalDb.countLocal(cid), 4);
    expect(await LocalDb.unreadCount(cid), 2);

    // 模拟定时保存已在途时退后台并发 flush + 连续改草稿
    for (var i = 0; i < 5; i++) {
      await LocalDb.setDraft(cid, '草稿版本 $i');
      await Future.wait([LocalDb.flush(), LocalDb.flush()]);
    }
    expect(await LocalDb.draft(cid), '草稿版本 4');
    final draftFile = File('${docDir.path}${Platform.pathSeparator}stories_drafts.json');
    final d = jsonDecode(await draftFile.readAsString()) as Map<String, dynamic>;
    expect(d['$cid'], '草稿版本 4');
  });

  test('cleanupTempCache 清理过期 rec_ 录音但不误删新文件或其它文件', () async {
    final now = DateTime.now();
    final oldRec = File('${tmpDir.path}${Platform.pathSeparator}rec_old_test.m4a');
    final newRec = File('${tmpDir.path}${Platform.pathSeparator}rec_new_test.m4a');
    final keepOther = File('${tmpDir.path}${Platform.pathSeparator}keep_old_test.tmp');
    for (final f in [oldRec, newRec, keepOther]) {
      await f.writeAsString('x');
    }
    await oldRec.setLastModified(now.subtract(const Duration(days: 5)));
    await keepOther.setLastModified(now.subtract(const Duration(days: 5)));
    await newRec.setLastModified(now);

    await cleanupTempCache(days: 3);

    expect(await oldRec.exists(), isFalse);
    expect(await newRec.exists(), isTrue);
    expect(await keepOther.exists(), isTrue);
  });
}
