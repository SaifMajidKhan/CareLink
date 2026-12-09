/// Keep these limits in sync with the backend's Credentials and Registration.
class AuthValidation {
  static String? name(String? value) {
    final text = (value ?? '').trim();
    if (text.isEmpty) return 'Enter your name.';
    if (text.runes.length > 80) return 'Use 80 characters or fewer.';
    return null;
  }

  static String? email(String? value) {
    final text = (value ?? '').trim();
    if (text.isEmpty) return 'Enter your email address.';
    if (text.length > 254 ||
        !RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(text)) {
      return 'Enter a valid email address.';
    }
    return null;
  }

  static String? password(String? value) {
    final length = (value ?? '').runes.length;
    if (length < 10) return 'Use at least 10 characters.';
    if (length > 128) return 'Use 128 characters or fewer.';
    return null;
  }

  /// The rules a NEW password must meet, in the order shown on screen.
  static final rules = <(String, bool Function(String))>[
    ('At least 10 characters', (v) => v.runes.length >= 10),
    ('A capital letter (A–Z)', (v) => RegExp(r'[A-Z]').hasMatch(v)),
    ('A number (0–9)', (v) => RegExp(r'[0-9]').hasMatch(v)),
    ('A special character (! @ # \$ …)', (v) => RegExp(r'[^A-Za-z0-9\s]').hasMatch(v)),
  ];

  /// For creating an account. Signing in still accepts older passwords.
  static String? newPassword(String? value) {
    final text = value ?? '';
    final basic = password(text);
    if (basic != null) return basic;
    if (!rules[1].$2(text)) return 'Add a capital letter.';
    if (!rules[2].$2(text)) return 'Add a number.';
    if (!rules[3].$2(text)) return 'Add a special character, like ! or @.';
    return null;
  }
}
