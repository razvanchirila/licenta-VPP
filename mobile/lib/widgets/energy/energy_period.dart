import 'dart:math' as math;

import 'package:intl/intl.dart';

const List<String> weekdaysRo = ['Lun', 'Mar', 'Mie', 'Joi', 'Vin', 'Sâm', 'Dum'];

class EnergyPeriod {
  EnergyPeriod._();

  static const String day = 'day';
  static const String week = 'week';
  static const String month = 'month';

  /// For months the day of month is clamped so 31 Jan -> 28 Feb instead of overflowing.
  static DateTime shift(DateTime base, String period, int direction) {
    switch (period) {
      case day:
        // not Duration(days: 1): the days when the clock changes have 23 or 25 hours
        return DateTime(base.year, base.month, base.day + direction);
      case week:
        return DateTime(base.year, base.month, base.day + direction * 7);
      case month:
        final firstOfTarget = DateTime(base.year, base.month + direction, 1);
        final lastDay = DateTime(firstOfTarget.year, firstOfTarget.month + 1, 0).day;
        return DateTime(firstOfTarget.year, firstOfTarget.month, math.min(base.day, lastDay));
      default:
        return base;
    }
  }

  static String label(DateTime? date, String period) {
    if (date == null) return 'Ziua simulată';
    switch (period) {
      case week:
        final weekStart = DateTime(date.year, date.month, date.day - date.weekday + 1);
        final weekEnd = DateTime(weekStart.year, weekStart.month, weekStart.day + 6);
        return '${DateFormat('dd/MM').format(weekStart)} - ${DateFormat('dd/MM').format(weekEnd)}';
      case month:
        return DateFormat('MM/yyyy').format(date);
      default:
        return DateFormat('dd/MM/yyyy').format(date);
    }
  }

  static String axisLabel(DateTime time, String period) {
    switch (period) {
      case week:
        return weekdaysRo[time.weekday - 1];
      case month:
        return DateFormat('dd').format(time);
      default:
        return DateFormat('HH:mm').format(time);
    }
  }

  /// Romanian adjectives agree with the noun: "Producție zilnică" but "Consum zilnic".
  static String adjective(String period, {bool feminine = true}) {
    final String base;
    switch (period) {
      case week:
        base = 'săptămânal';
      case month:
        base = 'lunar';
      default:
        base = 'zilnic';
    }
    return feminine ? '$baseă' : base;
  }
}
