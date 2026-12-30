import 'package:flutter/material.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../api.dart';
import '../util.dart';
import '../version.dart';

/// 小程序 WebView 容器（服务端托管 HTML + token 注入）
class MiniAppWebPage extends StatefulWidget {
  final Map<String, dynamic> app;
  const MiniAppWebPage({super.key, required this.app});

  @override
  State<MiniAppWebPage> createState() => _MiniAppWebPageState();
}

class _MiniAppWebPageState extends State<MiniAppWebPage> {
  late final WebViewController _ctl;
  int _progress = 0;
  bool _failed = false;

  /// 构建小程序页 URL：每个小程序都申请自己的最小作用域票据（balance / mini:<app>）
  Future<String> _buildUrl() async {
    final id = '${widget.app['id']}';
    final scope = id == 'balance' ? 'balance' : 'mini:$id';
    final scoped = await Api.ticketForScope(scope);
    if (scoped.isEmpty) return '';
    final base = fullUrl('/miniapps/$id/index.html', token: scoped);
    if (base.isEmpty) return '';
    return '$base&v=${Uri.encodeComponent(kAppVersion)}';
  }

  Future<void> _load() async {
    final url = await _buildUrl();
    if (!mounted) return;
    if (url.isEmpty) {
      setState(() => _failed = true);
      return;
    }
    await _ctl.loadRequest(Uri.parse(url));
  }

  @override
  void initState() {
    super.initState();
    _ctl = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xFFF7F7F7))
      ..setNavigationDelegate(NavigationDelegate(
        onProgress: (p) {
          if (mounted) setState(() => _progress = p);
        },
        onWebResourceError: (e) {
          if (e.isForMainFrame == true && mounted) setState(() => _failed = true);
        },
        onNavigationRequest: (req) {
          // 只放行与服务器完全同源（scheme + host + port 一致）的页面导航，
          // 避免同 IP 的其它端口服务被小程序 WebView 打开。
          final u = Uri.tryParse(req.url);
          if (isSameOrigin(u, apiBase)) {
            return NavigationDecision.navigate;
          }
          return NavigationDecision.prevent;
        },
      ));
    _load();
  }

  void _reload() {
    setState(() {
      _failed = false;
      _progress = 0;
    });
    _load();
  }

  Future<void> _goBackOrClose() async {
    try {
      if (await _ctl.canGoBack()) {
        await _ctl.goBack();
        return;
      }
    } catch (_) {}
    if (mounted) Navigator.of(context).pop(); // 不能走 maybePop：canPop=false 时会再次回调 onPopInvoked 形成死循环
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (didPop) return;
        _goBackOrClose();
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text('${widget.app['name'] ?? '小程序'}'),
          actions: [
            IconButton(icon: const Icon(Icons.refresh, size: 22), tooltip: '刷新', onPressed: _reload),
            const SizedBox(width: 4),
          ],
        ),
        body: Column(children: [
          if (_progress < 100 && !_failed)
            LinearProgressIndicator(value: _progress > 0 ? _progress / 100 : null, minHeight: 2),
          Expanded(
            child: _failed
                ? Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      const Text('小程序加载失败，请检查网络', style: TextStyle(color: Colors.grey)),
                      const SizedBox(height: 12),
                      FilledButton(onPressed: _reload, child: const Text('重试')),
                    ]),
                  )
                : WebViewWidget(controller: _ctl),
          ),
        ]),
      ),
    );
  }
}
