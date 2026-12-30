// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:stories/emoji_data.dart';
import 'package:stories/games/game_scores.dart';
import 'package:stories/user_profile.dart';
import 'package:stories/version.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('UserProfile load/save and phoneMasked', () async {
    SharedPreferences.setMockInitialValues({
      'user_profile': jsonEncode({
        'name': '小明',
        'gender': '男',
        'region': '山东',
        'phone': '13812345678',
        'wxid': 'wx_abc',
        'signature': 'hi',
        'pat': 'p',
        'avatar': '',
      }),
    });
    final p = await UserProfile.load();
    expect(p.name, '小明');
    expect(p.gender, '男');
    expect(p.region, '山东');
    expect(p.phone, '13812345678');
    expect(p.wxid, 'wx_abc');
    expect(p.phoneMasked, '138******78');
    expect(UserProfile(phone: '12345').phoneMasked, '12345');

    p.name = '小红';
    await p.save();
    final prefs = await SharedPreferences.getInstance();
    final saved = (jsonDecode(prefs.getString('user_profile')!) as Map).cast<String, dynamic>();
    expect(saved['name'], '小红');
    expect(saved['wxid'], 'wx_abc');
  });

  test('GameScores keeps the highest score only', () async {
    SharedPreferences.setMockInitialValues({});
    expect(await GameScores.best('2048'), 0);
    await GameScores.save('2048', 120);
    expect(await GameScores.best('2048'), 120);
    await GameScores.save('2048', 80);
    expect(await GameScores.best('2048'), 120);
    await GameScores.save('2048', 200);
    expect(await GameScores.best('2048'), 200);
    expect(await GameScores.best('jump'), 0);
  });

  test('EmojiData categories and emojiOf', () {
    expect(kEmojiCats, isNotEmpty);
    for (final cat in kEmojiCats) {
      expect(cat.name, isNotEmpty);
      expect(cat.items, isNotEmpty);
    }
    expect(emojiOf('😀 笑脸 开心'), '😀');
    expect(emojiOf('😀'), '😀');
  });

  test('kAppVersion uses semantic x.y.z format', () {
    expect(RegExp(r'^\d+\.\d+\.\d+$').hasMatch(kAppVersion), isTrue);
  });
}
