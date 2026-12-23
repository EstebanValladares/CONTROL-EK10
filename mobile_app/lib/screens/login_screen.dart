import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/ek10_api.dart';
import '../widgets/velas_eyes_loader.dart';

class LoginScreen extends StatefulWidget {
  final Ek10Api api;
  final VoidCallback onSuccess;

  const LoginScreen({super.key, required this.api, required this.onSuccess});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  late final TextEditingController _userCtrl;
  late final TextEditingController _passCtrl;
  late final TextEditingController _urlCtrl;
  bool _loading = false;
  bool _obscurePass = true;
  late bool _rememberMe;
  bool _showUrl = false;
  String _error = '';

  @override
  void initState() {
    super.initState();
    _userCtrl = TextEditingController(text: widget.api.savedUsername);
    _passCtrl = TextEditingController(text: widget.api.savedPassword);
    _urlCtrl = TextEditingController(text: widget.api.baseUrl);
    _rememberMe = widget.api.rememberMe;
  }

  @override
  void dispose() {
    _userCtrl.dispose();
    _passCtrl.dispose();
    _urlCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _loading = true;
      _error = '';
    });
    widget.api.baseUrl = _urlCtrl.text.trim();
    try {
      await widget.api.login(
        _userCtrl.text,
        _passCtrl.text,
        remember: _rememberMe,
      );
      TextInput.finishAutofillContext(shouldSave: _rememberMe);
      widget.onSuccess();
    } catch (e) {
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.white,
      body: Stack(
        children: [
          Positioned.fill(
            child: CustomPaint(painter: _GridBgPainter()),
          ),
          SafeArea(
            child: Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 24),
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 380),
                  child: Container(
                    padding: const EdgeInsets.fromLTRB(26, 32, 26, 28),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(24),
                      border: Border.all(color: const Color(0xFFE2E8F0)),
                      boxShadow: [
                        BoxShadow(
                          color: const Color(0xFF0F172A).withValues(alpha: 0.08),
                          blurRadius: 32,
                          offset: const Offset(0, 12),
                        ),
                      ],
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Center(
                          child: VelasEyesLoader(size: 82),
                        ),
                        const SizedBox(height: 16),
                        const Text(
                          'Login',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: Color(0xFF0F172A),
                            fontSize: 26,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.5,
                          ),
                        ),
                        const SizedBox(height: 4),
                        const Text(
                          'Inicia sesión con tu cuenta de Aryve',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Color(0xFF64748B), fontSize: 13),
                        ),
                        const SizedBox(height: 18),

                        if (widget.api.savedUsername.isNotEmpty &&
                            widget.api.savedPassword.isNotEmpty) ...[
                          InkWell(
                            onTap: _loading
                                ? null
                                : () {
                                    _userCtrl.text = widget.api.savedUsername;
                                    _passCtrl.text = widget.api.savedPassword;
                                    _submit();
                                  },
                            borderRadius: BorderRadius.circular(14),
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                              decoration: BoxDecoration(
                                color: const Color(0xFFF0F9FF),
                                borderRadius: BorderRadius.circular(14),
                                border: Border.all(color: const Color(0xFFBAE6FD)),
                              ),
                              child: Row(
                                children: [
                                  const CircleAvatar(
                                    radius: 15,
                                    backgroundColor: Color(0xFF0095D9),
                                    child: Icon(Icons.bolt_rounded, color: Colors.white, size: 17),
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        const Text(
                                          'Inicio rápido',
                                          style: TextStyle(
                                            color: Color(0xFF0369A1),
                                            fontSize: 11,
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                        Text(
                                          'Entrar como ${widget.api.savedUsername}',
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                          style: const TextStyle(
                                            color: Color(0xFF0F172A),
                                            fontSize: 13,
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                  const Icon(Icons.arrow_forward_ios_rounded,
                                      size: 14, color: Color(0xFF0284C7)),
                                ],
                              ),
                            ),
                          ),
                          const SizedBox(height: 16),
                        ],

                        AutofillGroup(
                          child: Column(
                            children: [
                              // Campo Usuario
                              TextField(
                                controller: _userCtrl,
                                keyboardType: TextInputType.emailAddress,
                                textInputAction: TextInputAction.next,
                                autofillHints: const [AutofillHints.username, AutofillHints.email],
                                style: const TextStyle(color: Color(0xFF0F172A), fontSize: 14),
                                decoration: _fieldDeco(
                                  hint: 'Usuario o correo Aryve',
                                  suffix: const Icon(Icons.person_outline, color: Color(0xFF94A3B8), size: 20),
                                ),
                              ),
                              const SizedBox(height: 12),

                              // Campo Contraseña con ojo para ver/ocultar
                              TextField(
                                controller: _passCtrl,
                                obscureText: _obscurePass,
                                textInputAction: TextInputAction.done,
                                autofillHints: const [AutofillHints.password],
                                style: const TextStyle(color: Color(0xFF0F172A), fontSize: 14),
                                onSubmitted: (_) => _submit(),
                                decoration: _fieldDeco(
                                  hint: 'Contraseña',
                                  suffix: IconButton(
                                    icon: Icon(
                                      _obscurePass ? Icons.visibility_outlined : Icons.visibility_off_outlined,
                                      color: const Color(0xFF94A3B8),
                                      size: 20,
                                    ),
                                    onPressed: () => setState(() => _obscurePass = !_obscurePass),
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 10),

                        // Checkbox Recordarme
                        Row(
                          children: [
                            SizedBox(
                              width: 24,
                              height: 24,
                              child: Checkbox(
                                value: _rememberMe,
                                activeColor: const Color(0xFF0F172A),
                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(5)),
                                onChanged: (v) => setState(() => _rememberMe = v ?? true),
                              ),
                            ),
                            const SizedBox(width: 8),
                            GestureDetector(
                              onTap: () => setState(() => _rememberMe = !_rememberMe),
                              child: const Text(
                                'Recordarme',
                                style: TextStyle(
                                  color: Color(0xFF334155),
                                  fontSize: 13,
                                  fontWeight: FontWeight.w500,
                                ),
                              ),
                            ),
                            const Spacer(),
                            IconButton(
                              tooltip: 'Servidor',
                              icon: Icon(
                                Icons.dns_outlined,
                                size: 17,
                                color: _showUrl ? const Color(0xFF0284C7) : const Color(0xFF94A3B8),
                              ),
                              onPressed: () => setState(() => _showUrl = !_showUrl),
                            ),
                          ],
                        ),

                        if (_showUrl) ...[
                          const SizedBox(height: 8),
                          TextField(
                            controller: _urlCtrl,
                            style: const TextStyle(color: Color(0xFF334155), fontSize: 12),
                            decoration: _fieldDeco(hint: 'URL del servidor EK10'),
                          ),
                        ],

                        if (_error.isNotEmpty) ...[
                          const SizedBox(height: 10),
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: const Color(0xFFFEF2F2),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: const Color(0xFFFECACA)),
                            ),
                            child: Text(
                              _error,
                              style: const TextStyle(color: Color(0xFFB91C1C), fontSize: 12),
                            ),
                          ),
                        ],

                        const SizedBox(height: 16),
                        ElevatedButton(
                          onPressed: _loading ? null : _submit,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: const Color(0xFF0095D9),
                            foregroundColor: Colors.white,
                            elevation: 0,
                            padding: const EdgeInsets.symmetric(vertical: 14),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                            ),
                          ),
                          child: _loading
                              ? const SizedBox(
                                  height: 18,
                                  width: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                    color: Colors.white,
                                  ),
                                )
                              : const Text(
                                  'Entrar con Aryve',
                                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                                ),
                        ),
                        const SizedBox(height: 16),
                        const Text(
                          'Un solo acceso: tus movimientos en EK10 quedarán registrados con tu cuenta de Aryve.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: Color(0xFF64748B), fontSize: 11, height: 1.4),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  InputDecoration _fieldDeco({required String hint, Widget? suffix}) => InputDecoration(
        hintText: hint,
        hintStyle: const TextStyle(color: Color(0xFF94A3B8), fontSize: 13),
        filled: true,
        fillColor: const Color(0xFFEAF0FA),
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
        suffixIcon: suffix,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFFDBE4F0)),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFFDBE4F0)),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFF0095D9), width: 1.5),
        ),
      );
}

class _GridBgPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = const Color(0xFFF1F5F9)
      ..strokeWidth = 1;
    const step = 22.0;
    for (double x = 0; x < size.width; x += step) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), paint);
    }
    for (double y = 0; y < size.height; y += step) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
    }
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
