import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/registro_oc_models.dart';
import '../models/telemetry_models.dart';

class Ek10Api {
  String baseUrl = 'https://db-velas.web.app/api/v1';
  String token = '';
  String userNombre = '';
  String savedUsername = '';
  String savedPassword = '';
  bool rememberMe = true;

  Future<bool> loadSavedSession() async {
    final prefs = await SharedPreferences.getInstance();
    baseUrl = prefs.getString('ek10_base_url') ?? baseUrl;
    rememberMe = prefs.getBool('ek10_remember') ?? true;
    savedUsername = prefs.getString('ek10_user') ?? '';
    savedPassword = prefs.getString('ek10_pass') ?? '';
    final tok = prefs.getString('ek10_token') ?? '';
    if (rememberMe && tok.isNotEmpty) {
      token = tok;
      userNombre = prefs.getString('ek10_nombre') ?? savedUsername;
      try {
        await _requestJson('GET', '/login/session');
        return true;
      } catch (_) {
        token = '';
      }
    }
    if (rememberMe && savedUsername.isNotEmpty && savedPassword.isNotEmpty) {
      try {
        await login(savedUsername, savedPassword, remember: true);
        return true;
      } catch (_) {}
    }
    return false;
  }

  Future<void> logout() async {
    token = '';
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('ek10_token');
  }

  Map<String, String> _headers({bool jsonBody = false}) {
    final map = <String, String>{
      'Accept': 'application/json',
    };
    if (jsonBody) map['Content-Type'] = 'application/json';
    if (token.isNotEmpty) map['Authorization'] = 'Bearer $token';
    return map;
  }

  Future<Map<String, dynamic>> _requestJson(
    String method,
    String path, {
    Map<String, dynamic>? body,
  }) async {
    final uri = Uri.parse('${baseUrl.replaceAll(RegExp(r'/+$'), '')}$path');
    final req = http.Request(method, uri);
    req.headers.addAll(_headers(jsonBody: body != null));
    if (body != null) {
      req.body = jsonEncode(body);
    }

    final streamed = await req.send().timeout(const Duration(seconds: 15));
    final res = await http.Response.fromStream(streamed);
    final decoded = res.body.isNotEmpty ? jsonDecode(res.body) : <String, dynamic>{};

    if (res.statusCode < 200 || res.statusCode >= 300) {
      final msg = decoded is Map && decoded['detail'] != null
          ? decoded['detail'].toString()
          : 'Error HTTP ${res.statusCode}';
      throw Exception(msg);
    }
    return decoded is Map<String, dynamic> ? decoded : <String, dynamic>{};
  }

  Future<void> login(String username, String password, {bool remember = true}) async {
    final data = await _requestJson(
      'POST',
      '/login',
      body: {
        'username': username.trim(),
        'password': password,
        'remember_me': remember,
      },
    );
    token = (data['access_token'] ?? '').toString();
    userNombre = (data['nombre'] ?? username).toString();
    rememberMe = remember;
    savedUsername = username.trim();
    savedPassword = password;

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('ek10_base_url', baseUrl);
    await prefs.setBool('ek10_remember', remember);
    if (remember) {
      await prefs.setString('ek10_user', savedUsername);
      await prefs.setString('ek10_pass', password);
      await prefs.setString('ek10_token', token);
      await prefs.setString('ek10_nombre', userNombre);
    } else {
      await prefs.remove('ek10_user');
      await prefs.remove('ek10_pass');
      await prefs.remove('ek10_token');
    }
  }

  Future<TelemetrySnapshot> fetchTelemetry() async {
    final data = await _requestJson('GET', '/ppto-kontrol/telemetria');
    return TelemetrySnapshot.fromJson(data);
  }

  Future<List<TelemetriaDia>> fetchTelemetriaCalendario({int dias = 60}) async {
    final data = await _requestJson('GET', '/ppto-kontrol/telemetria/calendario?dias=$dias');
    final list = data['dias'] as List<dynamic>? ?? [];
    return list.map((e) => TelemetriaDia.fromJson(e as Map<String, dynamic>)).toList();
  }

  Stream<TelemetrySnapshot> streamTelemetry() async* {
    while (true) {
      try {
        yield await fetchTelemetry();
      } catch (_) {}
      await Future<void>.delayed(const Duration(milliseconds: 1500));
    }
  }

  Future<TelemetrySnapshot> sendControl(String accion, {String? motivo}) async {
    final data = await _requestJson(
      'POST',
      '/ppto-kontrol/telemetria/control',
      body: {
        'accion': accion,
        if (motivo != null) 'motivo': motivo,
      },
    );
    return TelemetrySnapshot.fromJson(data);
  }

  Future<TelemetrySnapshot> updateConfig({
    double? pausaLimpiezaS,
    double? umbralDegradadoMs,
    double? umbralCriticoMs,
    int? scanWorkers,
  }) async {
    final data = await _requestJson(
      'PUT',
      '/ppto-kontrol/telemetria/config',
      body: {
        if (pausaLimpiezaS != null) 'pausa_base_limpieza_s': pausaLimpiezaS,
        if (umbralDegradadoMs != null) 'umbral_degradado_ms': umbralDegradadoMs,
        if (umbralCriticoMs != null) 'umbral_critico_ms': umbralCriticoMs,
        if (scanWorkers != null) 'scan_workers': scanWorkers,
      },
    );
    return TelemetrySnapshot.fromJson(data);
  }

