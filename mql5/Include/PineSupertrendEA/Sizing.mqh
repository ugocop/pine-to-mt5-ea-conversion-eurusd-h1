#ifndef PINESUPERTRENDEA_SIZING_MQH
#define PINESUPERTRENDEA_SIZING_MQH

// PORT:begin sizing
double LotsForRisk(const double sl_distance)
  {
   if(sl_distance <= 0.0)
      return 0.0;
   double risk_money = AccountInfoDouble(ACCOUNT_EQUITY) * InpRiskPercent / 100.0;
   double tick_size = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double tick_value = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_LOSS);
   if(tick_size <= 0.0 || tick_value <= 0.0)
      return 0.0;
   double loss_per_lot = (sl_distance / tick_size) * tick_value;
   if(loss_per_lot <= 0.0)
      return 0.0;
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double min_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double max_lot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(step <= 0.0)
      return 0.0;
   double lots = MathFloor(risk_money / loss_per_lot / step) * step;
   if(lots > max_lot)
      lots = MathFloor(max_lot / step) * step;
   if(lots + 1e-8 < min_lot)
      return 0.0;
   return lots;
  }
// PORT:end sizing

#endif
