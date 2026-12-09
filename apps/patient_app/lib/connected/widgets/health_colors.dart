import 'package:flutter/material.dart';

/// One colour per health type, used everywhere: the Today tile, the health
/// card and that type's own screen all match.
class HealthColor {
  const HealthColor(this.main, this.tint);
  final Color main, tint;
}

class HealthColors {
  static const medicine = HealthColor(Color(0xFF115E59), Color(0xFFE3F1EF));
  static const pressure = HealthColor(Color(0xFFB42318), Color(0xFFFDECEC));
  static const sugar = HealthColor(Color(0xFFB45309), Color(0xFFFFF4DF));
  static const steps = HealthColor(Color(0xFF1D4ED8), Color(0xFFEAF0FB));
  static const heart = HealthColor(Color(0xFFBE185D), Color(0xFFFCE7F3));
  static const reports = HealthColor(Color(0xFF475569), Color(0xFFEEF2F6));
}