  Future<List<ObraCartera>> fetchCartera() async {
    final data = await _requestJson('GET', '/ppto-kontrol/historial/cartera');
    final list = data['obras'] as List<dynamic>? ?? [];
    return list
        .map((e) => ObraCartera.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<DetalleObraGuardado> fetchDetalleObra(String clave) async {
    final data = await _requestJson(
      'GET',
      '/ppto-kontrol/historial/${Uri.encodeComponent(clave)}/detalle',
    );
    return DetalleObraGuardado.fromJson(data);
  }

  Future<List<ResumenDia>> fetchHistorialObra(String clave, {int dias = 30}) async {
    final data = await _requestJson(
      'GET',
      '/ppto-kontrol/historial/${Uri.encodeComponent(clave)}?dias=$dias',
    );
    final list = data['serie'] as List<dynamic>? ?? [];
    return list.map((e) => ResumenDia.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<String> iniciarLimpiezaTipo1({
    required int? idObra,
    required String claveObra,
    required List<Map<String, dynamic>> objetivos,
  }) async {
    final data = await _requestJson(
      'POST',
      '/ppto-kontrol/limpiar/iniciar',
      body: {
        'id_obra': idObra,
        'clave_obra': claveObra,
        'objetivos': objetivos,
      },
    );
    return (data['message'] ?? 'Limpieza iniciada').toString();
  }

  Future<String> generarExplosion({
    required int? idObra,
    required String claveObra,
  }) async {
    final data = await _requestJson(
      'POST',
      '/ppto-kontrol/explosion',
      body: {
        'id_obra': idObra,
        'clave_obra': claveObra,
      },
    );
    return 'Explosión completada (${data['clave'] ?? claveObra}) en ${data['duracion_segundos'] ?? 0}s';
  }

  Future<List<Map<String, dynamic>>> fetchObrasKontrol() async {
    final data = await _requestJson('GET', '/ppto-kontrol/obras');
    final list = data['obras'] as List<dynamic>? ?? [];
    return list.cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> fetchNovedadesKontrol({
    String? desde,
    String? hasta,
  }) async {
    final qp = <String, String>{};
    if (desde != null && desde.isNotEmpty) qp['desde'] = desde;
    if (hasta != null && hasta.isNotEmpty) qp['hasta'] = hasta;
    final qs = qp.isEmpty ? '' : '?${Uri(queryParameters: qp).query}';
    return _requestJson('GET', '/ppto-kontrol/novedades$qs');
  }

  Future<Map<String, dynamic>> iniciarEscaneoPptoKontrol(
    String claveObra, {
    String? desde,
    String? hasta,
  }) async {
    final qp = <String, String>{
      'clave_obra': claveObra.trim(),
      'incremental': 'true',
    };
    if (desde != null && desde.isNotEmpty) qp['desde'] = desde;
    if (hasta != null && hasta.isNotEmpty) qp['hasta'] = hasta;
    final qs = Uri(queryParameters: qp).query;
    return _requestJson('POST', '/ppto-kontrol/escanear/iniciar?$qs');
  }

  Future<Map<String, dynamic>> consultarEstadoEscaneo(String jobId) async {
    return _requestJson('GET', '/ppto-kontrol/escanear/estado/${Uri.encodeComponent(jobId)}');
  }

  Future<void> abortarEscaneo() async {
    await _requestJson('POST', '/ppto-kontrol/telemetria/abortar');
  }

  Future<Map<String, dynamic>> fetchProgramacion() async {
    return _requestJson('GET', '/ppto-kontrol/programacion');
  }

  Future<Map<String, dynamic>> guardarProgramacion({
    required bool activo,
    required List<dynamic> obras,
    required List<String> horas,
    required List<int> dias,
  }) async {
    return _requestJson(
      'PUT',
      '/ppto-kontrol/programacion',
      body: {
        'activo': activo,
        'obras': obras,
        'horas': horas,
        'dias': dias,
      },
    );
  }

  static const String _auditBaseUrl = 'https://apps.grupovelas.com/control_pagos';

  Future<AuditoriaResponse> fetchAuditoriaSeguimiento({
    String? q,
    String? usuario,
    String? estado,
    String? nivel,
    String? fecha,
    int limit = 250,
  }) async {
    final qp = <String, String>{'limit': '$limit'};
    if (q != null && q.trim().isNotEmpty) qp['q'] = q.trim();
    if (usuario != null && usuario.isNotEmpty) qp['usuario'] = usuario;
    if (estado != null && estado.isNotEmpty) qp['estado'] = estado;
    if (nivel != null && nivel.isNotEmpty) qp['nivel'] = nivel;
    if (fecha != null && fecha.isNotEmpty) qp['fecha'] = fecha;

    final uri = Uri.parse('$_auditBaseUrl/api/auditoria').replace(queryParameters: qp);
    final res = await http
        .get(uri, headers: const {'Accept': 'application/json'})
        .timeout(const Duration(seconds: 15));
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw Exception('Error HTTP ${res.statusCode}');
    }
    final decoded = jsonDecode(res.body);
    return AuditoriaResponse.fromJson(
      decoded is Map<String, dynamic> ? decoded : <String, dynamic>{},
    );
  }

  Future<EvolucionResponse> fetchAuditoriaEvolucion({
    int dias = 7,
    String? usuario,
    String? fechaFin,
  }) async {
    final qp = <String, String>{'dias': '$dias'};
    if (usuario != null && usuario.isNotEmpty) qp['usuario'] = usuario;
    if (fechaFin != null && fechaFin.isNotEmpty) qp['fecha_fin'] = fechaFin;

    final uri = Uri.parse('$_auditBaseUrl/api/auditoria/evolucion')
        .replace(queryParameters: qp);
    final res = await http
        .get(uri, headers: const {'Accept': 'application/json'})
        .timeout(const Duration(seconds: 15));
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw Exception('Error HTTP ${res.statusCode}');
    }
    final decoded = jsonDecode(res.body);
    return EvolucionResponse.fromJson(
      decoded is Map<String, dynamic> ? decoded : <String, dynamic>{},
    );
  }
}
