import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:image/image.dart' as img;

/// Width and height of a saved profile photo, in pixels.
const profilePhotoSize = 384;

/// Encodes square RGBA pixels as a JPEG (about 20–40 KB at 384 × 384).
/// Runs in a background isolate through [compute].
Uint8List encodeProfileJpeg(({Uint8List rgba, int width, int height}) input) {
  final image = img.Image.fromBytes(
    width: input.width,
    height: input.height,
    bytes: input.rgba.buffer,
    bytesOffset: input.rgba.offsetInBytes,
    numChannels: 4,
    order: img.ChannelOrder.rgba,
  );
  return img.encodeJpg(image, quality: 82);
}

/// Opens the crop screen. Returns the cropped JPEG, or null when cancelled.
Future<Uint8List?> showPhotoCrop(BuildContext context, Uint8List bytes) => Navigator.push<Uint8List>(
  context,
  MaterialPageRoute(fullscreenDialog: true, builder: (_) => PhotoCropScreen(bytes: bytes)),
);

/// Pinch to zoom and drag to place the face inside the circle, then save a
/// small square photo. The circle shows how the photo appears in the app.
class PhotoCropScreen extends StatefulWidget {
  const PhotoCropScreen({super.key, required this.bytes});
  final Uint8List bytes;

  @override
  State<PhotoCropScreen> createState() => _PhotoCropScreenState();
}

class _PhotoCropScreenState extends State<PhotoCropScreen> {
  final _boundary = GlobalKey();
  final _transform = TransformationController();
  Size? _image;
  double? _side;

