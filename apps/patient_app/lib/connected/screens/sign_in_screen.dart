import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/app_theme.dart';
import '../auth/account_role.dart';
import '../auth/auth_validation.dart';
import '../auth/social_sign_in.dart';
import '../config/app_config.dart';
import '../data/api_client.dart';
import '../widgets/social_sign_in_buttons.dart';

class SignInScreen extends StatefulWidget {
  const SignInScreen({
    super.key,
    required this.onSignedIn,
    this.initialServer,
    this.initialRegister = false,
    this.allowRegistration = true,
    this.registrationRole = AccountRole.patient,
    this.api,
    this.social,
    this.onChangeRole,
    this.roleChosen = false,
  });
  final Future<void> Function(String, Map<String, dynamic>) onSignedIn;
  final String? initialServer;
  final bool initialRegister, allowRegistration;
  final AccountRole registrationRole;
  final ApiClient? api;
  final SocialSignIn? social;

  /// Shown as "Change" beside the chosen role when creating an account.
  final VoidCallback? onChangeRole;

  /// True when the person picked "I take medicines" or "I look after someone"
  /// before signing in. Signing in to an account of the other kind then asks
  /// before continuing.
  final bool roleChosen;
  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _name = TextEditingController();
  final _confirmation = TextEditingController();
  late final ApiClient _api;
  late final SocialSignIn _social;
  late bool _register;
  bool _busy = false, _showPassword = false, _loadingProviders = false;
  Map<String, bool> _providers = {'google': false, 'facebook': false};
  Map<String, String> _fieldErrors = {};
  String? _error;
  bool get _caregiver => widget.registrationRole == AccountRole.caregiver;

  /// Creating a patient account with Google or Facebook ready: the email
  /// form stays folded away until "Sign up with email" is tapped.
  bool _emailOpen = false;
  bool get _socialFirst =>
      _register && !_caregiver && !_emailOpen && (_loadingProviders || _providers.values.any((on) => on));

  @override
  void initState() {
    super.initState();
    _register = widget.allowRegistration && widget.initialRegister;
    _api =
        widget.api ??
        ApiClient(
          (widget.initialServer ?? AppConfig.apiBase).trim().replaceAll(
            RegExp(r'/+$'),
            '',
          ),
        );
    _social = widget.social ?? SocialSignIn(_api);
    if (!_caregiver) {
      _loadingProviders = true;
      _loadProviders();
    }
  }

  Future<void> _loadProviders() async {
    try {
      final available = await _social.providers();
      if (mounted) setState(() => _providers = available);
    } catch (_) {
      // Email sign-in remains available if provider setup is not ready.
    } finally {
      if (mounted) setState(() => _loadingProviders = false);
    }
  }

