import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:flutter_interface/core/theme.dart';

/// Asks for a number between [min] and [max]; null when cancelled. A wrong value is explained in the dialog.
Future<double?> showAmountDialog(
  BuildContext context, {
  required String title,
  required String text,
  required String unit,
  required String initial,
  required String confirm,
  required double min,
  required double max,
}) {
  return showDialog<double>(
    context: context,
    builder: (_) =>
        _AmountDialog(title: title, text: text, unit: unit, initial: initial, confirm: confirm, min: min, max: max),
  );
}

class _AmountDialog extends StatefulWidget {
  final String title;
  final String text;
  final String unit;
  final String initial;
  final String confirm;
  final double min;
  final double max;

  const _AmountDialog({
    required this.title,
    required this.text,
    required this.unit,
    required this.initial,
    required this.confirm,
    required this.min,
    required this.max,
  });

  @override
  State<_AmountDialog> createState() => _AmountDialogState();
}

class _AmountDialogState extends State<_AmountDialog> {
  late final TextEditingController _controller = TextEditingController(text: widget.initial);
  String? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    final value = double.tryParse(_controller.text.trim().replaceAll(',', '.'));
    if (value == null || !(value >= widget.min && value <= widget.max)) {
      setState(() => _error = 'Între ${_plain(widget.min)} și ${_plain(widget.max)} ${widget.unit}');
      return;
    }
    Navigator.pop(context, value);
  }

  String _plain(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : '$v'.replaceAll('.', ',');

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      scrollable: true,
      backgroundColor: AppColors.surface,
      title: Text(widget.title, style: GoogleFonts.inter(color: Colors.white, fontSize: 18)),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(widget.text, style: GoogleFonts.inter(color: Colors.white70, fontSize: 13)),
          const SizedBox(height: 16),
          TextField(
            controller: _controller,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            style: GoogleFonts.inter(color: Colors.white),
            onSubmitted: (_) => _submit(),
            decoration: InputDecoration(
              suffixText: widget.unit,
              suffixStyle: GoogleFonts.inter(color: Colors.white54),
              errorText: _error,
              filled: true,
              fillColor: Colors.white.withValues(alpha: 0.05),
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(8), borderSide: BorderSide.none),
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text('Anulează', style: GoogleFonts.inter(color: Colors.white54)),
        ),
        TextButton(
          onPressed: _submit,
          child: Text(widget.confirm, style: GoogleFonts.inter(color: AppColors.tradingAccent)),
        ),
      ],
    );
  }
}
