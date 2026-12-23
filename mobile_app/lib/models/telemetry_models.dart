class TelemetrySnapshot {
  final String estadoSalud;
  final bool moduloPausado;
  final CircuitBreakerState circuitBreaker;
  final LoteState lote;
  final HilosState hilos;
  final RedState red;
  final ContadoresState contadores;
  final List<TelemetryEvent> eventos;

  TelemetrySnapshot({
    required this.estadoSalud,
    required this.moduloPausado,
    required this.circuitBreaker,
    required this.lote,
    required this.hilos,
    required this.red,
    required this.contadores,
    required this.eventos,
  });

  factory TelemetrySnapshot.fromJson(Map<String, dynamic> json) {
    final evList = (json['eventos'] as List<dynamic>? ?? [])
        .map((e) => TelemetryEvent.fromJson(e as Map<String, dynamic>))
        .toList();
    return TelemetrySnapshot(
      estadoSalud: (json['estado_salud'] ?? 'PAUSADO').toString(),
      moduloPausado: json['modulo_pausado'] == true,
      circuitBreaker: CircuitBreakerState.fromJson(
        (json['circuit_breaker'] as Map<String, dynamic>?) ?? {},
      ),
      lote: LoteState.fromJson((json['lote'] as Map<String, dynamic>?) ?? {}),
      hilos: HilosState.fromJson((json['hilos'] as Map<String, dynamic>?) ?? {}),
      red: RedState.fromJson((json['red'] as Map<String, dynamic>?) ?? {}),
      contadores: ContadoresState.fromJson(
        (json['contadores'] as Map<String, dynamic>?) ?? {},
      ),
      eventos: evList.reversed.toList(),
    );
  }
}

class CircuitBreakerState {
  final bool abierto;
  final bool manual;
  final String motivo;
  final int erroresConsecutivos;
  final int umbralErrores;
  final int cooldownRestanteS;

  CircuitBreakerState({
    required this.abierto,
    required this.manual,
    required this.motivo,
    required this.erroresConsecutivos,
    required this.umbralErrores,
    required this.cooldownRestanteS,
  });

  factory CircuitBreakerState.fromJson(Map<String, dynamic> json) =>
      CircuitBreakerState(
        abierto: json['abierto'] == true,
        manual: json['manual'] == true,
        motivo: (json['motivo'] ?? '').toString(),
        erroresConsecutivos: (json['errores_consecutivos'] as num?)?.toInt() ?? 0,
        umbralErrores: (json['umbral_errores'] as num?)?.toInt() ?? 3,
        cooldownRestanteS: (json['cooldown_restante_s'] as num?)?.toInt() ?? 0,
      );
}

class LoteState {
  final String operacion;
  final String obra;
  final int progreso;
  final int total;
  final bool pausadoManual;
  final bool abortando;

  LoteState({
    required this.operacion,
    required this.obra,
    required this.progreso,
    required this.total,
    required this.pausadoManual,
    required this.abortando,
  });

  factory LoteState.fromJson(Map<String, dynamic> json) => LoteState(
        operacion: (json['operacion'] ?? 'inactivo').toString(),
        obra: (json['obra'] ?? '').toString(),
        progreso: (json['progreso'] as num?)?.toInt() ?? 0,
        total: (json['total'] as num?)?.toInt() ?? 0,
        pausadoManual: json['pausado_manual'] == true,
        abortando: json['abortando'] == true,
      );
}

class HilosState {
  final int activos;
  final int maxHilos;
  final int enEspera;
  final int scanWorkersConfig;

  HilosState({
    required this.activos,
    required this.maxHilos,
    required this.enEspera,
    this.scanWorkersConfig = 1,
  });

  factory HilosState.fromJson(Map<String, dynamic> json) => HilosState(
        activos: (json['activos'] as num?)?.toInt() ?? 0,
        maxHilos: (json['max_hilos'] as num?)?.toInt() ?? 1,
        enEspera: (json['en_espera'] as num?)?.toInt() ?? 0,
        scanWorkersConfig: (json['scan_workers_config'] as num?)?.toInt() ?? 1,
      );
}

