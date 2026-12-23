import 'package:flutter/material.dart';
import 'screens/dashboard_screen.dart';
import 'screens/login_screen.dart';
import 'services/ek10_api.dart';
import 'widgets/velas_eyes_loader.dart';

void main() {
  runApp(const Ek10MonitorApp());
}

class Ek10MonitorApp extends StatefulWidget {
  const Ek10MonitorApp({super.key});

  @override
  State<Ek10MonitorApp> createState() => _Ek10MonitorAppState();
}

class _Ek10MonitorAppState extends State<Ek10MonitorApp> {
  final Ek10Api _api = Ek10Api();
  bool _checking = true;
  bool _loggedIn = false;

  @override
  void initState() {
    super.initState();
    _restore();
  }

  Future<void> _restore() async {
    final ok = await _api.loadSavedSession();
    if (mounted) {
      setState(() {
        _loggedIn = ok;
        _checking = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'EK10',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.light,
        scaffoldBackgroundColor: const Color(0xFFF8FAFC),
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF0095D9),
          brightness: Brightness.light,
        ),
      ),
      home: _checking
          ? const Scaffold(
              backgroundColor: Colors.white,
              body: Center(child: VelasEyesLoader(size: 84, label: 'Conectando con EK10...')),
            )
          : _loggedIn
              ? DashboardScreen(
                  api: _api,
                  onLogout: () async {
                    await _api.logout();
                    if (mounted) setState(() => _loggedIn = false);
                  },
                )
              : LoginScreen(
                  api: _api,
                  onSuccess: () => setState(() => _loggedIn = true),
                ),
    );
  }
}
