import 'dart:math' as math;
import 'package:flutter/material.dart';

/// VelocÃƒÂ­metro radial limpio en modo claro para latencia hacia Aryve.
class LatencyGauge extends StatelessWidget {
  final double latencyMs;
  final double maxMs;
  final String status;
  final Color accentColor;

  const LatencyGauge({
    super.key,
    required this.latencyMs,
    required this.maxMs,
    required this.status,
    required this.accentColor,
  });

  @override
  Widget build(BuildContext context) {
    final ratio = (latencyMs / (maxMs <= 0 ? 4500 : maxMs)).clamp(0.0, 1.0);
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0.0, end: ratio),
      duration: const Duration(milliseconds: 850),
      curve: Curves.easeOutCubic,
      builder: (context, animRatio, _) => SizedBox(
        height: 150,
        child: CustomPaint(
          painter: _GaugePainter(ratio: animRatio, color: accentColor),
          child: Center(
            child: Padding(
              padding: const EdgeInsets.only(top: 18),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    '${latencyMs.toStringAsFixed(0)} ms',
                    style: const TextStyle(
                      color: Color(0xFF0F172A),
                      fontSize: 25,
                      fontWeight: FontWeight.w800,
                      fontFamily: 'monospace',
                    ),
                  ),
                  const SizedBox(height: 4),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                    decoration: BoxDecoration(
                      color: accentColor.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: accentColor.withValues(alpha: 0.4)),
                    ),
                    child: Text(
                      status,
                      style: TextStyle(
                        color: accentColor,
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.7,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _GaugePainter extends CustomPainter {
  final double ratio;
  final Color color;

  _GaugePainter({required this.ratio, required this.color});

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height * 0.65);
    final radius = math.min(size.width, size.height) * 0.44;
    const startAngle = math.pi * 0.82;
    const sweepTotal = math.pi * 1.36;

    final trackPaint = Paint()
      ..color = const Color(0xFFE2E8F0)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 13
      ..strokeCap = StrokeCap.round;

    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      startAngle,
      sweepTotal,
      false,
      trackPaint,
    );

    if (ratio > 0) {
      final sweep = sweepTotal * ratio;
      final arcPaint = Paint()
        ..shader = const SweepGradient(
          startAngle: startAngle,
          endAngle: startAngle + sweepTotal,
          colors: [Color(0xFF10B981), Color(0xFFF59E0B), Color(0xFFE11D48)],
        ).createShader(Rect.fromCircle(center: center, radius: radius))
        ..style = PaintingStyle.stroke
        ..strokeWidth = 13
        ..strokeCap = StrokeCap.round;
      canvas.drawArc(
        Rect.fromCircle(center: center, radius: radius),
        startAngle,
        sweep,
        false,
        arcPaint,
      );
    }

    final tickPaint = Paint()
      ..color = const Color(0xFFCBD5E1)
      ..strokeWidth = 1.5;
    for (int i = 0; i <= 12; i++) {
      final a = startAngle + (sweepTotal * i / 12);
      final p1 = Offset(center.dx + (radius - 15) * math.cos(a), center.dy + (radius - 15) * math.sin(a));
      final p2 = Offset(center.dx + (radius - 20) * math.cos(a), center.dy + (radius - 20) * math.sin(a));
      canvas.drawLine(p1, p2, tickPaint);
    }
  }

  @override
  bool shouldRepaint(covariant _GaugePainter old) => old.ratio != ratio || old.color != color;
}

/// Anillo circular limpio en tarjeta blanca.
class CleanRingStat extends StatelessWidget {
  final String label;
  final String centerText;
  final double progress;
  final Color color;

  const CleanRingStat({
    super.key,
    required this.label,
    required this.centerText,
    required this.progress,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE2E8F0)),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0F172A).withValues(alpha: 0.03),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox(
            width: 56,
            height: 56,
            child: TweenAnimationBuilder<double>(
              tween: Tween<double>(begin: 0.0, end: progress.clamp(0.0, 1.0)),
              duration: const Duration(milliseconds: 900),
              curve: Curves.easeOutCubic,
              builder: (_, animProg, _) => CustomPaint(
                painter: _RingPainter(progress: animProg, color: color),
                child: Center(
                  child: Text(
                    centerText,
                    style: const TextStyle(
                      color: Color(0xFF0F172A),
                      fontSize: 12,
                      fontWeight: FontWeight.w800,
                      fontFamily: 'monospace',
                    ),
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            label,
            style: const TextStyle(color: Color(0xFF64748B), fontSize: 11, fontWeight: FontWeight.w600),
            textAlign: TextAlign.center,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    );
  }
}

class _RingPainter extends CustomPainter {
  final double progress;
  final Color color;

  _RingPainter({required this.progress, required this.color});

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.width - 10) / 2;
    final bg = Paint()
      ..color = const Color(0xFFF1F5F9)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 6;
    canvas.drawCircle(center, radius, bg);

    if (progress > 0) {
      final fg = Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 6
        ..strokeCap = StrokeCap.round;
      canvas.drawArc(
        Rect.fromCircle(center: center, radius: radius),
        -math.pi / 2,
        2 * math.pi * progress,
        false,
        fg,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _RingPainter old) => old.progress != progress || old.color != color;
}

/// GrÃƒÂ¡fica de lÃƒÂ­nea temporal de latencias con banda de alerta y baseline.
class LatencyWaveChart extends StatelessWidget {
  final List<double> valuesMs;
  final double? baselineMs;
  final double warnMs;

  const LatencyWaveChart({
    super.key,
    required this.valuesMs,
    this.baselineMs,
    required this.warnMs,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 125,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE2E8F0)),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF0F172A).withValues(alpha: 0.03),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: valuesMs.isEmpty
          ? const Center(
              child: Text(
                'Esperando muestras de latencia en vivo...',
                style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12),
              ),
            )
          : CustomPaint(
              painter: _WavePainter(values: valuesMs, baselineMs: baselineMs, warnMs: warnMs),
              size: Size.infinite,
            ),
    );
  }
}

