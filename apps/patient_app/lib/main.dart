import 'package:flutter/material.dart';
import 'connected/connected_app.dart';
import 'connected/models/privacy_policy.dart';
import 'connected/screens/privacy_policy_screen.dart';

void main() {
  final binding = WidgetsFlutterBinding.ensureInitialized();
  // Health Connect opens CareLink on this route to show why it asks for
  // health data. Show only the privacy policy, not the full app.
  if (binding.platformDispatcher.defaultRouteName == privacyRoute) {
    runApp(const PrivacyPolicyApp());
    return;
  }
  runApp(const ConnectedCareLinkApp());
}
