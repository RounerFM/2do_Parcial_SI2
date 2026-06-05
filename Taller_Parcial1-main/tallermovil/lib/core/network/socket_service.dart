import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../storage/local_storage.dart';
import 'api_client.dart';

class SocketService {
  static final SocketService _instance = SocketService._internal();
  factory SocketService() => _instance;
  SocketService._internal();

  WebSocketChannel? _channel;
  final _controller = StreamController<Map<String, dynamic>>.broadcast();
  bool _isConnected = false;
  Timer? _reconnectTimer;
  Timer? _heartbeatTimer;
  int _retryCount = 0;
  static const int _maxRetries = 10;
  static const int _heartbeatSeconds = 25;

  String? _currentPath;
  String? _currentToken;

  Stream<Map<String, dynamic>> get stream => _controller.stream;
  bool get isConnected => _isConnected;

  // ─── Conexiones tenant-aware ────────────────────────────────────

  Future<void> connectToIncident(int tenantId, int incidentId) async {
    final storage = LocalStorage();
    final token = await storage.getToken();
    if (token == null) return;
    _connectWithToken('/api/v1/ws/incidente/$tenantId/$incidentId', token);
  }

  Future<void> connectToTenant(int tenantId) async {
    final storage = LocalStorage();
    final token = await storage.getToken();
    if (token == null) return;
    _connectWithToken('/api/v1/ws/tenant/$tenantId', token);
  }

  // ─── Conexión legada por userId (compatibilidad) ────────────────

  Future<void> connect() async {
    final storage = LocalStorage();
    final userId = await storage.getUserId();
    if (userId == null) return;
    _connectWithToken('/api/v1/ws/$userId', null);
  }

  // ─── Núcleo de conexión ─────────────────────────────────────────

  void _connectWithToken(String path, String? token) {
    _clearTimers();

    if (_isConnected && _currentPath == path) return;
    _closeChannel();

    _currentPath = path;
    _currentToken = token;
    _retryCount = 0;
    _doConnect();
  }

  void _doConnect() {
    final wsBase = ApiClient.serverUrl.replaceFirst('http', 'ws');
    final query = _currentToken != null ? '?token=${Uri.encodeComponent(_currentToken!)}' : '';
    final url = '$wsBase$_currentPath$query';

    debugPrint('SocketService: connecting → $_currentPath (retry $_retryCount)');

    try {
      _channel = WebSocketChannel.connect(Uri.parse(url));
      _isConnected = true;
      _startHeartbeat();

      _channel!.stream.listen(
        (raw) {
          _retryCount = 0;
          try {
            final data = jsonDecode(raw as String) as Map<String, dynamic>;
            if (data['event'] == 'pong') return;
            _controller.add(data);
          } catch (e) {
            debugPrint('SocketService: parse error $e');
          }
        },
        onError: (_) => _handleDisconnect(),
        onDone: () => _handleDisconnect(),
        cancelOnError: true,
      );
    } catch (e) {
      debugPrint('SocketService: connect failed $e');
      _handleDisconnect();
    }
  }

  void _handleDisconnect() {
    _isConnected = false;
    _clearTimers();
    _channel?.sink.close();
    if (_retryCount < _maxRetries && _currentPath != null) {
      _retryCount++;
      final delay = Duration(milliseconds: (1000 * (1 << _retryCount)).clamp(1000, 30000));
      debugPrint('SocketService: reconnecting in ${delay.inSeconds}s (attempt $_retryCount)');
      _reconnectTimer = Timer(delay, _doConnect);
    } else {
      debugPrint('SocketService: max retries reached');
    }
  }

  void _startHeartbeat() {
    _heartbeatTimer?.cancel();
    _heartbeatTimer = Timer.periodic(
      const Duration(seconds: _heartbeatSeconds),
      (_) => send({'event': 'ping'}),
    );
  }

  // ─── Envío ──────────────────────────────────────────────────────

  void send(Map<String, dynamic> message) {
    if (_isConnected) {
      try {
        _channel?.sink.add(jsonEncode(message));
      } catch (e) {
        debugPrint('SocketService: send error $e');
      }
    }
  }

  void sendGpsUpdate(double lat, double lng) {
    send({'event': 'gps_update', 'data': {'lat': lat, 'lng': lng}});
  }

  // ─── Escuchar un evento específico ──────────────────────────────

  Stream<Map<String, dynamic>> on(String event) {
    return stream.where((m) => m['event'] == event);
  }

  // ─── Desconexión ────────────────────────────────────────────────

  void disconnect() {
    _currentPath = null;
    _currentToken = null;
    _retryCount = 0;
    _clearTimers();
    _closeChannel();
  }

  void _clearTimers() {
    _reconnectTimer?.cancel();
    _heartbeatTimer?.cancel();
  }

  void _closeChannel() {
    _isConnected = false;
    _channel?.sink.close();
    _channel = null;
  }

  void dispose() {
    disconnect();
    _controller.close();
  }
}
