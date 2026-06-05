import 'dart:async';
import 'package:connectivity_plus/connectivity_plus.dart';

/// Monitorea la conectividad de red y notifica cuando cambia.
class ConnectivityService {
  static final ConnectivityService _instance = ConnectivityService._internal();
  factory ConnectivityService() => _instance;
  ConnectivityService._internal();

  final _controller = StreamController<bool>.broadcast();
  StreamSubscription? _subscription;
  bool _isConnected = true;

  bool get isConnected => _isConnected;
  Stream<bool> get onConnectivityChanged => _controller.stream;

  void init() {
    _subscription = Connectivity().onConnectivityChanged.listen((results) {
      final connected = results.any((r) => r != ConnectivityResult.none);
      if (connected != _isConnected) {
        _isConnected = connected;
        _controller.add(connected);
      }
    });

    // Estado inicial
    Connectivity().checkConnectivity().then((results) {
      _isConnected = results.any((r) => r != ConnectivityResult.none);
    });
  }

  void dispose() {
    _subscription?.cancel();
    _controller.close();
  }
}