class RedState {
  final double? baselineMs;
  final double ultimaLatenciaMs;
  final double promedioMs;
  final double p50Ms;
  final double p95Ms;
  final double ratioDegradacion;
  final int reqUltimoMinuto;
  final double reqPorSeg;
  final double pausaBaseS;
  final double umbralDegradadoMs;
  final double umbralCriticoMs;

  RedState({
    required this.baselineMs,
    required this.ultimaLatenciaMs,
    required this.promedioMs,
    required this.p50Ms,
    required this.p95Ms,
    required this.ratioDegradacion,
    required this.reqUltimoMinuto,
    required this.reqPorSeg,
    required this.pausaBaseS,
    required this.umbralDegradadoMs,
    required this.umbralCriticoMs,
  });

  factory RedState.fromJson(Map<String, dynamic> json) => RedState(
        baselineMs: (json['baseline_ms'] as num?)?.toDouble(),
        ultimaLatenciaMs: (json['ultima_latencia_ms'] as num?)?.toDouble() ?? 0,
        promedioMs: (json['promedio_ms'] as num?)?.toDouble() ?? 0,
        p50Ms: (json['p50_ms'] as num?)?.toDouble() ?? 0,
        p95Ms: (json['p95_ms'] as num?)?.toDouble() ?? 0,
        ratioDegradacion: (json['ratio_degradacion'] as num?)?.toDouble() ?? 1.0,
        reqUltimoMinuto: (json['req_ultimo_minuto'] as num?)?.toInt() ?? 0,
        reqPorSeg: (json['req_por_seg'] as num?)?.toDouble() ?? 0,
        pausaBaseS: (json['pausa_base_s'] as num?)?.toDouble() ?? 0.25,
        umbralDegradadoMs: (json['umbral_degradado_ms'] as num?)?.toDouble() ?? 1500,
        umbralCriticoMs: (json['umbral_critico_ms'] as num?)?.toDouble() ?? 4500,
      );
}

class ContadoresState {
  final int totalPeticiones;
  final int exitosas2xx;
  final int erroresHttp;
  final int timeouts;
  final int erroresConexion;
  final int savesPutEnviados;
  final int omitidasSinTipo1;
  final int? ultimoStatusHttp;
  final String ultimoError;

  ContadoresState({
    required this.totalPeticiones,
    required this.exitosas2xx,
    required this.erroresHttp,
    required this.timeouts,
    required this.erroresConexion,
    required this.savesPutEnviados,
    required this.omitidasSinTipo1,
    required this.ultimoStatusHttp,
    required this.ultimoError,
  });

  factory ContadoresState.fromJson(Map<String, dynamic> json) => ContadoresState(
        totalPeticiones: (json['total_peticiones'] as num?)?.toInt() ?? 0,
        exitosas2xx: (json['exitosas_2xx'] as num?)?.toInt() ?? 0,
        erroresHttp: (json['errores_http'] as num?)?.toInt() ?? 0,
        timeouts: (json['timeouts'] as num?)?.toInt() ?? 0,
        erroresConexion: (json['errores_conexion'] as num?)?.toInt() ?? 0,
        savesPutEnviados: (json['saves_put_enviados'] as num?)?.toInt() ?? 0,
        omitidasSinTipo1: (json['omitidas_sin_tipo1'] as num?)?.toInt() ?? 0,
        ultimoStatusHttp: (json['ultimo_status_http'] as num?)?.toInt(),
        ultimoError: (json['ultimo_error'] ?? '').toString(),
      );
}

class TelemetryEvent {
  final int seq;
  final String ts;
  final String tipo;
  final String metodo;
  final String endpoint;
  final int? statusHttp;
  final double? latenciaMs;
  final String referencia;
  final String detalle;

  TelemetryEvent({
    required this.seq,
    required this.ts,
    required this.tipo,
    required this.metodo,
    required this.endpoint,
    required this.statusHttp,
    required this.latenciaMs,
    required this.referencia,
    required this.detalle,
  });

