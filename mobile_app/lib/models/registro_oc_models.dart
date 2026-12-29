class AuditoriaEvento {
  final int id;
  final String empresa;
  final String centroCostos;
  final int numeroOc;
  final int? usuarioId;
  final String usuarioNombre;
  final String usuarioRol;
  final String estadoSemaforo; // GUARDADO | EDITADO | ELIMINADO | ENVIADO
  final String accion;
  final String rubro;
  final double importeProgramado;
  final String concepto;
  final int archivosCantidad;
  final List<String> archivosNombres;
  final int archivosFaltantes;
  final int registrosCapturados;
  final int registrosTotales;
  final String? detalleCambio;
  final String? payloadJson;
  final String nivel; // OK | ADVERTENCIA | ERROR
  final int httpStatus;
  final int? duracionMs;
  final String? ipOrigen;
  final String? mensajeError;
  final String? origenTecnico;
  final String fechaHora;

  AuditoriaEvento({
    required this.id,
    required this.empresa,
    required this.centroCostos,
    required this.numeroOc,
    this.usuarioId,
    required this.usuarioNombre,
    required this.usuarioRol,
    required this.estadoSemaforo,
    required this.accion,
    required this.rubro,
    required this.importeProgramado,
    required this.concepto,
    required this.archivosCantidad,
    required this.archivosNombres,
    required this.archivosFaltantes,
    required this.registrosCapturados,
    required this.registrosTotales,
    this.detalleCambio,
    this.payloadJson,
    required this.nivel,
    required this.httpStatus,
    this.duracionMs,
    this.ipOrigen,
    this.mensajeError,
    this.origenTecnico,
    required this.fechaHora,
  });

  factory AuditoriaEvento.fromJson(Map<String, dynamic> j) => AuditoriaEvento(
        id: (j['id'] as num?)?.toInt() ?? 0,
        empresa: (j['empresa'] ?? 'ARYVE').toString(),
        centroCostos: (j['centro_costos'] ?? '').toString(),
        numeroOc: (j['numero_oc'] as num?)?.toInt() ?? 0,
        usuarioId: (j['usuario_id'] as num?)?.toInt(),
        usuarioNombre: (j['usuario_nombre'] ?? '').toString(),
        usuarioRol: (j['usuario_rol'] ?? '').toString(),
        estadoSemaforo: (j['estado_semaforo'] ?? 'GUARDADO').toString().toUpperCase(),
        accion: (j['accion'] ?? '').toString(),
        rubro: (j['rubro'] ?? '').toString(),
        importeProgramado: (j['importe_programado'] as num?)?.toDouble() ?? 0.0,
        concepto: (j['concepto'] ?? '').toString(),
        archivosCantidad: (j['archivos_cantidad'] as num?)?.toInt() ?? 0,
        archivosNombres: (j['archivos_nombres'] as List<dynamic>? ?? [])
            .map((e) => e.toString())
            .toList(),
        archivosFaltantes: (j['archivos_faltantes'] as num?)?.toInt() ?? 0,
        registrosCapturados: (j['registros_capturados'] as num?)?.toInt() ?? 0,
        registrosTotales: (j['registros_totales'] as num?)?.toInt() ?? 0,
        detalleCambio: j['detalle_cambio']?.toString(),
        payloadJson: j['payload_json']?.toString(),
        nivel: (j['nivel'] ?? 'OK').toString().toUpperCase(),
        httpStatus: (j['http_status'] as num?)?.toInt() ?? 200,
        duracionMs: (j['duracion_ms'] as num?)?.toInt(),
        ipOrigen: j['ip_origen']?.toString(),
        mensajeError: j['mensaje_error']?.toString(),
        origenTecnico: j['origen_tecnico']?.toString(),
        fechaHora: (j['fecha_hora'] ?? '').toString(),
      );
}

class AuditoriaResumen {
  final int guardados;
  final int editados;
  final int eliminados;
  final int enviados;
  final int errores;
  final int advertencias;
  final int confirmados;
  final int total;

  AuditoriaResumen({
    required this.guardados,
    required this.editados,
    required this.eliminados,
    required this.enviados,
    this.errores = 0,
    this.advertencias = 0,
    this.confirmados = 0,
    required this.total,
  });

  factory AuditoriaResumen.fromJson(Map<String, dynamic> j) => AuditoriaResumen(
        guardados: (j['guardados'] as num?)?.toInt() ?? 0,
        editados: (j['editados'] as num?)?.toInt() ?? 0,
        eliminados: (j['eliminados'] as num?)?.toInt() ?? 0,
        enviados: (j['enviados'] as num?)?.toInt() ?? 0,
        errores: (j['errores'] as num?)?.toInt() ?? 0,
        advertencias: (j['advertencias'] as num?)?.toInt() ?? 0,
        confirmados: (j['confirmados'] as num?)?.toInt() ?? 0,
        total: (j['total'] as num?)?.toInt() ?? 0,
      );
}

