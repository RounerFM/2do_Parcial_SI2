class AuthResponse {
  final String accessToken;
  final String tokenType;
  final String rol;
  final int userId;
  final String? taller;
  final int? tenantId;

  AuthResponse({
    required this.accessToken,
    required this.tokenType,
    required this.rol,
    required this.userId,
    this.taller,
    this.tenantId,
  });

  factory AuthResponse.fromJson(Map<String, dynamic> json) {
    return AuthResponse(
      accessToken: json['access_token'] as String,
      tokenType: json['token_type'] as String,
      rol: json['rol'] as String,
      userId: json['user_id'] as int,
      taller: json['taller'] as String?,
      tenantId: json['tenant_id'] as int?,
    );
  }
}
