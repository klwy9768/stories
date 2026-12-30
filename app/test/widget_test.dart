// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:stories/games/games_hub_page.dart';
import 'package:stories/pages/license_page.dart';
import 'package:stories/util.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('DefaultAvatar renders fallback icon without url', (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(body: DefaultAvatar(url: null)),
    ));
    expect(find.byIcon(Icons.person), findsOneWidget);
  });

  testWidgets('OpenSourceLicensePage renders component list and bottom sheet', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: OpenSourceLicensePage()));
    expect(find.text('Flutter / Dart'), findsOneWidget);
    expect(find.text('record'), findsOneWidget);
    expect(find.text('Material Icons'), findsOneWidget);

    await tester.tap(find.text('Flutter / Dart'));
    await tester.pumpAndSettle();
    expect(find.text('许可证：BSD-3-Clause'), findsOneWidget);
    expect(find.text('https://github.com/flutter/flutter'), findsOneWidget);
  });

  testWidgets('GamesHubPage lists built-in games with best scores', (tester) async {
    SharedPreferences.setMockInitialValues({'game_best_2048': 777});
    await tester.pumpWidget(const MaterialApp(home: GamesHubPage()));
    await tester.pumpAndSettle();
    expect(find.text('2048'), findsOneWidget);
    expect(find.text('星尘战机'), findsOneWidget);
    expect(find.text('最高分 777'), findsOneWidget);
  });
}
