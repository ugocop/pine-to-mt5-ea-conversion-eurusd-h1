#ifndef PINESUPERTRENDEA_PARITY_MQH
#define PINESUPERTRENDEA_PARITY_MQH

// One PARITY line per processed closed bar. Printing does not change decisions.
void LogParity(const datetime bar_time, const double close, const double ema, const double atr14,
               const double atr_st, const double st_line, const int st_dir, const int flip,
               const int signal, const bool levels, const double sl, const double tp)
  {
   if(!InpLogSignals)
      return;
   MqlDateTime dt;
   TimeToStruct(bar_time, dt);
   string ts = StringFormat("%04d-%02d-%02d %02d:%02d", dt.year, dt.mon, dt.day, dt.hour, dt.min);
   if(levels)
      PrintFormat("PARITY,%s,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%d,%d,%.6f,%.6f",
                  ts, close, ema, atr14, atr_st, st_line, st_dir, flip, signal, sl, tp);
   else
      PrintFormat("PARITY,%s,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%d,%d,,",
                  ts, close, ema, atr14, atr_st, st_line, st_dir, flip, signal);
  }

#endif
