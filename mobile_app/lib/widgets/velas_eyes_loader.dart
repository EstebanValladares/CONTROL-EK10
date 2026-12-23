import 'package:flutter/material.dart';

/// Logo/Loader animado de Grupo Velas con parpadeo suave en 60 fps.
/// Se muestra únicamente mientras exista una carga real en curso.
class VelasEyesLoader extends StatefulWidget {
  final double size;
  final String? label;

  const VelasEyesLoader({
    super.key,
    this.size = 76,
    this.label,
  });

  @override
  State<VelasEyesLoader> createState() => _VelasEyesLoaderState();
}

class _VelasEyesLoaderState extends State<VelasEyesLoader>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final Animation<double> _blinkScaleY;
  late final Animation<double> _pulseScale;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2400),
    )..repeat();

    _blinkScaleY = TweenSequence<double>([
      TweenSequenceItem(tween: ConstantTween<double>(1.0), weight: 42),
      TweenSequenceItem(
        tween: Tween<double>(begin: 1.0, end: 0.08)
            .chain(CurveTween(curve: Curves.easeInOut)),
        weight: 3,
      ),
      TweenSequenceItem(
        tween: Tween<double>(begin: 0.08, end: 1.0)
            .chain(CurveTween(curve: Curves.easeInOut)),
        weight: 3,
      ),
      TweenSequenceItem(tween: ConstantTween<double>(1.0), weight: 52),
    ]).animate(_ctrl);

    _pulseScale = TweenSequence<double>([
      TweenSequenceItem(
        tween: Tween<double>(begin: 1.0, end: 1.035)
            .chain(CurveTween(curve: Curves.easeInOut)),
        weight: 50,
      ),
      TweenSequenceItem(
        tween: Tween<double>(begin: 1.035, end: 1.0)
            .chain(CurveTween(curve: Curves.easeInOut)),
        weight: 50,
      ),
    ]).animate(_ctrl);
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final outerSize = widget.size;
    final innerSize = outerSize * 0.785;
    final imgWidth = outerSize * 0.64;

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        AnimatedBuilder(
          animation: _ctrl,
          builder: (_, __) {
            return Transform.scale(
              scale: _pulseScale.value,
              child: Container(
                width: outerSize,
                height: outerSize,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: Colors.white,
                  border: Border.all(
                    color: const Color(0xFF38BDF8).withValues(alpha: 0.35),
                    width: 2.5,
                  ),
                  boxShadow: [
                    BoxShadow(
                      color: const Color(0xFF0F172A).withValues(alpha: 0.14),
                      blurRadius: 18,
                      offset: const Offset(0, 6),
                    ),
                    BoxShadow(
                      color: const Color(0xFF38BDF8).withValues(alpha: 0.22),
                      blurRadius: 16,
                    ),
                  ],
                ),
                child: Center(
                  child: Container(
                    width: innerSize,
                    height: innerSize,
                    decoration: const BoxDecoration(
                      shape: BoxShape.circle,
                      color: Color(0xFF0A0F1A),
                    ),
                    clipBehavior: Clip.antiAlias,
                    child: Center(
                      child: Transform(
                        alignment: Alignment.center,
                        transform: Matrix4.diagonal3Values(
                          1.0,
                          _blinkScaleY.value,
                          1.0,
                        ),
                        child: Image.asset(
                          'assets/ojos_crop.png',
                          width: imgWidth,
                          fit: BoxFit.contain,
                          filterQuality: FilterQuality.high,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            );
          },
        ),
        if (widget.label != null && widget.label!.isNotEmpty) ...[
          const SizedBox(height: 12),
          Text(
            widget.label!,
            style: const TextStyle(
              color: Color(0xFF64748B),
              fontSize: 12,
              fontWeight: FontWeight.w600,
              letterSpacing: 0.2,
            ),
          ),
        ],
      ],
    );
  }
}