class AuditoriaResponse {
  final List<AuditoriaEvento> datos;
  final AuditoriaResumen resumen;
  final List<String> usuarios;
  final int ultimoId;

  AuditoriaResponse({
    required this.datos,
    required this.resumen,
    required this.usuarios,
    required this.ultimoId,
  });

  factory AuditoriaResponse.fromJson(Map<String, dynamic> j) => AuditoriaResponse(
        datos: (j['datos'] as List<dynamic>? ?? [])
            .map((e) => AuditoriaEvento.fromJson(e as Map<String, dynamic>))
            .toList(),
        resumen: AuditoriaResumen.fromJson(
            (j['resumen'] as Map<String, dynamic>?) ?? {}),
        usuarios: (j['usuarios'] as List<dynamic>? ?? [])
            .map((e) => e.toString())
            .toList(),
        ultimoId: (j['ultimo_id'] as num?)?.toInt() ?? 0,
      );
}

class DiaEvolucion {
  final String fecha;
  final int total;
  final int guardados;
  final int editados;
  final int eliminados;
  final int enviados;
  final int errores;
  final int advertencias;
  final int buenos;
  final double montoProgramado;

  DiaEvolucion({
    required this.fecha,
    required this.total,
    required this.guardados,
    required this.editados,
    required this.eliminados,
    required this.enviados,
    required this.errores,
    required this.advertencias,
    required this.buenos,
    required this.montoProgramado,
  });

  factory DiaEvolucion.fromJson(Map<String, dynamic> j) => DiaEvolucion(
        fecha: (j['fecha'] ?? '').toString(),
        total: (j['total'] as num?)?.toInt() ?? 0,
        guardados: (j['guardados'] as num?)?.toInt() ?? 0,
        editados: (j['editados'] as num?)?.toInt() ?? 0,
        eliminados: (j['eliminados'] as num?)?.toInt() ?? 0,
        enviados: (j['enviados'] as num?)?.toInt() ?? 0,
        errores: (j['errores'] as num?)?.toInt() ?? 0,
        advertencias: (j['advertencias'] as num?)?.toInt() ?? 0,
        buenos: (j['buenos'] as num?)?.toInt() ?? 0,
        montoProgramado: (j['monto_programado'] as num?)?.toDouble() ?? 0.0,
      );
}

class UsuarioEvolucion {
  final String usuarioNombre;
  final int total;
  final int enviados;
  final int eliminados;
  final int errores;

  UsuarioEvolucion({
    required this.usuarioNombre,
    required this.total,
    required this.enviados,
    required this.eliminados,
    required this.errores,
  });

  factory UsuarioEvolucion.fromJson(Map<String, dynamic> j) => UsuarioEvolucion(
        usuarioNombre: (j['usuario_nombre'] ?? '').toString(),
        total: (j['total'] as num?)?.toInt() ?? 0,
        enviados: (j['enviados'] as num?)?.toInt() ?? 0,
        eliminados: (j['eliminados'] as num?)?.toInt() ?? 0,
        errores: (j['errores'] as num?)?.toInt() ?? 0,
      );
}

class EvolucionResponse {
  final List<DiaEvolucion> dias;
  final List<UsuarioEvolucion> porUsuario;

  EvolucionResponse({required this.dias, required this.porUsuario});

  factory EvolucionResponse.fromJson(Map<String, dynamic> j) =>
      EvolucionResponse(
        dias: (j['dias'] as List<dynamic>? ?? [])
            .map((e) => DiaEvolucion.fromJson(e as Map<String, dynamic>))
            .toList(),
        porUsuario: (j['por_usuario'] as List<dynamic>? ?? [])
            .map((e) => UsuarioEvolucion.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class OcAgrupada {
  final String key;
  final String empresa;
  final String centroCostos;
  final int numeroOc;
  final String usuarioNombre;
  final String usuarioRol;
  String rubro;
  String concepto;
  double importeProgramado;
  final String ultimaFecha;
  final List<String> archivosNombres;
  int guardado;
  int editado;
  int eliminado;
  int enviado;
  final List<AuditoriaEvento> eventos;

  OcAgrupada({
    required this.key,
    required this.empresa,
    required this.centroCostos,
    required this.numeroOc,
    required this.usuarioNombre,
    required this.usuarioRol,
    required this.rubro,
    required this.concepto,
    required this.importeProgramado,
    required this.ultimaFecha,
    required this.archivosNombres,
    this.guardado = 0,
    this.editado = 0,
    this.eliminado = 0,
    this.enviado = 0,
    required this.eventos,
  });
}
