import 'package:flutter/material.dart';

/// One short step: an icon and a single line of text.
class GuideStep {
  const GuideStep(this.icon, this.text);
  final IconData icon;
  final String text;
}

/// Phone-specific steps for getting steps and vitals into Health Connect.
class HealthGuide {
  const HealthGuide({
    required this.key,
    required this.phone,
    required this.app,
    required this.steps,
    this.tip,
  });
  final String key, phone, app;
  final List<GuideStep> steps;
  final String? tip;
}

const _carelinkStep = GuideStep(
  Icons.refresh_rounded,
  'Come back to CareLink and tap refresh',
);

const samsungGuide = HealthGuide(
  key: 'samsung',
  phone: 'Samsung',
  app: 'Samsung Health',
  steps: [
    GuideStep(Icons.favorite_rounded, 'Open Samsung Health'),
    GuideStep(Icons.more_vert_rounded, 'Tap ⋮ (top right) → Settings'),
    GuideStep(Icons.link_rounded, 'Tap Health Connect'),
    GuideStep(Icons.toggle_on_rounded, 'Allow Steps, Heart rate, Blood pressure and Glucose'),
    _carelinkStep,
  ],
  tip: 'Still empty? In Samsung Health Settings, turn on “Consent to the processing of health and wellness data”, then restart the phone.',
);

const xiaomiGuide = HealthGuide(
  key: 'xiaomi',
  phone: 'Xiaomi, Redmi or POCO',
  app: 'Mi Fitness',
  steps: [
    GuideStep(Icons.watch_rounded, 'Open Mi Fitness (your band or watch app)'),
    GuideStep(Icons.person_rounded, 'Tap Profile'),
    GuideStep(Icons.share_rounded, 'Tap Third-party data → Health Connect'),
    GuideStep(Icons.toggle_on_rounded, 'Tap Allow all'),
    _carelinkStep,
  ],
  tip: 'Mi Fitness shares what your Xiaomi band or watch records. Keep the band synced with the app.',
);

const transsionGuide = HealthGuide(
  key: 'transsion',
  phone: 'Infinix, Tecno or itel',
  app: 'Health Connect',
  steps: [
    GuideStep(Icons.settings_rounded, 'Open phone Settings and search “Health Connect”'),
    GuideStep(Icons.smartphone_rounded, 'Tap Devices → this phone'),
    GuideStep(Icons.toggle_on_rounded, 'Turn on Steps'),
    _carelinkStep,
  ],
  tip: 'The built-in My Health app may not share with Health Connect. If your phone has no Devices option, add blood pressure and glucose in Profile → Health readings.',
);

const otherGuide = HealthGuide(
  key: 'other',
  phone: 'Other Android phones',
  app: 'Health Connect',
  steps: [
    GuideStep(Icons.settings_rounded, 'Open phone Settings and search “Health Connect”'),
    GuideStep(Icons.smartphone_rounded, 'Tap Devices → this phone → turn on Steps'),
    GuideStep(Icons.apps_rounded, 'Or allow your watch or fitness app under App permissions'),
    _carelinkStep,
  ],
);

const allGuides = [samsungGuide, xiaomiGuide, transsionGuide, otherGuide];

/// Picks the guide for a phone from Android's manufacturer and brand names.
HealthGuide guideFor(String maker) {
  final name = maker.toLowerCase();
  if (name.contains('samsung')) return samsungGuide;
  if (name.contains('xiaomi') || name.contains('redmi') || name.contains('poco')) {
    return xiaomiGuide;
  }
  if (name.contains('infinix') ||
      name.contains('tecno') ||
      name.contains('itel') ||
      name.contains('transsion')) {
    return transsionGuide;
  }
  return otherGuide;
}
