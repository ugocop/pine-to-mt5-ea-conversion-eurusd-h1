#ifndef PINESUPERTRENDEA_EXECUTION_MQH
#define PINESUPERTRENDEA_EXECUTION_MQH

#include <Trade/Trade.mqh>
#include <PineSupertrendEA/Signals.mqh>
#include <PineSupertrendEA/Sizing.mqh>

ulong OurTicket()
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;
      if((ulong)PositionGetInteger(POSITION_MAGIC) != (ulong)InpMagic)
         continue;
      return ticket;
     }
   return 0;
  }

int OurSide()
  {
   if(OurTicket() == 0)
      return 0;
   long kind = PositionGetInteger(POSITION_TYPE);
   if(kind == POSITION_TYPE_BUY)
      return 1;
   if(kind == POSITION_TYPE_SELL)
      return -1;
   return 0;
  }

// PORT:begin flip_exit
bool CloseOurPosition(CTrade &trade)
  {
   ulong ticket = OurTicket();
   if(ticket == 0)
      return true;
   if(!trade.PositionClose(ticket))
     {
      Print("flip close failed ticket ", ticket,
            " retcode ", trade.ResultRetcode(),
            " err ", GetLastError());
      return (OurTicket() == 0);
     }
   return (OurTicket() == 0);
  }
// PORT:end flip_exit

bool StopsAcceptable(const bool is_buy, const double sl, const double tp, double &sl_out, double &tp_out)
  {
   int stops_level = (int)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   int freeze_level = (int)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_FREEZE_LEVEL);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double level = (double)MathMax(stops_level, freeze_level) * point;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   sl_out = NormalizeDouble(sl, _Digits);
   tp_out = NormalizeDouble(tp, _Digits);
   if(is_buy)
     {
      if(!(sl_out < bid - level))
         return false;
      if(!(tp_out > bid + level))
         return false;
     }
   else
     {
      if(!(sl_out > ask + level))
         return false;
      if(!(tp_out < ask - level))
         return false;
     }
   return true;
  }

// PORT:begin entry
bool SendEntry(CTrade &trade, const ENUM_SIGNAL kind, const double sl, const double tp, const double atr14)
  {
   bool is_buy = (kind == SIG_LONG);
   double sl_n = 0.0;
   double tp_n = 0.0;
   if(!StopsAcceptable(is_buy, sl, tp, sl_n, tp_n))
     {
      Print("skip: stops invalid");
      return false;
     }
   double lots = LotsForRisk(InpSlAtr * atr14);
   if(lots <= 0.0)
     {
      Print("skip: lot below minimum");
      return false;
     }
   PrintFormat("lots=%.2f risk%%=%.2f sl=%.5f tp=%.5f", lots, InpRiskPercent, sl_n, tp_n);
   bool sent = is_buy
               ? trade.Buy(lots, _Symbol, 0.0, sl_n, tp_n, InpComment)
               : trade.Sell(lots, _Symbol, 0.0, sl_n, tp_n, InpComment);
   if(!sent)
      Print("entry failed retcode ", trade.ResultRetcode(), " err ", GetLastError());
   return sent;
  }
// PORT:end entry

#endif
