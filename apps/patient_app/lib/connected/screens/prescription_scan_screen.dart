import 'dart:convert';
import 'dart:typed_data';

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../data/api_client.dart';
import '../widgets/scan_guide_animation.dart';
import 'prescription_review_screen.dart';
import 'schedule_form.dart';

/// A photo chosen by the patient, ready to send for reading.
class PrescriptionPhoto {
  const PrescriptionPhoto(this.bytes, this.mimeType);
  final Uint8List bytes;
  final String mimeType;
}

typedef PhotoPicker = Future<PrescriptionPhoto?> Function({required bool camera});

/// Opens the phone's own camera or gallery (used for the gallery, and as a
/// fallback when CareLink's camera cannot start).
Future<PrescriptionPhoto?> pickPrescriptionPhoto({required bool camera}) async {
  final file = await ImagePicker().pickImage(
    source: camera ? ImageSource.camera : ImageSource.gallery,
    preferredCameraDevice: CameraDevice.rear,
    // Large enough for handwriting, small enough to upload quickly.
    maxWidth: 2000,
    maxHeight: 2000,
    imageQuality: 88,
  );
  if (file == null) return null;
  final name = file.name.toLowerCase();
  final mime = name.endsWith('.png')
      ? 'image/png'
      : name.endsWith('.webp')
      ? 'image/webp'
      : 'image/jpeg';
  return PrescriptionPhoto(await file.readAsBytes(), mime);
}

const _dark = Color(0xFF0E1A1A);
const _panel = Color(0xFF172625);
const _frame = Color(0xFF5EEAD4);

/// Scan a prescription: CareLink's own camera with a frame, flash and
/// gallery, like the confirmed design. After the photo: check it, then read.
///
/// Pops with the number of medicines the patient added (or null).
class PrescriptionScanScreen extends StatefulWidget {
  const PrescriptionScanScreen({
    super.key,
    required this.api,
    this.picker = pickPrescriptionPhoto,
    this.liveCamera = true,
  });
  final ApiClient api;
  final PhotoPicker picker;

  /// Use CareLink's camera preview. Off in tests.
  final bool liveCamera;

  @override
  State<PrescriptionScanScreen> createState() => _PrescriptionScanScreenState();
}