  @override
  void dispose() {
    for (final controller in [_email, _password, _name, _confirmation]) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> _accept(dynamic result) async {
    if (result is! Map ||
        result['token'] is! String ||
        result['user'] is! Map ||
        result['user']['id'] is! String) {
      throw ApiFailure('Sign-in could not be completed. Please try again.');
    }
    final role = AccountRole.fromApi(result['user']['role']);
    if (role == null) {
      throw ApiFailure('Use the CareLink web portal for this account.');
    }
    final expected = widget.registrationRole;
    if (!_register && (widget.roleChosen || _caregiver) && role != expected) {
      final keep = await _confirmOtherRole(role);
      if (!keep) {
        await _signOutQuietly(result['token'] as String);
        if (mounted) {
          _password.clear();
          setState(() {
            _error = role == AccountRole.caregiver
                ? 'That email belongs to a caregiver account. Sign in with your patient account.'
                : 'That email belongs to a patient account. Sign in with your caregiver account.';
          });
        }
        return;
      }
    }
    await widget.onSignedIn(_api.baseUrl, Map<String, dynamic>.from(result));
    TextInput.finishAutofillContext();
  }

  /// The account is the other kind from the one chosen. Returns true to
  /// continue with it anyway.
  Future<bool> _confirmOtherRole(AccountRole actual) async {
    final caregiver = actual == AccountRole.caregiver;
    final chosen = caregiver ? 'I take medicines' : 'I look after someone';
    final kind = caregiver ? 'caregiver' : 'patient';
    final answer = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (dialog) {
        final text = Theme.of(dialog).textTheme;
        return AlertDialog(
          key: const ValueKey('role-mismatch'),
          icon: Container(
            width: 56,
            height: 56,
            decoration: const BoxDecoration(color: AppTheme.tealSoft, shape: BoxShape.circle),
            child: Icon(
              caregiver ? Icons.volunteer_activism_rounded : Icons.medication_rounded,
              color: AppTheme.tealDark,
              size: 28,
            ),
          ),
          title: Text('This is a $kind account'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'You chose “$chosen”, but this email is signed up as a $kind'
                '${caregiver ? ' (someone who looks after patients)' : ' (someone who takes medicines)'}.',
                style: text.bodyMedium,
              ),
              const SizedBox(height: 10),
              Text(
                'Continue as a $kind, or go back and sign in with your '
                '${caregiver ? 'patient' : 'caregiver'} account.',
                style: text.bodyMedium?.copyWith(color: AppTheme.muted),
              ),
            ],
          ),
          actionsOverflowDirection: VerticalDirection.up,
          actionsOverflowButtonSpacing: 8,
          actions: [
            TextButton(
              key: const ValueKey('role-mismatch-back'),
              onPressed: () => Navigator.pop(dialog, false),
              child: const Text('Use another account'),
            ),
            FilledButton(
              key: const ValueKey('role-mismatch-continue'),
              onPressed: () => Navigator.pop(dialog, true),
              child: Text('Continue as $kind'),
            ),
          ],
        );
      },
    );
    return answer ?? false;
  }

  /// Ends the session the server just opened, so nothing stays signed in.
  Future<void> _signOutQuietly(String token) async {
    final previous = _api.token;
    _api.token = token;
    try {
      await _api.call('POST', '/auth/logout');
    } catch (_) {
      // Best effort: the token is never saved on this phone.
    } finally {
      _api.token = previous;
    }
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _error = null;
      _fieldErrors = {};
    });
    try {
      final result = await _api.call(
        'POST',
        _register ? '/auth/register' : '/auth/login',
        {
          'email': _email.text.trim().toLowerCase(),
          'password': _password.text,
          if (_register) 'name': _name.text.trim(),
          if (_register) 'role': widget.registrationRole.name,
        },
      );
      // A brand-new account goes on to "Add your medicines".
      if (_register && result is Map) result['new_account'] = true;
      await _accept(result);
    } on ApiFailure catch (error) {
      if (mounted) {
        setState(() {
          _fieldErrors = error.fieldErrors;
          _error = error.fieldErrors.isEmpty
              ? error.message
              : 'Please correct the highlighted details.';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Sign-in could not be completed. Please try again.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _socialSubmit(String provider) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await _accept(await _social.signIn(provider));
    } on ApiFailure catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Sign-in could not be completed. Please try again.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  InputDecoration _decoration(String label, IconData icon, String field) =>
      InputDecoration(
        labelText: label,
        prefixIcon: Icon(icon, size: 21),
        filled: true,
        fillColor: Colors.white,
        errorText: _fieldErrors[field],
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(14)),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: Color(0xFFCBD5E1)),
        ),
      );

  void _edited(String field) {
    if (_fieldErrors.containsKey(field)) {
      setState(() => _fieldErrors.remove(field));
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      backgroundColor: Colors.transparent,
      foregroundColor: const Color(0xFF0F172A),
      systemOverlayStyle: const SystemUiOverlayStyle(
        statusBarColor: Colors.transparent,
        statusBarIconBrightness: Brightness.dark,
        statusBarBrightness: Brightness.light,
      ),
      elevation: 0,
      title: Text(_caregiver ? 'Caregiver' : 'CareLink'),
    ),
    body: SafeArea(
      top: false,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 460),
          child: AutofillGroup(
            child: Form(
              key: _form,
              autovalidateMode: AutovalidateMode.onUserInteraction,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
                children: [
                  if (_register && widget.onChangeRole != null) ...[
                    _RoleChip(caregiver: _caregiver, onChange: widget.onChangeRole!),
                    const SizedBox(height: 18),
                  ],
                  Text(
                    _register
                        ? 'Create your account'
                        : (_caregiver ? 'Caregiver sign-in' : 'Welcome back'),
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    _register
                        ? (_caregiver
                              ? 'Use your email. Next, you’ll connect to the person you look after.'
                              : 'One tap with an account you already have, or use your email.')
                        : 'Sign in to see your medicines and updates.',
                    style: const TextStyle(color: Color(0xFF64748B)),
                  ),
                  const SizedBox(height: 18),
                  if (!_caregiver && _register && _emailOpen) ...[
                    Align(
                      alignment: Alignment.centerLeft,
                      child: TextButton.icon(
                        key: const ValueKey('auth-use-social'),
                        onPressed: _busy ? null : () => setState(() => _emailOpen = false),
                        icon: const Icon(Icons.arrow_back_rounded, size: 18),
                        label: const Text('Use Google or Facebook instead'),
                      ),
                    ),
                    const SizedBox(height: 4),
                  ] else if (!_caregiver) ...[
                    SocialSignInButtons(
                      available: _providers,
                      busy: _busy,
                      loading: _loadingProviders,
                      onSelected: _socialSubmit,
                    ),
                    const SizedBox(height: 12),
                    if (_socialFirst)
                      OutlinedButton.icon(
                        key: const ValueKey('auth-use-email'),
                        onPressed: _busy ? null : () => setState(() => _emailOpen = true),
                        style: OutlinedButton.styleFrom(
                          minimumSize: const Size.fromHeight(52),
                          backgroundColor: Colors.white,
                          side: const BorderSide(color: Color(0xFFCBD5E1)),
                        ),
                        icon: const Icon(Icons.mail_outline_rounded),
                        label: const Text('Sign up with email'),
                      )
                    else
                    const Row(
                      children: [
                        Expanded(child: Divider()),
                        Padding(
                          padding: EdgeInsets.symmetric(horizontal: 14),
                          child: Text(
                            'or use email',
                            style: TextStyle(color: Color(0xFF64748B)),
                          ),
                        ),
                        Expanded(child: Divider()),
                      ],
                    ),
                    const SizedBox(height: 12),
                  ],
                  if (!_socialFirst) ...[
                  if (_register) ...[
                    TextFormField(
                      key: const ValueKey('auth-name'),
                      controller: _name,
                      readOnly: _busy,
                      autofillHints: const [AutofillHints.name],
                      textCapitalization: TextCapitalization.words,
                      textInputAction: TextInputAction.next,
                      decoration: _decoration(
                        'Full name',
                        Icons.person_outline,
                        'name',
                      ),
                      validator: AuthValidation.name,
                      onChanged: (_) => _edited('name'),
                    ),
                    const SizedBox(height: 16),
                  ],
                  TextFormField(
                    key: const ValueKey('auth-email'),
                    controller: _email,
                    readOnly: _busy,
                    autofillHints: const [AutofillHints.email],
                    keyboardType: TextInputType.emailAddress,
                    textInputAction: TextInputAction.next,
                    autocorrect: false,
                    decoration: _decoration(
                      'Email address',
                      Icons.mail_outline_rounded,
                      'email',
                    ),
                    validator: AuthValidation.email,
                    onChanged: (_) => _edited('email'),
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    key: const ValueKey('auth-password'),
                    controller: _password,
                    readOnly: _busy,
                    autofillHints: [
                      _register
                          ? AutofillHints.newPassword
                          : AutofillHints.password,
                    ],
                    obscureText: !_showPassword,
                    autocorrect: false,
                    enableSuggestions: false,
                    textInputAction: _register
                        ? TextInputAction.next
                        : TextInputAction.done,
                    decoration:
                        _decoration(
                          'Password',
                          Icons.lock_outline_rounded,
                          'password',
                        ).copyWith(
                          suffixIcon: IconButton(
                            tooltip: _showPassword
                                ? 'Hide password'
                                : 'Show password',
                            onPressed: () =>
                                setState(() => _showPassword = !_showPassword),
                            icon: Icon(
                              _showPassword
                                  ? Icons.visibility_off_outlined
                                  : Icons.visibility_outlined,
                            ),
                          ),
                        ),
                    validator: _register ? AuthValidation.newPassword : AuthValidation.password,
                    onChanged: (_) {
                      _edited('password');
                      if (_register) setState(() {});
                    },
                    onFieldSubmitted: (_) {
                      if (!_register) _submit();
                    },
                  ),
                  if (_register) ...[
                    const SizedBox(height: 10),
                    _PasswordRules(value: _password.text),
                    const SizedBox(height: 14),
                    TextFormField(
                      key: const ValueKey('auth-confirmation'),
                      controller: _confirmation,
                      readOnly: _busy,
                      obscureText: !_showPassword,
                      autocorrect: false,
                      enableSuggestions: false,
                      textInputAction: TextInputAction.done,
                      decoration: _decoration(
                        'Confirm password',
                        Icons.lock_outline_rounded,
                        'confirmation',
                      ),
                      validator: (value) => value == _password.text
                          ? null
                          : 'Passwords do not match.',
                      onFieldSubmitted: (_) => _submit(),
                    ),
                  ],
                  ],
                  const SizedBox(height: 20),
                  if (_error != null) ...[
                    Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFEF2F2),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Text(
                        _error!,
                        style: const TextStyle(color: Color(0xFF991B1B)),
                      ),
                    ),
                    const SizedBox(height: 14),
                  ],
                  if (!_socialFirst)
                  FilledButton(
                    onPressed: _busy ? null : _submit,
                    child: _busy
                        ? const SizedBox(
                            width: 22,
                            height: 22,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : Text(_register ? 'Create account' : 'Sign in'),
                  ),
                  if (_register) ...[
                    const SizedBox(height: 10),
                    const Text(
                      'By continuing you agree to the CareLink privacy policy.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Color(0xFF64748B), fontSize: 12.5),
                    ),
                  ],
                  if (widget.allowRegistration) ...[
                    const SizedBox(height: 16),
                    TextButton(
                      onPressed: _busy
                          ? null
                          : () => setState(() {
                              _register = !_register;
                              _error = null;
                              _fieldErrors = {};
                              _confirmation.clear();
                              _form.currentState?.reset();
                            }),
                      child: Text(
                        _register
                            ? 'Already have an account? Sign in'
                            : 'New to CareLink? Create account',
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

class _RoleChip extends StatelessWidget {
  const _RoleChip({required this.caregiver, required this.onChange});
  final bool caregiver;
  final VoidCallback onChange;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.fromLTRB(10, 8, 4, 8),
    decoration: BoxDecoration(
      color: const Color(0xFFE3F1EF),
      borderRadius: BorderRadius.circular(16),
    ),
    child: Row(
      children: [
        Container(
          width: 38,
          height: 38,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: Colors.white,
            border: Border.all(color: const Color(0xFF115E59), width: 2),
          ),
          child: Icon(
            caregiver ? Icons.volunteer_activism_rounded : Icons.medication_rounded,
            size: 19,
            color: const Color(0xFF115E59),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('You chose', style: TextStyle(fontSize: 12, color: Color(0xFF64748B))),
              Text(
                caregiver ? 'I look after someone' : 'I take medicines',
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
            ],
          ),
        ),
        TextButton(onPressed: onChange, child: const Text('Change')),
      ],
    ),
  );
}

/// Four small rules under the new password. Each dot turns into a green
/// tick as soon as the password meets it.
class _PasswordRules extends StatelessWidget {
  const _PasswordRules({required this.value});
  final String value;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Padding(
      key: const ValueKey('password-rules'),
      padding: const EdgeInsets.symmetric(horizontal: 4),
      child: Wrap(
        spacing: 14,
        runSpacing: 6,
        children: [
          for (final (label, test) in AuthValidation.rules)
            Builder(
              builder: (context) {
                final met = test(value);
                return Semantics(
                  label: '$label: ${met ? 'done' : 'not yet'}',
                  child: ExcludeSemantics(
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        AnimatedContainer(
                          duration: const Duration(milliseconds: 180),
                          width: 16,
                          height: 16,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: met ? const Color(0xFF16A34A) : Colors.transparent,
                            border: Border.all(color: met ? const Color(0xFF16A34A) : const Color(0xFFCBD5E1), width: 2),
                          ),
                          child: met ? const Icon(Icons.check_rounded, size: 11, color: Colors.white) : null,
                        ),
                        const SizedBox(width: 6),
                        Text(
                          label,
                          style: text.bodySmall?.copyWith(
                            color: met ? const Color(0xFF15803D) : const Color(0xFF64748B),
                            fontWeight: met ? FontWeight.w600 : FontWeight.w400,
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
        ],
      ),
    );
  }
}
