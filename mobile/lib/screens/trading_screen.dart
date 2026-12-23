import 'dart:async';

import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:flutter_interface/core/async_value.dart';
import 'package:flutter_interface/core/theme.dart';
import 'package:flutter_interface/models/sim_prices.dart';
import 'package:flutter_interface/models/trading.dart';
import 'package:flutter_interface/services/api_client.dart';
import 'package:flutter_interface/services/user_api_service.dart';
import 'package:flutter_interface/widgets/common/async_body.dart';
import 'package:flutter_interface/widgets/common/screen_header.dart';
import 'package:flutter_interface/widgets/price_chart_widget.dart';
import 'package:flutter_interface/widgets/trading/history_tab.dart';
import 'package:flutter_interface/widgets/trading/trading_data.dart';
import 'package:flutter_interface/widgets/trading/trading_settings_tab.dart';
import 'package:flutter_interface/widgets/trading/amount_dialog.dart';
import 'package:flutter_interface/widgets/trading/wallet_tab.dart';

class TradingScreen extends StatefulWidget {
  const TradingScreen({super.key});

  @override
  State<TradingScreen> createState() => _TradingScreenState();
}

class _TradingScreenState extends State<TradingScreen>
    with SingleTickerProviderStateMixin, AsyncLoader<TradingData, TradingScreen> {
  static const Color _accent = AppColors.tradingAccent;

  late TabController _tabController;

  /// The price curve is loaded separately: it is optional for the other tabs.
  SimPrices? _prices;
  PriceSeries _series = PriceSeries.import;
  bool _isPriceLoading = false;
  String? _priceError;
  Timer? _priceTimer;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this);
    _loadTradingData();
    _loadPrices();
    _priceTimer = Timer.periodic(const Duration(seconds: 5), (_) => _refreshPrices());
  }

  @override
  void dispose() {
    _priceTimer?.cancel();
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _loadTradingData() => load(() async {
        final results = await Future.wait<Object?>([
          userApiService.getTradingPreferences(),
          userApiService.getWallet(),
          userApiService.getTradingStats(),
          userApiService.getTradingHistory(limit: 30),
          userApiService.getWalletTransactions(limit: 30),
          _fetchConfigOrNull(),
        ]);
        return TradingData(
          prefs: results[0] as TradingPrefs,
          wallet: results[1] as Wallet,
          stats: results[2] as TradingStats,
          history: results[3] as List<Trade>,
          walletTransactions: results[4] as List<WalletTx>,
          config: results[5] as SimConfig?,
        );
      }, keepPrevious: true);

  Future<SimConfig?> _fetchConfigOrNull() async {
    try {
      return await userApiService.getSimConfig();
    } catch (_) {
      return null;
    }
  }

  Future<void> _loadPrices() async {
    setState(() {
      _isPriceLoading = true;
      _priceError = null;
    });
    try {
      final prices = await userApiService.getSimPrices();
      if (!mounted) return;
      setState(() {
        _prices = prices;
        _isPriceLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _priceError = ApiException.from(e).message;
        _isPriceLoading = false;
      });
    }
  }

  /// Follows the simulated clock without a spinner; an error leaves the last curve on screen.
  Future<void> _refreshPrices() async {
    if (_isPriceLoading || _prices == null) return;
    try {
      final prices = await userApiService.getSimPrices();
      if (mounted) setState(() => _prices = prices);
    } catch (_) {}
  }

  void _showSnackBar(String message, {bool isError = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
          content: Semantics(container: true, identifier: 'snackbar', child: Text(message)),
          backgroundColor: isError ? Colors.red : Colors.green),
    );
  }

  Future<void> _transferToVpp(Wallet wallet) async {
    final rate = wallet.vppBaseRateLeiKwh.toStringAsFixed(2);
    final value = await showAmountDialog(
      context,
      title: 'Transferă energie în rezerva VPP',
      text: 'Energia se mută din bateria ta în rezerva VPP și operatorul te plătește cu $rate lei/kWh.',
      unit: 'kWh',
      initial: '1.0',
      confirm: 'Transferă',
      min: 0.01,
      max: 1000,
    );
    if (value == null || !mounted) return;
    try {
      final result = await userApiService.transferToVpp(value);
      if (!mounted) return;
      _showSnackBar(
        'Transferat ${result.energyTransferredKwh.toStringAsFixed(2)} kWh, '
        'încasat ${result.paymentLei.toStringAsFixed(2)} lei',
      );
      _loadTradingData();
    } on ApiException catch (e) {
      _showSnackBar(e.message, isError: true);
    }
  }

  Future<void> _topUpWallet() async {
    final value = await showAmountDialog(
      context,
      title: 'Alimentează portofelul',
      text: 'Portofelul plătește energia cumpărată de la vecini. La începutul fiecărei luni simulate, '
          'un sold mai mic decât cel inițial e completat automat.',
      unit: 'lei',
      initial: '50',
      confirm: 'Alimentează',
      min: 1,
      max: 1000,
    );
    if (value == null || !mounted) return;
    try {
      await userApiService.topUpWallet(value);
      _showSnackBar('Portofel alimentat cu ${value.toStringAsFixed(2)} lei');
      if (mounted) _loadTradingData();
    } on ApiException catch (e) {
      _showSnackBar(e.message, isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        backgroundColor: AppColors.surface,
        leading: const BackNavButton(),
        title: Text('Trading P2P', style: GoogleFonts.inter(color: Colors.white)),
        bottom: TabBar(
          controller: _tabController,
          indicatorColor: Colors.white,
          labelColor: Colors.white,
          unselectedLabelColor: Colors.white38,
          isScrollable: false,
          indicatorWeight: 3,
          indicatorSize: TabBarIndicatorSize.tab,
          labelStyle: GoogleFonts.inter(fontWeight: FontWeight.w600, fontSize: 12),
          unselectedLabelStyle: GoogleFonts.inter(fontWeight: FontWeight.w400, fontSize: 12),
          tabs: [
            _tab('trading-tab-price', 'Preț', Icons.show_chart),
            _tab('trading-tab-wallet', 'Portofel', Icons.account_balance_wallet),
            _tab('trading-tab-history', 'Istoric', Icons.history),
            _tab('trading-tab-settings', 'Setări', Icons.settings),
          ],
        ),
      ),
      body: SafeArea(
          top: false,
          child: AsyncBody<TradingData>(
            value: state,
            onRetry: _loadTradingData,
            accent: _accent,
            builder: (data) => TabBarView(
              controller: _tabController,
              children: [
                _buildPriceChartTab(),
                WalletTab(
                  wallet: data.wallet,
                  stats: data.stats,
                  transactions: data.walletTransactions,
                  onRefresh: _loadTradingData,
                  onTransfer: () => _transferToVpp(data.wallet),
                  onTopUp: _topUpWallet,
                ),
                HistoryTab(trades: data.history, onRefresh: _loadTradingData),
                TradingSettingsTab(prefs: data.prefs, config: data.config, onMessage: _showSnackBar),
              ],
            ),
          )),
    );
  }

  Widget _tab(String id, String text, IconData icon) =>
      Semantics(identifier: id, child: Tab(text: text, icon: Icon(icon)));

  Widget _buildPriceChartTab() {
    return SingleChildScrollView(
      physics: const ClampingScrollPhysics(),
      child: PriceChartWidget(
        prices: _prices,
        isLoading: _isPriceLoading,
        error: _priceError,
        series: _series,
        onSeriesChanged: (s) => setState(() => _series = s),
        onRefresh: _loadPrices,
      ),
    );
  }
}
