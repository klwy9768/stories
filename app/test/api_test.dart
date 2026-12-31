// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:stories/api.dart' as api;
import 'package:stories/log.dart' as api_log show Log;
import 'package:stories/secrets.dart' as app_secrets;

class _SeenRequest {
  final String method;
  final Uri uri;
  final String? token;
  final String body;

  _SeenRequest(this.method, this.uri, this.token, this.body);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late HttpServer server;
  final seen = <_SeenRequest>[];
  bool failNext = false;

  setUp(() async {
    seen.clear();
    failNext = false;
    HttpOverrides.global = null; // allow real loopback requests during tests
    api.apiBase = 'http://127.0.0.1:0';
    api.urlTicket = '';
    api.urlTicketExp = 0;
    app_secrets.appToken = 'test-token';
    SharedPreferences.setMockInitialValues({});

    server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    server.listen((req) async {
      final body = await utf8.decoder.bind(req).join();
      seen.add(_SeenRequest(req.method, req.uri, req.headers.value('X-App-Token'), body));
      req.response.headers.contentType = ContentType.json;
      if (req.uri.path == '/api/ticket') {
        final scope = req.uri.queryParameters['scope'] ?? '';
        req.response.write(jsonEncode({
          'ticket': scope.isEmpty ? 'generic-ticket' : 'scoped-$scope',
          'exp': 4102444800,
        }));
      } else if (failNext) {
        req.response.statusCode = 500;
        req.response.write(jsonEncode({'detail': 'boom'}));
      } else {
        req.response.write(jsonEncode({'ok': true}));
      }
      await req.response.close();
    });
    api.apiBase = 'http://127.0.0.1:${server.port}';
  });

  tearDown(() async {
    await server.close(force: true);
    api.apiBase = 'https://your-server.example.com';
    api.urlTicket = '';
    api.urlTicketExp = 0;
    app_secrets.appToken = '';
  });

  test('migrateBase upgrades legacy default http URL only', () {
    expect(api.migrateBase('http://your-server.example.com'), 'https://your-server.example.com');
    expect(api.migrateBase('http://your-server.example.com/api'),
        'https://your-server.example.com/api');
    expect(api.migrateBase('https://example.com'), 'https://example.com');
    expect(api.migrateBase('http://other.example.com'), 'http://other.example.com');
  });

  test('urlTicketUsable checks non-empty ticket and 30 minute safety margin', () {
    final now = DateTime.now().millisecondsSinceEpoch / 1000.0;
    expect(api.Api.urlTicketUsable, isFalse);
    api.urlTicket = 't';
    api.urlTicketExp = now + 100;
    expect(api.Api.urlTicketUsable, isFalse);
    api.urlTicketExp = now + 3600;
    expect(api.Api.urlTicketUsable, isTrue);
  });

  test('refreshUrlTicket/ensureUrlTicket fetch and reuse ticket', () async {
    await api.Api.ensureUrlTicket();
    expect(api.urlTicket, 'generic-ticket');
    expect(seen.length, 1);
    expect(seen.first.method, 'GET');
    expect(seen.first.uri.path, '/api/ticket');
    expect(seen.first.token, 'test-token');

    await api.Api.ensureUrlTicket();
    expect(seen.length, 1, reason: 'usable ticket should not trigger another request');

    api.urlTicketExp = 0;
    await api.Api.ensureUrlTicket();
    expect(seen.length, 2);
  });

  test('ticketForScope encodes scope and returns ticket', () async {
    final ticket = await api.Api.ticketForScope('mini:todo');
    expect(ticket, 'scoped-mini:todo');
    expect(seen.single.uri.path, '/api/ticket');
    expect(seen.single.uri.queryParameters['scope'], 'mini:todo');
    expect(seen.single.token, 'test-token');
  });

  test('GET/POST helpers send paths, query params, headers and JSON bodies', () async {
    expect(await api.Api.bootstrap(), {'ok': true});
    expect(seen.last.uri.path, '/api/bootstrap');
    expect(seen.last.token, 'test-token');

    await api.Api.chatMessages(7, 42, wait: true);
    expect(seen.last.uri.path, '/api/chat/messages');
    expect(seen.last.uri.queryParameters['character_id'], '7');
    expect(seen.last.uri.queryParameters['after_id'], '42');
    expect(seen.last.uri.queryParameters['wait'], 'true');

    await api.Api.memoryList(3, q: '你好 世界', limit: 5, offset: 2);
    expect(seen.last.uri.path, '/api/memory/list');
    expect(seen.last.uri.queryParameters['cid'], '3');
    expect(seen.last.uri.queryParameters['q'], '你好 世界');
    expect(seen.last.uri.queryParameters['limit'], '5');
    expect(seen.last.uri.queryParameters['offset'], '2');

    await api.Api.send(7, 'hello');
    expect(seen.last.method, 'POST');
    expect(seen.last.uri.path, '/api/chat/send');
    expect(seen.last.token, 'test-token');
    final payload = (jsonDecode(seen.last.body) as Map).cast<String, dynamic>();
    expect(payload['character_id'], 7);
    expect(payload['content'], 'hello');
  });

  test('non-2xx responses throw HttpException', () async {
    failNext = true;
    await expectLater(api.Api.bootstrap(), throwsA(isA<HttpException>()));
  });

  test('saveBase normalizes base and persists; saveToken trims and persists', () async {
    SharedPreferences.setMockInitialValues({});
    await api.Api.saveBase('example.com/');
    expect(api.apiBase, 'https://example.com');
    var prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('api_base'), 'https://example.com');

    await api.Api.saveBase('http://your-server.example.com');
    expect(api.apiBase, 'https://your-server.example.com');

    await api.Api.saveToken('  new-token  ');
    expect(app_secrets.appToken, 'new-token');
    prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('app_token'), 'new-token');

    await api.Api.saveToken('   ');
    expect(app_secrets.appToken, 'new-token');
  });

  test('loadBase migrates stored base, loads token and keeps usable ticket', () async {
    SharedPreferences.setMockInitialValues({
      'api_base': 'http://your-server.example.com',
      'app_token': 'persisted-token',
    });
    api.urlTicket = 'still-usable';
    api.urlTicketExp = DateTime.now().millisecondsSinceEpoch / 1000.0 + 3600;
    app_secrets.appToken = '';
    await api.Api.loadBase();
    if (api.kEnvApiBase.isNotEmpty) {
      expect(api.apiBase, api.migrateBase(api.kEnvApiBase),
          reason: 'compiled API_BASE keeps priority for server address');
    } else {
      expect(api.apiBase, 'https://your-server.example.com');
    }
    expect(app_secrets.appToken, 'persisted-token',
        reason: 'saved app_token must also load in API_BASE builds (matches background isolate)');
    expect(api_log.Log.baseUrl, api.apiBase);
    expect(seen, isEmpty, reason: 'usable ticket avoids network call during loadBase');
  });
}