/// GrÃƒÂ¡fica semanal L M M J V S D idÃƒÂ©ntica a la web EK10 (lÃƒÂ­nea rosa, ÃƒÂ¡rea y etiquetas).
class _WavePainter extends CustomPainter {
  final List<double> values;
  final double? baselineMs;
  final double warnMs;

  _WavePainter({required this.values, required this.baselineMs, required this.warnMs});

  @override
  void paint(Canvas canvas, Size size) {
    final maxV = math.max(warnMs * 1.05, values.reduce(math.max) * 1.15);
    double yFor(double v) => size.height - ((v / maxV).clamp(0.0, 1.0) * (size.height - 10)) - 5;

    // LÃƒÂ­nea de umbral degradado (ÃƒÂ¡mbar punteada)
    final warnY = yFor(warnMs);
    final warnPaint = Paint()
      ..color = const Color(0xFFF59E0B).withValues(alpha: 0.55)
      ..strokeWidth = 1.2;
    for (double x = 0; x < size.width; x += 8) {
      canvas.drawLine(Offset(x, warnY), Offset(math.min(x + 4, size.width), warnY), warnPaint);
    }

    // LÃƒÂ­nea baseline (verde punteada)
    if (baselineMs != null && baselineMs! > 0) {
      final baseY = yFor(baselineMs!);
      final basePaint = Paint()
        ..color = const Color(0xFF10B981).withValues(alpha: 0.55)
        ..strokeWidth = 1.2;
      for (double x = 0; x < size.width; x += 6) {
        canvas.drawLine(Offset(x, baseY), Offset(math.min(x + 3, size.width), baseY), basePaint);
      }
    }

    final linePaint = Paint()
      ..shader = const LinearGradient(
        colors: [Color(0xFF0095D9), Color(0xFF0284C7), Color(0xFFE11D48)],
      ).createShader(Rect.fromLTWH(0, 0, size.width, size.height))
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.6
      ..strokeCap = StrokeCap.round;

    final path = Path();
    final fillPath = Path();

    for (int i = 0; i < values.length; i++) {
      final x = values.length == 1 ? size.width / 2 : (i * size.width) / (values.length - 1);
      final y = yFor(values[i]);
      if (i == 0) {
        path.moveTo(x, y);
        fillPath.moveTo(x, size.height);
        fillPath.lineTo(x, y);
      } else {
        path.lineTo(x, y);
        fillPath.lineTo(x, y);
      }
    }
    fillPath.lineTo(values.length == 1 ? size.width / 2 : size.width, size.height);
    fillPath.close();

    final fillPaint = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [const Color(0xFF0095D9).withValues(alpha: 0.18), Colors.transparent],
      ).createShader(Rect.fromLTWH(0, 0, size.width, size.height));

