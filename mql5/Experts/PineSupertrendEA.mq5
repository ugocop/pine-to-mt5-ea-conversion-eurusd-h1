#property copyright "Portfolio sample"
#property version   "1.00"
#property description "Supertrend + EMA Expert Advisor ported from the Pine v6 strategy."

#include <Trade/Trade.mqh>

input int    InpEmaLen = 200;
input int    InpStPeriod = 10;
input double InpStFactor = 3.0;
input int    InpAtrLen = 14;
input double InpSlAtr = 1.5;
input double InpRR = 2.0;
input double InpRiskPercent = 1.0;
input int    InpWarmupBars = 1000;
input bool   InpAllowLong = true;
input bool   InpAllowShort = true;
input ulong  InpMagic = 20261209;
input int    InpDeviationPoints = 10;
input int    InpHistoryBars = 3000;
input bool   InpLogSignals = false;
input string InpComment = "PineSupertrendEA";

#include <PineSupertrendEA/Indicators.mqh>
#include <PineSupertrendEA/Signals.mqh>
#include <PineSupertrendEA/Sizing.mqh>
#include <PineSupertrendEA/Execution.mqh>
#include <PineSupertrendEA/ParityLog.mqh>

CTrade          g_trade;
IndicatorState  g_ind;
datetime        g_forming = 0;
datetime        g_last_closed = 0;
bool            g_wait_close = false;
bool            g_wait_entry = false;
ENUM_SIGNAL     g_pending_kind = SIG_NONE;
double          g_pending_sl = 0.0;
double          g_pending_tp = 0.0;
double          g_pending_atr = 0.0;

void RememberEntry(const SignalResult &sig)
  {
   if(sig.kind != SIG_NONE && sig.levels)
     {
      g_wait_entry = true;
      g_pending_kind = sig.kind;
      g_pending_sl = sig.sl;
      g_pending_tp = sig.tp;
      g_pending_atr = sig.atr14;
     }
  }

void ResolvePending()
  {
   if(g_wait_close)
     {
      if(OurTicket() != 0)
        {
         CloseOurPosition(g_trade);
         if(OurTicket() != 0)
            return;
        }
      g_wait_close = false;
     }
   if(g_wait_entry && OurSide() == 0)
     {
      SendEntry(g_trade, g_pending_kind, g_pending_sl, g_pending_tp, g_pending_atr);
      g_wait_entry = false;
      g_pending_kind = SIG_NONE;
     }
  }

void Decide(const SignalResult &sig)
  {
   if(g_wait_close)
      return;
   int side = OurSide();
   bool opposite = (side == 1 && sig.flip == -1) || (side == -1 && sig.flip == 1);
   if(opposite)
     {
      if(!CloseOurPosition(g_trade))
        {
         g_wait_close = true;
         RememberEntry(sig);
         return;
        }
     }
   if(OurSide() == 0 && sig.kind != SIG_NONE && sig.levels)
      SendEntry(g_trade, sig.kind, sig.sl, sig.tp, sig.atr14);
  }

void FeedBar(const MqlRates &bar, const bool decide)
  {
   int prev_dir = g_ind.has_dir ? g_ind.st_dir : 0;
   IndicatorUpdate(g_ind, bar);
   // bars_processed is the 0-based index, matching Python i >= warmup_bars.
   int bars_processed = g_ind.bar_index;
   SignalResult sig = EvaluateSignal(g_ind.st_dir, prev_dir, bar.close, g_ind.ema_out, g_ind.ema_ready,
                                     g_ind.atr14, g_ind.atr14_ready, bars_processed);
   LogParity(bar.time, bar.close, g_ind.ema_out, g_ind.atr14, g_ind.atr_st, g_ind.st_line,
             g_ind.st_dir, sig.flip, (int)sig.kind, sig.levels, sig.sl, sig.tp);
   if(decide)
      Decide(sig);
  }

int OnInit()
  {
   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(InpDeviationPoints);
   if(!g_trade.SetTypeFillingBySymbol(_Symbol))
      Print("SetTypeFillingBySymbol returned false, err ", GetLastError());
   if(Period() != PERIOD_H1)
      Print("warning: designed for H1, current timeframe is ", EnumToString((ENUM_TIMEFRAMES)Period()));

   IndicatorInit(g_ind, InpEmaLen, InpAtrLen, InpStPeriod, InpStFactor);
   MqlRates rates[];
   ArraySetAsSeries(rates, false);
   int copied = CopyRates(_Symbol, PERIOD_CURRENT, 1, InpHistoryBars, rates);
   if(copied < InpWarmupBars + 2)
     {
      Print("INIT_FAILED: need at least ", InpWarmupBars + 2, " closed bars, got ", copied);
      return INIT_FAILED;
     }
   for(int i = 0; i < copied; i++)
      FeedBar(rates[i], false);
   g_last_closed = rates[copied - 1].time;
   g_forming = iTime(_Symbol, PERIOD_CURRENT, 0);
   g_wait_close = false;
   g_wait_entry = false;
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   Print("PineSupertrendEA stopped, reason ", reason);
  }

void OnTick()
  {
   if(g_wait_close || g_wait_entry)
      ResolvePending();

   datetime forming = iTime(_Symbol, PERIOD_CURRENT, 0);
   if(forming == 0 || forming == g_forming)
      return;
   g_forming = forming;

   MqlRates rates[];
   ArraySetAsSeries(rates, false);
   int copied = CopyRates(_Symbol, PERIOD_CURRENT, 1, InpHistoryBars, rates);
   if(copied <= 0)
      return;
   int first_new = -1;
   for(int i = 0; i < copied; i++)
     {
      if(rates[i].time > g_last_closed)
        {
         first_new = i;
         break;
        }
     }
   if(first_new < 0)
      return;
   for(int i = first_new; i < copied; i++)
     {
      bool newest = (i == copied - 1);
      FeedBar(rates[i], newest);
     }
   g_last_closed = rates[copied - 1].time;
  }
