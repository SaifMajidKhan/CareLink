import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../widgets/carelink_logo.dart';

/// The first-time intro: a short animated splash, then three slides
/// (scan, reminders, family). Shown once; "Watch the intro again" replays it.
class IntroScreen extends StatefulWidget {
  const IntroScreen({super.key, required this.onDone});

  /// Called when the person finishes or skips the intro.
  final VoidCallback onDone;

  @override
  State<IntroScreen> createState() => _IntroScreenState();
}

class _IntroScreenState extends State<IntroScreen> with TickerProviderStateMixin {
  late final _splash = AnimationController(vsync: this, duration: const Duration(milliseconds: 1600));
  late final _slides = [
    for (var i = 0; i < 3; i++) AnimationController(vsync: this, duration: const Duration(milliseconds: 2600)),
  ];
  final _pages = PageController();
  bool _showSlides = false, _still = false, _started = false;
  int _page = 0;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _still = MediaQuery.disableAnimationsOf(context);
    if (_still) {
      _splash.value = 1;
      for (final c in _slides) {
        c.value = 1;
      }
      _showSlides = true;
    } else {
      _splash.forward().whenComplete(_openSlides);
    }
  }

  void _openSlides() {
    if (!mounted || _showSlides) return;
    setState(() => _showSlides = true);
    if (!_still) _slides[0].forward(from: 0);
  }

  void _turned(int page) {
    setState(() => _page = page);
    if (!_still) _slides[page].forward(from: 0);
  }

  void _next() {
    if (_page == 2) {
      widget.onDone();
    } else {
      _pages.nextPage(duration: const Duration(milliseconds: 320), curve: Curves.easeOutCubic);
    }
  }

  @override
  void dispose() {
    _splash.dispose();
    for (final c in _slides) {
      c.dispose();
    }
    _pages.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 350),
      child: _showSlides ? _slidesView(context) : _SplashView(animation: _splash, onTap: _openSlides),
    );
  }

  Widget _slidesView(BuildContext context) {
    final text = Theme.of(context).textTheme;
    const titles = ['Scan your prescription', 'Never miss a dose', 'Your family stays in the loop'];
    const bodies = [
      'Take a photo of the doctor’s slip. CareLink reads the medicines and times for you. You check them, then save.',
      'CareLink reminds you at the right time. One tap on I took it records your dose. Busy? Snooze it for a few minutes.',
      'Connect a son, daughter or carer. They see your doses and get an alert if an important medicine is missed. You choose who sees what.',
    ];
    return Scaffold(
      key: const ValueKey('intro-slides'),
      backgroundColor: AppTheme.background,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Text('${_page + 1} of 3', style: text.labelLarge?.copyWith(color: AppTheme.muted)),
                  const Spacer(),
                  TextButton(
                    key: const ValueKey('intro-skip'),
                    onPressed: widget.onDone,
                    child: const Text('Skip'),
                  ),
                ],
              ),
              Expanded(
                child: PageView.builder(
                  controller: _pages,
                  itemCount: 3,
                  onPageChanged: _turned,
                  itemBuilder: (context, i) => ListView(
                    padding: const EdgeInsets.only(top: 8),
                    children: [
                      Container(
                        height: 330,
                        decoration: BoxDecoration(color: const Color(0xFFE6F2F0), borderRadius: BorderRadius.circular(28)),
                        clipBehavior: Clip.antiAlias,
                        child: ExcludeSemantics(
                          // Drawings keep their size; very large text is capped here.
                          child: MediaQuery.withClampedTextScaling(
                            maxScaleFactor: 1.2,
                            child: AnimatedBuilder(
                            animation: _slides[i],
                            builder: (context, _) => Padding(
                              padding: const EdgeInsets.all(14),
                              // The drawing shrinks to fit any panel size.
                              child: FittedBox(
                                fit: BoxFit.scaleDown,
                                child: SizedBox(
                                  width: 290,
                                  child: switch (i) {
                                    0 => _ScanScene(t: _slides[i].value),
                                    1 => _RemindScene(t: _slides[i].value),
                                    _ => _FamilyScene(t: _slides[i].value),
                                  },
                                ),
                              ),
                            ),
                          ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 26),
                      Semantics(
                        header: true,
                        child: Text(titles[i], style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                      ),
                      const SizedBox(height: 10),
                      Text(bodies[i], style: text.bodyLarge?.copyWith(color: const Color(0xFF45524F), height: 1.45)),
                    ],
                  ),
                ),
              ),
              Row(
                children: [
                  for (var i = 0; i < 3; i++)
                    AnimatedContainer(
                      duration: const Duration(milliseconds: 250),
                      margin: const EdgeInsets.only(right: 6),
                      width: i == _page ? 22 : 8,
                      height: 8,
                      decoration: BoxDecoration(
                        color: i == _page ? AppTheme.tealDark : const Color(0xFFC8D3D1),
                        borderRadius: BorderRadius.circular(4),
                      ),
                    ),
                  const Spacer(),
                  ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 220),
                    child: FilledButton(
                    key: const ValueKey('intro-next'),
                    onPressed: _next,
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(0, 52),
                      padding: const EdgeInsets.symmetric(horizontal: 26),
                      shape: const StadiumBorder(),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Flexible(
                          child: Text(_page == 2 ? 'Get started' : 'Next', maxLines: 1, overflow: TextOverflow.ellipsis),
                        ),
                        const SizedBox(width: 8),
                        const Icon(Icons.arrow_forward_rounded, size: 18),
                      ],
                    ),
                  ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

double _part(double t, double from, double to) =>
    Curves.easeOutCubic.transform(((t - from) / (to - from)).clamp(0.0, 1.0));

/// Teal splash: the heart pulses with ripples, then the name and promise.
class _SplashView extends StatelessWidget {
  const _SplashView({required this.animation, required this.onTap});
  final AnimationController animation;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Scaffold(
    key: const ValueKey('intro-splash'),
    backgroundColor: AppTheme.tealDark,
    body: Semantics(
      button: true,
      label: 'CareLink. Your medicines on time. Your family in the loop. Tap to continue.',
      child: InkWell(
        onTap: onTap,
        child: SizedBox.expand(
          child: ExcludeSemantics(
          child: AnimatedBuilder(
            animation: animation,
            builder: (context, _) {
              final t = animation.value;
              final heart = _part(t, 0, 0.3);
              final name = _part(t, 0.3, 0.5);
              final line = _part(t, 0.45, 0.65);
              return Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  SizedBox(
                    width: 180,
                    height: 180,
                    child: Stack(
                      alignment: Alignment.center,
                      children: [
                        for (final delay in [0.1, 0.35])
                          Builder(
                            builder: (_) {
                              final r = _part(t, delay, delay + 0.5);
                              return Opacity(
                                opacity: (1 - r) * (r > 0 ? 0.5 : 0),
                                child: Container(
                                  width: 92 + 88 * r,
                                  height: 92 + 88 * r,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    border: Border.all(color: Colors.white, width: 2),
                                  ),
                                ),
                              );
                            },
                          ),
                        Transform.scale(
                          scale: 0.6 + 0.4 * heart,
                          child: Opacity(
                            opacity: heart,
                            child: Container(
                              width: 92,
                              height: 92,
                              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(28)),
                              alignment: Alignment.center,
                              // The same heart and pulse as the app icon.
                              child: const CareLinkHeart(size: 58, heart: AppTheme.teal, pulse: Colors.white),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 18),
                  Opacity(
                    opacity: name,
                    child: Transform.translate(
                      offset: Offset(0, 12 * (1 - name)),
                      child: const Text(
                        'CareLink',
                        style: TextStyle(color: Colors.white, fontSize: 34, fontWeight: FontWeight.w800, letterSpacing: -0.6),
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Opacity(
                    opacity: line,
                    child: const Text(
                      'Your medicines on time.\nYour family in the loop.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Color(0xFFD5EEEA), fontSize: 16, height: 1.4),
                    ),
                  ),
                  const SizedBox(height: 40),
                  Container(
                    width: 120,
                    height: 4,
                    alignment: Alignment.centerLeft,
                    decoration: BoxDecoration(color: Colors.white24, borderRadius: BorderRadius.circular(2)),
                    child: FractionallySizedBox(
                      widthFactor: t,
                      child: Container(
                        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(2)),
                      ),
                    ),
                  ),
                ],
              );
            },
          ),
          ),
        ),
      ),
    ),
  );
}

/// Slide 1: a prescription slides up, a scan line passes, medicines appear.
class _ScanScene extends StatelessWidget {
  const _ScanScene({required this.t});
  final double t;

  @override
  Widget build(BuildContext context) {
    final paper = _part(t, 0, 0.2);
    final sweep = ((t - 0.15) / 0.45).clamp(0.0, 1.0);
    Widget line(double w, bool dark) => Container(
      width: w,
      height: 7,
      margin: const EdgeInsets.only(top: 9),
      decoration: BoxDecoration(color: dark ? const Color(0xFFC4D0CE) : const Color(0xFFD9E2E0), borderRadius: BorderRadius.circular(4)),
    );
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Opacity(
          opacity: paper,
          child: Transform.translate(
            offset: Offset(0, 16 * (1 - paper)),
            child: Container(
              width: 190,
              height: 170,
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(14),
                boxShadow: const [BoxShadow(color: Color(0x24115E59), blurRadius: 18, offset: Offset(0, 6))],
              ),
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Rx', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, fontStyle: FontStyle.italic, color: AppTheme.tealDark)),
                      line(140, true),
                      line(110, false),
                      line(150, true),
                      line(90, false),
                      line(128, true),
                    ],
                  ),
                  if (sweep > 0 && sweep < 1)
                    Positioned(
                      left: -16,
                      right: -16,
                      top: -12 + 170 * sweep,
                      child: Container(
                        height: 3,
                        decoration: const BoxDecoration(
                          color: Color(0xFF14B8A6),
                          boxShadow: [BoxShadow(color: Color(0x7314B8A6), blurRadius: 14, spreadRadius: 4)],
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(height: 14),
        for (final (i, label) in const ['Amlodipine 5 mg · morning', 'Metformin 500 mg · twice a day', 'Losartan 50 mg · at night'].indexed)
          Builder(
            builder: (_) {
              final c = _part(t, 0.6 + i * 0.1, 0.72 + i * 0.1);
              return Opacity(
                opacity: c,
                child: Transform.translate(offset: Offset(0, 8 * (1 - c)), child: _Pill(label)),
              );
            },
          ),
      ],
    );
  }
}

class _Pill extends StatelessWidget {
  const _Pill(this.label, {this.icon = Icons.check_rounded, this.color = AppTheme.teal});
  final String label;
  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    width: 250,
    margin: const EdgeInsets.only(top: 6),
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
    decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12)),
    child: Row(
      children: [
        Icon(icon, size: 16, color: color),
        const SizedBox(width: 8),
        Expanded(
          child: Text(label, maxLines: 2, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
        ),
      ],
    ),
  );
}

/// Slide 2: a reminder drops in, then "I took it" turns into "Taken".
class _RemindScene extends StatelessWidget {
  const _RemindScene({required this.t});
  final double t;

  @override
  Widget build(BuildContext context) {
    final drop = _part(t, 0, 0.25);
    final tap = _part(t, 0.45, 0.6);
    final done = t >= 0.6;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Opacity(
          opacity: drop,
          child: Transform.translate(
            offset: Offset(0, -30 * (1 - drop)),
            child: Container(
              width: 280,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(18),
                boxShadow: const [BoxShadow(color: Color(0x1F115E59), blurRadius: 18, offset: Offset(0, 6))],
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 38,
                    height: 38,
                    decoration: BoxDecoration(color: AppTheme.tealDark, borderRadius: BorderRadius.circular(11)),
                    child: const Icon(Icons.notifications_active_rounded, color: Colors.white, size: 21),
                  ),
                  const SizedBox(width: 10),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('CareLink · now', style: TextStyle(fontSize: 11.5, color: AppTheme.muted)),
                        SizedBox(height: 2),
                        Text('Time for Amlodipine 5 mg', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                        Text('1 tablet after breakfast', style: TextStyle(fontSize: 13, color: Color(0xFF45524F))),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(height: 26),
        Stack(
          alignment: Alignment.center,
          children: [
            AnimatedContainer(
              duration: const Duration(milliseconds: 250),
              width: 260,
              height: 52,
              padding: const EdgeInsets.symmetric(horizontal: 12),
              decoration: BoxDecoration(
                color: done ? Colors.white : AppTheme.tealDark,
                borderRadius: BorderRadius.circular(26),
                border: Border.all(color: AppTheme.tealDark, width: 2),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(done ? Icons.check_circle_rounded : Icons.check_rounded, color: done ? AppTheme.tealDark : Colors.white, size: 20),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      done ? 'Taken at 8:02 AM' : 'I took it',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: done ? AppTheme.tealDark : Colors.white),
                    ),
                  ),
                ],
              ),
            ),
            if (tap > 0 && tap < 1)
              Opacity(
                opacity: 1 - tap,
                child: Container(
                  width: 30 + 60 * tap,
                  height: 30 + 60 * tap,
                  decoration: const BoxDecoration(color: Color(0x55FFFFFF), shape: BoxShape.circle),
                ),
              ),
          ],
        ),
      ],
    );
  }
}

/// Slide 3: you and your caregiver, linked; updates and an alert appear.
class _FamilyScene extends StatelessWidget {
  const _FamilyScene({required this.t});
  final double t;

  Widget _person(String label, Color ring, IconData icon, double show) => Opacity(
    opacity: show,
    child: Column(
      children: [
        Container(
          width: 74,
          height: 74,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: const Color(0xFFE2E8F0),
            border: Border.all(color: ring, width: 3),
          ),
          child: Icon(icon, size: 40, color: const Color(0xFF64748B)),
        ),
        const SizedBox(height: 6),
        SizedBox(
          width: 96,
          child: Text(
            label,
            textAlign: TextAlign.center,
            maxLines: 2,
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
          ),
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final a = _part(t, 0, 0.18), b = _part(t, 0.1, 0.28);
    final link = ((t - 0.25) / 0.3).clamp(0.0, 1.0);
    final n1 = _part(t, 0.55, 0.68), n2 = _part(t, 0.7, 0.85);
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            _person('You', AppTheme.tealDark, Icons.person_rounded, a),
            SizedBox(
              width: 60,
              height: 74,
              child: Stack(
                alignment: Alignment.centerLeft,
                children: [
                  Container(height: 2, margin: const EdgeInsets.symmetric(horizontal: 6), color: const Color(0xFFB8D8D3)),
                  if (link > 0)
                    Positioned(
                      left: 6 + 34 * link,
                      child: Container(
                        width: 14,
                        height: 14,
                        decoration: const BoxDecoration(color: AppTheme.teal, shape: BoxShape.circle),
                      ),
                    ),
                ],
              ),
            ),
            _person('Your caregiver', const Color(0xFFD97706), Icons.volunteer_activism_rounded, b),
          ],
        ),
        const SizedBox(height: 22),
        Opacity(
          opacity: n1,
          child: Transform.translate(
            offset: Offset(0, 8 * (1 - n1)),
            child: const _Pill('You took Amlodipine at 8:02 AM', icon: Icons.check_circle_rounded),
          ),
        ),
        Opacity(
          opacity: n2,
          child: Transform.translate(
            offset: Offset(0, 8 * (1 - n2)),
            child: const _Pill(
              'Losartan not taken yet. Your caregiver gets an alert.',
              icon: Icons.notifications_active_rounded,
              color: Color(0xFFD97706),
            ),
          ),
        ),
      ],
    );
  }
}
