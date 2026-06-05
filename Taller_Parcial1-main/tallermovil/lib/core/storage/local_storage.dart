import 'package:shared_preferences/shared_preferences.dart';

/// Wrappea SharedPreferences para manejar la sesión persistente (similar al localStorage web).
class LocalStorage {
  static const String _keyToken = 'access_token';
  static const String _keyCodTaller = 'cod_taller';
  static const String _keyRol = 'rol';
  static const String _keyUserId = 'user_id';
  static const String _keyTenantId = 'tenant_id';

  // --- Token ---
  Future<void> saveToken(String token) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyToken, token);
  }

  Future<String?> getToken() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_keyToken);
  }

  // --- Datos de Sesión (Taller, Rol, UserID) ---
  Future<void> saveSessionData({required String codTaller, required String rol, required int userId, int? tenantId}) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyCodTaller, codTaller);
    await prefs.setString(_keyRol, rol);
    await prefs.setInt(_keyUserId, userId);
    if (tenantId != null) await prefs.setInt(_keyTenantId, tenantId);
  }

  Future<int?> getTenantId() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getInt(_keyTenantId);
  }

  Future<String?> getCodTaller() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_keyCodTaller);
  }

  Future<String?> getRol() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_keyRol);
  }

  Future<int?> getUserId() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getInt(_keyUserId);
  }

  // --- Limpieza ---
  Future<void> clearSession() async {
    final prefs = await SharedPreferences.getInstance();
    // Limpiamos las llaves específicas de sesión
    await prefs.remove(_keyToken);
    await prefs.remove(_keyCodTaller);
    await prefs.remove(_keyRol);
    await prefs.remove(_keyUserId);
  }
}
