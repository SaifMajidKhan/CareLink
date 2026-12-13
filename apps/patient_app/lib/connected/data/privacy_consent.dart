import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'api_client.dart';

/// The privacy-policy version this build asks people to agree to.
/// Must match POLICY_VERSION in backend/app/lifecycle.py. When the policy
/// changes, bump both, and everyone sees the privacy screen again.
const privacyPolicyVersion = '2026-12-13';

/// The choices made on the first-launch privacy screen.
class PrivacyChoice {
  const PrivacyChoice({required this.version, required this.research});
  final String version;

  /// "Help improve CareLink": keep anonymous records for model training.
  final bool research;

  bool get current => version == privacyPolicyVersion;
}

/// Saves privacy choices on the phone and sends them to the server.
///
/// The privacy screen appears before anyone signs in, so the choice is kept
/// on the phone first and sent to the account after sign-in. The server keeps
/// every change as history, which is the proof of what was agreed.
class PrivacyConsent {
  PrivacyConsent._();

  static const _key = 'carelink_privacy_choice';
  static const _storage = FlutterSecureStorage();

  static Future<PrivacyChoice?> read() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return null;
      final data = jsonDecode(raw) as Map<String, dynamic>;
      return PrivacyChoice(version: '${data['version']}', research: data['research'] == true);
    } catch (_) {
      return null;
    }
  }

  static Future<void> save({required bool research, String? userId}) async {
    final data = <String, dynamic>{
      'version': privacyPolicyVersion,
      'research': research,
      if (userId != null) 'synced': userId,
    };
    try {
      await _storage.write(key: _key, value: jsonEncode(data));
    } catch (_) {
      // Asked again next time; nothing is lost.
    }
  }

  static Future<String?> _syncedFor() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return null;
      return (jsonDecode(raw) as Map<String, dynamic>)['synced'] as String?;
    } catch (_) {
      return null;
    }
  }

  /// After signing in: record the agreement on this account.
  ///
  /// If the account already has a research choice (for example made on
  /// another phone), that choice wins and is copied to this phone.
  /// Best-effort: an offline phone tries again at the next sign-in or open.
  static Future<void> sync(ApiClient api, String userId) async {
    final local = await read();
    if (local == null || !local.current) return;
    if (await _syncedFor() == userId) return;
    try {
      final status = await api.call('GET', '/me/consents');
      if (status is! Map) return;
      if (status['needs_terms'] == true) {
        await api.call('POST', '/me/consents', {
          'kind': 'terms',
          'granted': true,
          'policy_version': privacyPolicyVersion,
          'source': 'onboarding',
        });
      }
      var research = local.research;
      if (status['research_set'] == true) {
        research = status['research'] == true;
      } else {
        await api.call('POST', '/me/consents', {
          'kind': 'research',
          'granted': research,
          'policy_version': privacyPolicyVersion,
          'source': 'onboarding',
        });
      }
      await save(research: research, userId: userId);
    } catch (_) {
      // Try again later.
    }
  }

  /// The switch in Profile → Settings. Throws [ApiFailure] if it could not be saved.
  static Future<bool> setResearch(ApiClient api, String userId, bool value) async {
    final status = await api.call('POST', '/me/consents', {
      'kind': 'research',
      'granted': value,
      'policy_version': privacyPolicyVersion,
      'source': 'settings',
    });
    final saved = status is Map ? status['research'] == true : value;
    await save(research: saved, userId: userId);
    return saved;
  }

  /// The account's current choice, falling back to the phone's copy offline.
  static Future<bool> research(ApiClient api) async {
    try {
      final status = await api.call('GET', '/me/consents');
      if (status is Map && status['research_set'] == true) return status['research'] == true;
    } catch (_) {
      // Use the phone's copy.
    }
    return (await read())?.research ?? false;
  }
}
