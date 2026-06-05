import 'package:flutter/material.dart';
import '../../core/network/api_client.dart';
import '../../core/storage/local_storage.dart';
import '../../core/theme/app_colors.dart';
import '../../shared/components/buttons/t_button.dart';
import '../../shared/components/cards/t_card.dart';
import '../../shared/components/feedback/t_badge.dart';
import '../../shared/components/layout/t_spacing.dart';
import '../../shared/components/loaders/t_loader.dart';
import '../../shared/components/typography/t_text.dart';

class CotizacionDetailView extends StatefulWidget {
  final int emergenciaId;

  const CotizacionDetailView({super.key, required this.emergenciaId});

  @override
  State<CotizacionDetailView> createState() => _CotizacionDetailViewState();
}

class _CotizacionDetailViewState extends State<CotizacionDetailView> {
  Map<String, dynamic>? _cotizacion;
  bool _isLoading = true;
  bool _isResponding = false;
  String? _error;

  late final ApiClient _apiClient;

  @override
  void initState() {
    super.initState();
    _apiClient = ApiClient(localStorage: LocalStorage());
    _loadCotizacion();
  }

  Future<void> _loadCotizacion() async {
    setState(() { _isLoading = true; _error = null; });
    try {
      final resp = await _apiClient.dio.get('/cotizaciones/emergencia/${widget.emergenciaId}');
      setState(() { _cotizacion = resp.data; _isLoading = false; });
    } catch (e) {
      setState(() { _error = 'No hay cotización disponible aún.'; _isLoading = false; });
    }
  }

  Future<void> _responder(String decision) async {
    if (_cotizacion == null) return;
    setState(() => _isResponding = true);
    try {
      await _apiClient.dio.post(
        '/cotizaciones/${_cotizacion!['id']}/responder',
        data: {'decision': decision},
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(decision == 'aceptar' ? '✅ Cotización aceptada' : '❌ Cotización rechazada'),
            backgroundColor: decision == 'aceptar' ? AppColors.success : AppColors.danger,
          ),
        );
        Navigator.pop(context, decision);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error: $e'), backgroundColor: AppColors.danger),
        );
      }
    } finally {
      if (mounted) setState(() => _isResponding = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: TText.h3('Cotización del Taller')),
      body: _isLoading
          ? const Center(child: TLoader())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      const Icon(Icons.receipt_long_outlined, size: 64, color: AppColors.textMuted),
                      TSpacing.verticalMedium(),
                      TText.body(_error!),
                      TSpacing.verticalMedium(),
                      TButton(label: 'Actualizar', onPressed: _loadCotizacion, variant: TButtonVariant.outline),
                    ],
                  ),
                )
              : _buildContent(),
    );
  }

  Widget _buildContent() {
    final c = _cotizacion!;
    final items = (c['items'] as List?) ?? [];
    final estado = c['estado'] as String? ?? 'pendiente';
    final monto = c['monto_total']?.toString() ?? '0.00';
    final tiempoEst = c['tiempo_estimado_min'] as int?;
    final yaRespondida = estado != 'pendiente';

    return SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Estado actual
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              TText.h2('Presupuesto'),
              _estadoBadge(estado),
            ],
          ),
          TSpacing.verticalMedium(),

          // Items
          TCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TText.label('DETALLE DE SERVICIOS / REPUESTOS'),
                TSpacing.verticalSmall(),
                if (items.isEmpty)
                  TText.body('Sin items detallados.')
                else
                  ...items.map((item) => Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              TText.body(item['descripcion'] ?? ''),
                              TText.label('${item['cantidad']}x @ \$${item['precio_unitario']}'),
                            ],
                          ),
                        ),
                        TText.h3('\$${item['subtotal'] ?? item['total'] ?? 0}'),
                      ],
                    ),
                  )),
                const Divider(color: AppColors.border),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    TText.h3('TOTAL'),
                    TText.h2('\$$monto', color: AppColors.primary),
                  ],
                ),
              ],
            ),
          ),
          TSpacing.verticalMedium(),

          // Tiempo estimado
          if (tiempoEst != null)
            TCard(
              child: Row(
                children: [
                  const Icon(Icons.timer_outlined, color: AppColors.primary),
                  TSpacing.horizontalMedium(),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        TText.label('TIEMPO ESTIMADO DE REPARACIÓN'),
                        TText.h3(tiempoEst >= 60
                            ? '${(tiempoEst / 60).toStringAsFixed(1)} horas'
                            : '$tiempoEst minutos'),
                      ],
                    ),
                  ),
                ],
              ),
            ),

          // Notas del taller
          if (c['notas'] != null && (c['notas'] as String).isNotEmpty) ...[
            TSpacing.verticalMedium(),
            TCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TText.label('NOTAS DEL TALLER'),
                  TSpacing.verticalSmall(),
                  TText.body(c['notas']),
                ],
              ),
            ),
          ],

          TSpacing.verticalLarge(),

          // Acciones — solo si está pendiente
          if (!yaRespondida) ...[
            TButton(
              label: 'Aceptar cotización',
              icon: Icons.check_circle_outline,
              isLoading: _isResponding,
              onPressed: _isResponding ? null : () => _responder('aceptar'),
              variant: TButtonVariant.primary,
            ),
            TSpacing.verticalSmall(),
            TButton(
              label: 'Rechazar cotización',
              icon: Icons.cancel_outlined,
              isLoading: _isResponding,
              onPressed: _isResponding ? null : () => _responder('rechazar'),
              variant: TButtonVariant.outline,
            ),
          ] else
            TCard(
              color: yaRespondida && estado == 'aceptada'
                  ? AppColors.successBg.withValues(alpha: 0.3)
                  : AppColors.danger.withValues(alpha: 0.1),
              child: Center(
                child: TText.body(
                  estado == 'aceptada'
                      ? '✅ Ya aceptaste esta cotización'
                      : '❌ Rechazaste esta cotización',
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _estadoBadge(String estado) {
    switch (estado) {
      case 'aceptada':
        return TBadge.success('Aceptada');
      case 'rechazada':
        return TBadge.error('Rechazada');
      default:
        return TBadge.warning('Pendiente de respuesta');
    }
  }
}
