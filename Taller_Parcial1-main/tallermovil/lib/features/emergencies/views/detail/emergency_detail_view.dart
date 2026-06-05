import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:path_provider/path_provider.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/network/socket_service.dart';
import '../../../../core/storage/local_storage.dart';
import '../../../../core/theme/app_colors.dart';
import '../../../../shared/components/cards/t_card.dart';
import '../../../../shared/components/feedback/t_badge.dart';
import '../../../../shared/components/layout/t_spacing.dart';
import '../../../../shared/components/typography/t_text.dart';
import '../../../../shared/components/buttons/t_button.dart';
import '../../../../shared/components/loaders/t_loader.dart';
import '../../../chat/ui/chat_view.dart';
import '../../../cotizaciones/cotizacion_detail_view.dart';
import 'package:url_launcher/url_launcher.dart';

class EmergencyDetailView extends StatefulWidget {
  final Map<String, dynamic> emergency;

  const EmergencyDetailView({super.key, required this.emergency});

  @override
  State<EmergencyDetailView> createState() => _EmergencyDetailViewState();
}

class _EmergencyDetailViewState extends State<EmergencyDetailView> {
  final AudioPlayer _audioPlayer = AudioPlayer();
  bool isPlaying = false;

  Map<String, dynamic> _emergencyData = {};
  bool _isLoading = true;

  // GPS en tiempo real del taller
  LatLng? _tallerLocation;
  StreamSubscription? _wsSubscription;
  final MapController _mapController = MapController();

  // Cotización
  bool _hasCotizacion = false;
  String _estadoCotizacion = 'pendiente';

  late final ApiClient _apiClient;

  @override
  void initState() {
    super.initState();
    _apiClient = ApiClient(localStorage: LocalStorage());
    _emergencyData = widget.emergency;
    _audioPlayer.onPlayerStateChanged.listen((state) {
      if (mounted) setState(() => isPlaying = state == PlayerState.playing);
    });
    _refreshData();
  }

  Future<void> _refreshData() async {
    try {
      final resp = await _apiClient.dio.get('/emergencias/${widget.emergency['id']}');
      if (mounted) {
        setState(() {
          _emergencyData = resp.data;
          _isLoading = false;
        });
        _connectWebSocket();
        _checkCotizacion();
      }
    } catch (e) {
      debugPrint('Error refreshing emergency: $e');
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _connectWebSocket() async {
    final storage = LocalStorage();
    final tenantId = await storage.getTenantId();
    final emergencyId = _emergencyData['id'] as int?;
    if (tenantId == null || emergencyId == null) return;

    await SocketService().connectToIncident(tenantId, emergencyId);

    _wsSubscription = SocketService().stream.listen((msg) {
      final event = msg['event'] as String?;
      final data = msg['data'] as Map<String, dynamic>?;

      if (event == 'gps_update' && data != null) {
        final lat = (data['lat'] as num?)?.toDouble();
        final lng = (data['lng'] as num?)?.toDouble();
        if (lat != null && lng != null && mounted) {
          setState(() => _tallerLocation = LatLng(lat, lng));
          try {
            _mapController.move(LatLng(lat, lng), 14);
          } catch (_) {}
        }
      } else if (event == 'estado_cambio' && data != null) {
        if (mounted) setState(() => _emergencyData['estado_actual'] = data['nuevo_estado']);
      } else if (event == 'cotizacion_enviada') {
        if (mounted) setState(() => _hasCotizacion = true);
        _showCotizacionBanner();
      } else if (event == 'pago_confirmado') {
        if (mounted) _refreshData();
      }
    });
  }

  Future<void> _checkCotizacion() async {
    try {
      final resp = await _apiClient.dio.get('/cotizaciones/emergencia/${_emergencyData['id']}');
      if (mounted) {
        setState(() {
          _hasCotizacion = true;
          _estadoCotizacion = resp.data['estado'] as String? ?? 'pendiente';
        });
      }
    } catch (_) {
      // Sin cotización aún — normal
    }
  }

  void _showCotizacionBanner() {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: const Text('📋 El taller envió una cotización. Toca para verla.'),
        backgroundColor: AppColors.primary,
        duration: const Duration(seconds: 6),
        action: SnackBarAction(
          label: 'Ver',
          textColor: Colors.white,
          onPressed: _openCotizacion,
        ),
      ),
    );
  }

