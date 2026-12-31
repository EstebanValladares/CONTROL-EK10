import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../models/telemetry_models.dart';
import '../services/ek10_api.dart';
import '../widgets/telemetry_charts.dart';
import '../widgets/velas_eyes_loader.dart';
import 'registro_oc_tab.dart';

class DashboardScreen extends StatefulWidget {
  final Ek10Api api;
  final VoidCallback onLogout;

  const DashboardScreen({super.key, required this.api, required this.onLogout});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  static const _notifChannel = MethodChannel('ek10_monitor/notifications');

  // 2 vistas principales abajo: 0 = Monitor (Análisis / Calendario), 1 = Auditoría (Escaneo / Historial / Programar)
  int _bottomTab = 0;
  int _moduloPrincipal = 0; // 0 = Auditoría, 1 = Registro OC
  int _monitorSubTab = 0; // 0 = Análisis, 1 = Calendario
  int _auditoriaSubTab = 1; // 0 = Escaneo, 1 = Historial (Tipo 1), 2 = Programar

  // Calendario de Monitor
  List<TelemetriaDia> _calDias = [];
  bool _loadingCal = false;
  DateTime _calMes = DateTime.now().toUtc().subtract(const Duration(hours: 6));
  String _calDiaSel = '';

  TelemetrySnapshot? _snap;
  StreamSubscription<TelemetrySnapshot>? _sub;
  final List<double> _latHistory = [];
  bool _estabaEnLote = false;
  bool _estabaCircuitoAbierto = false;

  // Historial Tipo 1
  List<ObraCartera> _cartera = [];
  bool _loadingCartera = false;
  String? _obraSeleccionada;
  DetalleObraGuardado? _detalle;
  bool _loadingDetalle = false;
  int? _filtroTipoHist = 1; // null = Todos, 1 = Tipo 1, 4 = Tipo 4, etc.
  String _busquedaObraHist = '';
  String _filtroInsumoHist = '';
  List<ResumenDia> _serieObra = [];
  int _semanaOffset = 0;
  String _diaSeleccionado = '';

  // Auditoría & Programar
  final _obraCtrl = TextEditingController(text: 'KB2');
  bool _loadingNovedades = false;
  List<Map<String, dynamic>> _novedadesObras = [];
  Map<String, dynamic>? _novedadSel;
  bool _scanning = false;
  int _scanProgress = 0;
  String _scanMsg = '';
  String _scanError = '';
  Map<String, dynamic>? _scanRes;
  Timer? _scanPollTimer;
  Map<String, dynamic>? _programacion;
  bool _loadingProg = false;
  bool _consolaAbierta = false;
  TimeOfDay _horaPicker = const TimeOfDay(hour: 9, minute: 0);
  Timer? _clockTimer;
  String _horaMexicoActual = '';

  @override
  void initState() {
    super.initState();
    _actualizarRelojMexico();
    _clockTimer = Timer.periodic(const Duration(seconds: 15), (_) {
      if (mounted) _actualizarRelojMexico();
    });
    _notifChannel.invokeMethod('requestPermission').catchError((_) {});
    _sub = widget.api.streamTelemetry().listen((s) {
      if (!mounted) return;
      setState(() {
        _snap = s;
        if (s.red.ultimaLatenciaMs > 0) {
          _latHistory.add(s.red.ultimaLatenciaMs);
          if (_latHistory.length > 35) _latHistory.removeAt(0);
        }
      });
      _actualizarNotificacionBarra(s);
    });
    _cargarCartera();
    _cargarNovedades();
    _cargarProgramacion();
    _cargarCalendarioMonitor();
  }

  Future<void> _cargarNovedades() async {
    setState(() => _loadingNovedades = true);
    try {
      final obrasFut = widget.api.fetchObrasKontrol().catchError((_) => <Map<String, dynamic>>[]);
      final novFut = widget.api.fetchNovedadesKontrol(desde: '2026-12-24');
      final obrasList = await obrasFut;
      final nov = await novFut;
      final mapaObras = <int, Map<String, dynamic>>{};
      for (final o in obrasList) {
        final oid = (o['id_obra'] as num?)?.toInt();
        if (oid != null) mapaObras[oid] = o;
      }
      final regs = (nov['registros'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>();
      final grupos = <int, Map<String, dynamic>>{};
      for (final r in regs) {
        final oid = (r['IdObra'] as num).toInt();
        final g = grupos.putIfAbsent(oid, () {
          final info = mapaObras[oid];
          return {
            'id_obra': oid,
            'clave': (info?['clave'] ?? 'ID $oid').toString(),
            'nombre': (info?['nombre'] ?? 'Obra en catálogo EK10').toString(),
            'registros': <Map<String, dynamic>>[],
            'tarjetas': <int>{},
          };
        });
        (g['registros'] as List<Map<String, dynamic>>).add(r);
        (g['tarjetas'] as Set<int>).add((r['IdTarjeta'] as num).toInt());
      }
      final lista = grupos.values.toList()
        ..sort((a, b) => (b['registros'] as List).length.compareTo((a['registros'] as List).length));
      if (!mounted) return;
      setState(() => _novedadesObras = lista);
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loadingNovedades = false);
    }
  }

  Future<void> _iniciarEscaneo() async {
    final clave = _obraCtrl.text.trim();
    if (clave.isEmpty) {
      setState(() => _scanError = 'Ingresa o selecciona una obra.');
      return;
    }
    _scanPollTimer?.cancel();
    setState(() {
      _scanning = true;
      _scanProgress = 5;
      _scanMsg = 'Iniciando escaneo incremental de ${clave.toUpperCase()}...';
      _scanError = '';
      _scanRes = null;
    });
    try {
      final start = await widget.api.iniciarEscaneoPptoKontrol(clave, desde: '2026-12-24');
      final jobId = (start['job_id'] ?? '').toString();
      if (jobId.isEmpty) throw Exception('No se recibió job_id.');
      _scanPollTimer = Timer.periodic(const Duration(milliseconds: 1400), (t) async {
        if (!mounted || !_scanning) {
          t.cancel();
          return;
        }
        try {
          final st = await widget.api.consultarEstadoEscaneo(jobId);
          if (!mounted) return;
          setState(() {
            _scanProgress = (st['progress'] as num?)?.toInt() ?? _scanProgress;
            _scanMsg = (st['message'] ?? _scanMsg).toString();
          });
          if (st['status'] == 'done') {
            t.cancel();
            setState(() {
              _scanning = false;
              _scanProgress = 100;
              _scanRes = st['result'] as Map<String, dynamic>?;
            });
            _cargarCartera();
          } else if (st['status'] == 'error') {
            t.cancel();
            setState(() {
              _scanning = false;
              _scanError = (st['error'] ?? st['message'] ?? 'Error al escanear.').toString();
            });
          }
        } catch (e) {
          t.cancel();
          if (mounted) {
            setState(() {
              _scanning = false;
              _scanError = e.toString().replaceFirst('Exception: ', '');
            });
          }
        }
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _scanning = false;
          _scanError = e.toString().replaceFirst('Exception: ', '');
        });
      }
    }
  }

  Future<void> _detenerEscaneo() async {
    _scanPollTimer?.cancel();
    setState(() {
      _scanning = false;
      _scanMsg = 'Escaneo detenido.';
    });
    try {
      await widget.api.abortarEscaneo();
    } catch (_) {}
  }

