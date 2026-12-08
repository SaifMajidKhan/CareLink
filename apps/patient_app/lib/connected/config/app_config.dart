/// Deployment settings belong to the build, not the patient's sign-in form.
class AppConfig {
  static const apiBase = String.fromEnvironment(
    'CARELINK_API',
    defaultValue: 'https://carelink-api-us.onrender.com',
  );
  /// Public privacy policy: the always-online copy used in the Play Console.
  /// The API serves the same text at '$apiBase/privacy' as a backup.
  static const privacyPolicyUrl =
      'https://carelink-app.blogspot.com/p/carelink-privacy-policy-bodyfont.html';
  static const callbackScheme = 'carelink';
  static const callbackHost = 'auth';
  static const callbackPath = '/callback';
}