class _PrescriptionScanScreenState extends State<PrescriptionScanScreen>
    with WidgetsBindingObserver, SingleTickerProviderStateMixin {
  PrescriptionPhoto? _photo;
  CameraController? _camera;
  FlashMode _flash = FlashMode.off;
  bool _reading = false, _capturing = false, _cameraFailed = false;
  String? _error;
  late final _sweep = AnimationController(vsync: this, duration: const Duration(milliseconds: 2200));

  /// Scans left today and the daily limit, from the server (null if unknown).
  int? _left, _limit;

  bool get _live => _camera?.value.isInitialized == true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _loadQuota();
    if (widget.liveCamera) _startCamera();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _sweep.dispose();
    _camera?.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!widget.liveCamera) return;
    // Free the camera when the app is in the background; start it again after.
    if (state == AppLifecycleState.inactive || state == AppLifecycleState.paused) {
      final camera = _camera;
      _camera = null;
      camera?.dispose();
      _sweep.stop();
      if (mounted) setState(() {});
    } else if (state == AppLifecycleState.resumed && _photo == null && _camera == null) {
      _startCamera();
    }
  }

  Future<void> _startCamera() async {
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) throw StateError('No camera');
      final back = cameras.firstWhere(
        (c) => c.lensDirection == CameraLensDirection.back,
        orElse: () => cameras.first,
      );
      final controller = CameraController(
        back,
        ResolutionPreset.veryHigh,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.jpeg,
      );
      await controller.initialize();
      await controller.setFlashMode(_flash);
      if (!mounted) {
        await controller.dispose();
        return;
      }
      setState(() {
        _camera = controller;
        _cameraFailed = false;
      });
      if (!MediaQuery.disableAnimationsOf(context)) _sweep.repeat(reverse: true);
    } catch (_) {
      // No permission or no camera: the shutter uses the phone camera instead.
      if (mounted) setState(() => _cameraFailed = true);
    }
  }

  Future<void> _loadQuota() async {
    try {
      final quota = await widget.api.call('GET', '/prescriptions/quota');
      if (mounted && quota is Map) {
        setState(() {
          _left = quota['left'] as int?;
          _limit = quota['limit'] as int?;
        });
      }
    } catch (_) {
      // Not essential: the server still enforces the limit.
    }
  }

  Future<void> _shutter() async {
    if (_capturing) return;
    setState(() {
      _error = null;
      _capturing = true;
    });
    try {
      if (_live) {
        final file = await _camera!.takePicture();
        final bytes = await file.readAsBytes();
        _sweep.stop();
        if (mounted) setState(() => _photo = PrescriptionPhoto(bytes, 'image/jpeg'));
      } else {
        final photo = await widget.picker(camera: true);
        if (photo != null && mounted) setState(() => _photo = photo);
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'The camera could not take a photo. Allow camera access for CareLink in Android Settings, or choose a photo from the gallery.',
        );
      }
    } finally {
      if (mounted) setState(() => _capturing = false);
    }
  }

  Future<void> _gallery() async {
    setState(() => _error = null);
    try {
      final photo = await widget.picker(camera: false);
      if (photo != null && mounted) {
        _sweep.stop();
        setState(() => _photo = photo);
      }
    } catch (_) {
      if (mounted) setState(() => _error = 'The photo could not be opened. Please choose another one.');
    }
  }

  Future<void> _toggleFlash() async {
    final next = _flash == FlashMode.off ? FlashMode.torch : FlashMode.off;
    try {
      await _camera?.setFlashMode(next);
      if (mounted) setState(() => _flash = next);
    } catch (_) {
      if (mounted) setState(() => _error = 'This phone’s flash could not be turned on.');
    }
  }

  void _retake() {
    setState(() {
      _photo = null;
      _error = null;
    });
    if (_live && !MediaQuery.disableAnimationsOf(context)) _sweep.repeat(reverse: true);
  }

  Future<void> _manual() async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => ScheduleForm(api: widget.api)),
    );
    if (saved == true && mounted) Navigator.pop(context, 1);
  }

  void _howTo() => showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (sheet) => const SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: ScanGuideAnimation(),
      ),
    ),
  );

  Future<void> _read() async {
    final photo = _photo;
    if (photo == null) return;
    setState(() {
      _reading = true;
      _error = null;
    });
    try {
      final result = await widget.api.call('POST', '/prescriptions/extract', {
        'image_base64': base64Encode(photo.bytes),
        'mime_type': photo.mimeType,
      });
      if (!mounted) return;
      final added = await Navigator.push<int>(
        context,
        MaterialPageRoute(
          builder: (_) => PrescriptionReviewScreen(
            api: widget.api,
            result: Map<String, dynamic>.from(result as Map),
            photo: photo.bytes,
          ),
        ),
      );
      if (mounted && added != null && added > 0) {
        Navigator.pop(context, added);
      } else if (mounted) {
        _loadQuota(); // A scan was used even if nothing was added.
      }
    } on ApiFailure catch (failure) {
      if (mounted) {
        setState(
          () => _error = failure.status == 503
              ? 'Prescription scanning is not set up on the server yet. You can still enter the medicines manually.'
              : failure.message,
        );
      }
      _loadQuota();
    } catch (_) {
      if (mounted) setState(() => _error = 'The prescription could not be read. Please try again.');
    } finally {
      if (mounted) setState(() => _reading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final photo = _photo;
    final text = Theme.of(context).textTheme;
    final white = text.bodyMedium?.copyWith(color: Colors.white);
    return Scaffold(
      backgroundColor: _dark,
      body: SafeArea(
        child: Column(
          children: [
            // Top bar: close, title, scans left, help.
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 4, 8, 4),
              child: Row(
                children: [
                  IconButton(
                    tooltip: 'Close',
                    onPressed: _reading ? null : () => Navigator.maybePop(context),
                    icon: const Icon(Icons.close_rounded, color: Colors.white),
                  ),
                  Expanded(
                    child: Text(
                      photo == null ? 'Scan a prescription' : 'Check the photo',
                      style: text.titleMedium?.copyWith(color: Colors.white, fontWeight: FontWeight.w700),
                    ),
                  ),
                  if (_left != null && _limit != null)
                    Container(
                      key: const ValueKey('scan-quota'),
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                        color: _left == 0 ? const Color(0xFF7F1D1D) : const Color(0xFF23403D),
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(
                        _left == 0 ? 'No scans left today' : '$_left of $_limit scans left today',
                        style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600),
                      ),
                    ),
                  IconButton(
                    tooltip: 'How to scan',
                    onPressed: _howTo,
                    icon: const Icon(Icons.help_outline_rounded, color: Colors.white),
                  ),
                ],
              ),
            ),
            // The frame: live camera, the chosen photo, or a drawn slip.
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 6, 16, 8),
                child: Container(
                  decoration: BoxDecoration(color: _panel, borderRadius: BorderRadius.circular(26)),
                  clipBehavior: Clip.antiAlias,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      if (photo != null)
                        Image.memory(photo.bytes, fit: BoxFit.contain, semanticLabel: 'Prescription photo')
                      else if (_live)
                        FittedBox(
                          fit: BoxFit.cover,
                          clipBehavior: Clip.hardEdge,
                          child: SizedBox(
                            width: _camera!.value.previewSize?.height ?? 1080,
                            height: _camera!.value.previewSize?.width ?? 1920,
                            child: CameraPreview(_camera!),
                          ),
                        )
                      else
                        const _DrawnSlip(),
                      if (photo == null)
                        Padding(
                          padding: const EdgeInsets.all(22),
                          child: AnimatedBuilder(
                            animation: _sweep,
                            builder: (context, _) => CustomPaint(painter: _FramePainter(_live ? _sweep.value : 0.15)),
                          ),
                        ),
                      if (_reading)
                        Container(
                          color: const Color(0xCC0E1A1A),
                          alignment: Alignment.center,
                          padding: const EdgeInsets.all(24),
                          child: Semantics(
                            liveRegion: true,
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const CircularProgressIndicator(color: _frame),
                                const SizedBox(height: 16),
                                Text('Reading the handwriting…', style: text.titleMedium?.copyWith(color: Colors.white)),
                                const SizedBox(height: 4),
                                Text(
                                  'The photo is read twice and compared. This can take up to 30 seconds.',
                                  textAlign: TextAlign.center,
                                  style: text.bodySmall?.copyWith(color: const Color(0xFFB8CFCB)),
                                ),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 24),
              child: Text(
                photo == null
                    ? 'Fit the whole slip inside the frame.\nGood light, no shadow. Urdu or English is fine.'
                    : 'Is every medicine line sharp and inside the photo?',
                textAlign: TextAlign.center,
                style: white?.copyWith(color: const Color(0xFFD5E4E2)),
              ),
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 10, 20, 0),
                child: Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: const Color(0xFF3B1717), borderRadius: BorderRadius.circular(12)),
                  child: Text(_error!, style: text.bodySmall?.copyWith(color: const Color(0xFFFECACA))),
                ),
              ),
            const SizedBox(height: 14),
            if (photo == null)
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  _RoundButton(
                    key: const ValueKey('scan-gallery'),
                    icon: Icons.photo_library_outlined,
                    tooltip: 'Choose a photo from the gallery',
                    onTap: _gallery,
                  ),
                  Semantics(
                    button: true,
                    label: 'Take photo',
                    child: InkResponse(
                      key: const ValueKey('scan-take-photo'),
                      onTap: _capturing ? null : _shutter,
                      radius: 44,
                      child: Container(
                        width: 78,
                        height: 78,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          border: Border.all(color: Colors.white, width: 4),
                        ),
                        padding: const EdgeInsets.all(5),
                        child: Container(
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: _capturing ? Colors.white54 : Colors.white,
                          ),
                        ),
                      ),
                    ),
                  ),
                  _RoundButton(
                    key: const ValueKey('scan-flash'),
                    icon: _flash == FlashMode.off ? Icons.flash_off_rounded : Icons.flash_on_rounded,
                    tooltip: _flash == FlashMode.off ? 'Turn the light on' : 'Turn the light off',
                    onTap: _live ? _toggleFlash : null,
                    active: _flash != FlashMode.off,
                  ),
                ],
              )
            else
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20),
                child: Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: OutlinedButton.icon(
                        key: const ValueKey('scan-retake'),
                        onPressed: _reading ? null : _retake,
                        style: OutlinedButton.styleFrom(
                          foregroundColor: Colors.white,
                          side: const BorderSide(color: Color(0xFF4B6461)),
                          minimumSize: const Size.fromHeight(52),
                          padding: const EdgeInsets.symmetric(horizontal: 12),
                        ),
                        icon: const Icon(Icons.refresh_rounded),
                        // One line always, even with large text: it shrinks instead of wrapping.
                        label: const FittedBox(fit: BoxFit.scaleDown, child: Text('Retake', maxLines: 1)),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      flex: 3,
                      child: FilledButton.icon(
                        key: const ValueKey('scan-read'),
                        onPressed: _reading || _left == 0 ? null : _read,
                        style: FilledButton.styleFrom(
                          backgroundColor: const Color(0xFF14B8A6),
                          foregroundColor: _dark,
                          minimumSize: const Size.fromHeight(52),
                          padding: const EdgeInsets.symmetric(horizontal: 12),
                        ),
                        icon: const Icon(Icons.auto_awesome_outlined),
                        label: FittedBox(
                          fit: BoxFit.scaleDown,
                          child: Text(_reading ? 'Reading…' : 'Read prescription', maxLines: 1),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            TextButton(
              key: const ValueKey('scan-manual'),
              onPressed: _reading ? null : _manual,
              child: const Text('Enter the medicines manually', style: TextStyle(color: _frame)),
            ),
            if (_cameraFailed && photo == null)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Text(
                  'The shutter opens your phone’s camera.',
                  style: text.bodySmall?.copyWith(color: const Color(0xFF9FB6B3)),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({super.key, required this.icon, required this.tooltip, this.onTap, this.active = false});
  final IconData icon;
  final String tooltip;
  final VoidCallback? onTap;
  final bool active;

  @override
  Widget build(BuildContext context) => IconButton(
    tooltip: tooltip,
    onPressed: onTap,
    style: IconButton.styleFrom(
      backgroundColor: active ? const Color(0xFFFDE68A) : const Color(0xFF23403D),
      foregroundColor: active ? _dark : Colors.white,
      disabledBackgroundColor: const Color(0xFF1C2E2C),
      disabledForegroundColor: const Color(0xFF4B6461),
      minimumSize: const Size(54, 54),
    ),
    icon: Icon(icon),
  );
}

/// The camera frame: four glowing corners and a moving scan line.
class _FramePainter extends CustomPainter {
  _FramePainter(this.t);
  final double t;

  @override
  void paint(Canvas canvas, Size size) {
    final corner = Paint()
      ..color = _frame
      ..strokeWidth = 4
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;
    const l = 30.0;
    final w = size.width, h = size.height;
    for (final (x, y, dx, dy) in [(0.0, 0.0, 1.0, 1.0), (w, 0.0, -1.0, 1.0), (0.0, h, 1.0, -1.0), (w, h, -1.0, -1.0)]) {
      canvas.drawLine(Offset(x, y), Offset(x + l * dx, y), corner);
      canvas.drawLine(Offset(x, y), Offset(x, y + l * dy), corner);
    }
    final y = 8 + (h - 16) * t;
    canvas.drawLine(
      Offset(10, y),
      Offset(w - 10, y),
      Paint()
        ..color = _frame.withValues(alpha: 0.45)
        ..strokeWidth = 10
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 8),
    );
    canvas.drawLine(
      Offset(10, y),
      Offset(w - 10, y),
      Paint()
        ..color = _frame
        ..strokeWidth = 2.5,
    );
  }

  @override
  bool shouldRepaint(covariant _FramePainter old) => old.t != t;
}

/// Shown while the camera starts, or when it cannot be used.
class _DrawnSlip extends StatelessWidget {
  const _DrawnSlip();

  @override
  Widget build(BuildContext context) {
    Widget line(double w, bool dark) => Container(
      width: w,
      height: 8,
      margin: const EdgeInsets.only(top: 12),
      decoration: BoxDecoration(
        color: dark ? const Color(0xFF8FA3A8) : const Color(0xFFB7C4C8),
        borderRadius: BorderRadius.circular(4),
      ),
    );
    return ExcludeSemantics(
      child: Center(
        child: Transform.rotate(
          angle: -0.03,
          child: Container(
            width: 190,
            height: 240,
            padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
            decoration: BoxDecoration(color: const Color(0xFFE5E7EB), borderRadius: BorderRadius.circular(8)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Rx', style: TextStyle(fontSize: 26, fontStyle: FontStyle.italic, fontWeight: FontWeight.w700, color: Color(0xFF5B6B72))),
                line(140, true),
                line(110, false),
                line(150, true),
                line(90, false),
                line(126, true),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