  Future<void> _cargarCalendarioMonitor() async {
    setState(() => _loadingCal = true);
    try {
      final list = await widget.api.fetchTelemetriaCalendario(dias: 90);
      if (!mounted) return;
      setState(() {
        _calDias = list;
        if (_calDiaSel.isEmpty && list.isNotEmpty) {
          _calDiaSel = list.last.fecha;
          final parts = _calDiaSel.split('-');
          if (parts.length == 3) {
            _calMes = DateTime(int.parse(parts[0]), int.parse(parts[1]), 1);
          }
        }
      });
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loadingCal = false);
    }
  }

  void _actualizarNotificacionBarra(TelemetrySnapshot s) {
    final cbAbierto = s.circuitBreaker.abierto;
    if (cbAbierto && !_estabaCircuitoAbierto) {
      _notifChannel.invokeMethod('showStatus', {
        'title': '⚠️ EK10 Circuit Breaker ABIERTO',
        'body': s.circuitBreaker.motivo.isNotEmpty
            ? s.circuitBreaker.motivo
            : 'Peticiones detenidas para proteger la red de Aryve.',
        'progress': 0,
        'max': 0,
        'ongoing': false,
        'alert': true,
      }).catchError((_) {});
    }
    _estabaCircuitoAbierto = cbAbierto;

    final enLote = s.lote.operacion != 'inactivo';
    if (enLote) {
      _estabaEnLote = true;
      _notifChannel.invokeMethod('showStatus', {
        'title': 'EK10 · ${s.lote.operacion.toUpperCase()} ${s.lote.obra} (${s.lote.progreso}/${s.lote.total})',
        'body': '${s.estadoSalud} · ${s.red.ultimaLatenciaMs.toStringAsFixed(0)} ms · ${s.red.reqUltimoMinuto} req/m',
        'progress': s.lote.progreso,
        'max': s.lote.total,
        'ongoing': true,
        'alert': false,
      }).catchError((_) {});
    } else if (_estabaEnLote) {
      _estabaEnLote = false;
      _notifChannel.invokeMethod('cancelStatus').catchError((_) {});
    }
  }

  void _actualizarRelojMexico() {
    final mx = DateTime.now().toUtc().subtract(const Duration(hours: 6));
    final hh = mx.hour.toString().padLeft(2, '0');
    final mm = mx.minute.toString().padLeft(2, '0');
    setState(() => _horaMexicoActual = '$hh:$mm');
  }

  @override
  void dispose() {
    _clockTimer?.cancel();
    _scanPollTimer?.cancel();
    _sub?.cancel();
    _obraCtrl.dispose();
    super.dispose();
  }

  Future<void> _cargarCartera() async {
    setState(() => _loadingCartera = true);
    try {
      final list = await widget.api.fetchCartera();
      if (!mounted) return;
      setState(() => _cartera = list);
      if (_obraSeleccionada == null && list.isNotEmpty) {
        _seleccionarObra(list.first.clave);
      }
    } catch (e) {
      _toast(e.toString());
    } finally {
      if (mounted) setState(() => _loadingCartera = false);
    }
  }

  Future<void> _cargarProgramacion() async {
    setState(() => _loadingProg = true);
    try {
      final p = await widget.api.fetchProgramacion();
      if (mounted) setState(() => _programacion = p);
    } catch (_) {
    } finally {
      if (mounted) setState(() => _loadingProg = false);
    }
  }

  Future<void> _seleccionarObra(String clave) async {
    setState(() {
      _obraSeleccionada = clave;
      _loadingDetalle = true;
      _detalle = null;
      _serieObra = [];
    });
    try {
      final results = await Future.wait([
        widget.api.fetchDetalleObra(clave),
        widget.api.fetchHistorialObra(clave, dias: 90).catchError((_) => <ResumenDia>[]),
      ]);
      if (mounted && _obraSeleccionada == clave) {
        setState(() {
          _detalle = results[0] as DetalleObraGuardado;
          _serieObra = results[1] as List<ResumenDia>;
        });
      }
    } catch (e) {
      _toast(e.toString());
    } finally {
      if (mounted) setState(() => _loadingDetalle = false);
    }
  }

  Future<void> _enviarControl(String accion) async {
    try {
      final s = await widget.api.sendControl(accion);
      if (mounted) setState(() => _snap = s);
      _toast('Control enviado: $accion');
    } catch (e) {
      _toast(e.toString());
    }
  }

  Future<void> _limpiarTipo1({TarjetaHistorial? tarjeta}) async {
    if (_detalle == null) return;
    final tarjetas = tarjeta != null ? [tarjeta] : _detalle!.detalle;
    final objetivos = <Map<String, dynamic>>[];

    for (final t in tarjetas) {
      final porFila = <String, Map<String, dynamic>>{};
      for (final n in t.negativos) {
        if (!n.esTipo1) continue;
        final key = '${n.idAsignacion ?? 'f'}-${n.fila}';
        if (porFila.containsKey(key)) {
          porFila[key]!['negativos_antes'] =
              (porFila[key]!['negativos_antes'] as int) + 1;
        } else {
          porFila[key] = {
            'id_wbs': t.idWbs,
            'id_asignacion': n.idAsignacion,
            'fila': n.fila,
            'id_tabulador': n.idTabulador ?? _detalle!.idTabulador,
            'codigo': '${t.codigo} #${n.fila}',
            'nombre': t.nombre,
            'negativos_antes': 1,
          };
        }
      }
      objetivos.addAll(porFila.values);
    }

    if (objetivos.isEmpty) {
      _toast('Sin insumos Tipo 1 para limpiar.');
      return;
    }

    try {
      final msg = await widget.api.iniciarLimpiezaTipo1(
        idObra: _detalle!.idObra,
        claveObra: _detalle!.clave,
        objetivos: objetivos,
      );
      _toast(msg);
      if (mounted) setState(() => _bottomTab = 0);
    } catch (e) {
      _toast(e.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> _generarExplosionObra() async {
    if (_detalle == null) return;
    _toast('Generando explosión para ${_detalle!.clave}...');
    try {
      final msg = await widget.api.generarExplosion(
        idObra: _detalle!.idObra,
        claveObra: _detalle!.clave,
      );
      _toast(msg);
    } catch (e) {
      _toast(e.toString().replaceFirst('Exception: ', ''));
    }
  }

  void _toast(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg), behavior: SnackBarBehavior.floating),
    );
  }

  Color _saludColor(String salud) {
    switch (salud) {
      case 'SALUDABLE':
        return const Color(0xFF10B981);
      case 'DEGRADADO':
        return const Color(0xFFF59E0B);
      case 'CRITICO':
      case 'CIRCUIT_OPEN':
        return const Color(0xFFE11D48);
      default:
        return const Color(0xFF0095D9);
    }
  }

  @override
  Widget build(BuildContext context) {
    final snap = _snap;
    final saludColor = _saludColor(snap?.estadoSalud ?? 'PAUSADO');

    return Scaffold(
      backgroundColor: const Color(0xFFF8FAFC),
      appBar: AppBar(
        backgroundColor: Colors.white,
        foregroundColor: const Color(0xFF0F172A),
        elevation: 0,
        surfaceTintColor: Colors.white,
        shape: const Border(bottom: BorderSide(color: Color(0xFFE2E8F0))),
        title: Row(
          children: [
            Container(
              width: 28,
              height: 28,
              padding: const EdgeInsets.all(5),
              decoration: const BoxDecoration(shape: BoxShape.circle, color: Colors.black),
              child: Image.asset('assets/ojos_crop.png', fit: BoxFit.contain),
            ),
            const SizedBox(width: 10),
            const Text(
              'EK10',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: Color(0xFF0F172A)),
            ),
          ],
        ),
        actions: [
          if (_moduloPrincipal == 0 && snap != null)
            Center(
              child: Container(
                margin: const EdgeInsets.only(right: 6),
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: saludColor.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: saludColor.withValues(alpha: 0.35)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(color: saludColor, shape: BoxShape.circle),
                    ),
                    const SizedBox(width: 5),
                    Text(
                      snap.estadoSalud,
                      style: TextStyle(
                        color: saludColor,
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          IconButton(
            icon: const Icon(Icons.logout_rounded, size: 20, color: Color(0xFF64748B)),
            onPressed: widget.onLogout,
          ),
        ],
      ),
      body: _moduloPrincipal == 0
          ? Column(
              children: [
                // Selector superior exclusivo de Auditoría: Monitor | Obras
                Container(
                  color: Colors.white,
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
                  child: Container(
                    padding: const EdgeInsets.all(4),
                    decoration: BoxDecoration(
                      color: const Color(0xFFF1F5F9),
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: const Color(0xFFE2E8F0)),
                    ),
                    child: Row(
                      children: [
                        _topModeBtn(0, 'Monitor', Icons.monitor_heart_outlined),
                        _topModeBtn(1, 'Obras', Icons.shield_outlined),
                      ],
                    ),
                  ),
                ),
                const Divider(height: 1, color: Color(0xFFE2E8F0)),
                Expanded(
                  child: _bottomTab == 0
                      ? _buildMonitorTab(snap, saludColor)
                      : _buildAuditoriaUnifiedTab(snap),
                ),
              ],
            )
          : RegistroOcTab(api: widget.api),
      bottomNavigationBar: NavigationBar(
        height: 62,
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        indicatorColor: const Color(0xFFE0F2FE),
        selectedIndex: _moduloPrincipal,
        onDestinationSelected: (i) => setState(() => _moduloPrincipal = i),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.shield_outlined, color: Color(0xFF64748B)),
            selectedIcon: Icon(Icons.shield_rounded, color: Color(0xFF0284C7)),
            label: 'Auditoría',
          ),
          NavigationDestination(
            icon: Icon(Icons.receipt_long_outlined, color: Color(0xFF64748B)),
            selectedIcon: Icon(Icons.receipt_long_rounded, color: Color(0xFF0891B2)),
            label: 'Registro OC',
          ),
        ],
      ),
    );
  }

  Widget _topModeBtn(int index, String label, IconData icon) {
    final active = _bottomTab == index;
    return Expanded(
      child: GestureDetector(
        onTap: () => setState(() => _bottomTab = index),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: active ? const Color(0xFF0F172A) : Colors.transparent,
            borderRadius: BorderRadius.circular(10),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 15, color: active ? Colors.white : const Color(0xFF64748B)),
              const SizedBox(width: 6),
              Text(
                label,
                style: TextStyle(
                  color: active ? Colors.white : const Color(0xFF475569),
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  // ── PESTAÑA 1: MONITOR (Análisis en vivo | Calendario diario) ──
  Widget _buildMonitorTab(TelemetrySnapshot? snap, Color saludColor) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 6),
          child: Container(
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: const Color(0xFFF1F5F9),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            child: Row(
              children: [
                _monitorSubBtn(0, 'Análisis', Icons.monitor_heart_outlined),
                _monitorSubBtn(1, 'Calendario', Icons.calendar_month_outlined),
              ],
            ),
          ),
        ),
        Expanded(
          child: _monitorSubTab == 0
              ? _buildMonitorAnalisisSubTab(snap, saludColor)
              : _buildMonitorCalendarioSubTab(),
        ),
      ],
    );
  }

  Widget _monitorSubBtn(int index, String label, IconData icon) {
    final active = _monitorSubTab == index;
    return Expanded(
      child: GestureDetector(
        onTap: () => setState(() => _monitorSubTab = index),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 9),
          decoration: BoxDecoration(
            color: active ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(12),
            boxShadow: active
                ? [
                    BoxShadow(
                      color: const Color(0xFF0F172A).withValues(alpha: 0.06),
                      blurRadius: 6,
                      offset: const Offset(0, 2),
                    ),
                  ]
                : null,
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 15, color: active ? const Color(0xFF0095D9) : const Color(0xFF64748B)),
              const SizedBox(width: 6),
              Text(
                label,
                style: TextStyle(
                  color: active ? const Color(0xFF0F172A) : const Color(0xFF64748B),
                  fontSize: 12,
                  fontWeight: active ? FontWeight.w700 : FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildMonitorAnalisisSubTab(TelemetrySnapshot? snap, Color saludColor) {
    if (snap == null) {
      return const Center(
        child: VelasEyesLoader(size: 78, label: 'Conectando telemetría en vivo...'),
      );
    }
    final red = snap.red;
    final cb = snap.circuitBreaker;
    final lote = snap.lote;
    final totalReq = snap.contadores.totalPeticiones;
    final tasaOk = totalReq > 0 ? snap.contadores.exitosas2xx / totalReq : 1.0;
    final pctLote = lote.total > 0 ? lote.progreso / lote.total : 0.0;

    return RefreshIndicator(
      onRefresh: () async {
        final fresh = await widget.api.fetchTelemetry();
        if (mounted) setState(() => _snap = fresh);
      },
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (cb.abierto)
            _banner(
              color: const Color(0xFFE11D48),
              icon: Icons.gpp_bad_outlined,
              title: 'CIRCUIT BREAKER ABIERTO',
              subtitle: cb.motivo.isNotEmpty ? cb.motivo : 'Detenido por protección de red.',
            ),

          // 1. Velocímetro + métricas clave
          Container(
            padding: const EdgeInsets.all(16),
            decoration: _cardDeco(),
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Latencia BD Aryve',
                      style: TextStyle(color: Color(0xFF0F172A), fontSize: 14, fontWeight: FontWeight.w800),
                    ),
                    Text(
                      'Baseline: ${red.baselineMs != null ? '${red.baselineMs!.toStringAsFixed(0)} ms' : '—'}',
                      style: const TextStyle(color: Color(0xFF64748B), fontSize: 11, fontFamily: 'monospace'),
                    ),
                  ],
                ),
                LatencyGauge(
                  latencyMs: red.ultimaLatenciaMs,
                  maxMs: red.umbralCriticoMs,
                  status: snap.estadoSalud,
                  accentColor: saludColor,
                ),
                const Divider(color: Color(0xFFF1F5F9)),
                const SizedBox(height: 6),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceAround,
                  children: [
                    _miniStat('p50', '${red.p50Ms.toStringAsFixed(0)} ms'),
                    _miniStat('p95', '${red.p95Ms.toStringAsFixed(0)} ms'),
                    _miniStat('Req/min', '${red.reqUltimoMinuto}'),
                    _miniStat('Pausa', '${red.pausaBaseS}s'),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // 2. Salud + Degradación + Hilos
          Row(
            children: [
              Expanded(
                child: CleanRingStat(
                  label: 'Salud 2xx',
                  centerText: '${(tasaOk * 100).toStringAsFixed(0)}%',
                  progress: tasaOk,
                  color: const Color(0xFF10B981),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: CleanRingStat(
                  label: 'Degradación',
                  centerText: '${red.ratioDegradacion.toStringAsFixed(1)}x',
                  progress: (red.ratioDegradacion / 4.0).clamp(0.05, 1.0),
                  color: red.ratioDegradacion >= 2.0 ? const Color(0xFFF59E0B) : const Color(0xFF0095D9),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: CleanRingStat(
                  label: 'Hilos',
                  centerText: '${snap.hilos.activos}/${(snap.lote.operacion == 'limpieza' || snap.lote.operacion == 'explosion') ? 1 : snap.hilos.scanWorkersConfig}',
                  progress: snap.hilos.activos / ((snap.lote.operacion == 'limpieza' || snap.lote.operacion == 'explosion') ? 1 : snap.hilos.scanWorkersConfig).clamp(1, 3),
                  color: const Color(0xFF0F172A),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // 3. Curva de latencia + Pulso en barras
          LatencyWaveChart(
            valuesMs: _latHistory,
            baselineMs: red.baselineMs,
            warnMs: red.umbralDegradadoMs,
          ),
          const SizedBox(height: 10),
          LatencyBarChart(
            valuesMs: _latHistory,
            warnMs: red.umbralDegradadoMs,
          ),
          const SizedBox(height: 14),

          // 4. Lote & Freno de Emergencia (agrupados en 1 tarjeta limpia)
          Container(
            padding: const EdgeInsets.all(16),
            decoration: _cardDeco(),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      'Lote: ${lote.operacion.toUpperCase()} ${lote.obra}',
                      style: const TextStyle(color: Color(0xFF0F172A), fontWeight: FontWeight.w800, fontSize: 13),
                    ),
                    Text(
                      '${lote.progreso}/${lote.total}',
                      style: const TextStyle(color: Color(0xFF0284C7), fontWeight: FontWeight.w700, fontFamily: 'monospace', fontSize: 12),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                ClipRRect(
                  borderRadius: BorderRadius.circular(6),
                  child: LinearProgressIndicator(
                    value: pctLote.clamp(0.0, 1.0),
                    minHeight: 6,
                    backgroundColor: const Color(0xFFF1F5F9),
                    color: const Color(0xFF0095D9),
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  '2xx: ${snap.contadores.exitosas2xx}  ·  PUTs: ${snap.contadores.savesPutEnviados}  ·  Omitidas: ${snap.contadores.omitidasSinTipo1}  ·  Errores: ${snap.contadores.timeouts + snap.contadores.erroresHttp}',
                  style: const TextStyle(color: Color(0xFF64748B), fontSize: 11),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    const Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Hilos de escaneo (1–3)',
                            style: TextStyle(color: Color(0xFF0F172A), fontSize: 11.5, fontWeight: FontWeight.w700),
                          ),
                          Text(
                            'Baja solo si sube latencia · Limpieza fija en 1',
                            style: TextStyle(color: Color(0xFF64748B), fontSize: 10),
                          ),
                        ],
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.all(3),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF1F5F9),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [1, 2, 3].map((w) {
                          final sel = snap.hilos.scanWorkersConfig == w;
                          return InkWell(
                            onTap: () async {
                              try {
                                await widget.api.updateConfig(scanWorkers: w);
                                if (mounted) setState(() {});
                                _toast('Escaneo ajustado a $w hilo${w == 1 ? '' : 's'}');
                              } catch (e) {
                                _toast(e.toString().replaceFirst('Exception: ', ''));
                              }
                            },
                            borderRadius: BorderRadius.circular(8),
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 5),
                              decoration: BoxDecoration(
                                color: sel ? const Color(0xFF0F172A) : Colors.transparent,
                                borderRadius: BorderRadius.circular(8),
                              ),
                              child: Text(
                                '$w',
                                style: TextStyle(
                                  color: sel ? Colors.white : const Color(0xFF475569),
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                            ),
                          );
                        }).toList(),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: _ctrlBtn(
                        lote.pausadoManual ? 'Reanudar' : 'Pausar',
                        lote.pausadoManual ? Icons.play_arrow_rounded : Icons.pause_rounded,
                        const Color(0xFFD97706),
                        () => _enviarControl(lote.pausadoManual ? 'reanudar' : 'pausar'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _ctrlBtn(
                        'Abortar',
                        Icons.stop_circle_outlined,
                        const Color(0xFFE11D48),
                        () => _enviarControl('abortar'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: _ctrlBtn(
                        cb.abierto ? 'Reset' : 'Kill',
                        cb.abierto ? Icons.lock_open_rounded : Icons.power_settings_new_rounded,
                        cb.abierto ? const Color(0xFF10B981) : const Color(0xFFB91C1C),
                        () => _enviarControl(cb.abierto ? 'resetear_circuito' : 'abrir_circuito'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // 5. Consola colapsable para no saturar
          Container(
            decoration: _cardDeco(),
            child: Column(
              children: [
                ListTile(
                  dense: true,
                  onTap: () => setState(() => _consolaAbierta = !_consolaAbierta),
                  leading: const Icon(Icons.terminal_rounded, size: 18, color: Color(0xFF64748B)),
                  title: Text(
                    'Consola de peticiones (${snap.eventos.length})',
                    style: const TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w700),
                  ),
                  trailing: Icon(
                    _consolaAbierta ? Icons.expand_less : Icons.expand_more,
                    color: const Color(0xFF64748B),
                  ),
                ),
                if (_consolaAbierta) ...[
                  const Divider(height: 1, color: Color(0xFFF1F5F9)),
                  Padding(
                    padding: const EdgeInsets.all(12),
                    child: snap.eventos.isEmpty
                        ? const Text(
                            'Sin peticiones registradas aún.',
                            style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                          )
                        : Column(
                            children: snap.eventos.take(20).map((ev) {
                              final color = ev.tipo == 'error'
                                  ? const Color(0xFFE11D48)
                                  : ev.tipo == 'warn'
                                      ? const Color(0xFFD97706)
                                      : ev.tipo == 'ok'
                                          ? const Color(0xFF10B981)
                                          : const Color(0xFF0284C7);
                              return Padding(
                                padding: const EdgeInsets.symmetric(vertical: 3),
                                child: Row(
                                  children: [
                                    Text(
                                      ev.metodo.padRight(5),
                                      style: TextStyle(color: color, fontSize: 10, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                                    ),
                                    const SizedBox(width: 6),
                                    Expanded(
                                      child: Text(
                                        '${ev.endpoint} ${ev.referencia} ${ev.detalle}'.trim(),
                                        style: const TextStyle(color: Color(0xFF334155), fontSize: 11, fontFamily: 'monospace'),
                                        overflow: TextOverflow.ellipsis,
                                      ),
                                    ),
                                    if (ev.latenciaMs != null)
                                      Text(
                                        '${ev.latenciaMs!.toStringAsFixed(0)}ms',
                                        style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700, fontFamily: 'monospace'),
                                      ),
                                  ],
                                ),
                              );
                            }).toList(),
                          ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMonitorCalendarioSubTab() {
    final byFecha = {for (final d in _calDias) d.fecha: d};
    final y = _calMes.year;
    final m = _calMes.month;
    final firstDay = DateTime(y, m, 1);
    final daysInMonth = DateTime(y, m + 1, 0).day;
    final offset = firstDay.weekday - 1; // 0=Lunes
    const meses = [
      '', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
      'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
    ];
    const letras = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
    final mxHoy = DateTime.now().toUtc().subtract(const Duration(hours: 6));
    final hoyIso =
        '${mxHoy.year}-${mxHoy.month.toString().padLeft(2, '0')}-${mxHoy.day.toString().padLeft(2, '0')}';
    final selIso = _calDiaSel.isNotEmpty ? _calDiaSel : hoyIso;
    final sel = byFecha[selIso];

    final tasaOk = sel != null && sel.totalPeticiones > 0
        ? sel.exitosas2xx / sel.totalPeticiones
        : (sel != null ? 1.0 : 0.0);
    final estabilidad = sel != null
        ? (1.0 - (sel.decaidas * 0.25)).clamp(0.1, 1.0)
        : 0.0;
    final velScore = sel != null
        ? (sel.p50Ms > 0 ? (1.0 - (sel.p50Ms / 2500.0)).clamp(0.15, 1.0) : 0.85)
        : 0.0;

    return RefreshIndicator(
      onRefresh: _cargarCalendarioMonitor,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // 1. Calendario Mensual con indicadores
          Container(
            padding: const EdgeInsets.all(14),
            decoration: _cardDeco(),
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    IconButton(
                      visualDensity: VisualDensity.compact,
                      icon: const Icon(Icons.chevron_left, size: 20),
                      onPressed: () => setState(() => _calMes = DateTime(y, m - 1, 1)),
                    ),
                    Text(
                      '${meses[m]} $y',
                      style: const TextStyle(color: Color(0xFF0F172A), fontSize: 14, fontWeight: FontWeight.w800),
                    ),
                    IconButton(
                      visualDensity: VisualDensity.compact,
                      icon: const Icon(Icons.chevron_right, size: 20),
                      onPressed: () => setState(() => _calMes = DateTime(y, m + 1, 1)),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Row(
                  children: letras
                      .map((l) => Expanded(
                            child: Center(
                              child: Text(l, style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10.5, fontWeight: FontWeight.w700)),
                            ),
                          ))
                      .toList(),
                ),
                const SizedBox(height: 6),
                if (_loadingCal)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 20),
                    child: LinearProgressIndicator(color: Color(0xFF0095D9)),
                  )
                else
                  GridView.builder(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: offset + daysInMonth,
                    gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: 7,
                      mainAxisSpacing: 4,
                      crossAxisSpacing: 4,
                      childAspectRatio: 1.05,
                    ),
                    itemBuilder: (_, idx) {
                      if (idx < offset) return const SizedBox.shrink();
                      final day = idx - offset + 1;
                      final iso = '$y-${m.toString().padLeft(2, '0')}-${day.toString().padLeft(2, '0')}';
                      final info = byFecha[iso];
                      final isSel = iso == selIso;
                      final hasData = info != null;
                      Color dotColor = const Color(0xFF10B981);
                      if (info != null) {
                        if (info.errores > 0) {
                          dotColor = const Color(0xFFE11D48);
                        } else if (info.decaidas > 0 || info.p95Ms >= 1500) {
                          dotColor = const Color(0xFFF59E0B);
                        }
                      }
                      return GestureDetector(
                        onTap: () => setState(() => _calDiaSel = iso),
                        child: Container(
                          decoration: BoxDecoration(
                            color: isSel
                                ? const Color(0xFF0F172A)
                                : hasData
                                    ? const Color(0xFFF8FAFC)
                                    : Colors.transparent,
                            borderRadius: BorderRadius.circular(10),
                            border: iso == hoyIso && !isSel
                                ? Border.all(color: const Color(0xFF0095D9), width: 1.2)
                                : hasData && !isSel
                                    ? Border.all(color: const Color(0xFFE2E8F0))
                                    : null,
                          ),
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Text(
                                '$day',
                                style: TextStyle(
                                  color: isSel
                                      ? Colors.white
                                      : hasData
                                          ? const Color(0xFF0F172A)
                                          : const Color(0xFF94A3B8),
                                  fontSize: 12,
                                  fontWeight: hasData || isSel ? FontWeight.w800 : FontWeight.w500,
                                ),
                              ),
                              if (hasData) ...[
                                const SizedBox(height: 2),
                                Container(
                                  width: 5,
                                  height: 5,
                                  decoration: BoxDecoration(color: dotColor, shape: BoxShape.circle),
                                ),
                              ],
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                const SizedBox(height: 8),
                const Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    _LegendDot(color: Color(0xFF10B981), label: 'Sano'),
                    SizedBox(width: 12),
                    _LegendDot(color: Color(0xFFF59E0B), label: 'Decaída'),
                    SizedBox(width: 12),
                    _LegendDot(color: Color(0xFFE11D48), label: 'Errores'),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // 2. Analítica del día seleccionado (Anillos concéntricos + métricas)
          if (sel == null)
            Container(
              padding: const EdgeInsets.all(24),
              decoration: _cardDeco(),
              child: Text(
                '$selIso · Sin ejecuciones registradas este día.',
                textAlign: TextAlign.center,
                style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
              ),
            )
          else ...[
            Container(
              padding: const EdgeInsets.all(16),
              decoration: _cardDeco(),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        'Resumen del $selIso',
                        style: const TextStyle(color: Color(0xFF0F172A), fontSize: 14, fontWeight: FontWeight.w800),
                      ),
                      Text(
                        '${sel.obrasCount} obra(s)',
                        style: const TextStyle(color: Color(0xFF0284C7), fontSize: 12, fontWeight: FontWeight.w700),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      ConcentricHealthRings(
                        outerProgress: tasaOk,
                        midProgress: estabilidad,
                        innerProgress: velScore,
                        centerValue: '${(tasaOk * 100).toStringAsFixed(0)}%',
                        centerLabel: 'SALUD',
                      ),
                      const SizedBox(width: 16),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            _ringLegendRow(const Color(0xFF0095D9), 'Salud 2xx', '${(tasaOk * 100).toStringAsFixed(0)}%'),
                            const SizedBox(height: 8),
                            _ringLegendRow(const Color(0xFF10B981), 'Estabilidad', '${sel.decaidas} decaídas'),
                            const SizedBox(height: 8),
                            _ringLegendRow(const Color(0xFFE11D48), 'Velocidad',
                                sel.p50Ms > 0 ? '${sel.p50Ms.toStringAsFixed(0)} ms' : '${sel.tiempoTotalS.toStringAsFixed(1)}s total'),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const Divider(color: Color(0xFFF1F5F9), height: 22),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                    children: [
                      _miniStat('Tiempo', '${sel.tiempoTotalS.toStringAsFixed(1)}s'),
                      _miniStat('p95', sel.p95Ms > 0 ? '${sel.p95Ms.toStringAsFixed(0)}ms' : '—'),
                      _miniStat('Negativos', '${sel.totalNegativos}'),
                      _miniStat('Resueltos', '${sel.resueltos}'),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            SafetyThresholdBars(
              p95Ms: sel.p95Ms,
              limitMs: 1500,
              tasaExito: tasaOk,
              decaidas: sel.decaidas,
            ),
            const SizedBox(height: 12),
            if (sel.obras.isNotEmpty)
              Container(
                padding: const EdgeInsets.all(14),
                decoration: _cardDeco(),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Obras analizadas este día',
                      style: TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: sel.obras
                          .map((c) => Chip(
                                label: Text(c),
                                backgroundColor: const Color(0xFFF8FAFC),
                                side: const BorderSide(color: Color(0xFFE2E8F0)),
                                labelStyle: const TextStyle(color: Color(0xFF0F172A), fontSize: 11, fontWeight: FontWeight.w700),
                              ))
                          .toList(),
                    ),
                  ],
                ),
              ),
          ],
        ],
      ),
    );
  }

  Widget _ringLegendRow(Color color, String label, String val) => Row(
        children: [
          Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 8),
          Expanded(child: Text(label, style: const TextStyle(color: Color(0xFF64748B), fontSize: 11.5))),
          Text(val, style: const TextStyle(color: Color(0xFF0F172A), fontSize: 11.5, fontWeight: FontWeight.w800, fontFamily: 'monospace')),
        ],
      );
  Widget _buildAuditoriaUnifiedTab(TelemetrySnapshot? snap) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 6),
          child: Container(
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: const Color(0xFFF1F5F9),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            child: Row(
              children: [
                _subTabBtn(0, 'Auditoría', Icons.shield_outlined),
                _subTabBtn(1, 'Historial', Icons.history, badge: _cartera.isNotEmpty ? '${_cartera.length}' : null),
                _subTabBtn(2, 'Programar', Icons.calendar_today_outlined),
              ],
            ),
          ),
        ),
        Expanded(
          child: _auditoriaSubTab == 0
              ? _buildEscaneoSubTab(snap)
              : _auditoriaSubTab == 1
                  ? _buildHistorialSubTab(snap)
                  : _buildProgramarSubTab(),
        ),
      ],
    );
  }

  Widget _subTabBtn(int index, String label, IconData icon, {String? badge}) {
    final active = _auditoriaSubTab == index;
    return Expanded(
      child: GestureDetector(
        onTap: () => setState(() => _auditoriaSubTab = index),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 9),
          decoration: BoxDecoration(
            color: active ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(12),
            boxShadow: active
                ? [
                    BoxShadow(
                      color: const Color(0xFF0F172A).withValues(alpha: 0.06),
                      blurRadius: 6,
                      offset: const Offset(0, 2),
                    ),
                  ]
                : null,
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 15, color: active ? const Color(0xFF0F172A) : const Color(0xFF64748B)),
              const SizedBox(width: 5),
              Text(
                label,
                style: TextStyle(
                  color: active ? const Color(0xFF0F172A) : const Color(0xFF64748B),
                  fontSize: 12,
                  fontWeight: active ? FontWeight.w700 : FontWeight.w600,
                ),
              ),
              if (badge != null) ...[
                const SizedBox(width: 5),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                  decoration: BoxDecoration(
                    color: const Color(0xFFE2E8F0),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    badge,
                    style: const TextStyle(color: Color(0xFF475569), fontSize: 10, fontWeight: FontWeight.w700),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildEscaneoSubTab(TelemetrySnapshot? snap) {
    final bloqueado = snap?.moduloPausado ?? false;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        // Tarjeta principal igual a la web móvil
        Container(
          padding: const EdgeInsets.all(18),
          decoration: _cardDeco(),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 42,
                    height: 42,
                    decoration: BoxDecoration(
                      color: const Color(0xFFFFF1F2),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: const Color(0xFFFECDD3)),
                    ),
                    child: const Icon(Icons.shield_outlined, color: Color(0xFFE11D48), size: 20),
                  ),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Auditoría PptoKontrol',
                          style: TextStyle(color: Color(0xFF0F172A), fontSize: 16, fontWeight: FontWeight.w800),
                        ),
                        SizedBox(height: 2),
                        Text(
                          'Detección en vivo de tarjetas fraccionadas y saldos negativos por obra.',
                          style: TextStyle(color: Color(0xFF64748B), fontSize: 12, height: 1.35),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              TextField(
                controller: _obraCtrl,
                style: const TextStyle(color: Color(0xFF0F172A), fontSize: 14),
                decoration: InputDecoration(
                  prefixIcon: const Icon(Icons.search, color: Color(0xFF94A3B8), size: 19),
                  hintText: 'Clave de obra (ej. KB2, KB3, AT1)...',
                  hintStyle: const TextStyle(color: Color(0xFF94A3B8), fontSize: 13),
                  filled: true,
                  fillColor: const Color(0xFFF8FAFC),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: const BorderSide(color: Color(0xFFE2E8F0)),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: const BorderSide(color: Color(0xFFE2E8F0)),
                  ),
                ),
              ),
              const SizedBox(height: 10),
              if (!_scanning)
                ElevatedButton.icon(
                  onPressed: bloqueado ? null : _iniciarEscaneo,
                  icon: const Icon(Icons.refresh_rounded, size: 17),
                  label: const Text('Escanear obra', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF0F172A),
                    foregroundColor: Colors.white,
                    disabledBackgroundColor: const Color(0xFF94A3B8),
                    disabledForegroundColor: Colors.white,
                    elevation: 0,
                    padding: const EdgeInsets.symmetric(vertical: 14),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  ),
                )
              else
                ElevatedButton.icon(
                  onPressed: _detenerEscaneo,
                  icon: const Icon(Icons.stop_circle_outlined, size: 17),
                  label: Text('Detener ($_scanProgress%)', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFFE11D48),
                    foregroundColor: Colors.white,
                    elevation: 0,
                    padding: const EdgeInsets.symmetric(vertical: 14),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  ),
                ),
            ],
          ),
        ),
        if (_scanning) ...[
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: _cardDeco(),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(_scanMsg, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFF334155))),
                const SizedBox(height: 8),
                LinearProgressIndicator(value: (_scanProgress.clamp(5, 100)) / 100.0, minHeight: 6),
              ],
            ),
          ),
        ],
        if (_scanError.isNotEmpty) ...[
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFFFF1F2),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: const Color(0xFFFECDD3)),
            ),
            child: Text(_scanError, style: const TextStyle(color: Color(0xFFBE123C), fontSize: 12)),
          ),
        ],
        if (_scanRes != null) ...[
          const SizedBox(height: 12),
          _buildScanResultMobile(_scanRes!),
        ],
        const SizedBox(height: 14),
        // Lista compacta de obras con movimiento en la API
        Container(
          padding: const EdgeInsets.all(14),
          decoration: _cardDeco(),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    'OBRAS API (${_novedadesObras.length})',
                    style: const TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w800),
                  ),
                  TextButton.icon(
                    onPressed: _loadingNovedades ? null : _cargarNovedades,
                    icon: _loadingNovedades
                        ? const SizedBox(width: 13, height: 13, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.refresh_rounded, size: 15),
                    label: const Text('Actualizar', style: TextStyle(fontSize: 12)),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              SizedBox(
                height: 240,
                child: _novedadesObras.isEmpty
                    ? Center(
                        child: Text(
                          _loadingNovedades ? 'Consultando API...' : 'Sin obras recientes.',
                          style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                        ),
                      )
                    : ListView.separated(
                        itemCount: _novedadesObras.length,
                        separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFF1F5F9)),
                        itemBuilder: (_, i) {
                          final item = _novedadesObras[i];
                          final clave = item['clave'].toString();
                          final nombre = item['nombre'].toString();
                          final tarjCount = (item['tarjetas'] as Set<int>).length;
                          final regCount = (item['registros'] as List).length;
                          final sel = _novedadSel?['id_obra'] == item['id_obra'];
                          return ListTile(
                            dense: true,
                            selected: sel,
                            selectedTileColor: const Color(0xFFF0F9FF),
                            contentPadding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            title: Text('$clave · $nombre', maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                            subtitle: Text('$tarjCount tarj. · $regCount reg. API', style: const TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                            trailing: TextButton(
                              onPressed: bloqueado || _scanning
                                  ? null
                                  : () {
                                      setState(() {
                                        _novedadSel = item;
                                        _obraCtrl.text = clave.startsWith('ID ') ? '${item['id_obra']}' : clave;
                                      });
                                      _iniciarEscaneo();
                                    },
                              child: const Text('Analizar', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                            ),
                            onTap: () {
                              setState(() {
                                _novedadSel = item;
                                _obraCtrl.text = clave.startsWith('ID ') ? '${item['id_obra']}' : clave;
                              });
                            },
                          );
                        },
                      ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildScanResultMobile(Map<String, dynamic> res) {
    final resumen = (res['resumen'] as Map<String, dynamic>?) ?? {};
    final obra = (res['obra'] as Map<String, dynamic>?) ?? {};
    final tarjetas = (res['tarjetas'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>();
    final anomalias = tarjetas.where((t) => t['tiene_anomalia'] == true).toList();
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: _cardDeco(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            '${obra['clave'] ?? ''} — ${obra['nombre'] ?? ''}',
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: Color(0xFF0F172A)),
          ),
          const SizedBox(height: 6),
          Text(
            'Auditadas: ${resumen['total_tarjetas_auditadas'] ?? tarjetas.length} · Negativos: ${resumen['total_suministros_negativos'] ?? 0} · Fracc: ${resumen['total_fraccionadas'] ?? 0}',
            style: const TextStyle(fontSize: 11.5, color: Color(0xFF475569), fontWeight: FontWeight.w600),
          ),
          if (anomalias.isNotEmpty) ...[
            const SizedBox(height: 8),
            ...anomalias.take(15).map((t) => Padding(
                  padding: const EdgeInsets.symmetric(vertical: 3),
                  child: Text(
                    '• ${t['codigo'] ?? ''} ${t['nombre'] ?? ''} (${t['total_suministros_negativos'] ?? 0} neg.)',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 11.5, color: Color(0xFFBE123C)),
                  ),
                )),
          ] else
            const Padding(
              padding: EdgeInsets.only(top: 8),
              child: Text('Sin negativos en las tarjetas consultadas.', style: TextStyle(fontSize: 12, color: Color(0xFF059669), fontWeight: FontWeight.w600)),
            ),
        ],
      ),
    );
  }

  Widget _buildHistorialSubTab(TelemetrySnapshot? snap) {
    final bloqueado = snap?.moduloPausado ?? true;
    final qObra = _busquedaObraHist.trim().toLowerCase();
    final carteraFiltrada = qObra.isEmpty
        ? _cartera
        : _cartera
            .where((o) =>
                o.clave.toLowerCase().contains(qObra) ||
                o.nombre.toLowerCase().contains(qObra))
            .toList();
    final totalNegCartera = _cartera.fold<int>(0, (acc, o) => acc + o.totalNegativos);

    final tarjetas = _detalle?.detalle ?? [];
    final tarjetasVisibles = <TarjetaHistorial>[];
    int totalTipo1 = 0;
    final conteoPorTipo = <int, int>{};
    final qIns = _filtroInsumoHist.trim().toLowerCase();

    for (final t in tarjetas) {
      for (final n in t.negativos) {
        if (n.esTipo1) totalTipo1 += 1;
        final dig = n.tipoDigito;
        if (dig > 0) conteoPorTipo[dig] = (conteoPorTipo[dig] ?? 0) + 1;
      }
      if (_filtroTipoHist != null &&
          !t.negativos.any((n) => n.tipoDigito == _filtroTipoHist)) {
        continue;
      }
      final baseLista = t.negativos;
      if (baseLista.isEmpty) continue;
      if (qIns.isEmpty) {
        tarjetasVisibles.add(
          TarjetaHistorial(idWbs: t.idWbs, codigo: t.codigo, nombre: t.nombre, negativos: baseLista),
        );
      } else {
        final matchTarj = t.codigo.toLowerCase().contains(qIns) || t.nombre.toLowerCase().contains(qIns);
        final filtrados = matchTarj
            ? baseLista
            : baseLista
                .where((n) => n.clave.toLowerCase().contains(qIns) || n.nombre.toLowerCase().contains(qIns))
                .toList();
        if (filtrados.isNotEmpty) {
          tarjetasVisibles.add(
            TarjetaHistorial(idWbs: t.idWbs, codigo: t.codigo, nombre: t.nombre, negativos: filtrados),
          );
        }
      }
    }
    final tiposOrdenados = conteoPorTipo.keys.toList()..sort();

    return RefreshIndicator(
      onRefresh: _cargarCartera,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // 1. Tarjeta CARTERA igual a la web móvil
          Container(
            padding: const EdgeInsets.all(14),
            decoration: _cardDeco(),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.baseline,
                  textBaseline: TextBaseline.alphabetic,
                  children: [
                    const Text(
                      'CARTERA',
                      style: TextStyle(color: Color(0xFF64748B), fontSize: 11, fontWeight: FontWeight.w700, letterSpacing: 0.5),
                    ),
                    const SizedBox(width: 8),
                    Text(
                      '$totalNegCartera',
                      style: const TextStyle(color: Color(0xFFE11D48), fontSize: 22, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                    ),
                    const Spacer(),
                    Text(
                      'neg. en ${_cartera.length} obras',
                      style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 11),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  onChanged: (v) => setState(() => _busquedaObraHist = v),
                  style: const TextStyle(color: Color(0xFF0F172A), fontSize: 13),
                  decoration: InputDecoration(
                    prefixIcon: const Icon(Icons.search, color: Color(0xFF94A3B8), size: 17),
                    hintText: 'Buscar obra...',
                    hintStyle: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                    filled: true,
                    fillColor: const Color(0xFFF8FAFC),
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                    border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFE2E8F0))),
                    enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFE2E8F0))),
                  ),
                ),
                const SizedBox(height: 10),
                if (_loadingCartera)
                  const LinearProgressIndicator(color: Color(0xFF0095D9))
                else
                  SizedBox(
                    height: 36,
                    child: ListView.separated(
                      scrollDirection: Axis.horizontal,
                      itemCount: carteraFiltrada.length,
                      separatorBuilder: (_, _) => const SizedBox(width: 6),
                      itemBuilder: (_, i) {
                        final o = carteraFiltrada[i];
                        final sel = o.clave == _obraSeleccionada;
                        return ChoiceChip(
                          selected: sel,
                          onSelected: (_) => _seleccionarObra(o.clave),
                          label: Text('${o.clave} · ${o.totalNegativos}'),
                          selectedColor: const Color(0xFF0F172A),
                          backgroundColor: const Color(0xFFF8FAFC),
                          side: BorderSide(color: sel ? const Color(0xFF0F172A) : const Color(0xFFE2E8F0)),
                          labelStyle: TextStyle(
                            color: sel ? Colors.white : const Color(0xFF334155),
                            fontWeight: FontWeight.w700,
                            fontSize: 11,
                          ),
                        );
                      },
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // 1b. Calendario / Evolución semanal de datos guardados (igual a la web)
          if (_obraSeleccionada != null) _buildCalendarioSemanalCard(),
          if (_obraSeleccionada != null) const SizedBox(height: 14),

          // 2. Tarjeta Detalle de Obra igual a la web móvil
          if (_loadingDetalle)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(
                child: VelasEyesLoader(size: 72, label: 'Cargando detalle de obra...'),
              ),
            )
          else if (_detalle != null)
            Container(
              padding: const EdgeInsets.all(16),
              decoration: _cardDeco(),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(
                          color: const Color(0xFF0F172A),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          _detalle!.clave,
                          style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w800),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              _detalle!.nombre.isNotEmpty ? _detalle!.nombre : _detalle!.clave,
                              style: const TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w800),
                            ),
                            if (_detalle!.fecha.isNotEmpty)
                              Text(
                                'Guardado: ${_detalle!.fecha}',
                                style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 11),
                              ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),

                  // 3 KPI Boxes igual a la web
                  Row(
                    children: [
                      _kpiBox('${_detalle!.totalFraccionadas}', 'FRACCIONADAS', const Color(0xFFD97706), const Color(0xFFFFFBEB), const Color(0xFFFDE68A)),
                      const SizedBox(width: 8),
                      _kpiBox('${_detalle!.totalNegativos}', 'NEGATIVOS', const Color(0xFFE11D48), const Color(0xFFFFF1F2), const Color(0xFFFECDD3)),
                      const SizedBox(width: 8),
                      _kpiBox('${_detalle!.totalCorregidos}', 'CORREGIDOS', const Color(0xFF059669), const Color(0xFFECFDF5), const Color(0xFFA7F3D0)),
                    ],
                  ),
                  const SizedBox(height: 12),

                  // Buscador de tarjeta o insumo
                  TextField(
                    onChanged: (v) => setState(() => _filtroInsumoHist = v),
                    style: const TextStyle(color: Color(0xFF0F172A), fontSize: 13),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search, color: Color(0xFF94A3B8), size: 17),
                      hintText: 'Filtrar tarjeta o insumo...',
                      hintStyle: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                      filled: true,
                      fillColor: const Color(0xFFF8FAFC),
                      isDense: true,
                      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFE2E8F0))),
                      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Color(0xFFE2E8F0))),
                    ),
                  ),
                  const SizedBox(height: 10),

                  // Filtro compacto por Tipo + Limpiar Tipo 1 + Generar explosión
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                        decoration: BoxDecoration(
                          color: const Color(0xFFF1F5F9),
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(color: const Color(0xFFE2E8F0)),
                        ),
                        child: DropdownButtonHideUnderline(
                          child: DropdownButton<int?>(
                            value: _filtroTipoHist,
                            isDense: true,
                            style: const TextStyle(color: Color(0xFF0F172A), fontSize: 11.5, fontWeight: FontWeight.w700),
                            onChanged: (v) => setState(() => _filtroTipoHist = v),
                            items: [
                              ...tiposOrdenados.map((tp) => DropdownMenuItem<int?>(
                                    value: tp,
                                    child: Text('Tipo $tp (${conteoPorTipo[tp] ?? 0})'),
                                  )),
                              DropdownMenuItem<int?>(
                                value: null,
                                child: Text('Todos (${_detalle!.totalNegativos})'),
                              ),
                            ],
                          ),
                        ),
                      ),
                      if (totalTipo1 > 0)
                        ElevatedButton.icon(
                          onPressed: bloqueado ? null : () => _limpiarTipo1(),
                          icon: const Icon(Icons.auto_awesome_outlined, size: 14),
                          label: Text('Limpiar Tipo 1 ($totalTipo1)', style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700)),
                          style: ElevatedButton.styleFrom(
                            backgroundColor: const Color(0xFF10B981),
                            foregroundColor: Colors.white,
                            disabledBackgroundColor: const Color(0xFF86D4B8),
                            disabledForegroundColor: Colors.white,
                            elevation: 0,
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                          ),
                        ),
                      OutlinedButton.icon(
                        onPressed: bloqueado ? null : _generarExplosionObra,
                        icon: const Icon(Icons.account_tree_outlined, size: 14),
                        label: const Text('Generar explosión', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700)),
                        style: OutlinedButton.styleFrom(
                          foregroundColor: const Color(0xFFBE123C),
                          disabledForegroundColor: const Color(0xFFFDA4AF),
                          backgroundColor: const Color(0xFFFFF1F2),
                          side: BorderSide(color: bloqueado ? const Color(0xFFFECDD3) : const Color(0xFFFDA4AF)),
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  const Divider(color: Color(0xFFF1F5F9)),

                  if (tarjetasVisibles.isEmpty)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 24),
                      child: Center(
                        child: Text(
                          _filtroTipoHist == null
                              ? 'Sin insumos negativos en esta obra.'
                              : 'Sin tarjetas con insumos negativos de Tipo $_filtroTipoHist en esta obra.',
                          style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
                        ),
                      ),
                    )
                  else
                    ...tarjetasVisibles.map((t) => Padding(
                          padding: const EdgeInsets.symmetric(vertical: 8),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Expanded(
                                    child: Text.rich(
                                      TextSpan(
                                        children: [
                                          TextSpan(
                                            text: '${t.codigo} ',
                                            style: const TextStyle(color: Color(0xFF0284C7), fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                                          ),
                                          TextSpan(
                                            text: t.nombre,
                                            style: const TextStyle(color: Color(0xFF0F172A), fontWeight: FontWeight.w700),
                                          ),
                                        ],
                                      ),
                                      style: const TextStyle(fontSize: 12, height: 1.35),
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  if (t.negativos.any((n) => n.esTipo1))
                                    InkWell(
                                      onTap: bloqueado ? null : () => _limpiarTipo1(tarjeta: t),
                                      borderRadius: BorderRadius.circular(8),
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                        decoration: BoxDecoration(
                                          color: const Color(0xFFECFDF5),
                                          borderRadius: BorderRadius.circular(8),
                                          border: Border.all(color: const Color(0xFFA7F3D0)),
                                        ),
                                        child: Text(
                                          'Limpiar',
                                          style: TextStyle(
                                            color: bloqueado ? const Color(0xFF6EE7B7) : const Color(0xFF059669),
                                            fontSize: 10.5,
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                      ),
                                    ),
                                  const SizedBox(width: 6),
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                                    decoration: BoxDecoration(
                                      color: const Color(0xFFFFF1F2),
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    child: Text(
                                      '${t.negativos.length}',
                                      style: const TextStyle(color: Color(0xFFE11D48), fontSize: 10.5, fontWeight: FontWeight.w800),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 8),
                              Container(
                                margin: const EdgeInsets.only(left: 4),
                                padding: const EdgeInsets.only(left: 12),
                                decoration: const BoxDecoration(
                                  border: Border(left: BorderSide(color: Color(0xFFE2E8F0), width: 2)),
                                ),
                                child: Column(
                                  children: t.negativos
                                      .map((n) => Padding(
                                            padding: const EdgeInsets.symmetric(vertical: 3),
                                            child: Row(
                                              children: [
                                                SizedBox(
                                                  width: 68,
                                                  child: Text(
                                                    n.clave,
                                                    style: const TextStyle(color: Color(0xFF0284C7), fontFamily: 'monospace', fontSize: 11, fontWeight: FontWeight.w600),
                                                  ),
                                                ),
                                                Expanded(
                                                  child: Text(
                                                    n.nombre,
                                                    style: const TextStyle(color: Color(0xFF475569), fontSize: 11),
                                                    overflow: TextOverflow.ellipsis,
                                                  ),
                                                ),
                                                const SizedBox(width: 6),
                                                Container(
                                                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                                  decoration: BoxDecoration(
                                                    color: n.esTipo1 ? const Color(0xFFECFDF5) : const Color(0xFFF1F5F9),
                                                    borderRadius: BorderRadius.circular(6),
                                                    border: Border.all(
                                                      color: n.esTipo1 ? const Color(0xFFA7F3D0) : const Color(0xFFE2E8F0),
                                                    ),
                                                  ),
                                                  child: Text(
                                                    n.esTipo1 ? 'Tipo 1' : 'Otro',
                                                    style: TextStyle(
                                                      color: n.esTipo1 ? const Color(0xFF059669) : const Color(0xFF64748B),
                                                      fontSize: 9.5,
                                                      fontWeight: FontWeight.w700,
                                                    ),
                                                  ),
                                                ),
                                              ],
                                            ),
                                          ))
                                      .toList(),
                                ),
                              ),
                              const Divider(color: Color(0xFFF8FAFC), height: 18),
                            ],
                          ),
                        )),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildCalendarioSemanalCard() {
    final mxHoy = DateTime.now().toUtc().subtract(const Duration(hours: 6));
    final hoyIso =
        '${mxHoy.year}-${mxHoy.month.toString().padLeft(2, '0')}-${mxHoy.day.toString().padLeft(2, '0')}';
    final lunes = mxHoy.subtract(Duration(days: mxHoy.weekday - 1)).add(Duration(days: _semanaOffset * 7));
    final byFecha = {for (final r in _serieObra) r.fecha: r};
    const letras = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
    const nombresDia = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];

    final dias = List.generate(7, (i) {
      final d = lunes.add(Duration(days: i));
      final iso = '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
      final ddmm = '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}';
      return (
        idx: i,
        letra: letras[i],
        nombre: nombresDia[i],
        fecha: iso,
        ddmm: ddmm,
        esHoy: iso == hoyIso,
        data: byFecha[iso],
      );
    });

    final selIso = _diaSeleccionado.isNotEmpty && dias.any((d) => d.fecha == _diaSeleccionado)
        ? _diaSeleccionado
        : (dias.any((d) => d.esHoy) ? hoyIso : dias.first.fecha);
    final selInfo = dias.firstWhere((d) => d.fecha == selIso, orElse: () => dias.first);
    final selIdx = selInfo.idx;
    final todayIdx = dias.where((d) => d.esHoy).map((d) => d.idx).firstOrNull;
    final rangoTexto = '${dias.first.ddmm} – ${dias.last.ddmm}';

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: _cardDeco(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Evolución semanal', style: TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w800)),
                  Text('${_obraSeleccionada ?? ''} · $rangoTexto', style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 11)),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(color: const Color(0xFF0F172A), borderRadius: BorderRadius.circular(8)),
                child: const Text('Semana', style: TextStyle(color: Colors.white, fontSize: 10.5, fontWeight: FontWeight.w700)),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // Navegador de semana igual a la web
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: const Color(0xFFF8FAFC),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: const Color(0xFFF1F5F9)),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                IconButton(
                  visualDensity: VisualDensity.compact,
                  icon: const Icon(Icons.chevron_left, size: 18, color: Color(0xFF475569)),
                  onPressed: () => setState(() {
                    _semanaOffset -= 1;
                    _diaSeleccionado = '';
                  }),
                ),
                Text(
                  _semanaOffset == 0
                      ? 'Esta semana ($rangoTexto)'
                      : 'Semana del ${dias.first.ddmm} ($rangoTexto)',
                  style: const TextStyle(color: Color(0xFF334155), fontSize: 11, fontWeight: FontWeight.w700),
                ),
                IconButton(
                  visualDensity: VisualDensity.compact,
                  icon: Icon(Icons.chevron_right, size: 18, color: _semanaOffset >= 0 ? const Color(0xFFCBD5E1) : const Color(0xFF475569)),
                  onPressed: _semanaOffset >= 0
                      ? null
                      : () => setState(() {
                            _semanaOffset += 1;
                            _diaSeleccionado = '';
                          }),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),

          // Gráfica de línea rosa L M M J V S D igual a la web
          Container(
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(
              color: const Color(0xFFF8FAFC).withValues(alpha: 0.7),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: const Color(0xFFF1F5F9)),
            ),
            child: WeeklyEvolutionChart(
              valuesByDay: dias.map((d) => d.data?.totalNegativos).toList(),
              selectedIndex: selIdx,
              todayIndex: todayIdx,
            ),
          ),
          const SizedBox(height: 10),

          // Tabla semanal Datos | L M M J V S D (idéntica a la web)
          Container(
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            clipBehavior: Clip.antiAlias,
            child: Column(
              children: [
                // Cabecera
                Container(
                  color: const Color(0xFFF8FAFC),
                  child: Row(
                    children: [
                      const SizedBox(
                        width: 66,
                        child: Padding(
                          padding: EdgeInsets.symmetric(horizontal: 8, vertical: 7),
                          child: Text('Datos', style: TextStyle(color: Color(0xFF64748B), fontSize: 10.5, fontWeight: FontWeight.w700)),
                        ),
                      ),
                      ...dias.map((d) {
                        final sel = d.idx == selIdx;
                        return Expanded(
                          child: GestureDetector(
                            onTap: () => setState(() => _diaSeleccionado = d.fecha),
                            child: Container(
                              padding: const EdgeInsets.symmetric(vertical: 7),
                              color: sel ? const Color(0xFF0F172A) : Colors.transparent,
                              alignment: Alignment.center,
                              child: Text(
                                d.letra,
                                style: TextStyle(
                                  color: sel ? Colors.white : const Color(0xFF475569),
                                  fontSize: 10.5,
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                            ),
                          ),
                        );
                      }),
                    ],
                  ),
                ),
                _weekRow('Tiempo', dias, selIdx, (d) => d.data != null && d.data!.duracionSegundos > 0 ? '${d.data!.duracionSegundos.toStringAsFixed(1)}s' : '', const Color(0xFF475569), false),
                _weekRow('Negativos', dias, selIdx, (d) => d.data != null ? '${d.data!.totalNegativos}' : '', const Color(0xFFE11D48), true),
                _weekRow('Resueltos', dias, selIdx, (d) => d.data != null ? (d.data!.resueltos > 0 ? '↓${d.data!.resueltos}' : '0') : '', const Color(0xFF059669), true),
                _weekRow('Nuevos', dias, selIdx, (d) => d.data != null ? (d.data!.nuevos > 0 ? '↑${d.data!.nuevos}' : '0') : '', const Color(0xFFE11D48), true),
                _weekRow('Fracc.', dias, selIdx, (d) => d.data != null ? '${d.data!.totalFraccionadas}' : '', const Color(0xFFD97706), true),
              ],
            ),
          ),
          const SizedBox(height: 10),

          // Footer del día seleccionado igual a la web
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: const Color(0xFFF8FAFC),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Row(
                  children: [
                    Text('${selInfo.nombre} ${selInfo.ddmm}', style: const TextStyle(color: Color(0xFF0F172A), fontSize: 11.5, fontWeight: FontWeight.w800)),
                    if (selInfo.esHoy) ...[
                      const SizedBox(width: 6),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                        decoration: BoxDecoration(color: const Color(0xFF0F172A), borderRadius: BorderRadius.circular(4)),
                        child: const Text('HOY', style: TextStyle(color: Colors.white, fontSize: 9, fontWeight: FontWeight.w800)),
                      ),
                    ],
                  ],
                ),
                Text(
                  selInfo.data == null
                      ? 'Sin registro este día'
                      : '${selInfo.data!.totalNegativos} neg. · ${selInfo.data!.tarjetasConNegativos} tarjetas',
                  style: const TextStyle(color: Color(0xFFE11D48), fontSize: 11, fontWeight: FontWeight.w700),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _weekRow(
    String label,
    List<dynamic> dias,
    int selIdx,
    String Function(dynamic) textFn,
    Color textColor,
    bool bold,
  ) =>
      Container(
        decoration: const BoxDecoration(border: Border(top: BorderSide(color: Color(0xFFF1F5F9)))),
        child: Row(
          children: [
            SizedBox(
              width: 66,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 7),
                child: Text(label, style: const TextStyle(color: Color(0xFF64748B), fontSize: 10.5, fontWeight: FontWeight.w600)),
              ),
            ),
            ...dias.map((d) {
              final sel = d.idx == selIdx;
              return Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _diaSeleccionado = d.fecha),
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 7),
                    color: sel ? const Color(0xFFF1F5F9) : Colors.transparent,
                    alignment: Alignment.center,
                    child: Text(
                      textFn(d),
                      style: TextStyle(
                        color: textColor,
                        fontSize: 10.5,
                        fontWeight: bold ? FontWeight.w700 : FontWeight.w500,
                        fontFamily: 'monospace',
                      ),
                    ),
                  ),
                ),
              );
            }),
          ],
        ),
      );

  Widget _kpiBox(String value, String label, Color textColor, Color bg, Color border) => Expanded(
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 6),
          decoration: BoxDecoration(
            color: bg,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: border),
          ),
          child: Column(
            children: [
              Text(value, style: TextStyle(color: textColor, fontSize: 18, fontWeight: FontWeight.w800, fontFamily: 'monospace')),
              const SizedBox(height: 2),
              Text(label, style: TextStyle(color: textColor.withValues(alpha: 0.85), fontSize: 9.5, fontWeight: FontWeight.w700)),
            ],
          ),
        ),
      );

  Future<void> _guardarProgCambios({
    bool? activo,
    List<String>? horas,
    List<int>? dias,
  }) async {
    final p = _programacion ?? {};
    final nextActivo = activo ?? (p['activo'] == true);
    final nextObras = (p['obras'] as List<dynamic>? ?? []);
    final nextHoras = horas ?? (p['horas'] as List<dynamic>? ?? []).map((e) => e.toString()).toList();
    final nextDias = dias ?? (p['dias'] as List<dynamic>? ?? [0, 1, 2, 3, 4]).map((e) => (e as num).toInt()).toList();

    try {
      final updated = await widget.api.guardarProgramacion(
        activo: nextActivo,
        obras: nextObras,
        horas: nextHoras,
        dias: nextDias,
      );
      if (mounted) setState(() => _programacion = updated);
    } catch (e) {
      _toast(e.toString());
    }
  }

  String _fmtHora24(TimeOfDay t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  String _fmtHora12(TimeOfDay t) {
    final h12 = t.hourOfPeriod == 0 ? 12 : t.hourOfPeriod;
    final mm = t.minute.toString().padLeft(2, '0');
    final suf = t.period == DayPeriod.am ? 'a. m.' : 'p. m.';
    return '${h12.toString().padLeft(2, '0')}:$mm  $suf';
  }

  Widget _buildProgramarSubTab() {
    if (_loadingProg) {
      return const Center(
        child: VelasEyesLoader(size: 76, label: 'Cargando programación...'),
      );
    }
    final p = _programacion ?? {};
    final activo = p['activo'] == true;
    final obras = (p['obras'] as List<dynamic>? ?? []);
    final horas = (p['horas'] as List<dynamic>? ?? []).map((e) => e.toString()).toList();
    final diasList = (p['dias'] as List<dynamic>? ?? [0, 1, 2, 3, 4]).map((e) => (e as num).toInt()).toList();
    final diasSet = diasList.toSet();
    const diasLabels = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
    const accesosRapidos = ['08:00', '09:00', '13:00', '18:00', '21:00'];
    final horaServidor = (p['hora_servidor'] ?? '').toString().trim();
    final relojTexto = _horaMexicoActual.isNotEmpty ? _horaMexicoActual : (horaServidor.isNotEmpty ? horaServidor : '—');

    return RefreshIndicator(
      onRefresh: _cargarProgramacion,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // 1. HORARIOS ARRIBA (igual a la web móvil + hora exacta México UTC-6)
          Container(
            padding: const EdgeInsets.all(16),
            decoration: _cardDeco(),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Horarios', style: TextStyle(color: Color(0xFF0F172A), fontSize: 16, fontWeight: FontWeight.w800)),
                        SizedBox(height: 2),
                        Text('Hora local México (UTC-6)', style: TextStyle(color: Color(0xFF64748B), fontSize: 11.5)),
                      ],
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF1F5F9),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: const Color(0xFFE2E8F0)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.access_time_rounded, size: 13, color: Color(0xFF475569)),
                          const SizedBox(width: 5),
                          Text(
                            relojTexto,
                            style: const TextStyle(color: Color(0xFF0F172A), fontSize: 12, fontWeight: FontWeight.w700, fontFamily: 'monospace'),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),

                // Selector de hora + botón + Agregar
                Row(
                  children: [
                    Expanded(
                      child: InkWell(
                        onTap: () async {
                          final picked = await showTimePicker(context: context, initialTime: _horaPicker);
                          if (picked != null && mounted) {
                            setState(() => _horaPicker = picked);
                          }
                        },
                        borderRadius: BorderRadius.circular(12),
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                          decoration: BoxDecoration(
                            color: const Color(0xFFF8FAFC),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: const Color(0xFFE2E8F0)),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                _fmtHora12(_horaPicker),
                                style: const TextStyle(color: Color(0xFF0F172A), fontSize: 14, fontWeight: FontWeight.w600),
                              ),
                              const Icon(Icons.access_time, size: 18, color: Color(0xFF64748B)),
                            ],
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    ElevatedButton.icon(
                      onPressed: () {
                        final h = _fmtHora24(_horaPicker);
                        if (!horas.contains(h)) {
                          final next = [...horas, h]..sort();
                          _guardarProgCambios(horas: next);
                        }
                      },
                      icon: const Icon(Icons.add, size: 16),
                      label: const Text('Agregar', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: const Color(0xFF0F172A),
                        foregroundColor: Colors.white,
                        elevation: 0,
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),

                const Text('Accesos rápidos', style: TextStyle(color: Color(0xFF64748B), fontSize: 11.5, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: accesosRapidos.map((h) {
                    final sel = horas.contains(h);
                    return InkWell(
                      onTap: () {
                        final next = sel ? horas.where((x) => x != h).toList() : ([...horas, h]..sort());
                        _guardarProgCambios(horas: next);
                      },
                      borderRadius: BorderRadius.circular(10),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                        decoration: BoxDecoration(
                          color: sel ? const Color(0xFF0F172A) : const Color(0xFFF8FAFC),
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: sel ? const Color(0xFF0F172A) : const Color(0xFFE2E8F0)),
                        ),
                        child: Text(
                          h,
                          style: TextStyle(
                            color: sel ? Colors.white : const Color(0xFF334155),
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            fontFamily: 'monospace',
                          ),
                        ),
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 14),
                const Divider(color: Color(0xFFF1F5F9)),
                const SizedBox(height: 6),

                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Horas configuradas', style: TextStyle(color: Color(0xFF475569), fontSize: 12, fontWeight: FontWeight.w700)),
                    Text('${horas.length}', style: const TextStyle(color: Color(0xFF64748B), fontSize: 12, fontWeight: FontWeight.w700)),
                  ],
                ),
                const SizedBox(height: 8),
                if (horas.isEmpty)
                  const Text(
                    'Agrega al menos una hora para programar escaneos.',
                    style: TextStyle(color: Color(0xFF94A3B8), fontSize: 11.5),
                  )
                else
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: horas
                        .map((h) => InputChip(
                              label: Text(h),
                              deleteIcon: const Icon(Icons.close, size: 14),
                              onDeleted: () {
                                final next = horas.where((x) => x != h).toList();
                                _guardarProgCambios(horas: next);
                              },
                              backgroundColor: const Color(0xFFF1F5F9),
                              side: BorderSide.none,
                              labelStyle: const TextStyle(color: Color(0xFF0F172A), fontSize: 12, fontWeight: FontWeight.w700, fontFamily: 'monospace'),
                            ))
                        .toList(),
                  ),
                const SizedBox(height: 12),
                const Divider(color: Color(0xFFF1F5F9)),
                const SizedBox(height: 6),

                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Días de ejecución', style: TextStyle(color: Color(0xFF475569), fontSize: 12, fontWeight: FontWeight.w700)),
                    Row(
                      children: [
                        InkWell(
                          onTap: () => _guardarProgCambios(dias: [0, 1, 2, 3, 4]),
                          child: const Text('L–V', style: TextStyle(color: Color(0xFF64748B), fontSize: 11.5, fontWeight: FontWeight.w700)),
                        ),
                        const Text(' · ', style: TextStyle(color: Color(0xFF94A3B8))),
                        InkWell(
                          onTap: () => _guardarProgCambios(dias: [0, 1, 2, 3, 4, 5, 6]),
                          child: const Text('Todos', style: TextStyle(color: Color(0xFF64748B), fontSize: 11.5, fontWeight: FontWeight.w700)),
                        ),
                      ],
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: List.generate(7, (idx) {
                    final on = diasSet.contains(idx);
                    return InkWell(
                      onTap: () {
                        final next = on
                            ? (diasList.length > 1 ? diasList.where((d) => d != idx).toList() : diasList)
                            : ([...diasList, idx]..sort());
                        _guardarProgCambios(dias: next);
                      },
                      borderRadius: BorderRadius.circular(10),
                      child: Container(
                        width: 40,
                        height: 38,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: on ? const Color(0xFF0F172A) : const Color(0xFFF1F5F9),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          diasLabels[idx],
                          style: TextStyle(
                            color: on ? Colors.white : const Color(0xFF64748B),
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    );
                  }),
                ),
                const SizedBox(height: 12),
                const Text(
                  'Cada escaneo completado se guarda automáticamente en la pestaña Historial.',
                  style: TextStyle(color: Color(0xFF94A3B8), fontSize: 11),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // 2. OBRAS PROGRAMADAS ABAJO
          Container(
            padding: const EdgeInsets.all(16),
            decoration: _cardDeco(),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Text('Obras programadas', style: TextStyle(color: Color(0xFF0F172A), fontSize: 15, fontWeight: FontWeight.w800)),
                    const SizedBox(width: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      decoration: BoxDecoration(color: const Color(0xFFF1F5F9), borderRadius: BorderRadius.circular(10)),
                      child: Text('${obras.length}', style: const TextStyle(color: Color(0xFF475569), fontSize: 11, fontWeight: FontWeight.w700)),
                    ),
                    const Spacer(),
                    Chip(
                      label: Text(activo ? 'Automático ON' : 'Automático OFF'),
                      backgroundColor: activo ? const Color(0xFFD1FAE5) : const Color(0xFFF1F5F9),
                      side: BorderSide.none,
                      labelStyle: TextStyle(color: activo ? const Color(0xFF047857) : const Color(0xFF64748B), fontWeight: FontWeight.w800, fontSize: 11),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                const Text(
                  'Se escanean en orden y cada bolita se marca en verde al terminar.',
                  style: TextStyle(color: Color(0xFF64748B), fontSize: 11.5),
                ),
                const SizedBox(height: 12),
                if (obras.isEmpty)
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.symmetric(vertical: 22, horizontal: 16),
                    decoration: BoxDecoration(
                      color: const Color(0xFFF8FAFC),
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: const Color(0xFFE2E8F0)),
                    ),
                    child: const Text(
                      'Aún no has marcado obras en la programación.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Color(0xFF64748B), fontSize: 12),
                    ),
                  )
                else
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: obras
                        .map((o) => Chip(
                              label: Text((o['clave'] ?? '').toString()),
                              backgroundColor: const Color(0xFFF8FAFC),
                              side: const BorderSide(color: Color(0xFFE2E8F0)),
                              labelStyle: const TextStyle(color: Color(0xFF0F172A), fontSize: 11, fontWeight: FontWeight.w700),
                            ))
                        .toList(),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  BoxDecoration _cardDeco() => BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE2E8F0)),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0F172A).withValues(alpha: 0.03),
            blurRadius: 12,
            offset: const Offset(0, 4),
          ),
        ],
      );

  Widget _miniStat(String label, String value) => Column(
        children: [
          Text(label, style: const TextStyle(color: Color(0xFF64748B), fontSize: 11)),
          const SizedBox(height: 2),
          Text(value, style: const TextStyle(color: Color(0xFF0F172A), fontSize: 12, fontWeight: FontWeight.w800, fontFamily: 'monospace')),
        ],
      );

  Widget _barRow(String label, int val, int max, Color color) {
    final ratio = max > 0 ? (val / max).clamp(0.0, 1.0) : 0.0;
    return Padding(
      padding: const EdgeInsets.only(bottom: 7),
      child: Column(
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(label, style: const TextStyle(color: Color(0xFF475569), fontSize: 11, fontWeight: FontWeight.w500)),
              Text('$val', style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w800, fontFamily: 'monospace')),
            ],
          ),
          const SizedBox(height: 3),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: ratio,
              minHeight: 5,
              backgroundColor: const Color(0xFFF1F5F9),
              color: color,
            ),
          ),
        ],
      ),
    );
  }

  Widget _banner({
    required Color color,
    required IconData icon,
    required String title,
    required String subtitle,
  }) =>
      Container(
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.08),
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: color.withValues(alpha: 0.3)),
        ),
        child: Row(
          children: [
            Icon(icon, color: color, size: 22),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 12)),
                  Text(subtitle, style: const TextStyle(color: Color(0xFF334155), fontSize: 11)),
                ],
              ),
            ),
          ],
        ),
      );

  Widget _ctrlBtn(String label, IconData icon, Color color, VoidCallback onTap) =>
      ElevatedButton.icon(
        onPressed: onTap,
        icon: Icon(icon, size: 15),
        label: Text(label, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
        style: ElevatedButton.styleFrom(
          elevation: 0,
          backgroundColor: color.withValues(alpha: 0.10),
          foregroundColor: color,
          side: BorderSide(color: color.withValues(alpha: 0.35)),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        ),
      );
}

class _LegendDot extends StatelessWidget {
  final Color color;
  final String label;
  const _LegendDot({required this.color, required this.label});

  @override
  Widget build(BuildContext context) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(width: 7, height: 7, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 4),
          Text(label, style: const TextStyle(color: Color(0xFF64748B), fontSize: 10.5)),
        ],
      );
}
