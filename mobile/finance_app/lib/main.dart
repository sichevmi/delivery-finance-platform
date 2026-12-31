import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:webview_flutter_android/webview_flutter_android.dart';

/// Адрес web-бухгалтерии.
///
/// По умолчанию — тестовый стенд: nginx раздаёт `web/dist` и проксирует `/api`
/// на backend, поэтому фронт и API живут на одном origin (CORS не нужен,
/// относительный `API_BASE = /api/v1` из web/src/api/client.ts работает как есть).
///
/// Переопределяется при сборке:
///   flutter build apk --dart-define=WEB_URL=http://192.168.1.10:5173/
const String kWebUrl = String.fromEnvironment(
  'WEB_URL',
  defaultValue: 'http://195.19.20.178/',
);

/// Фоллбэк-режим: грузить статику из `assets/web` вместо сервера.
///
/// Требует отдельной подготовки web-сборки (`base: "./"` в vite.config.ts,
/// абсолютный `VITE_API_BASE_URL`) — подробности в pubspec.yaml.
const bool kUseLocalAssets = bool.fromEnvironment('USE_LOCAL_ASSETS');

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  if (!kReleaseMode) {
    // chrome://inspect на устройстве/эмуляторе — отладка содержимого WebView.
    AndroidWebViewController.enableDebugging(true);
  }
  runApp(const FinanceApp());
}

class FinanceApp extends StatelessWidget {
  const FinanceApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'FinFlow Бухгалтерия',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF2563EB)),
      ),
      home: const WebShellPage(),
    );
  }
}

/// Экран-обёртка над WebView: открывает React-бухгалтерию.
///
/// Отвечает за: загрузку стартовой страницы, навигацию «назад» (аппаратная
/// кнопка Android), учёт клавиатуры, индикатор загрузки и экран ошибки с
/// повтором. Куки/DOM storage используются штатные (WebView по умолчанию
/// хранит их между запусками; токены приложения лежат в localStorage).
class WebShellPage extends StatefulWidget {
  const WebShellPage({super.key});

  @override
  State<WebShellPage> createState() => _WebShellPageState();
}

class _WebShellPageState extends State<WebShellPage> {
  WebViewController? _controller;
  int _progress = 0;
  bool _loading = true;
  String? _errorText;

  Uri get _startUri => Uri.parse(kWebUrl);

  @override
  void initState() {
    super.initState();
    _initController();
  }

  Future<void> _initController() async {
    final controller = WebViewController();

    await controller.setJavaScriptMode(JavaScriptMode.unrestricted);
    await controller.setBackgroundColor(const Color(0xFFFFFFFF));
    await controller.setNavigationDelegate(
      NavigationDelegate(
        onProgress: (value) {
          if (!mounted) return;
          setState(() => _progress = value);
        },
        onPageStarted: (_) {
          if (!mounted) return;
          setState(() {
            _loading = true;
            _errorText = null;
          });
        },
        onPageFinished: (_) {
          if (!mounted) return;
          setState(() {
            _loading = false;
            _progress = 100;
          });
        },
        onNavigationRequest: (request) {
          if (_isAllowed(request.url)) return NavigationDecision.navigate;
          _showMessage('Внешняя ссылка заблокирована: ${request.url}');
          return NavigationDecision.prevent;
        },
        onWebResourceError: (error) {
          // Ошибки сабресурсов (шрифты, картинки) экран не ломают.
          if (error.isForMainFrame == false) return;
          if (!mounted) return;
          setState(() {
            _loading = false;
            _errorText = _describeError(error);
          });
        },
      ),
    );

    if (!mounted) return;
    setState(() => _controller = controller);
    await _loadStartPage();
  }

  /// Пускаем только свой origin: бухгалтерия — SPA, наружу ссылок нет.
  bool _isAllowed(String url) {
    final uri = Uri.tryParse(url);
    if (uri == null) return false;
    // Внутренние переходы WebView и blob-ссылки (recharts, скачивание чанков).
    if (uri.scheme == 'about' || uri.scheme == 'data' || uri.scheme == 'blob') {
      return true;
    }
    if (kUseLocalAssets) {
      // file:///android_asset/... — статика из APK.
      return uri.scheme == 'file' ||
          uri.host == 'appassets.androidplatform.net';
    }
    return uri.host == _startUri.host && uri.port == _startUri.port;
  }

  String _describeError(WebResourceError error) {
    final details = 'Код ${error.errorCode}: ${error.description}';
    return kUseLocalAssets ? details : 'Страница: $kWebUrl\n$details';
  }

  Future<void> _loadStartPage() async {
    final controller = _controller;
    if (controller == null) return;

    if (mounted) {
      setState(() {
        _loading = true;
        _progress = 0;
        _errorText = null;
      });
    }

    if (kUseLocalAssets) {
      await controller.loadFlutterAsset('assets/web/index.html');
    } else {
      await controller.loadRequest(_startUri);
    }
  }

  /// Аппаратная кнопка «назад»: шаг назад по истории WebView, а если истории
  /// нет — обычный выход из приложения.
  Future<void> _onBackPressed(bool didPop) async {
    if (didPop) return;
    final controller = _controller;
    if (controller != null && await controller.canGoBack()) {
      await controller.goBack();
      return;
    }
    await SystemNavigator.pop();
  }

  void _showMessage(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  Widget build(BuildContext context) {
    // Клавиатуру учитываем сами: при edge-to-edge (Android 15+) adjustResize
    // из манифеста не сжимает WebView, и поля логина уезжают под клавиатуру.
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;

    return PopScope<Object?>(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) => _onBackPressed(didPop),
      child: Scaffold(
        resizeToAvoidBottomInset: false,
        body: SafeArea(
          child: Padding(
            padding: EdgeInsets.only(bottom: bottomInset),
            child: Column(
              children: <Widget>[
                SizedBox(
                  height: 2,
                  child: _loading
                      ? LinearProgressIndicator(
                          value: _progress <= 0 ? null : _progress / 100,
                        )
                      : const SizedBox.shrink(),
                ),
                Expanded(child: _buildContent()),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildContent() {
    final errorText = _errorText;
    if (errorText != null) {
      return _ErrorView(
        message: errorText,
        onRetry: _loadStartPage,
        onReload: () => _controller?.reload(),
      );
    }

    final controller = _controller;
    if (controller == null) {
      return const Center(child: CircularProgressIndicator());
    }
    return WebViewWidget(controller: controller);
  }
}

/// Экран ошибки загрузки: показываем причину и даём повторить запрос.
class _ErrorView extends StatelessWidget {
  const _ErrorView({
    required this.message,
    required this.onRetry,
    required this.onReload,
  });

  final String message;
  final Future<void> Function() onRetry;
  final VoidCallback onReload;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            Icon(Icons.cloud_off_outlined,
                size: 56, color: theme.colorScheme.error),
            const SizedBox(height: 16),
            Text(
              'Не удалось открыть бухгалтерию',
              style: theme.textTheme.titleMedium,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 8),
            Text(
              message,
              style: theme.textTheme.bodySmall,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh),
              label: const Text('Повторить'),
            ),
            const SizedBox(height: 8),
            TextButton(
              onPressed: onReload,
              child: const Text('Перезагрузить страницу'),
            ),
          ],
        ),
      ),
    );
  }
}
