import 'dart:convert';
import 'package:sqflite/sqflite.dart';
import 'package:path/path.dart';

/// Base de datos SQLite local para emergencias pendientes de sincronización.
class OfflineDb {
  static Database? _db;

  static Future<Database> get db async {
    _db ??= await _open();
    return _db!;
  }

  static Future<Database> _open() async {
    final dbPath = await getDatabasesPath();
    final path = join(dbPath, 'piaev_offline.db');
    return openDatabase(
      path,
      version: 1,
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE pending_emergency (
            local_uuid   TEXT PRIMARY KEY,
            descripcion  TEXT NOT NULL,
            texto_adicional TEXT,
            direccion    TEXT NOT NULL,
            latitud      REAL,
            longitud     REAL,
            hora         TEXT NOT NULL,
            placa        TEXT NOT NULL,
            audio_url    TEXT,
            evidencias   TEXT,        -- JSON array de URLs
            sync_status  TEXT NOT NULL DEFAULT 'pending',
            created_at   TEXT NOT NULL,
            server_id    INTEGER
          )
        ''');
      },
    );
  }

  // ─── Guardar emergencia offline ───────────────────────────────

  static Future<void> savePendingEmergency({
    required String localUuid,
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
    final database = await db;
    await database.insert(
      'pending_emergency',
      {
        'local_uuid': localUuid,
        'descripcion': descripcion,
        'texto_adicional': textoAdicional,
        'direccion': direccion,
        'latitud': latitud,
        'longitud': longitud,
        'hora': hora,
        'placa': placa,
        'audio_url': audioUrl,
        'evidencias': jsonEncode(evidencias),
        'sync_status': 'pending',
        'created_at': DateTime.now().toIso8601String(),
        'server_id': null,
      },
      conflictAlgorithm: ConflictAlgorithm.ignore,
    );
  }

  // ─── Consultas ────────────────────────────────────────────────

  static Future<List<Map<String, dynamic>>> getPendingEmergencies() async {
    final database = await db;
    return database.query(
      'pending_emergency',
      where: 'sync_status = ?',
      whereArgs: ['pending'],
    );
  }

  static Future<List<Map<String, dynamic>>> getAllEmergencies() async {
    final database = await db;
    return database.query('pending_emergency', orderBy: 'created_at DESC');
  }

  // ─── Actualizar estado ────────────────────────────────────────

  static Future<void> markSynced(String localUuid, int serverId) async {
    final database = await db;
    await database.update(
      'pending_emergency',
      {'sync_status': 'synced', 'server_id': serverId},
      where: 'local_uuid = ?',
      whereArgs: [localUuid],
    );
  }

  static Future<void> markError(String localUuid, String error) async {
    final database = await db;
    await database.update(
      'pending_emergency',
      {'sync_status': 'error'},
      where: 'local_uuid = ?',
      whereArgs: [localUuid],
    );
  }

  // ─── Contar pendientes ────────────────────────────────────────

  static Future<int> countPending() async {
    final database = await db;
    final result = await database.rawQuery(
      'SELECT COUNT(*) as cnt FROM pending_emergency WHERE sync_status = ?',
      ['pending'],
    );
    return result.first['cnt'] as int;
  }
}