    canvas.drawPath(fillPath, fillPaint);
    canvas.drawPath(path, linePaint);
  }

  @override
  bool shouldRepaint(covariant _WavePainter old) => old.values != values || old.baselineMs != baselineMs;
}

/// GrÃƒÂ¡fica de barras verticales para ver el pulso de latencia por peticiÃƒÂ³n.
class LatencyBarChart extends StatelessWidget {
  final List<double> valuesMs;
  final double warnMs;

  const LatencyBarChart({
    super.key,
    required this.valuesMs,
    required this.warnMs,
  });

  @override
  Widget build(BuildContext context) {
    final maxV = valuesMs.isEmpty ? warnMs : math.max(warnMs, valuesMs.reduce(math.max) * 1.15);
    return Container(
      height: 76,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: valuesMs.isEmpty
          ? const Center(
              child: Text(
                'Pulso por petición (barras en vivo)',
                style: TextStyle(color: Color(0xFF94A3B8), fontSize: 11),
              ),
            )
          : Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: valuesMs.map((v) {
                final hRatio = (v / maxV).clamp(0.08, 1.0);
                final color = v >= warnMs
                    ? const Color(0xFFE11D48)
                    : v >= warnMs * 0.65
                        ? const Color(0xFFF59E0B)
                        : const Color(0xFF0095D9);
                return Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 1.5),
                    child: FractionallySizedBox(
                      heightFactor: hRatio,
                      alignment: Alignment.bottomCenter,
                      child: Container(
                        decoration: BoxDecoration(
                          color: color,
                          borderRadius: BorderRadius.circular(3),
                        ),
                      ),
                    ),
                  ),
                );
              }).toList(),
            ),
    );
  }
}

/// GrÃ¡fica semanal L M M J V S D idÃ©ntica a la web EK10 (lÃ­nea rosa, Ã¡rea y etiquetas).
class WeeklyEvolutionChart extends StatelessWidget {
  final List<int?> valuesByDay; // 7 elementos (L..D), null si no hay registro
  final int selectedIndex;
  final int? todayIndex;

  const WeeklyEvolutionChart({
    super.key,
    required this.valuesByDay,
    required this.selectedIndex,
    this.todayIndex,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 155,
      child: CustomPaint(
        painter: _WeeklyPainter(
          valuesByDay: valuesByDay,
          selectedIndex: selectedIndex,
          todayIndex: todayIndex,
        ),
        size: Size.infinite,
      ),
    );
  }
}

class _WeeklyPainter extends CustomPainter {
  final List<int?> valuesByDay;
  final int selectedIndex;
  final int? todayIndex;

  _WeeklyPainter({
    required this.valuesByDay,
    required this.selectedIndex,
    required this.todayIndex,
  });

  @override
  void paint(Canvas canvas, Size size) {
    const pl = 34.0;
    const pr = 16.0;
    const pt = 22.0;
    const pb = 26.0;
    const letras = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];

    double xAt(int i) => pl + (i * (size.width - pl - pr)) / 6.0;

