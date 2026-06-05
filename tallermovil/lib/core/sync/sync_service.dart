import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:dio/dio.dart';

import '../sync/offline_db.dart';
import '../sync/connectivity_service.dart';
import '../network/api_client.dart';
import '../storage/local_storage.dart';

/// Servicio de sincronización offline → servidor.
/// Se activa automáticamente al recuperar conectividad.
class SyncService {
  static final SyncService _instance = SyncService._internal();
  factory SyncService() => _instance;
  SyncService._internal();

  final _pendingCount = ValueNotifier<int>(0);
  ValueNotifier<int> get pendingCount => _pendingCount;

  bool _syncing = false;
  StreamSubscription? _connectivitySub;

  // ─── Inicializar ──────────────────────────────────────────────

  void init(ApiClient apiClient) {
    _apiClient = apiClient;
    _connectivitySub = ConnectivityService().onConnectivityChanged.listen((isConnected) {
      if (isConnected) {
        syncPendingEmergencies();
      }
    });
    _refreshPendingCount();
  }

  late ApiClient _apiClient;

  // ─── Guardar emergencia offline ───────────────────────────────

  Future<String> saveOfflineEmergency({
    required String descripcion,
    String? textoAdicional,
    required String direccion,
    double? latitud,
    double? longitud,
    required String hora,
    required String placa,
    String? audioUrl,
    List<String> evidencias = const [],
  }) async {
    final uuid = _generateUuid();
    await OfflineDb.savePendingEmergency(
      localUuid: uuid,
      descripcion: descripcion,
      textoAdicional: textoAdicional,
      direccion: direccion,
      latitud: latitud,
      longitud: longitud,
      hora: hora,
      placa: placa,
      audioUrl: audioUrl,
      evidencias: evidencias,
    );
    await _refreshPendingCount();
    // Intentar sync inmediato si hay conexión
    if (ConnectivityService().isConnected) {
      syncPendingEmergencies();
    }
    return uuid;
  }

  // ─── Sincronizar pendientes ───────────────────────────────────

  Future<void> syncPendingEmergencies() async {
    if (_syncing) return;
    _syncing = true;

    try {
      final pending = await OfflineDb.getPendingEmergencies();
      if (pending.isEmpty) {
        _syncing = false;
        return;
      }

      debugPrint('[Sync] Sincronizando ${pending.length} emergencias...');

      for (final em in pending) {
        await _syncOne(em);
      }

      await _refreshPendingCount();
    } catch (e) {
      debugPrint('[Sync] Error durante sync: $e');
    } finally {
      _syncing = false;
    }
  }

  Future<void> _syncOne(Map<String, dynamic> em) async {
    try {
      final evidencias = em['evidencias'] != null
          ? (jsonDecode(em['evidencias'] as String) as List).cast<String>()
          : <String>[];

      final response = await _apiClient.dio.post(
        '/sync/emergencias',
        data: {
          'local_uuid': em['local_uuid'],
          'descripcion': em['descripcion'],
          'texto_adicional': em['texto_adicional'],
          'direccion': em['direccion'],
          'latitud': em['latitud'],
          'longitud': em['longitud'],
          'hora': em['hora'],
          'placaVehiculo': em['placa'],
          'audio_url': em['audio_url'],
          'evidencias_urls': evidencias,
          'created_at_local': em['created_at'],
        },
      );

      final data = response.data as Map<String, dynamic>;
      final serverId = data['server_id'] as int?;
      if (serverId != null) {
        await OfflineDb.markSynced(em['local_uuid'] as String, serverId);
        debugPrint('[Sync] ✅ ${em['local_uuid']} → server_id=$serverId');
      }
    } on DioException catch (e) {
      if (e.response?.statusCode == 409 || e.response?.data?['status'] == 'already_exists') {
        // Ya existe, marcar como sincronizado
        await OfflineDb.markSynced(em['local_uuid'] as String, -1);
      } else {
        await OfflineDb.markError(em['local_uuid'] as String, e.message ?? 'error');
        debugPrint('[Sync] ❌ Error en ${em['local_uuid']}: ${e.message}');
      }
    }
  }

  Future<void> _refreshPendingCount() async {
    _pendingCount.value = await OfflineDb.countPending();
  }

  // ─── UUID simple (sin dependencia extra) ─────────────────────

  String _generateUuid() {
    final now = DateTime.now().millisecondsSinceEpoch;
    final rand = (now * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFF;
    return '${now.toRadixString(16)}-${rand.toRadixString(16)}-offline';
  }

  void dispose() {
    _connectivitySub?.cancel();
  }
}