  factory TelemetryEvent.fromJson(Map<String, dynamic> json) => TelemetryEvent(
        seq: (json['seq'] as num?)?.toInt() ?? 0,
        ts: (json['ts'] ?? '').toString(),
        tipo: (json['tipo'] ?? 'info').toString(),
        metodo: (json['metodo'] ?? '').toString(),
        endpoint: (json['endpoint'] ?? '').toString(),
        statusHttp: (json['status_http'] as num?)?.toInt(),
        latenciaMs: (json['latencia_ms'] as num?)?.toDouble(),
        referencia: (json['referencia'] ?? '').toString(),
        detalle: (json['detalle'] ?? '').toString(),
      );
}

class ObraCartera {
  final String clave;
  final String nombre;
  final int? idObra;
  final int totalNegativos;
  final int totalFraccionadas;
  final String fecha;

  ObraCartera({
    required this.clave,
    required this.nombre,
    required this.idObra,
    required this.totalNegativos,
    required this.totalFraccionadas,
    required this.fecha,
  });

  factory ObraCartera.fromJson(Map<String, dynamic> json) => ObraCartera(
        clave: (json['clave'] ?? '').toString(),
        nombre: (json['nombre'] ?? '').toString(),
        idObra: (json['id_obra'] as num?)?.toInt(),
        totalNegativos: (json['total_suministros_negativos'] as num?)?.toInt() ?? 0,
        totalFraccionadas: (json['total_fraccionadas'] as num?)?.toInt() ?? 0,
        fecha: (json['fecha'] ?? '').toString(),
      );
}

class TarjetaHistorial {
  final int idWbs;
  final String codigo;
  final String nombre;
  final List<InsumoNegativoHist> negativos;

  TarjetaHistorial({
    required this.idWbs,
    required this.codigo,
    required this.nombre,
    required this.negativos,
  });