    // Franja del dÃƒÂ­a seleccionado
    final selX = xAt(selectedIndex.clamp(0, 6));
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromLTWH(selX - 18, pt - 6, 36, size.height - pt - pb + 6),
        const Radius.circular(8),
      ),
      Paint()..color = const Color(0xFF0F172A).withValues(alpha: 0.045),
    );

    final validVals = valuesByDay.whereType<int>().toList();
    if (validVals.isEmpty) {
      canvas.drawLine(
        Offset(pl, size.height - pb),
        Offset(size.width - pr, size.height - pb),
        Paint()..color = const Color(0xFFCBD5E1),
      );
      final tp = TextPainter(
        text: const TextSpan(
          text: 'Sin registros esta semana',
          style: TextStyle(color: Color(0xFF94A3B8), fontSize: 11),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset((pl + size.width - pr - tp.width) / 2, size.height / 2 - 8));
    } else {
      final rawMax = validVals.reduce(math.max);
      final rawMin = validVals.reduce(math.min);
      final pad = math.max(5, ((rawMax - rawMin) * 0.2).round());
      final minV = math.max(0, rawMin - pad);
      final maxV = math.max(minV + 1, rawMax + pad);
      final range = (maxV - minV).toDouble();
      double yAt(int v) => size.height - pb - ((v - minV) / range) * (size.height - pt - pb);

      // Grid horizontal
      final gridPaint = Paint()
        ..color = const Color(0xFFE2E8F0)
        ..strokeWidth = 1;
      for (final gv in [maxV, ((maxV + minV) / 2).round(), minV]) {
        final gy = yAt(gv);
        for (double x = pl; x < size.width - pr; x += 6) {
          canvas.drawLine(Offset(x, gy), Offset(math.min(x + 3, size.width - pr), gy), gridPaint);
        }
        final tp = TextPainter(
          text: TextSpan(text: '$gv', style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 9.5)),
          textDirection: TextDirection.ltr,
        )..layout();
        tp.paint(canvas, Offset(pl - tp.width - 6, gy - 6));
      }

      final pts = <({double x, double y, int val, int idx})>[];
      for (int i = 0; i < 7; i++) {
        final v = valuesByDay[i];
        if (v != null) pts.add((x: xAt(i), y: yAt(v), val: v, idx: i));
      }

      if (pts.length > 1) {
        final area = Path()..moveTo(pts.first.x, size.height - pb);
        final line = Path()..moveTo(pts.first.x, pts.first.y);
        for (final p in pts) {
          area.lineTo(p.x, p.y);
          line.lineTo(p.x, p.y);
        }
        area.lineTo(pts.last.x, size.height - pb);
        area.close();
        canvas.drawPath(area, Paint()..color = const Color(0xFFE11D48).withValues(alpha: 0.12));
        canvas.drawPath(
          line,
          Paint()
            ..color = const Color(0xFFE11D48)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2.2
            ..strokeCap = StrokeCap.round
            ..strokeJoin = StrokeJoin.round,
        );
      }

      for (final p in pts) {
        final isSel = p.idx == selectedIndex;
        canvas.drawCircle(
          Offset(p.x, p.y),
          isSel ? 5.5 : 4.2,
          Paint()..color = isSel ? const Color(0xFFE11D48) : Colors.white,
        );
        canvas.drawCircle(
          Offset(p.x, p.y),
          isSel ? 5.5 : 4.2,
          Paint()
            ..color = const Color(0xFFE11D48)
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2,
        );
        final tp = TextPainter(
          text: TextSpan(
            text: '${p.val}',
            style: const TextStyle(color: Color(0xFF1E293B), fontSize: 9.5, fontWeight: FontWeight.w700),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        tp.paint(canvas, Offset(p.x - tp.width / 2, p.y - 16));
      }
    }

    // Etiquetas L M M J V S D
    for (int i = 0; i < 7; i++) {
      final lx = xAt(i);
      final ly = size.height - 12;
      final isSel = i == selectedIndex;
      if (isSel) {
        canvas.drawCircle(Offset(lx, ly), 9.5, Paint()..color = const Color(0xFF0F172A));
      }
      final tp = TextPainter(
        text: TextSpan(
          text: letras[i],
          style: TextStyle(
            color: isSel ? Colors.white : const Color(0xFF475569),
            fontSize: 10,
            fontWeight: isSel ? FontWeight.w800 : FontWeight.w600,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(lx - tp.width / 2, ly - tp.height / 2));
    }
  }

  @override
  bool shouldRepaint(covariant _WeeklyPainter old) =>
      old.valuesByDay != valuesByDay || old.selectedIndex != selectedIndex;
}

/// Anillos concÃ©ntricos estilo Diagram (Salud, Estabilidad, Velocidad) en modo claro.
class ConcentricHealthRings extends StatelessWidget {
  final double outerProgress; // Salud 2xx
  final double midProgress; // Estabilidad (sin decaÃ­das)
  final double innerProgress; // Velocidad
  final String centerValue;
  final String centerLabel;

  const ConcentricHealthRings({
    super.key,
    required this.outerProgress,
    required this.midProgress,
    required this.innerProgress,
    required this.centerValue,
    required this.centerLabel,
  });

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      key: ValueKey('$centerValue-$outerProgress-$midProgress-$innerProgress'),
      tween: Tween<double>(begin: 0.0, end: 1.0),
      duration: const Duration(milliseconds: 950),
      curve: Curves.easeOutCubic,
      builder: (_, t, _) => SizedBox(
        width: 146,
        height: 146,
        child: CustomPaint(
          painter: _ConcentricPainter(
            outer: (outerProgress * t).clamp(0.02, 1.0),
            mid: (midProgress * t).clamp(0.02, 1.0),
            inner: (innerProgress * t).clamp(0.02, 1.0),
          ),
          child: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  centerValue,
                  style: const TextStyle(
                    color: Color(0xFF0F172A),
                    fontSize: 22,
                    fontWeight: FontWeight.w800,
                    fontFamily: 'monospace',
                  ),
                ),
                Text(
                  centerLabel,
                  style: const TextStyle(
                    color: Color(0xFF64748B),
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ConcentricPainter extends CustomPainter {
  final double outer;
  final double mid;
  final double inner;

  _ConcentricPainter({required this.outer, required this.mid, required this.inner});

  @override
  void paint(Canvas canvas, Size size) {
    final c = Offset(size.width / 2, size.height / 2);
    final specs = [
      (r: size.width * 0.44, val: outer, color: const Color(0xFF0095D9)),
      (r: size.width * 0.34, val: mid, color: const Color(0xFF10B981)),
      (r: size.width * 0.24, val: inner, color: const Color(0xFFE11D48)),
    ];
    for (final s in specs) {
      canvas.drawCircle(
        c,
        s.r,
        Paint()
          ..color = const Color(0xFFF1F5F9)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 8,
      );
      canvas.drawArc(
        Rect.fromCircle(center: c, radius: s.r),
        -math.pi / 2,
        2 * math.pi * s.val,
        false,
        Paint()
          ..color = s.color
          ..style = PaintingStyle.stroke
          ..strokeWidth = 8
          ..strokeCap = StrokeCap.round,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _ConcentricPainter old) =>
      old.outer != outer || old.mid != mid || old.inner != inner;
}

/// Barras animadas de distancia al límite de saturación (Velocidad vs Límite 1500/4500ms).
class SafetyThresholdBars extends StatelessWidget {
  final double p95Ms;
  final double limitMs;
  final double tasaExito;
  final int decaidas;

  const SafetyThresholdBars({
    super.key,
    required this.p95Ms,
    required this.limitMs,
    required this.tasaExito,
    required this.decaidas,
  });

  @override
  Widget build(BuildContext context) {
    final velUso = limitMs > 0 ? (p95Ms / limitMs).clamp(0.0, 1.0) : 0.0;
    final margenEstabilidad = (1.0 - (decaidas * 0.2)).clamp(0.0, 1.0);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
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
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Distancia al límite de red',
            style: TextStyle(color: Color(0xFF0F172A), fontSize: 13, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 2),
          Text(
            'Límite alerta: ${limitMs.toStringAsFixed(0)} ms · Crítico: 4500 ms',
            style: const TextStyle(color: Color(0xFF94A3B8), fontSize: 11),
          ),
          const SizedBox(height: 12),
          _animTrack(
            'Uso de latencia (p95 vs límite)',
            '${(velUso * 100).toStringAsFixed(0)}%',
            velUso,
            velUso >= 0.85
                ? const Color(0xFFE11D48)
                : velUso >= 0.55
                    ? const Color(0xFFF59E0B)
                    : const Color(0xFF0095D9),
          ),
          const SizedBox(height: 10),
          _animTrack(
            'Respuestas 2xx sin timeout',
            '${(tasaExito * 100).toStringAsFixed(0)}%',
            tasaExito,
            const Color(0xFF10B981),
          ),
          const SizedBox(height: 10),
          _animTrack(
            'Margen antes de Circuit Breaker',
            '${(margenEstabilidad * 100).toStringAsFixed(0)}%',
            margenEstabilidad,
            const Color(0xFF6366F1),
          ),
        ],
      ),
    );
  }

  Widget _animTrack(String label, String rightText, double target, Color color) =>
      TweenAnimationBuilder<double>(
        key: ValueKey('$label-$target'),
        tween: Tween<double>(begin: 0.0, end: target.clamp(0.02, 1.0)),
        duration: const Duration(milliseconds: 900),
        curve: Curves.easeOutCubic,
        builder: (_, v, _) => Column(
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(label, style: const TextStyle(color: Color(0xFF475569), fontSize: 11, fontWeight: FontWeight.w600)),
                Text(rightText, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w800, fontFamily: 'monospace')),
              ],
            ),
            const SizedBox(height: 4),
            ClipRRect(
              borderRadius: BorderRadius.circular(5),
              child: LinearProgressIndicator(
                value: v,
                minHeight: 7,
                backgroundColor: const Color(0xFFF1F5F9),
                color: color,
              ),
            ),
          ],
        ),
      );
}



/// GrÃ¡fica semanal L M M J V S D idÃ©ntica a la web EK10 (lÃ­nea rosa, Ã¡rea y etiquetas).