  /// 1 = no zoom (the slider at the left), up to [_maxZoom].
  double _zoom = 1;
  static const _maxZoom = 6.0;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _decode();
  }

  @override
  void dispose() {
    _transform.dispose();
    super.dispose();
  }

  Future<void> _decode() async {
    try {
      final image = await decodeImageFromList(widget.bytes);
      final size = Size(image.width.toDouble(), image.height.toDouble());
      image.dispose();
      if (mounted) setState(() => _image = size);
    } catch (_) {
      if (mounted) setState(() => _error = 'This photo could not be opened. Please choose another.');
    }
  }

  /// The photo's size on screen: just large enough to fill the square.
  Size _cover(Size image, double side) {
    final scale = side / math.min(image.width, image.height);
    return Size(image.width * scale, image.height * scale);
  }

  /// Zoom to [zoom] around the middle of the square, keeping the photo
  /// covering the whole square. Used by the − / + buttons and the slider.
  void _zoomTo(double zoom) {
    final side = _side, image = _image;
    if (side == null || image == null) return;
    final next = zoom.clamp(1.0, _maxZoom);
    final child = _cover(image, side);
    final m = _transform.value;
    final scale = m.getMaxScaleOnAxis();
    final dx = m.getTranslation().x, dy = m.getTranslation().y;
    // The point of the photo now in the middle stays in the middle.
    final px = (side / 2 - dx) / scale, py = (side / 2 - dy) / scale;
    final nx = (side / 2 - px * next).clamp(side - child.width * next, 0.0);
    final ny = (side / 2 - py * next).clamp(side - child.height * next, 0.0);
    _transform.value = Matrix4.identity()
      ..setEntry(0, 0, next)
      ..setEntry(1, 1, next)
      ..setEntry(0, 3, nx)
      ..setEntry(1, 3, ny);
    setState(() => _zoom = next);
  }

  void _followGesture() {
    final zoom = _transform.value.getMaxScaleOnAxis().clamp(1.0, _maxZoom);
    if ((zoom - _zoom).abs() > 0.001) setState(() => _zoom = zoom);
  }

  /// Start with the photo centred in the square.
  void _centre(Size child, double side) {
    _side = side;
    _zoom = 1;
    final start = Matrix4.translationValues(-(child.width - side) / 2, -(child.height - side) / 2, 0);
    if (_transform.value == Matrix4.identity()) {
      _transform.value = start;
    } else {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _transform.value = start;
      });
    }
  }

  Future<void> _use() async {
    final side = _side;
    final boundary = _boundary.currentContext?.findRenderObject();
    if (side == null || boundary is! RenderRepaintBoundary) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final image = await boundary.toImage(pixelRatio: profilePhotoSize / side);
      final data = await image.toByteData(format: ui.ImageByteFormat.rawRgba);
      final width = image.width, height = image.height;
      image.dispose();
      if (data == null) throw StateError('No pixels');
      final rgba = data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
      final jpeg = await compute(encodeProfileJpeg, (rgba: rgba, width: width, height: height));
      if (mounted) Navigator.pop(context, jpeg);
    } catch (_) {
      if (mounted) {
        setState(() {
          _busy = false;
          _error = 'The photo could not be prepared. Please try again.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      key: const ValueKey('photo-crop'),
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        iconTheme: const IconThemeData(color: Colors.white),
        title: Text(
          'Move and zoom',
          style: text.titleLarge?.copyWith(color: Colors.white, fontWeight: FontWeight.w600),
        ),
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: LayoutBuilder(
                builder: (context, box) {
                  final side = math.min(box.maxWidth, box.maxHeight) - 32;
                  final image = _image;
                  if (image == null || side <= 0) {
                    return Center(
                      child: _error == null
                          ? const CircularProgressIndicator(color: Colors.white)
                          : const Icon(Icons.broken_image_outlined, color: Colors.white54, size: 48),
                    );
                  }
                  final child = _cover(image, side);
                  if (_side != side) _centre(child, side);
                  return Center(
                    child: SizedBox.square(
                      dimension: side,
                      child: Stack(
                        children: [
                          RepaintBoundary(
                            key: _boundary,
                            child: ClipRect(
                              child: ColoredBox(
                                color: Colors.white,
                                child: InteractiveViewer(
                                  key: const ValueKey('photo-crop-area'),
                                  transformationController: _transform,
                                  constrained: false,
                                  minScale: 1,
                                  maxScale: _maxZoom,
                                  onInteractionUpdate: (_) => _followGesture(),
                                  onInteractionEnd: (_) => _followGesture(),
                                  boundaryMargin: EdgeInsets.zero,
                                  child: SizedBox(
                                    width: child.width,
                                    height: child.height,
                                    child: Image.memory(widget.bytes, fit: BoxFit.fill, gaplessPlayback: true),
                                  ),
                                ),
                              ),
                            ),
                          ),
                          const Positioned.fill(child: IgnorePointer(child: CustomPaint(painter: _CircleMask()))),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(24, 10, 24, 2),
              child: _error != null
                  ? Text(
                      _error!,
                      textAlign: TextAlign.center,
                      style: text.bodyMedium?.copyWith(color: const Color(0xFFFCA5A5)),
                    )
                  : Row(
                      key: const ValueKey('photo-crop-tip'),
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.info_outline_rounded, size: 16, color: Colors.white70),
                        const SizedBox(width: 6),
                        Flexible(
                          child: Text(
                            'Slide to zoom in on your face. Drag the photo to move it.',
                            textAlign: TextAlign.center,
                            style: text.bodySmall?.copyWith(color: Colors.white70),
                          ),
                        ),
                      ],
                    ),
            ),
            Center(
              // A short zoom bar, not the full width of the screen.
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 280),
                child: Row(
                children: [
                  IconButton(
                    key: const ValueKey('photo-zoom-out'),
                    tooltip: 'Zoom out',
                    color: Colors.white,
                    disabledColor: Colors.white24,
                    onPressed: _image == null || _zoom <= 1 ? null : () => _zoomTo(_zoom - 0.5),
                    icon: const Icon(Icons.remove_circle_outline_rounded),
                  ),
                  Expanded(
                    child: SliderTheme(
                      data: SliderTheme.of(context).copyWith(
                        activeTrackColor: Colors.white,
                        inactiveTrackColor: Colors.white24,
                        thumbColor: Colors.white,
                        overlayColor: Colors.white12,
                      ),
                      child: Slider(
                        key: const ValueKey('photo-zoom-slider'),
                        semanticFormatterCallback: (v) => 'Zoom ${v.toStringAsFixed(1)} times',
                        min: 1,
                        max: _maxZoom,
                        value: _zoom.clamp(1.0, _maxZoom),
                        onChanged: _image == null ? null : _zoomTo,
                      ),
                    ),
                  ),
                  IconButton(
                    key: const ValueKey('photo-zoom-in'),
                    tooltip: 'Zoom in',
                    color: Colors.white,
                    disabledColor: Colors.white24,
                    onPressed: _image == null || _zoom >= _maxZoom ? null : () => _zoomTo(_zoom + 0.5),
                    icon: const Icon(Icons.add_circle_outline_rounded),
                  ),
                ],
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
              child: Row(
                children: [
                  Expanded(
                    child: OutlinedButton(
                      key: const ValueKey('photo-crop-cancel'),
                      style: OutlinedButton.styleFrom(
                        foregroundColor: Colors.white,
                        side: const BorderSide(color: Colors.white38),
                        minimumSize: const Size.fromHeight(50),
                      ),
                      onPressed: _busy ? null : () => Navigator.pop(context),
                      child: const Text('Cancel'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: FilledButton(
                      key: const ValueKey('photo-crop-use'),
                      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                      onPressed: _busy || _image == null ? null : _use,
                      child: Text(_busy ? 'Saving…' : 'Use photo'),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Darkens everything outside the circle and draws a thin white ring.
class _CircleMask extends CustomPainter {
  const _CircleMask();

  @override
  void paint(Canvas canvas, Size size) {
    final circle = Rect.fromCircle(center: size.center(Offset.zero), radius: size.shortestSide / 2 - 1);
    final shade = Path()
      ..fillType = PathFillType.evenOdd
      ..addRect(Offset.zero & size)
      ..addOval(circle);
    canvas.drawPath(shade, Paint()..color = const Color(0x99000000));
    canvas.drawOval(
      circle,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..color = Colors.white,
    );
  }

  @override
  bool shouldRepaint(_CircleMask old) => false;
}