  Future<void> _openCotizacion() async {
    final result = await Navigator.push<String>(
      context,
      MaterialPageRoute(
        builder: (_) => CotizacionDetailView(emergenciaId: _emergencyData['id'] as int),
      ),
    );
    if (result != null && mounted) {
      setState(() => _estadoCotizacion = result == 'aceptar' ? 'aceptada' : 'rechazada');
      if (result == 'aceptar') _refreshData();
    }
  }

  // ─── Mock Payment ────────────────────────────────────────────────

  Future<void> _pagarConMockGateway() async {
    final emergenciaId = _emergencyData['id'] as int;
    try {
      // Paso 1: crear orden
      final ordenResp = await _apiClient.dio.post(
        '/pagos/mock/crear-orden',
        data: {'emergencia_id': emergenciaId},
      );
      final pagoId = ordenResp.data['pago_id'] as int;
      final monto = ordenResp.data['monto'];

      if (!mounted) return;

      // Confirmar con el usuario
      final confirmar = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: AppColors.surface,
          title: TText.h3('Confirmar Pago'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TText.body('Monto a pagar:'),
              TSpacing.verticalSmall(),
              TText.h2('\$$monto', color: AppColors.primary),
              TSpacing.verticalSmall(),
              TText.label('Método: Tarjeta de crédito (simulado)'),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('CANCELAR')),
            TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('PAGAR', style: TextStyle(color: AppColors.primary))),
          ],
        ),
      );

      if (confirmar != true || !mounted) return;

      // Paso 2: procesar
      final pagoResp = await _apiClient.dio.post(
        '/pagos/mock/pagar',
        data: {'pago_id': pagoId, 'metodo_pago': 'tarjeta_credito'},
      );
      final transactionId = pagoResp.data['transaction_id'] as String;

      // Paso 3: confirmar
      await _apiClient.dio.post(
        '/pagos/mock/confirmar',
        data: {'transaction_id': transactionId},
      );

      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('✅ Pago realizado correctamente'), backgroundColor: AppColors.success),
        );
        _refreshData();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error en el pago: $e'), backgroundColor: AppColors.danger),
        );
      }
    }
  }

  @override
  void dispose() {
    _wsSubscription?.cancel();
    SocketService().disconnect();
    _audioPlayer.dispose();
    super.dispose();
  }

  String _fixUrl(String? url) {
    if (url == null) return '';
    if (url.startsWith('http')) return url;
    final clean = url.startsWith('/') ? url.substring(1) : url;
    return '${ApiClient.serverUrl}/$clean';
  }

  Future<void> _toggleAudio() async {
    final audioUrl = _emergencyData['audio_url'];
    if (audioUrl == null) return;
    final absoluteUrl = _fixUrl(audioUrl);
    try {
      if (isPlaying) { await _audioPlayer.stop(); return; }
      final tempDir = await getTemporaryDirectory();
      final file = File('${tempDir.path}/${absoluteUrl.split('/').last}');
      if (!await file.exists()) {
        await _apiClient.dio.download(absoluteUrl, file.path);
      }
      await _audioPlayer.play(DeviceFileSource(file.path));
    } catch (e) {
      debugPrint('Audio error: $e');
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return Scaffold(appBar: AppBar(title: const Text('Cargando...')), body: const Center(child: TLoader()));
    }

    final e = _emergencyData;
    final resIA = e['resumen_ia'];
    final vehiculo = e['vehiculo'];
    final lat = e['latitud'] as double?;
    final lng = e['longitud'] as double?;
    final estado = e['estado_actual']?.toString().toUpperCase() ?? 'PENDIENTE';
    final pagado = e['pago']?['estado'] == 'COMPLETADO';
    final mostrarPago = (['ATENDIDO', 'FINALIZADA'].contains(estado) || e['idPago'] != null) &&
        (e['monto_pago'] ?? e['pago']?['monto']) != null;

    return Scaffold(
      appBar: AppBar(
        title: TText.h3('Detalle de Emergencia'),
        actions: [
          if (['PENDIENTE', 'INICIADA'].contains(estado))
            IconButton(
              icon: const Icon(Icons.cancel_outlined, color: AppColors.danger),
              onPressed: () async {
                final ok = await showDialog<bool>(
                  context: context,
                  builder: (ctx) => AlertDialog(
                    backgroundColor: AppColors.surface,
                    title: TText.h3('Cancelar Reporte'),
                    content: TText.body('¿Confirmas la cancelación?'),
                    actions: [
                      TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('VOLVER')),
                      TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('CANCELAR', style: TextStyle(color: AppColors.danger))),
                    ],
                  ),
                );
                if (ok == true) {
                  await _apiClient.dio.delete('/emergencias/${e['id']}');
                  if (mounted) Navigator.pop(context, true);
                }
              },
            ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Estado
            TCard(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  TText.h2('Estado'),
                  _buildStatusBadge(estado),
                ],
              ),
            ),
            TSpacing.verticalMedium(),

            // Banner cotización pendiente
            if (_hasCotizacion && _estadoCotizacion == 'pendiente')
              GestureDetector(
                onTap: _openCotizacion,
                child: TCard(
                  color: AppColors.primary.withValues(alpha: 0.15),
                  child: Row(
                    children: [
                      const Icon(Icons.receipt_long, color: AppColors.primary),
                      TSpacing.horizontalMedium(),
                      Expanded(child: TText.body('Tienes una cotización pendiente. Toca para revisar.')),
                      const Icon(Icons.chevron_right, color: AppColors.primary),
                    ],
                  ),
                ),
              ),
            if (_hasCotizacion && _estadoCotizacion == 'pendiente') TSpacing.verticalMedium(),

            // Mapa — estático o con tracking en tiempo real del taller
            if (lat != null && lng != null) ...[
              TText.h3('Ubicación'),
              TSpacing.verticalSmall(),
              TCard(
                padding: 0,
                child: SizedBox(
                  height: 240,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: FlutterMap(
                      mapController: _mapController,
                      options: MapOptions(
                        initialCenter: LatLng(lat, lng),
                        initialZoom: 14,
                      ),
                      children: [
                        TileLayer(
                          urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                          userAgentPackageName: 'com.example.tallermovil',
                        ),
                        MarkerLayer(markers: [
                          Marker(
                            point: LatLng(lat, lng),
                            width: 40, height: 40,
                            child: const Icon(Icons.location_on, color: AppColors.danger, size: 40),
                          ),
                          if (_tallerLocation != null)
                            Marker(
                              point: _tallerLocation!,
                              width: 40, height: 40,
                              child: const Icon(Icons.car_repair, color: AppColors.primary, size: 36),
                            ),
                        ]),
                      ],
                    ),
                  ),
                ),
              ),
              if (_tallerLocation != null) ...[
                TSpacing.verticalSmall(),
                TCard(
                  child: Row(
                    children: [
                      const Icon(Icons.car_repair, color: AppColors.primary, size: 18),
                      TSpacing.horizontalSmall(),
                      TText.label('Taller en camino — ubicación en tiempo real'),
                    ],
                  ),
                ),
              ],
              TSpacing.verticalLarge(),
            ],

            // Pago
            if (mostrarPago) ...[
              TText.h3('Factura y Pago'),
              TSpacing.verticalSmall(),
              TCard(
                color: AppColors.successBg.withValues(alpha: 0.2),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        TText.body('Total:'),
                        TText.h2('\$${e['monto_pago'] ?? e['pago']?['monto']}'),
                      ],
                    ),
                    TSpacing.verticalSmall(),
                    if (e['pago']?['detalle_factura']?['items'] != null)
                      ...(e['pago']['detalle_factura']['items'] as List).map((item) =>
                        Padding(
                          padding: const EdgeInsets.only(bottom: 4),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Expanded(child: Text('${item['cantidad']}x ${item['descripcion']}', style: const TextStyle(color: Colors.white70, fontSize: 12))),
                              Text('\$${item['total']}', style: const TextStyle(color: Colors.white, fontSize: 12)),
                            ],
                          ),
                        )
                      ),
                    TSpacing.verticalMedium(),
                    if (pagado) ...[
                      const Icon(Icons.check_circle, color: AppColors.success, size: 40),
                      TSpacing.verticalSmall(),
                      Center(child: TText.h3('SERVICIO PAGADO')),
                    ] else ...[
                      TButton(
                        label: 'Pagar ahora',
                        icon: Icons.payment,
                        variant: TButtonVariant.primary,
                        onPressed: _pagarConMockGateway,
                      ),
                      TSpacing.verticalSmall(),
                      TButton(
                        label: 'Descargar Factura PDF',
                        icon: Icons.picture_as_pdf,
                        variant: TButtonVariant.outline,
                        onPressed: () async {
                          final url = Uri.parse('${ApiClient.baseUrl}/facturacion/${e['id']}/pdf');
                          if (await canLaunchUrl(url)) launchUrl(url, mode: LaunchMode.externalApplication);
                        },
                      ),
                    ],
                  ],
                ),
              ),
              TSpacing.verticalLarge(),
            ],

            // Vehículo
            TText.h3('Vehículo'),
            TSpacing.verticalSmall(),
            TCard(
              child: Row(
                children: [
                  const Icon(Icons.directions_car, color: AppColors.primary, size: 32),
                  TSpacing.horizontalMedium(),
                  Expanded(child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      TText.h3(vehiculo != null ? '${vehiculo['marca']} ${vehiculo['modelo']}' : 'N/A'),
                      TText.label('Placa: ${e['placaVehiculo']}'),
                    ],
                  )),
                ],
              ),
            ),
            TSpacing.verticalLarge(),

            // Evidencia / audio
            TText.h3('Evidencia'),
            TSpacing.verticalSmall(),
            TCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TText.body(e['descripcion'] ?? ''),
                  if (e['audio_url'] != null) ...[
                    TSpacing.verticalMedium(),
                    TButton(
                      label: isPlaying ? 'Detener Audio' : 'Escuchar Reporte',
                      icon: isPlaying ? Icons.stop : Icons.play_arrow,
                      onPressed: _toggleAudio,
                      variant: TButtonVariant.outline,
                    ),
                  ],
                  if (e['evidencias'] != null && (e['evidencias'] as List).isNotEmpty) ...[
                    TSpacing.verticalMedium(),
                    TText.label('Fotos adjuntas:'),
                    TSpacing.verticalSmall(),
                    SizedBox(
                      height: 100,
                      child: ListView.builder(
                        scrollDirection: Axis.horizontal,
                        itemCount: (e['evidencias'] as List).length,
                        itemBuilder: (ctx, i) {
                          final imgUrl = _fixUrl(e['evidencias'][i]['direccion']);
                          return Container(
                            margin: const EdgeInsets.only(right: 8),
                            width: 100,
                            decoration: BoxDecoration(color: AppColors.neutral100, borderRadius: BorderRadius.circular(8)),
                            child: ClipRRect(
                              borderRadius: BorderRadius.circular(8),
                              child: Image.network(imgUrl, fit: BoxFit.cover,
                                errorBuilder: (_, __, ___) => const Icon(Icons.broken_image)),
                            ),
                          );
                        },
                      ),
                    ),
                  ],
                ],
              ),
            ),
            TSpacing.verticalLarge(),

            // Análisis IA
            if (resIA != null) ...[
              TText.h3('Análisis IA'),
              TSpacing.verticalSmall(),
              TCard(
                color: AppColors.primary900.withValues(alpha: 0.2),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(children: [
                      const Icon(Icons.auto_awesome, color: AppColors.primary, size: 20),
                      TSpacing.horizontalSmall(),
                      TText.h3('Diagnóstico'),
                    ]),
                    TSpacing.verticalSmall(),
                    TText.body(resIA['resumen'] ?? ''),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 100),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => ChatView(emergenciaId: e['id'] as int)),
        ),
        backgroundColor: AppColors.primary,
        icon: const Icon(Icons.chat_bubble, color: Colors.white),
        label: const Text('Chat con Taller', style: TextStyle(color: Colors.white)),
      ),
    );
  }

  Widget _buildStatusBadge(String status) {
    switch (status) {
      case 'PENDIENTE': return TBadge.warning('Pendiente');
      case 'ASIGNADO': return TBadge.info('Asignado');
      case 'EN PROCESO': return TBadge.info('En Proceso');
      case 'EN_CAMINO': return TBadge.info('En Camino');
      case 'FINALIZADA':
      case 'COMPLETADO':
      case 'ATENDIDO': return TBadge.success('Finalizado');
      case 'CANCELADO': return TBadge.error('Cancelado');
      default: return TBadge.info(status);
    }
  }
}
