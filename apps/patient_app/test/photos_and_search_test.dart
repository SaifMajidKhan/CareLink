import 'dart:convert';
import 'dart:typed_data';

import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/data/patient_labels.dart';
import 'package:carelink_patient/connected/screens/caregiver_home_screen.dart';
import 'package:carelink_patient/connected/screens/photo_crop_screen.dart';
import 'package:carelink_patient/connected/widgets/profile_photo.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as img;

/// A 1×1 PNG, so Image.memory has something real to draw.
final png = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==',
);

class PeopleApi extends ApiClient {
  PeopleApi() : super('https://people.example.test');
  final uploads = <String>[];

  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (path == '/connections') {
      Map<String, dynamic> row(String id, String name) =>
          {'id': 'c-$id', 'patient': id, 'patient_name': name, 'caregiver': 'carer-1', 'state': 'active'};
      return [
        row('CL-0000000000001111', 'Amina Khan'),
        row('CL-0000000000002222', 'Amina Khan'),
        row('CL-000000000000BBBB', 'Bilal Ahmed'),
      ];
    }
    if (path == '/me') return {'id': 'carer-1', 'name': 'Sara', 'role': 'caregiver', 'photo': null};
    if (path == '/me/photo' && method == 'PUT') {
      uploads.add('${(body! as Map)['image_base64']}');
      return {'photo': '2026-12-16T09:00:00+00:00'};
    }
    if (path == '/me/photo' && method == 'DELETE') return {'photo': null};
    return <dynamic>[];
  }
}

Future<PeopleApi> openHome(WidgetTester tester) async {
  final api = PeopleApi();
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: CaregiverHomeScreen(
        api: api,
        user: const {'id': 'carer-1', 'name': 'Sara Malik', 'role': 'caregiver'},
        labels: PatientLabels.memory(),
        onLogout: () async {},
        onRenew: (_) async {},
      ),
    ),
  );
  await tester.pumpAndSettle();
  return api;
}

void main() {
  testWidgets('caregivers search their patients by name or Patient ID', (tester) async {
    await openHome(tester);
    final search = find.byKey(const ValueKey('caregiver-search'));
    expect(search, findsOneWidget);
    await tester.enterText(search, 'bil');
    await tester.pumpAndSettle();
    expect(find.text('Bilal Ahmed'), findsOneWidget);
    expect(find.text('Amina Khan'), findsNothing);
    await tester.enterText(search, '2222');
    await tester.pumpAndSettle();
    expect(find.text('Amina Khan'), findsOneWidget);
    await tester.enterText(search, 'nobody here');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('caregiver-search-empty')), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('caregiver-search-clear')));
    await tester.pumpAndSettle();
    expect(find.text('Amina Khan'), findsNWidgets(2));
  });

  testWidgets('Add stays in the top bar once patients are listed', (tester) async {
    await openHome(tester);
    expect(find.byKey(const ValueKey('caregiver-add-top')), findsOneWidget);
    expect(find.text('Add a patient'), findsNothing);
  });

  testWidgets('two patients with the same name show the end of their Patient ID', (tester) async {
    await openHome(tester);
    expect(find.text('Patient ID ends 1111'), findsOneWidget);
    expect(find.text('Patient ID ends 2222'), findsOneWidget);
    expect(find.textContaining('ends BBBB'), findsNothing);
  });

  testWidgets('a profile photo is uploaded small and shown at once', (tester) async {
    final api = PeopleApi();
    String? version;
    var cropped = 0;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: Center(
            child: ProfilePhotoEditor(
              api: api,
              userId: 'carer-1',
              version: null,
              fallback: const Icon(Icons.person, key: ValueKey('no-photo')),
              picker: (_) async => Uint8List.fromList(png),
              cropper: (_, bytes) async {
                cropped++;
                return bytes;
              },
              onChanged: (v) => version = v,
            ),
          ),
        ),
      ),
    );
    expect(find.byKey(const ValueKey('no-photo')), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('photo-change')));
    await tester.pumpAndSettle();
    expect(find.text('Remove photo'), findsNothing);
    await tester.tap(find.byKey(const ValueKey('photo-gallery')));
    await tester.pumpAndSettle();
    expect(cropped, 1);
    expect(api.uploads, [base64Encode(png)]);
    expect(version, isNotNull);
    expect(find.byType(Image), findsOneWidget);
    expect(find.text('Photo updated.'), findsOneWidget);
  });

  testWidgets('without a photo the initials or icon are shown', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: PhotoAvatar(api: null, userId: 'x', version: null, size: 40, fallback: Text('AK')),
      ),
    );
    expect(find.text('AK'), findsOneWidget);
  });

  test('the cropped photo is saved as a small square JPEG', () {
    const side = 16;
    final rgba = Uint8List(side * side * 4);
    for (var i = 0; i < rgba.length; i += 4) {
      rgba[i] = 200;
      rgba[i + 3] = 255;
    }
    final jpeg = encodeProfileJpeg((rgba: rgba, width: side, height: side));
    expect(jpeg.sublist(0, 3), [0xFF, 0xD8, 0xFF]);
    final back = img.decodeJpg(jpeg)!;
    expect([back.width, back.height], [side, side]);
  });

  testWidgets('the crop screen shows the photo in a circle and can be cancelled', (tester) async {
    Uint8List? result = Uint8List(1);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () async => result = await showPhotoCrop(context, Uint8List.fromList(png)),
            child: const Text('open'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    // Decoding the photo happens outside the test clock.
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 200)));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('photo-crop')), findsOneWidget);
    expect(find.byKey(const ValueKey('photo-crop-area')), findsOneWidget);
    expect(find.text('Use photo'), findsOneWidget);
    // The zoom bar starts at the left; + zooms in, − goes back.
    expect(find.byKey(const ValueKey('photo-crop-tip')), findsOneWidget);
    Slider slider() => tester.widget<Slider>(find.byKey(const ValueKey('photo-zoom-slider')));
    expect(slider().value, 1);
    await tester.tap(find.byKey(const ValueKey('photo-zoom-in')));
    await tester.pump();
    expect(slider().value, 1.5);
    await tester.tap(find.byKey(const ValueKey('photo-zoom-out')));
    await tester.pump();
    expect(slider().value, 1);
    await tester.tap(find.byKey(const ValueKey('photo-crop-cancel')));
    await tester.pumpAndSettle();
    expect(result, isNull);
  });
}
