import 'package:flutter/foundation.dart';
import 'package:uuid/uuid.dart';
import '../network/api_client.dart';
import '../storage/local_storage.dart';
import 'offline_db.dart';
import 'connectivity_service.dart';

class SyncService {
  static final SyncService _instance = SyncService._internal();
  factory SyncService() => _instance;
  SyncService._internal();

  ApiClient? _apiClient;
  final ValueNotifier<int> pendingCount = ValueNotifier(0);

  void init(ApiClient apiClient) {
    _apiClient = apiClient;
    ConnectivityService().onConnectivityChanged.listen((isConnected) {
      if (isConnected) syncPendingEmergencies();
    });
    _refreshCount();
  }

  Future<void> _refreshCount() async {
    pendingCount.value = await OfflineDb.countPending();
  }

  /// Guarda la emergencia offline y la sincroniza si hay red.
  Future<String> saveOfflineEmergency({
    required String descripcion,
    required String direccion,
    double? latitud,
    double? longitud,
    required String hora,
    required String placaVehiculo,
    int? idCategoria,
    int? idPrioridad,
  }) async {
    final localUuid = const Uuid().v4();
    await OfflineDb.savePendingEmergency(
      localUuid: localUuid,
      descripcion: descripcion,
      direccion: direccion,
      latitud: latitud,
      longitud: longitud,
      hora: hora,
      placaVehiculo: placaVehiculo,
      idCategoria: idCategoria,
      idPrioridad: idPrioridad,
    );
    await _refreshCount();

    if (ConnectivityService().isConnected) {
      syncPendingEmergencies();
    }
    return localUuid;
  }

  Future<void> syncPendingEmergencies() async {
    if (_apiClient == null) return;
    final pending = await OfflineDb.getPendingEmergencies();
    if (pending.isEmpty) return;

    final storage = LocalStorage();
    final token = await storage.getToken();
    if (token == null) return;

    for (final row in pending) {
      try {
        final resp = await _apiClient!.dio.post(
          '/sync/emergencias',
          data: {
            'local_uuid': row['local_uuid'],
            'descripcion': row['descripcion'],
            'direccion': row['direccion'],
            'latitud': row['latitud'],
            'longitud': row['longitud'],
            'hora': row['hora'],
            'placaVehiculo': row['placa_vehiculo'],
            'idCategoria': row['id_categoria'],
            'idPrioridad': row['id_prioridad'],
          },
        );
        final serverId = resp.data['server_id'] as int? ?? resp.data['id'] as int?;
        if (serverId != null) {
          await OfflineDb.markSynced(row['local_uuid'] as String, serverId);
        }
      } catch (e) {
        await OfflineDb.markError(row['local_uuid'] as String, e.toString());
        debugPrint('SyncService: error syncing ${row['local_uuid']}: $e');
      }
    }
    await _refreshCount();
  }
}
