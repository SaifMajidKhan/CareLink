import 'package:carelink_patient/connected/screens/reading_form.dart';
import 'package:carelink_patient/connected/widgets/scan_guide_animation.dart';
import 'package:carelink_patient/connected/widgets/sugar_meter_guide.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

Future<void> show(WidgetTester tester, Widget child, {bool still = false}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      builder: (context, page) => MediaQuery(
        data: MediaQuery.of(context).copyWith(disableAnimations: still),
        child: page!,
      ),
      home: child,
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('the sugar meter lights up and shows the number being typed', (tester) async {
    final api = UiApi();
    await show(tester, ReadingForm(api: api, initialKind: 'glucose'));
    expect(find.byType(SugarMeterGuide), findsOneWidget);
    expect(find.byKey(const ValueKey('sugar-screen')), findsOneWidget);
    expect(find.text('The big number on your sugar meter'), findsOneWidget);

    await tester.showKeyboard(find.byKey(const ValueKey('reading-value')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('sugar-screen-lit')), findsOneWidget);
    expect(find.text('The big number on the screen'), findsOneWidget);

    await tester.enterText(find.byKey(const ValueKey('reading-value')), '118');
    await tester.pumpAndSettle();
    expect(
      find.descendant(of: find.byType(SugarMeterGuide), matching: find.text('118')),
      findsOneWidget,
    );
    expect(find.byKey(const ValueKey('sugar-low')), findsNothing);
    expect(find.byKey(const ValueKey('sugar-high')), findsNothing);

    await tester.tap(find.text('Save reading'));
    await tester.pumpAndSettle();
    final body = api.writes.single.body;
    expect(body['kind'], 'glucose');
    expect(body['value'], 118);
    expect(body['unit'], 'mg/dL');
    expect(body['secondary'], isNull);
  });

  testWidgets('low and very high sugar show a safety message', (tester) async {
    await show(tester, ReadingForm(api: UiApi(), initialKind: 'glucose'));
    await tester.enterText(find.byKey(const ValueKey('reading-value')), '55');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('sugar-low')), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('reading-value')), '350');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('sugar-low')), findsNothing);
    expect(find.byKey(const ValueKey('sugar-high')), findsOneWidget);
  });

  testWidgets('mmol/L readings show the mg/dL value too', (tester) async {
    await show(tester, ReadingForm(api: UiApi(), initialKind: 'glucose'));
    await tester.tap(
      find.descendant(of: find.byKey(const ValueKey('reading-unit')), matching: find.text('mmol/L')),
    );
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('reading-value')), '6.5');
    await tester.pumpAndSettle();
    expect(find.text('= 117 mg/dL'), findsOneWidget);
    // 3.5 mmol/L is 63 mg/dL: low.
    await tester.enterText(find.byKey(const ValueKey('reading-value')), '3.5');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('sugar-low')), findsOneWidget);
  });

  for (final kind in ['blood_pressure', 'glucose']) {
    testWidgets('the $kind form fits one phone screen without scrolling', (tester) async {
      tester.view.physicalSize = const Size(360, 740);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await show(tester, ReadingForm(api: UiApi(), initialKind: kind));
      final field = kind == 'glucose' ? 'reading-value' : 'reading-pulse';
      expect(find.byKey(ValueKey(field)).hitTestable(), findsOneWidget);
      expect(find.text('Measured').hitTestable(), findsOneWidget);
      expect(find.text('Save reading').hitTestable(), findsOneWidget);
    });
  }

  testWidgets('the scan guide walks through the steps once and can replay', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(body: ListView(children: const [ScanGuideAnimation()])),
      ),
    );
    await tester.pump();
    expect(find.byKey(const ValueKey('scan-step-0')), findsOneWidget);
    expect(find.text('1. Put the prescription flat on a table'), findsOneWidget);
    expect(find.byKey(const ValueKey('scan-guide-replay')), findsNothing);

    await tester.pump(const Duration(milliseconds: 1500));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('2. Use good light, with no shadows'), findsOneWidget);

    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('scan-step-4')), findsOneWidget);
    expect(find.text('5. CareLink reads the medicines. You check them.'), findsOneWidget);
    expect(find.text('Metformin 500 mg · twice a day'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('scan-guide-replay')));
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.byKey(const ValueKey('scan-step-0')), findsOneWidget);
    await tester.pumpAndSettle();
  });

  testWidgets('with animations off the scan guide shows every step at once', (tester) async {
    await show(
      tester,
      Scaffold(body: ListView(children: const [ScanGuideAnimation()])),
      still: true,
    );
    for (final (_, label) in ScanGuideAnimation.steps) {
      expect(find.text(label), findsOneWidget);
    }
    expect(find.byKey(const ValueKey('scan-guide-replay')), findsNothing);
  });
}
