import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../models/registro_oc_models.dart';
import '../services/ek10_api.dart';
import '../widgets/velas_eyes_loader.dart';

class RegistroOcTab extends StatefulWidget {
  final Ek10Api api;

  const RegistroOcTab({super.key, required this.api});

  @override
  State<RegistroOcTab> createState() => _RegistroOcTabState();
}

class _RegistroOcTabState extends State<RegistroOcTab> {
  int _subTab = 0; // 0 = Seguimiento, 1 = Reporte, 2 = Gráficas

  // ── Seguimiento & Reporte ───────────────────────────────────────────────
  bool _loadingSeg = true;
  String? _errorSeg;
  List<AuditoriaEvento> _eventos = [];
  AuditoriaResumen _resumen = AuditoriaResumen(
    guardados: 0,
    editados: 0,
    eliminados: 0,
    enviados: 0,
    total: 0,
  );
  List<String> _usuarios = [];
  String _busqueda = '';
  String _filtroUsuario = '';
  String _filtroEstado = '';
  String _filtroNivel = '';
  bool _porOc = true;
  String? _expandidoOcKey;
  int? _expandidoRepId;
  int _paginaSeg = 1;
  int _paginaRep = 1;
  static const int _porPagina = 20;
  bool _enVivo = false;
  Timer? _liveTimer;

  // ── Gráficas ────────────────────────────────────────────────────────────
  bool _loadingGraf = true;
  String? _errorGraf;
  List<DiaEvolucion> _dias = [];
  List<UsuarioEvolucion> _porUsuario = [];
  String _usuarioGraf = '';
  String _metricaGraf = 'total'; // total | buenos | fallos
  int _rangoDias = 7; // 7 | 30 | 90
  int _offsetSemanas = 0;
  int _diaActivoIdx = 0;

  @override
  void initState() {
    super.initState();
    _cargarSeguimiento();
    _cargarEvolucion();
  }

  @override
  void dispose() {
    _liveTimer?.cancel();
    super.dispose();
  }

  void _toggleEnVivo() {
    setState(() => _enVivo = !_enVivo);
    _liveTimer?.cancel();
    if (_enVivo) {
      _liveTimer = Timer.periodic(const Duration(seconds: 10), (_) {
        _cargarSeguimiento(silencioso: true);
      });
    }
  }

