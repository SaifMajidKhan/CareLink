import 'package:flutter/material.dart';

import 'carelink_logo.dart';

class CareLinkBrand extends StatelessWidget {
  const CareLinkBrand({super.key, this.compact = false});
  final bool compact;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      CareLinkMark(size: compact ? 42 : 54),
      const SizedBox(width: 12),
      Flexible(
        child: FittedBox(
          fit: BoxFit.scaleDown,
          alignment: Alignment.centerLeft,
          child: Text(
            'CareLink',
            style: TextStyle(
              color: const Color(0xFF0F172A),
              fontSize: compact ? 23 : 30,
              fontWeight: FontWeight.w700,
              letterSpacing: -0.6,
            ),
          ),
        ),
      ),
    ],
  );
}
