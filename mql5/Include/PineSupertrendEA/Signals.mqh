#ifndef PINESUPERTRENDEA_SIGNALS_MQH
#define PINESUPERTRENDEA_SIGNALS_MQH

enum ENUM_SIGNAL
  {
   SIG_NONE = 0,
   SIG_LONG = 1,
   SIG_SHORT = -1
  };

struct SignalResult
  {
   ENUM_SIGNAL kind;
   int         flip;
   double      sl;
   double      tp;
   bool        levels;
   double      atr14;
  };

// PORT:begin flip
int FlipDirection(const int st_dir, const int prev_dir)
  {
   if(st_dir == -1 && prev_dir == 1)
      return 1;
   if(st_dir == 1 && prev_dir == -1)
      return -1;
   return 0;
  }
// PORT:end flip

// PORT:begin signal
ENUM_SIGNAL SignalFromFlip(const int flip, const double close, const double ema, const bool ema_ready,
                           const int bars_processed)
  {
   if(bars_processed < InpWarmupBars)
      return SIG_NONE;
   if(flip == 1 && InpAllowLong && ema_ready && close > ema)
      return SIG_LONG;
   if(flip == -1 && InpAllowShort && ema_ready && close < ema)
      return SIG_SHORT;
   return SIG_NONE;
  }
// PORT:end signal

// PORT:begin sl_tp
void StopTarget(const ENUM_SIGNAL kind, const double close, const double atr14, double &sl, double &tp)
  {
   double risk = InpSlAtr * atr14;
   if(kind == SIG_LONG)
     {
      sl = close - risk;
      tp = close + InpRR * risk;
     }
   else
     {
      sl = close + risk;
      tp = close - InpRR * risk;
     }
  }
// PORT:end sl_tp

SignalResult EvaluateSignal(const int st_dir, const int prev_dir, const double close, const double ema,
                             const bool ema_ready, const double atr14, const bool atr_ready,
                             const int bars_processed)
  {
   SignalResult result;
   result.kind = SIG_NONE;
   result.flip = FlipDirection(st_dir, prev_dir);
   result.sl = 0.0;
   result.tp = 0.0;
   result.levels = false;
   result.atr14 = atr14;
   result.kind = SignalFromFlip(result.flip, close, ema, ema_ready, bars_processed);
   if(result.kind != SIG_NONE && atr_ready && atr14 > 0.0)
     {
      StopTarget(result.kind, close, atr14, result.sl, result.tp);
      result.levels = true;
     }
   else if(result.kind != SIG_NONE)
      result.kind = SIG_NONE;
   return result;
  }

#endif