  factory TarjetaHistorial.fromJson(Map<String, dynamic> json) =>
      TarjetaHistorial(
        idWbs: (json['id_wbs'] as num?)?.toInt() ?? 0,
        codigo: (json['codigo'] ?? '').toString(),
        nombre: (json['nombre'] ?? '').toString(),
        negativos: (json['negativos'] as List<dynamic>? ?? [])
            .map((e) => InsumoNegativoHist.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class InsumoNegativoHist {
  final int fila;
  final int? idAsignacion;
  final int? idTabulador;
  final String tipoKontrol;
  final String clave;
  final String nombre;

  InsumoNegativoHist({
    required this.fila,
    required this.idAsignacion,
    required this.idTabulador,
    required this.tipoKontrol,
    required this.clave,
    required this.nombre,
  });

  bool get esTipo1 => clave.trim().startsWith('1');
  int get tipoDigito {
    final c = clave.trim();
    if (c.isEmpty) return 0;
    return int.tryParse(c[0]) ?? 0;
  }

  factory InsumoNegativoHist.fromJson(Map<String, dynamic> json) =>
      InsumoNegativoHist(
        fila: (json['fila'] as num?)?.toInt() ?? 1,
        idAsignacion: (json['id_asignacion'] as num?)?.toInt(),
        idTabulador: (json['id_tabulador'] as num?)?.toInt(),
        tipoKontrol: (json['tipo_kontrol'] ?? '').toString(),
        clave: (json['clave'] ?? '').toString(),
        nombre: (json['nombre'] ?? '').toString(),
      );
}

class DetalleObraGuardado {
  final String clave;
  final String nombre;
  final int? idObra;
  final int? idTabulador;
  final String fecha;
  final int totalFraccionadas;
  final int totalNegativos;
  final int totalCorregidos;
  final List<TarjetaHistorial> detalle;

  DetalleObraGuardado({
    required this.clave,
    required this.nombre,
    required this.idObra,
    required this.idTabulador,
    required this.fecha,
    required this.totalFraccionadas,
    required this.totalNegativos,
    required this.totalCorregidos,
    required this.detalle,
  });

  factory DetalleObraGuardado.fromJson(Map<String, dynamic> json) =>
      DetalleObraGuardado(
        clave: (json['clave'] ?? '').toString(),
        nombre: (json['nombre'] ?? '').toString(),
        idObra: (json['id_obra'] as num?)?.toInt(),
        idTabulador: (json['id_tabulador'] as num?)?.toInt(),
        fecha: (json['fecha'] ?? '').toString(),
        totalFraccionadas: (json['total_fraccionadas'] as num?)?.toInt() ?? 0,
        totalNegativos: (json['total_suministros_negativos'] as num?)?.toInt() ?? 0,
        totalCorregidos: (json['corregidos'] as List<dynamic>?)?.length ??
            (json['total_corregidos'] as num?)?.toInt() ??
            0,
        detalle: (json['detalle'] as List<dynamic>? ?? [])
            .map((e) => TarjetaHistorial.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class ResumenDia {
  final String fecha;
  final double duracionSegundos;
  final int totalFraccionadas;
  final int tarjetasConNegativos;
  final int totalNegativos;
  final int nuevos;
  final int resueltos;

  ResumenDia({
    required this.fecha,
    required this.duracionSegundos,
    required this.totalFraccionadas,
    required this.tarjetasConNegativos,
    required this.totalNegativos,
    required this.nuevos,
    required this.resueltos,
  });

  factory ResumenDia.fromJson(Map<String, dynamic> json) => ResumenDia(
        fecha: (json['fecha'] ?? '').toString(),
        duracionSegundos: (json['duracion_segundos'] as num?)?.toDouble() ?? 0,
        totalFraccionadas: (json['total_fraccionadas'] as num?)?.toInt() ?? 0,
        tarjetasConNegativos: (json['tarjetas_con_negativos'] as num?)?.toInt() ?? 0,
        totalNegativos: (json['total_suministros_negativos'] as num?)?.toInt() ?? 0,
        nuevos: (json['nuevos'] as num?)?.toInt() ?? 0,
        resueltos: (json['resueltos'] as num?)?.toInt() ?? 0,
      );
}

class TelemetriaDia {
  final String fecha;
  final List<String> obras;
  final int obrasCount;
  final double tiempoTotalS;
  final int totalNegativos;
  final int resueltos;
  final double p50Ms;
  final double p95Ms;
  final int totalPeticiones;
  final int exitosas2xx;
  final int errores;
  final int decaidas;

  TelemetriaDia({
    required this.fecha,
    required this.obras,
    required this.obrasCount,
    required this.tiempoTotalS,
    required this.totalNegativos,
    required this.resueltos,
    required this.p50Ms,
    required this.p95Ms,
    required this.totalPeticiones,
    required this.exitosas2xx,
    required this.errores,
    required this.decaidas,
  });

  factory TelemetriaDia.fromJson(Map<String, dynamic> json) => TelemetriaDia(
        fecha: (json['fecha'] ?? '').toString(),
        obras: (json['obras'] as List<dynamic>? ?? []).map((e) => e.toString()).toList(),
        obrasCount: (json['obras_count'] as num?)?.toInt() ?? 0,
        tiempoTotalS: (json['tiempo_total_s'] as num?)?.toDouble() ?? 0,
        totalNegativos: (json['total_negativos'] as num?)?.toInt() ?? 0,
        resueltos: (json['resueltos'] as num?)?.toInt() ?? 0,
        p50Ms: (json['p50_ms'] as num?)?.toDouble() ?? 0,
        p95Ms: (json['p95_ms'] as num?)?.toDouble() ?? 0,
        totalPeticiones: (json['total_peticiones'] as num?)?.toInt() ?? 0,
        exitosas2xx: (json['exitosas_2xx'] as num?)?.toInt() ?? 0,
        errores: (json['errores'] as num?)?.toInt() ?? 0,
        decaidas: (json['decaidas'] as num?)?.toInt() ?? 0,
      );
}