  Future<void> _cargarSeguimiento({bool silencioso = false}) async {
    if (!silencioso && mounted) {
      setState(() {
        _loadingSeg = true;
        _errorSeg = null;
      });
    }
    try {
      final res = await widget.api.fetchAuditoriaSeguimiento(limit: 250);
      if (!mounted) return;
      setState(() {
        _eventos = res.datos;
        _resumen = res.resumen;
        _usuarios = res.usuarios;
        _loadingSeg = false;
        _errorSeg = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loadingSeg = false;
        _errorSeg = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  ({int sem, int anio, String domingoIso, String iniCorta, String finCorta})
      _infoSemanaIso(int offset) {
    final hoy = DateTime.now();
    final diffToMon = hoy.weekday - 1;
    final lunes = DateTime(hoy.year, hoy.month, hoy.day - diffToMon + offset * 7);
    final domingo = lunes.add(const Duration(days: 6));
    final jueves = lunes.add(const Duration(days: 3));
    final inicioAnio = DateTime(jueves.year, 1, 1);
    final sem = ((jueves.difference(inicioAnio).inDays + 1) / 7).ceil();
    String fIso(DateTime d) =>
        '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    String fCorta(DateTime d) =>
        '${d.day.toString().padLeft(2, '0')}/${d.month.toString().padLeft(2, '0')}';
    return (
      sem: sem,
      anio: jueves.year,
      domingoIso: fIso(domingo),
      iniCorta: fCorta(lunes),
      finCorta: fCorta(domingo),
    );
  }

  Future<void> _cargarEvolucion() async {
    if (mounted) {
      setState(() {
        _loadingGraf = true;
        _errorGraf = null;
      });
    }
    try {
      final fechaFin =
          _rangoDias == 7 ? _infoSemanaIso(_offsetSemanas).domingoIso : null;
      final res = await widget.api.fetchAuditoriaEvolucion(
        dias: _rangoDias,
        usuario: _usuarioGraf.isEmpty ? null : _usuarioGraf,
        fechaFin: fechaFin,
      );
      if (!mounted) return;
      final hoy = DateTime.now();
      final hoyIso =
          '${hoy.year}-${hoy.month.toString().padLeft(2, '0')}-${hoy.day.toString().padLeft(2, '0')}';
      final idxHoy = res.dias.indexWhere((d) => d.fecha == hoyIso);
      setState(() {
        _dias = res.dias;
        _porUsuario = res.porUsuario;
        _diaActivoIdx = idxHoy >= 0 ? idxHoy : math.max(0, res.dias.length - 1);
        _loadingGraf = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loadingGraf = false;
        _errorGraf = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  List<AuditoriaEvento> get _eventosFiltradosSeg {
    final q = _busqueda.trim().toLowerCase();
    return _eventos.where((ev) {
      if (_filtroEstado.isNotEmpty && ev.estadoSemaforo != _filtroEstado) {
        return false;
      }
      if (_filtroUsuario.isNotEmpty && ev.usuarioNombre != _filtroUsuario) {
        return false;
      }
      if (q.isNotEmpty) {
        final txt = [
          ev.usuarioNombre,
          ev.empresa,
          ev.centroCostos,
          '${ev.numeroOc}',
          ev.rubro,
          ev.concepto,
          ev.detalleCambio ?? '',
          ...ev.archivosNombres,
        ].join(' ').toLowerCase();
        if (!txt.contains(q)) return false;
      }
      return true;
    }).toList();
  }

  List<OcAgrupada> get _ocAgrupadas {
    final map = <String, OcAgrupada>{};
    for (final ev in _eventosFiltradosSeg) {
      final key = ev.numeroOc > 0
          ? '${ev.empresa}-${ev.centroCostos}-${ev.numeroOc}'
          : 'PROG-${ev.id}';
      final grp = map.putIfAbsent(
        key,
        () => OcAgrupada(
          key: key,
          empresa: ev.empresa,
          centroCostos: ev.centroCostos.isEmpty ? '-' : ev.centroCostos,
          numeroOc: ev.numeroOc,
          usuarioNombre: ev.usuarioNombre,
          usuarioRol: ev.usuarioRol,
          rubro: ev.rubro,
          concepto: ev.concepto,
          importeProgramado: ev.importeProgramado,
          ultimaFecha: ev.fechaHora,
          archivosNombres: [...ev.archivosNombres],
          eventos: [],
        ),
      );
      grp.eventos.add(ev);
      if (ev.estadoSemaforo == 'GUARDADO') grp.guardado += 1;
      if (ev.estadoSemaforo == 'EDITADO') grp.editado += 1;
      if (ev.estadoSemaforo == 'ELIMINADO') grp.eliminado += 1;
      if (ev.estadoSemaforo == 'ENVIADO') grp.enviado += 1;
      if (grp.rubro.isEmpty && ev.rubro.isNotEmpty) grp.rubro = ev.rubro;
      if (grp.concepto.isEmpty && ev.concepto.isNotEmpty) grp.concepto = ev.concepto;
      if (grp.importeProgramado == 0 && ev.importeProgramado > 0) {
        grp.importeProgramado = ev.importeProgramado;
      }
      for (final n in ev.archivosNombres) {
        if (n.isNotEmpty && !grp.archivosNombres.contains(n)) {
          grp.archivosNombres.add(n);
        }
      }
    }
    return map.values.toList();
  }

  List<AuditoriaEvento> get _eventosFiltradosRep {
    final q = _busqueda.trim().toLowerCase();
    return _eventos.where((ev) {
      if (_filtroNivel.isNotEmpty && ev.nivel != _filtroNivel) return false;
      if (_filtroUsuario.isNotEmpty && ev.usuarioNombre != _filtroUsuario) {
        return false;
      }
      if (q.isNotEmpty) {
        final txt = [
          ev.usuarioNombre,
          ev.accion,
          ev.centroCostos,
          '${ev.numeroOc}',
          ev.mensajeError ?? '',
          ev.origenTecnico ?? '',
          ev.detalleCambio ?? '',
        ].join(' ').toLowerCase();
        if (!txt.contains(q)) return false;
      }
      return true;
    }).toList();
  }

  String _fmtMoney(double val) {
    final s = val.toStringAsFixed(2);
    final parts = s.split('.');
    final intPart = parts[0].replaceAllMapped(
      RegExp(r'(\d{1,3})(?=(\d{3})+(?!\d))'),
      (m) => '${m[1]},',
    );
    return '\$$intPart.${parts[1]}';
  }

  String _fmtPayload(String? raw) {
    if (raw == null || raw.trim().isEmpty) return 'Sin payload';
    try {
      const enc = JsonEncoder.withIndent('  ');
      return enc.convert(jsonDecode(raw));
    } catch (_) {
      return raw;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        // Sub-tabs: Seguimiento | Reporte | Gráficas
        Container(
          color: Colors.white,
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
          child: Container(
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: const Color(0xFFF1F5F9),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              children: [
                _subTabBtn(0, 'Seguimiento', Icons.timeline_rounded),
                _subTabBtn(1, 'Reporte', Icons.receipt_long_outlined),
                _subTabBtn(2, 'Gráficas', Icons.show_chart_rounded),
              ],
            ),
          ),
        ),
        Expanded(
          child: _subTab == 0
              ? _buildSeguimiento()
              : _subTab == 1
                  ? _buildReporte()
                  : _buildGraficas(),
        ),
      ],
    );
  }

  Widget _subTabBtn(int idx, String label, IconData icon) {
    final active = _subTab == idx;
    return Expanded(
      child: GestureDetector(
        onTap: () => setState(() => _subTab = idx),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: active ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(10),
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
              Icon(
                icon,
                size: 14,
                color: active ? const Color(0xFF0891B2) : const Color(0xFF64748B),
              ),
              const SizedBox(width: 5),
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

  Widget _cardBox({required Widget child, EdgeInsets? padding}) => Container(
        padding: padding ?? const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xFFE2E8F0)),
          boxShadow: [
            BoxShadow(
              color: const Color(0xFF0F172A).withValues(alpha: 0.03),
              blurRadius: 10,
              offset: const Offset(0, 3),
            ),
          ],
        ),
        child: child,
      );

  Widget _kpiTile(String title, String value, Color accent, Color bg, Color border) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: border),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: accent,
                fontSize: 9.5,
                fontWeight: FontWeight.w800,
                letterSpacing: 0.4,
              ),
            ),
            const SizedBox(height: 3),
            Text(
              value,
              style: const TextStyle(
                color: Color(0xFF0F172A),
                fontSize: 19,
                fontWeight: FontWeight.w800,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildFiltrosBar({required bool esReporte}) {
    return _cardBox(
      padding: const EdgeInsets.all(12),
      child: Column(
        children: [
          TextField(
            onChanged: (v) => setState(() {
              _busqueda = v;
              _paginaSeg = 1;
              _paginaRep = 1;
            }),
            style: const TextStyle(color: Color(0xFF0F172A), fontSize: 12.5),
            decoration: InputDecoration(
              prefixIcon: const Icon(Icons.search, size: 17, color: Color(0xFF94A3B8)),
              hintText: esReporte
                  ? 'Buscar error, OC, controlador, usuario...'
                  : 'Buscar OC, CC, usuario, archivo...',
              hintStyle: const TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
              filled: true,
              fillColor: const Color(0xFFF8FAFC),
              isDense: true,
              contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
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
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF8FAFC),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: const Color(0xFFE2E8F0)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<String>(
                      isExpanded: true,
                      isDense: true,
                      value: _usuarios.contains(_filtroUsuario) ? _filtroUsuario : '',
                      style: const TextStyle(
                        color: Color(0xFF0F172A),
                        fontSize: 11.5,
                        fontWeight: FontWeight.w600,
                      ),
                      onChanged: (v) => setState(() {
                        _filtroUsuario = v ?? '';
                        _paginaSeg = 1;
                        _paginaRep = 1;
                      }),
                      items: [
                        const DropdownMenuItem(value: '', child: Text('Todos los usuarios')),
                        ..._usuarios.map(
                          (u) => DropdownMenuItem(
                            value: u,
                            child: Text(u, overflow: TextOverflow.ellipsis),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF8FAFC),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: const Color(0xFFE2E8F0)),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: esReporte
                        ? DropdownButton<String>(
                            isExpanded: true,
                            isDense: true,
                            value: _filtroNivel,
                            style: const TextStyle(
                              color: Color(0xFF0F172A),
                              fontSize: 11.5,
                              fontWeight: FontWeight.w600,
                            ),
                            onChanged: (v) => setState(() {
                              _filtroNivel = v ?? '';
                              _paginaRep = 1;
                            }),
                            items: const [
                              DropdownMenuItem(value: '', child: Text('Todos los niveles')),
                              DropdownMenuItem(value: 'ERROR', child: Text('Errores críticos')),
                              DropdownMenuItem(value: 'ADVERTENCIA', child: Text('Faltantes / 400')),
                              DropdownMenuItem(value: 'OK', child: Text('Confirmados OK')),
                            ],
                          )
                        : DropdownButton<String>(
                            isExpanded: true,
                            isDense: true,
                            value: _filtroEstado,
                            style: const TextStyle(
                              color: Color(0xFF0F172A),
                              fontSize: 11.5,
                              fontWeight: FontWeight.w600,
                            ),
                            onChanged: (v) => setState(() {
                              _filtroEstado = v ?? '';
                              _paginaSeg = 1;
                            }),
                            items: const [
                              DropdownMenuItem(value: '', child: Text('Todos los estados')),
                              DropdownMenuItem(value: 'GUARDADO', child: Text('Guardado')),
                              DropdownMenuItem(value: 'EDITADO', child: Text('Editado')),
                              DropdownMenuItem(value: 'ELIMINADO', child: Text('Eliminado')),
                              DropdownMenuItem(value: 'ENVIADO', child: Text('Enviado')),
                            ],
                          ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              InkWell(
                onTap: _toggleEnVivo,
                borderRadius: BorderRadius.circular(10),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                  decoration: BoxDecoration(
                    color: _enVivo ? const Color(0xFFECFDF5) : const Color(0xFFF1F5F9),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                      color: _enVivo ? const Color(0xFFA7F3D0) : const Color(0xFFE2E8F0),
                    ),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        width: 7,
                        height: 7,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: _enVivo ? const Color(0xFF10B981) : const Color(0xFF94A3B8),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        _enVivo ? 'En vivo' : 'Pausado',
                        style: TextStyle(
                          color: _enVivo ? const Color(0xFF047857) : const Color(0xFF475569),
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              if (!esReporte) ...[
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.all(2),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF1F5F9),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Row(
                    children: [
                      _vistaChip('Por OC', _porOc, () => setState(() {
                            _porOc = true;
                            _paginaSeg = 1;
                          })),
                      _vistaChip('Mov.', !_porOc, () => setState(() {
                            _porOc = false;
                            _paginaSeg = 1;
                          })),
                    ],
                  ),
                ),
              ],
              const Spacer(),
              ElevatedButton.icon(
                onPressed: _loadingSeg ? null : () => _cargarSeguimiento(),
                icon: const Icon(Icons.refresh_rounded, size: 14),
                label: const Text('Actualizar', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700)),
                style: ElevatedButton.styleFrom(
                  backgroundColor: const Color(0xFF0891B2),
                  foregroundColor: Colors.white,
                  elevation: 0,
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _vistaChip(String label, bool active, VoidCallback onTap) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
        decoration: BoxDecoration(
          color: active ? Colors.white : Colors.transparent,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: active ? const Color(0xFF0F172A) : const Color(0xFF64748B),
            fontSize: 11,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }

  Widget _paginacionBar(int pagina, int totalItems, void Function(int) onPage) {
    if (totalItems == 0) return const SizedBox.shrink();
    final totalPags = math.max(1, (totalItems / _porPagina).ceil());
    final ini = (pagina - 1) * _porPagina + 1;
    final fin = math.min(totalItems, pagina * _porPagina);
    return _cardBox(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      child: Row(
        children: [
          Expanded(
            child: Text(
              '$ini–$fin de $totalItems · Pág. $pagina/$totalPags',
              style: const TextStyle(color: Color(0xFF64748B), fontSize: 11.5, fontWeight: FontWeight.w600),
            ),
          ),
          OutlinedButton(
            onPressed: pagina <= 1 ? null : () => onPage(pagina - 1),
            style: OutlinedButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              minimumSize: Size.zero,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
            ),
            child: const Text('← Ant.', style: TextStyle(fontSize: 11.5)),
          ),
          const SizedBox(width: 6),
          OutlinedButton(
            onPressed: pagina >= totalPags ? null : () => onPage(pagina + 1),
            style: OutlinedButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              minimumSize: Size.zero,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
            ),
            child: const Text('Sig. →', style: TextStyle(fontSize: 11.5)),
          ),
        ],
      ),
    );
  }

  // ── 1. SEGUIMIENTO ──────────────────────────────────────────────────────
  Widget _buildSeguimiento() {
    if (_loadingSeg && _eventos.isEmpty) {
      return const Center(child: VelasEyesLoader(size: 76, label: 'Cargando Registro OC...'));
    }

    final totalLista = _porOc ? _ocAgrupadas.length : _eventosFiltradosSeg.length;
    final start = (_paginaSeg - 1) * _porPagina;
    final end = math.min(totalLista, start + _porPagina);

    return RefreshIndicator(
      onRefresh: () => _cargarSeguimiento(),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              _kpiTile('GUARDADOS', '${_resumen.guardados}', const Color(0xFFD97706), const Color(0xFFFFFBEB), const Color(0xFFFDE68A)),
              const SizedBox(width: 8),
              _kpiTile('EDITADOS', '${_resumen.editados}', const Color(0xFF7C3AED), const Color(0xFFF5F3FF), const Color(0xFFDDD6FE)),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              _kpiTile('ELIMINADOS', '${_resumen.eliminados}', const Color(0xFFE11D48), const Color(0xFFFFF1F2), const Color(0xFFFECDD3)),
              const SizedBox(width: 8),
              _kpiTile('ENVIADOS BI', '${_resumen.enviados}', const Color(0xFF059669), const Color(0xFFECFDF5), const Color(0xFFA7F3D0)),
            ],
          ),
          const SizedBox(height: 12),
          _buildFiltrosBar(esReporte: false),
          if (_errorSeg != null) ...[
            const SizedBox(height: 10),
            _cardBox(
              child: Text('Error: $_errorSeg', style: const TextStyle(color: Color(0xFFE11D48), fontSize: 12)),
            ),
          ],
          const SizedBox(height: 12),
          if (totalLista == 0)
            _cardBox(
              child: const Center(
                child: Padding(
                  padding: EdgeInsets.symmetric(vertical: 24),
                  child: Text('Sin registros con los filtros actuales.', style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12)),
                ),
              ),
            )
          else if (_porOc)
            ..._ocAgrupadas.sublist(start, end).map(_buildOcAgrupadaCard)
          else
            ..._eventosFiltradosSeg.sublist(start, end).map(_buildMovimientoCard),
          const SizedBox(height: 10),
          _paginacionBar(_paginaSeg, totalLista, (p) => setState(() => _paginaSeg = p)),
        ],
      ),
    );
  }

  Widget _buildOcAgrupadaCard(OcAgrupada g) {
    final expandido = _expandidoOcKey == g.key;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: _cardBox(
        padding: const EdgeInsets.all(13),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            InkWell(
              onTap: () => setState(() => _expandidoOcKey = expandido ? null : g.key),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: const Color(0xFF0F172A),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          g.numeroOc > 0 ? 'OC #${g.numeroOc}' : 'Envío BI',
                          style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          '${g.empresa} · CC ${g.centroCostos}',
                          style: const TextStyle(color: Color(0xFF475569), fontSize: 11.5, fontWeight: FontWeight.w600),
                        ),
                      ),
                      Text(
                        _fmtMoney(g.importeProgramado),
                        style: const TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          g.usuarioNombre,
                          style: const TextStyle(color: Color(0xFF0F172A), fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                      ),
                      Text(
                        g.ultimaFecha,
                        style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10.5, fontFamily: 'monospace'),
                      ),
                    ],
                  ),
                  if (g.concepto.isNotEmpty || g.rubro.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(
                      '${g.rubro.isNotEmpty ? '${g.rubro} · ' : ''}${g.concepto}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Color(0xFF64748B), fontSize: 11),
                    ),
                  ],
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      _etapaPill('Guard.', g.guardado > 0, const Color(0xFFD97706), const Color(0xFFFFFBEB), const Color(0xFFFDE68A)),
                      const SizedBox(width: 6),
                      _etapaPill('Edit.', g.editado > 0, const Color(0xFF7C3AED), const Color(0xFFF5F3FF), const Color(0xFFDDD6FE)),
                      const SizedBox(width: 6),
                      _etapaPill('Elim.', g.eliminado > 0, const Color(0xFFE11D48), const Color(0xFFFFF1F2), const Color(0xFFFECDD3)),
                      const SizedBox(width: 6),
                      _etapaPill('Env.', g.enviado > 0, const Color(0xFF059669), const Color(0xFFECFDF5), const Color(0xFFA7F3D0)),
                    ],
                  ),
                ],
              ),
            ),
            if (expandido) ...[
              const SizedBox(height: 10),
              const Divider(height: 1, color: Color(0xFFF1F5F9)),
              const SizedBox(height: 8),
              ...g.eventos.map((ev) => Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF8FAFC),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Row(
                        children: [
                          Text(
                            ev.estadoSemaforo,
                            style: const TextStyle(color: Color(0xFF0F172A), fontSize: 10, fontWeight: FontWeight.w800),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              ev.detalleCambio ?? ev.accion,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(color: Color(0xFF475569), fontSize: 11),
                            ),
                          ),
                          Text(
                            ev.fechaHora.length >= 11 ? ev.fechaHora.substring(11) : ev.fechaHora,
                            style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10, fontFamily: 'monospace'),
                          ),
                        ],
                      ),
                    ),
                  )),
            ],
          ],
        ),
      ),
    );
  }

  Widget _etapaPill(String label, bool active, Color fg, Color bg, Color border) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 5),
        decoration: BoxDecoration(
          color: active ? bg : const Color(0xFFF8FAFC),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: active ? border : const Color(0xFFE2E8F0)),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            if (active) ...[
              Icon(Icons.check_rounded, size: 12, color: fg),
              const SizedBox(width: 3),
            ],
            Text(
              label,
              style: TextStyle(
                color: active ? fg : const Color(0xFFCBD5E1),
                fontSize: 10.5,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildMovimientoCard(AuditoriaEvento ev) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: _cardBox(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(
                  ev.estadoSemaforo,
                  style: const TextStyle(color: Color(0xFF0F172A), fontSize: 10.5, fontWeight: FontWeight.w800),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    '${ev.empresa} · CC ${ev.centroCostos.isEmpty ? '-' : ev.centroCostos} · OC #${ev.numeroOc}',
                    style: const TextStyle(color: Color(0xFF475569), fontSize: 11, fontFamily: 'monospace'),
                  ),
                ),
                Text(
                  _fmtMoney(ev.importeProgramado),
                  style: const TextStyle(color: Color(0xFF0F172A), fontSize: 12, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              '${ev.usuarioNombre} · ${ev.detalleCambio ?? ev.concepto}',
              style: const TextStyle(color: Color(0xFF475569), fontSize: 11.5),
            ),
            const SizedBox(height: 3),
            Text(
              ev.fechaHora,
              style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10, fontFamily: 'monospace'),
            ),
          ],
        ),
      ),
    );
  }

  // ── 2. REPORTE (LOGGER) ─────────────────────────────────────────────────
  Widget _buildReporte() {
    if (_loadingSeg && _eventos.isEmpty) {
      return const Center(child: VelasEyesLoader(size: 76, label: 'Cargando bitácora...'));
    }

    final errs = _eventos.where((e) => e.nivel == 'ERROR').length;
    final advs = _eventos.where((e) => e.nivel == 'ADVERTENCIA').length;
    final oks = _eventos.where((e) => e.nivel == 'OK').length;
    final tasa = _eventos.isNotEmpty ? ((oks / _eventos.length) * 100).round() : 100;

    final lista = _eventosFiltradosRep;
    final start = (_paginaRep - 1) * _porPagina;
    final end = math.min(lista.length, start + _porPagina);

    return RefreshIndicator(
      onRefresh: () => _cargarSeguimiento(),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              _kpiTile('ERRORES', '$errs', const Color(0xFFE11D48), const Color(0xFFFFF1F2), const Color(0xFFFECDD3)),
              const SizedBox(width: 8),
              _kpiTile('FALTANTES', '$advs', const Color(0xFFD97706), const Color(0xFFFFFBEB), const Color(0xFFFDE68A)),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              _kpiTile('GUARDADOS OK', '$oks', const Color(0xFF059669), const Color(0xFFECFDF5), const Color(0xFFA7F3D0)),
              const SizedBox(width: 8),
              _kpiTile('TASA ÉXITO', '$tasa%', const Color(0xFF0891B2), const Color(0xFFECFEFF), const Color(0xFFA5F3FC)),
            ],
          ),
          const SizedBox(height: 12),
          _buildFiltrosBar(esReporte: true),
          const SizedBox(height: 12),
          if (lista.isEmpty)
            _cardBox(
              child: const Center(
                child: Padding(
                  padding: EdgeInsets.symmetric(vertical: 24),
                  child: Text('Sin eventos de bitácora con estos filtros.', style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12)),
                ),
              ),
            )
          else
            ...lista.sublist(start, end).map(_buildReporteItemCard),
          const SizedBox(height: 10),
          _paginacionBar(_paginaRep, lista.length, (p) => setState(() => _paginaRep = p)),
        ],
      ),
    );
  }

  Widget _buildReporteItemCard(AuditoriaEvento ev) {
    final expandido = _expandidoRepId == ev.id;
    final Color fg = ev.nivel == 'ERROR'
        ? const Color(0xFFBE123C)
        : ev.nivel == 'ADVERTENCIA'
            ? const Color(0xFFB45309)
            : const Color(0xFF047857);
    final Color bg = ev.nivel == 'ERROR'
        ? const Color(0xFFFFF1F2)
        : ev.nivel == 'ADVERTENCIA'
            ? const Color(0xFFFFFBEB)
            : const Color(0xFFECFDF5);
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: _cardBox(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            InkWell(
              onTap: () => setState(() => _expandidoRepId = expandido ? null : ev.id),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                        decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(10)),
                        child: Text(
                          '${ev.nivel} · ${ev.httpStatus}',
                          style: TextStyle(color: fg, fontSize: 10, fontWeight: FontWeight.w800),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          ev.accion.isEmpty ? 'evento' : ev.accion,
                          style: const TextStyle(color: Color(0xFF0F172A), fontSize: 12, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                        ),
                      ),
                      if (ev.numeroOc > 0)
                        Text(
                          'OC #${ev.numeroOc}',
                          style: const TextStyle(color: Color(0xFF475569), fontSize: 11, fontWeight: FontWeight.w700, fontFamily: 'monospace'),
                        ),
                    ],
                  ),
                  const SizedBox(height: 5),
                  Text(
                    ev.mensajeError ?? ev.detalleCambio ?? 'Operación completada correctamente',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: Color(0xFF334155), fontSize: 11.5),
                  ),
                  const SizedBox(height: 5),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${ev.usuarioNombre} · ${ev.ipOrigen ?? ''}',
                          style: const TextStyle(color: Color(0xFF64748B), fontSize: 10.5),
                        ),
                      ),
                      Text(
                        ev.fechaHora,
                        style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 10, fontFamily: 'monospace'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            if (expandido) ...[
              const SizedBox(height: 8),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: const Color(0xFF0F172A),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: SelectableText(
                  _fmtPayload(ev.payloadJson),
                  style: const TextStyle(
                    color: Color(0xFF6EE7B7),
                    fontSize: 10.5,
                    fontFamily: 'monospace',
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  // ── 3. GRÁFICAS ─────────────────────────────────────────────────────────
  Widget _buildGraficas() {
    if (_loadingGraf && _dias.isEmpty) {
      return const Center(child: VelasEyesLoader(size: 76, label: 'Cargando gráficas...'));
    }

    int totMov = 0;
    int totBuenos = 0;
    int totFallos = 0;
    int totElim = 0;
    double totMonto = 0;
    for (final d in _dias) {
      totMov += d.total;
      totBuenos += d.buenos;
      totFallos += d.errores + d.advertencias;
      totElim += d.eliminados;
      totMonto += d.montoProgramado;
    }

    final infoSem = _infoSemanaIso(_offsetSemanas);
    final tituloSem = _rangoDias == 7
        ? 'SEM: ${infoSem.sem}-${infoSem.anio}${_offsetSemanas == 0 ? ' (En Curso)' : ''} · ${infoSem.iniCorta} – ${infoSem.finCorta}'
        : 'Últimos $_rangoDias días';

    final diaActivo = (_dias.isNotEmpty && _diaActivoIdx >= 0 && _diaActivoIdx < _dias.length)
        ? _dias[_diaActivoIdx]
        : null;

    return RefreshIndicator(
      onRefresh: _cargarEvolucion,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              _kpiTile('MOVIMIENTOS', '$totMov', const Color(0xFF0891B2), const Color(0xFFECFEFF), const Color(0xFFA5F3FC)),
              const SizedBox(width: 8),
              _kpiTile('BUENOS', '$totBuenos', const Color(0xFF059669), const Color(0xFFECFDF5), const Color(0xFFA7F3D0)),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              _kpiTile('FALLOS', '$totFallos', const Color(0xFFE11D48), const Color(0xFFFFF1F2), const Color(0xFFFECDD3)),
              const SizedBox(width: 8),
              _kpiTile('ELIMINADOS', '$totElim', const Color(0xFF64748B), const Color(0xFFF8FAFC), const Color(0xFFE2E8F0)),
            ],
          ),
          const SizedBox(height: 12),

          // Usuarios activos
          _cardBox(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'ACTIVIDAD POR USUARIO',
                  style: TextStyle(color: Color(0xFF64748B), fontSize: 10.5, fontWeight: FontWeight.w800, letterSpacing: 0.5),
                ),
                const SizedBox(height: 8),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: [
                      _userChip('Todos ($totMov)', _usuarioGraf.isEmpty, () {
                        setState(() => _usuarioGraf = '');
                        _cargarEvolucion();
                      }),
                      ..._porUsuario.map((u) => Padding(
                            padding: const EdgeInsets.only(left: 6),
                            child: _userChip(
                              '${u.usuarioNombre} (${u.total})',
                              _usuarioGraf == u.usuarioNombre,
                              () {
                                setState(() => _usuarioGraf = u.usuarioNombre);
                                _cargarEvolucion();
                              },
                            ),
                          )),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Tarjeta principal de Gráfica semanal
          _cardBox(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Expanded(
                      child: Text(
                        'Gráfica semanal',
                        style: TextStyle(color: Color(0xFF0F172A), fontSize: 15, fontWeight: FontWeight.w800),
                      ),
                    ),
                    Text(
                      _fmtMoney(totMonto),
                      style: const TextStyle(color: Color(0xFF0891B2), fontSize: 12, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    _metricaBtn('Total', 'total'),
                    _metricaBtn('Buenos', 'buenos'),
                    _metricaBtn('Fallos', 'fallos'),
                    const SizedBox(width: 6),
                    _rangoBtn('Sem', 7),
                    _rangoBtn('30d', 30),
                    _rangoBtn('90d', 90),
                  ],
                ),
                if (_rangoDias == 7) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                    decoration: BoxDecoration(
                      color: const Color(0xFFF8FAFC),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: const Color(0xFFE2E8F0)),
                    ),
                    child: Row(
                      children: [
                        IconButton(
                          icon: const Icon(Icons.chevron_left_rounded, size: 18),
                          onPressed: () {
                            setState(() => _offsetSemanas -= 1);
                            _cargarEvolucion();
                          },
                          visualDensity: VisualDensity.compact,
                        ),
                        Expanded(
                          child: Text(
                            tituloSem,
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: Color(0xFF334155), fontSize: 11.5, fontWeight: FontWeight.w700),
                          ),
                        ),
                        IconButton(
                          icon: const Icon(Icons.chevron_right_rounded, size: 18),
                          onPressed: _offsetSemanas >= 0
                              ? null
                              : () {
                                  setState(() => _offsetSemanas += 1);
                                  _cargarEvolucion();
                                },
                          visualDensity: VisualDensity.compact,
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                if (_metricaGraf == 'total')
                  const Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      _LegendDot(color: Color(0xFF10B981), label: 'Buenos'),
                      SizedBox(width: 12),
                      _LegendDot(color: Color(0xFFE11D48), label: 'Fallos'),
                    ],
                  ),
                const SizedBox(height: 4),
                SizedBox(
                  height: 165,
                  width: double.infinity,
                  child: CustomPaint(
                    painter: _DualLineChartPainter(
                      dias: _dias,
                      metrica: _metricaGraf,
                      selectedIdx: _diaActivoIdx,
                      esSemana: _rangoDias == 7,
                    ),
                  ),
                ),
                if (_rangoDias == 7 && _dias.length == 7) ...[
                  const SizedBox(height: 6),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: List.generate(7, (i) {
                      const labels = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
                      final sel = _diaActivoIdx == i;
                      return Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _diaActivoIdx = i),
                          child: Center(
                            child: Container(
                              width: 24,
                              height: 24,
                              alignment: Alignment.center,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: sel ? const Color(0xFF0F172A) : Colors.transparent,
                              ),
                              child: Text(
                                labels[i],
                                style: TextStyle(
                                  color: sel ? Colors.white : const Color(0xFF64748B),
                                  fontSize: 11,
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                            ),
                          ),
                        ),
                      );
                    }),
                  ),
                ],
                if (diaActivo != null) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                    decoration: BoxDecoration(
                      color: const Color(0xFFF8FAFC),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: const Color(0xFFE2E8F0)),
                    ),
                    child: Row(
                      children: [
                        Text(
                          diaActivo.fecha,
                          style: const TextStyle(color: Color(0xFF0F172A), fontSize: 11.5, fontWeight: FontWeight.w800, fontFamily: 'monospace'),
                        ),
                        const Spacer(),
                        Text(
                          '${diaActivo.buenos} buenos · ${diaActivo.errores + diaActivo.advertencias} fallos · ${diaActivo.eliminados} elim.',
                          style: const TextStyle(color: Color(0xFF475569), fontSize: 11, fontWeight: FontWeight.w600),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (_errorGraf != null) ...[
            const SizedBox(height: 10),
            _cardBox(
              child: Text('Error: $_errorGraf', style: const TextStyle(color: Color(0xFFE11D48), fontSize: 12)),
            ),
          ],
        ],
      ),
    );
  }

  Widget _userChip(String label, bool sel, VoidCallback onTap) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
        decoration: BoxDecoration(
          color: sel ? const Color(0xFF0F172A) : const Color(0xFFF8FAFC),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: sel ? const Color(0xFF0F172A) : const Color(0xFFE2E8F0)),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: sel ? Colors.white : const Color(0xFF334155),
            fontSize: 11,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }

  Widget _metricaBtn(String label, String key) {
    final sel = _metricaGraf == key;
    return GestureDetector(
      onTap: () => setState(() => _metricaGraf = key),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: sel ? const Color(0xFF0F172A) : const Color(0xFFF1F5F9),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: sel ? Colors.white : const Color(0xFF475569),
            fontSize: 11,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }

  Widget _rangoBtn(String label, int dias) {
    final sel = _rangoDias == dias;
    return GestureDetector(
      onTap: () {
        setState(() {
          _rangoDias = dias;
          _offsetSemanas = 0;
        });
        _cargarEvolucion();
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: sel ? const Color(0xFF0891B2) : const Color(0xFFF1F5F9),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: sel ? Colors.white : const Color(0xFF475569),
            fontSize: 11,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}

class _LegendDot extends StatelessWidget {
  final Color color;
  final String label;

  const _LegendDot({required this.color, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(width: 8, height: 8, decoration: BoxDecoration(shape: BoxShape.circle, color: color)),
        const SizedBox(width: 4),
        Text(label, style: const TextStyle(color: Color(0xFF475569), fontSize: 10.5, fontWeight: FontWeight.w700)),
      ],
    );
  }
}

class _DualLineChartPainter extends CustomPainter {
  final List<DiaEvolucion> dias;
  final String metrica;
  final int selectedIdx;
  final bool esSemana;

  _DualLineChartPainter({
    required this.dias,
    required this.metrica,
    required this.selectedIdx,
    required this.esSemana,
  });

  @override
  void paint(Canvas canvas, Size size) {
    if (dias.isEmpty) return;
    const pl = 28.0;
    const pr = 12.0;
    const pt = 18.0;
    const pb = 14.0;
    final w = size.width - pl - pr;
    final h = size.height - pt - pb;
    final n = dias.length;

    int maxV = 1;
    for (final d in dias) {
      final b = d.buenos;
      final f = d.errores + d.advertencias;
      if (metrica == 'buenos' && b > maxV) maxV = b;
      if (metrica == 'fallos' && f > maxV) maxV = f;
      if (metrica == 'total' && math.max(b, f) > maxV) maxV = math.max(b, f);
    }

    double xAt(int i) => n <= 1 ? pl + w / 2 : pl + (i / (n - 1)) * w;
    double yAt(int v) => pt + h - (v / maxV) * h;

    final gridPaint = Paint()
      ..color = const Color(0xFFE2E8F0)
      ..strokeWidth = 1;
    for (final gv in [0, (maxV / 2).round(), maxV]) {
      final y = yAt(gv);
      canvas.drawLine(Offset(pl, y), Offset(size.width - pr, y), gridPaint);
      final tp = TextPainter(
        text: TextSpan(text: '$gv', style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 9.5)),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(pl - tp.width - 5, y - tp.height / 2));
    }

    void drawSeries(List<int> vals, Color color, {bool fill = false}) {
      if (!vals.any((v) => v > 0)) return;
      final path = Path();
      final area = Path();
      for (int i = 0; i < n; i++) {
        final ptOff = Offset(xAt(i), yAt(vals[i]));
        if (i == 0) {
          path.moveTo(ptOff.dx, ptOff.dy);
          area.moveTo(ptOff.dx, yAt(0));
          area.lineTo(ptOff.dx, ptOff.dy);
        } else {
          path.lineTo(ptOff.dx, ptOff.dy);
          area.lineTo(ptOff.dx, ptOff.dy);
        }
      }
      if (fill) {
        area.lineTo(xAt(n - 1), yAt(0));
        area.close();
        canvas.drawPath(area, Paint()..color = color.withValues(alpha: 0.13));
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = color
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.2
          ..strokeJoin = StrokeJoin.round,
      );
      for (int i = 0; i < n; i++) {
        if (!esSemana && vals[i] == 0 && i != selectedIdx) continue;
        final c = Offset(xAt(i), yAt(vals[i]));
        canvas.drawCircle(c, i == selectedIdx ? 5 : 3.5, Paint()..color = Colors.white);
        canvas.drawCircle(
          c,
          i == selectedIdx ? 5 : 3.5,
          Paint()
            ..color = color
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2,
        );
      }
    }

    final buenos = dias.map((d) => d.buenos).toList();
    final fallos = dias.map((d) => d.errores + d.advertencias).toList();

    if (metrica == 'total' || metrica == 'buenos') {
      drawSeries(buenos, const Color(0xFF10B981), fill: true);
    }
    if (metrica == 'total' || metrica == 'fallos') {
      drawSeries(fallos, const Color(0xFFE11D48), fill: metrica == 'fallos');
    }
  }

  @override
  bool shouldRepaint(covariant _DualLineChartPainter old) =>
      old.dias != dias || old.metrica != metrica || old.selectedIdx != selectedIdx;
}
