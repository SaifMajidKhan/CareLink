import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../core/theme/app_theme.dart';
import 'auth/account_role.dart';
import 'data/api_client.dart';
import 'data/account_store.dart';
import 'screens/caregiver_home_screen.dart';
import 'screens/sign_in_screen.dart';
import 'screens/dashboard.dart';
import 'screens/intro_screen.dart';
import 'screens/welcome_screen.dart';

class ConnectedCareLinkApp extends StatefulWidget {
  const ConnectedCareLinkApp({super.key});
  @override
  State<ConnectedCareLinkApp> createState() => _ConnectedCareLinkAppState();
}

class _ConnectedCareLinkAppState extends State<ConnectedCareLinkApp> {
  static const _secure = FlutterSecureStorage(
    aOptions: AndroidOptions(
      migrateOnAlgorithmChange: true,
      migrateWithBackup: true,
      resetOnError: false,
    ),
  );
  Map<String, dynamic>? _session;
  ApiClient? _api;
  AccountStore? _store;
  bool _loading = true;
  String? _error;

  /// The animated intro shows once, on the first open of the app.
  bool _showIntro = false;

  /// A patient who just created an account goes on to "Add your medicines".
  bool _newAccount = false;
  static const _introKey = 'carelink_intro_seen';
  @override
  void initState() {
    super.initState();
    _restore();
  }

  Future<void> _restore() async {
    try {
      _showIntro = await _secure.read(key: _introKey) == null;
    } catch (_) {
      _showIntro = false;
    }
    try {
      final raw = await _secure.read(key: 'carelink_session');
      if (raw != null) _setSession(Map<String, dynamic>.from(jsonDecode(raw)));
    } on ApiFailure catch (failure) {
      // For example a portal-only account: explain, and let the person sign out.
      _error = failure.message;
    } catch (_) {
      _error =
          'Your saved sign-in could not be read. Restart the app, or sign out and sign in again.';
    }
    if (mounted) setState(() => _loading = false);
  }

  Future<void> _resetSavedSession() async {
    try {
      await _secure.delete(key: 'carelink_session');
    } catch (_) {
      // Nothing more to clear; the guest screen still lets the person sign in.
    }
    if (mounted) {
      setState(() {
        _error = null;
        _session = null;
        _api = null;
        _store = null;
      });
    }
  }

  void _setSession(Map<String, dynamic> data) {
    final user = data['user'] as Map;
    final role = AccountRole.fromApi(user['role']);
    if (role == null) throw ApiFailure('This account uses the web portal.');
    final api = ApiClient(data['server'], token: data['token']);
    _session = data;
    _api = api;
    _store = role == AccountRole.patient ? AccountStore(api, user['id']) : null;
  }

  Future<void> _finishIntro() async {
    try {
      await _secure.write(key: _introKey, value: '1');
    } catch (_) {
      // Showing it again next time is harmless.
    }
    if (mounted) setState(() => _showIntro = false);
  }

  Future<void> _signedIn(String server, Map<String, dynamic> data) async {
    _newAccount = data.remove('new_account') == true && data['user']?['role'] == 'patient';
    data['server'] = server;
    await _secure.write(key: 'carelink_session', value: jsonEncode(data));
    if (mounted) setState(() => _setSession(data));
  }

  Future<void> _profileChanged(Map<String, dynamic> user) async {
    if (_session == null || user['id'] != _store?.userId) return;
    final updated = {..._session!, 'user': user};
    await _secure.write(key: 'carelink_session', value: jsonEncode(updated));
    if (mounted) setState(() => _session = updated);
  }

  Future<void> _authenticate(
    BuildContext pageContext,
    bool register,
    AccountRole registrationRole,
  ) async {
    await Navigator.of(pageContext).push(
      MaterialPageRoute<void>(
        builder: (loginContext) => SignInScreen(
          initialRegister: register,
          registrationRole: registrationRole,
          onChangeRole: () => Navigator.of(loginContext).pop(),
          onSignedIn: (server, data) async {
            await _signedIn(server, data);
            if (loginContext.mounted) Navigator.of(loginContext).pop();
          },
        ),
      ),
    );
  }

  Future<void> _logout() async {
    await _secure.delete(key: 'carelink_session');
    await _store?.close();
    if (mounted) {
      setState(() {
        _session = null;
        _api = null;
        _store = null;
      });
    }
  }

  Future<void> _renew(BuildContext pageContext) async {
    final current = _session!;
    final api = _api!;
    final user = current['user'] as Map;
    await Navigator.of(pageContext).push(
      MaterialPageRoute<void>(
        builder: (loginContext) => SignInScreen(
          initialServer: api.baseUrl,
          registrationRole: AccountRole.fromApi(user['role'])!,
          allowRegistration: false,
          onSignedIn: (server, data) async {
            if (server != api.baseUrl ||
                data['user']['id'] != user['id'] ||
                data['user']['role'] != user['role']) {
              throw ApiFailure(
                'Sign in to the same CareLink account to reconnect.',
              );
            }
            data['server'] = server;
            await _secure.write(
              key: 'carelink_session',
              value: jsonEncode(data),
            );
            api.token = data['token'];
            if (mounted) setState(() => _session = data);
            if (loginContext.mounted) Navigator.of(loginContext).pop();
          },
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'CareLink',
    debugShowCheckedModeBanner: false,
    theme: AppTheme.light,
    home: _loading
        ? const Scaffold(body: Center(child: CircularProgressIndicator()))
        : _error != null
        ? Scaffold(
            body: SafeArea(
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(_error!, textAlign: TextAlign.center),
                      const SizedBox(height: 20),
                      FilledButton(
                        onPressed: _resetSavedSession,
                        child: const Text('Sign out and start again'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          )
        : _session == null && _showIntro
        ? IntroScreen(onDone: _finishIntro)
        : _session == null
        ? Builder(
            builder: (pageContext) => WelcomeScreen(
              onContinue: (role) => _authenticate(pageContext, true, role),
              onSignIn: () => _authenticate(pageContext, false, AccountRole.patient),
              onWatchIntro: () => setState(() => _showIntro = true),
            ),
          )
        : _store == null
        ? CaregiverHomeScreen(
            key: ValueKey(_session!['user']['id']),
            api: _api!,
            user: Map<String, dynamic>.from(_session!['user']),
            onLogout: _logout,
            onRenew: _renew,
          )
        : Dashboard(
            key: ValueKey(_store!.scope),
            store: _store!,
            user: Map<String, dynamic>.from(_session!['user']),
            onLogout: _logout,
            onRenew: _renew,
            onProfileChanged: _profileChanged,
            firstRun: _newAccount,
          ),
  );
}
