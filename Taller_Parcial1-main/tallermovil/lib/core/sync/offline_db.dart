import 'package:sqflite/sqflite.dart';
import 'package:path/path.dart';

class OfflineDb {
  static Database? _db;

  static Future<Database> get database async {
    _db ??= await _init();
    return _db!;
  }

  static Future<Database> _init() async {
    final path = join(await getDatabasesPath(), 'piaev_offline.db');
    return openDatabase(
      path,
      version: 1,
      onCreate: (db, _) async {
        await db.execute('''
          CREATE TABLE pending_emergency (
            local_uuid TEXT PRIMARY KEY,
            descripcion TEXT,
            direccion TEXT,
            latitud REAL,
            longitud REAL,
            hora TEXT,
            placa_vehiculo TEXT,
            id_categoria INTEGER,
            id_prioridad INTEGER,
            sync_status TEXT DEFAULT 'pending',
            server_id INTEGER,
            created_at TEXT,
            error_msg TEXT
          )
        ''');
      },
    );
  }

  static Future<void> savePendingEmergency({
    required String localUuid,
    required String descripcion,
    required String direccion,
    double? latitud,
    double? longitud,
    required String hora,
    required String placaVehiculo,
    int? idCategoria,
    int? idPrioridad,
  }) async {
    final db = await database;
    await db.insert(
      'pending_emergency',
      {
        'local_uuid': localUuid,
        'descripcion': descripcion,
        'direccion': direccion,
        'latitud': latitud,
        'longitud': longitud,
        'hora': hora,
        'placa_vehiculo': placaVehiculo,
        'id_categoria': idCategoria,
        'id_prioridad': idPrioridad,
        'sync_status': 'pending',
        'created_at': DateTime.now().toIso8601String(),
      },
      conflictAlgorithm: ConflictAlgorithm.ignore,
    );
  }

  static Future<List<Map<String, dynamic>>> getPendingEmergencies() async {
    final db = await database;
    return db.query('pending_emergency', where: "sync_status = 'pending'");
  }

  static Future<void> markSynced(String localUuid, int serverId) async {
    final db = await database;
    await db.update(
      'pending_emergency',
      {'sync_status': 'synced', 'server_id': serverId},
      where: 'local_uuid = ?',
      whereArgs: [localUuid],
    );
  }

  static Future<void> markError(String localUuid, String error) async {
    final db = await database;
    await db.update(
      'pending_emergency',
      {'sync_status': 'error', 'error_msg': error},
      where: 'local_uuid = ?',
      whereArgs: [localUuid],
    );
  }

  static Future<int> countPending() async {
    final db = await database;
    final result = await db.rawQuery(
      "SELECT COUNT(*) as cnt FROM pending_emergency WHERE sync_status = 'pending'",
    );
    return (result.first['cnt'] as int?) ?? 0;
  }
}
