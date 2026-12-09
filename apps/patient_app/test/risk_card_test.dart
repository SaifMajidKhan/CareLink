import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/widgets/risk_card.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class RiskApi extends ApiClient {
  RiskApi(this.answer) : super('https://risk.example.test');
  final Object answer;
  final paths = <String>[];
  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    paths.add(path);
    if (answer is Exception) throw answer as Exception;
    return answer;
  }
}

Map<String, dynamic> estimate(String level, double score, {List<String> factors = const []}) => {
  'status': 'ok',
  'level': level,
  'score': score,
  'percent': (score * 100).round(),
  'flagged': level == 'high',
  'factors': [for (final f in factors) {'text': f}],
  'suggestions': ['Your caregiver can see this and may check in with you.'],
  'disclaimer': 'Experimental estimate from a model trained on simulated data.',
  'model': {
    'algorithm': 'Logistic regression',
    'version': 'synthetic-v1',
    'validation': {'roc_auc': 0.689, 'precision': 0.655, 'recall': 0.299},
  },
};

Future<void> show(WidgetTester tester, RiskApi api, {String? name}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: Scaffold(
        body: ListView(children: [RiskCard(api: api, patientId: 'patient 1', patientName: name)]),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a high estimate shows the level, the reasons and how it works', (tester) async {
    final api = RiskApi(estimate('high', 0.62, factors: ['7 doses reported skipped in the last 14 days']));
    await show(tester, api);
    expect(api.paths.single, '/patients/patient%201/risk');
    expect(find.text('Chance of missing a dose today'), findsOneWidget);
    expect(find.text('Experimental'), findsOneWidget);
    expect(find.text('High'), findsOneWidget);
    expect(find.text('62% estimated chance'), findsOneWidget);
    expect(find.text('7 doses reported skipped in the last 14 days'), findsOneWidget);
    await tester.tap(find.text('How this works'));
    await tester.pumpAndSettle();
    expect(find.textContaining('simulated patient histories'), findsOneWidget);
    expect(find.textContaining('ROC AUC 0.689'), findsOneWidget);
  });

  testWidgets('caregivers see whose estimate it is', (tester) async {
    await show(tester, RiskApi(estimate('low', 0.16)), name: 'Amina');
    expect(find.text('Chance Amina misses a dose today'), findsOneWidget);
    expect(find.text('Low'), findsOneWidget);
    expect(find.text('Why'), findsNothing);
  });

  testWidgets('new patients are told how many more days are needed', (tester) async {
    await show(tester, RiskApi({'status': 'not_enough_data', 'days_needed': 4}));
    expect(find.textContaining('after 4 more days'), findsOneWidget);
  });

  testWidgets('the card hides itself when the server cannot be reached', (tester) async {
    await show(tester, RiskApi(ApiFailure('offline')));
    expect(find.byKey(const ValueKey('risk-card')), findsNothing);
  });
}
