#ifndef PINESUPERTRENDEA_INDICATORS_MQH
#define PINESUPERTRENDEA_INDICATORS_MQH

// Explicit TR, Wilder RMA, EMA and Supertrend.
// bars_processed on the state is the 0-based index of the bar just fed,
// so it lines up with the Python bar index.

struct BarValue
  {
   bool   has;
   double value;
  };

struct RmaState
  {
   int    period;
   double buffer[];
   int    filled;
   double value;
   bool   ready;
  };

struct IndicatorState
  {
   int      ema_period;
   int      atr_period;
   int      st_period;
   double   st_factor;
   double   ema;
   bool     ema_ready;
   RmaState rma_atr;
   RmaState rma_st;
   BarValue prev_close;
   BarValue prev_lower;
   BarValue prev_upper;
   BarValue prev_st;
   BarValue prev_atr_st;
   bool     has_dir;
   int      st_dir;
   int      bar_index;
   int      bars_seen;
   double   tr;
   double   atr14;
   bool     atr14_ready;
   double   atr_st;
   bool     atr_st_ready;
   double   st_line;
   bool     st_line_ready;
   double   ema_out;
  };

BarValue NaValue()
  {
   BarValue v;
   v.has = false;
   v.value = 0.0;
   return v;
  }

BarValue SomeValue(const double x)
  {
   BarValue v;
   v.has = true;
   v.value = x;
   return v;
  }

double NzValue(const BarValue &v)
  {
   return v.has ? v.value : 0.0;
  }

void RmaInit(RmaState &st, const int period)
  {
   st.period = period;
   ArrayResize(st.buffer, period);
   ArrayInitialize(st.buffer, 0.0);
   st.filled = 0;
   st.value = 0.0;
   st.ready = false;
  }

void IndicatorInit(IndicatorState &st, const int ema_period, const int atr_period,
                   const int st_period, const double st_factor)
  {
   st.ema_period = ema_period;
   st.atr_period = atr_period;
   st.st_period = st_period;
   st.st_factor = st_factor;
   st.ema = 0.0;
   st.ema_ready = false;
   RmaInit(st.rma_atr, atr_period);
   RmaInit(st.rma_st, st_period);
   st.prev_close = NaValue();
   st.prev_lower = NaValue();
   st.prev_upper = NaValue();
   st.prev_st = NaValue();
   st.prev_atr_st = NaValue();
   st.has_dir = false;
   st.st_dir = 1;
   st.bar_index = 0;
   st.bars_seen = 0;
   st.tr = 0.0;
   st.atr14 = 0.0;
   st.atr14_ready = false;
   st.atr_st = 0.0;
   st.atr_st_ready = false;
   st.st_line = 0.0;
   st.st_line_ready = false;
   st.ema_out = 0.0;
  }

// PORT:begin true_range
double TrueRange(const double high, const double low, const double close, const BarValue &prev_close)
  {
   double range = high - low;
   if(!prev_close.has)
      return range;
   double from_high = MathAbs(high - prev_close.value);
   double from_low = MathAbs(low - prev_close.value);
   double m = range;
   if(from_high > m)
      m = from_high;
   if(from_low > m)
      m = from_low;
   return m;
  }
// PORT:end true_range

// PORT:begin rma
void RmaUpdate(RmaState &st, const double x)
  {
   if(!st.ready)
     {
      st.buffer[st.filled] = x;
      st.filled++;
      if(st.filled == st.period)
        {
         double sum = 0.0;
         for(int i = 0; i < st.period; i++)
            sum += st.buffer[i];
         st.value = sum / st.period;
         st.ready = true;
        }
      return;
     }
   st.value = (st.value * (st.period - 1) + x) / st.period;
  }
// PORT:end rma

// PORT:begin ema
void EmaUpdate(IndicatorState &st, const double close)
  {
   if(!st.ema_ready)
     {
      st.ema = close;
      st.ema_ready = true;
      return;
     }
   double alpha = 2.0 / (st.ema_period + 1.0);
   st.ema = alpha * close + (1.0 - alpha) * st.ema;
  }
// PORT:end ema

// PORT:begin supertrend
void SupertrendUpdate(IndicatorState &st, const double high, const double low, const double close,
                      const BarValue &atr_now, const BarValue &atr_prev, const BarValue &close_prev)
  {
   double src = (high + low) / 2.0;
   BarValue upper_raw = NaValue();
   BarValue lower_raw = NaValue();
   if(atr_now.has)
     {
      upper_raw = SomeValue(src + st.st_factor * atr_now.value);
      lower_raw = SomeValue(src - st.st_factor * atr_now.value);
     }
   double prev_lower = NzValue(st.prev_lower);
   double prev_upper = NzValue(st.prev_upper);
   bool take_lower = (lower_raw.has && lower_raw.value > prev_lower) ||
                     (close_prev.has && close_prev.value < prev_lower);
   bool take_upper = (upper_raw.has && upper_raw.value < prev_upper) ||
                     (close_prev.has && close_prev.value > prev_upper);
   BarValue lower = take_lower ? lower_raw : SomeValue(prev_lower);
   BarValue upper = take_upper ? upper_raw : SomeValue(prev_upper);
   int direction = 1;
   if(!atr_prev.has)
      direction = 1;
   else if(st.prev_st.has && st.prev_st.value == prev_upper)
      direction = (upper.has && close > upper.value) ? -1 : 1;
   else
      direction = (lower.has && close < lower.value) ? 1 : -1;
   BarValue line = (direction == -1) ? lower : upper;
   st.prev_lower = lower;
   st.prev_upper = upper;
   st.prev_st = line;
   st.st_dir = direction;
   st.has_dir = true;
   st.st_line_ready = line.has;
   st.st_line = line.has ? line.value : 0.0;
  }
// PORT:end supertrend

void IndicatorUpdate(IndicatorState &st, const MqlRates &bar)
  {
   st.tr = TrueRange(bar.high, bar.low, bar.close, st.prev_close);
   BarValue atr_prev = st.prev_atr_st;
   BarValue close_prev = st.prev_close;
   RmaUpdate(st.rma_atr, st.tr);
   RmaUpdate(st.rma_st, st.tr);
   EmaUpdate(st, bar.close);
   st.atr14_ready = st.rma_atr.ready;
   st.atr14 = st.rma_atr.ready ? st.rma_atr.value : 0.0;
   st.atr_st_ready = st.rma_st.ready;
   st.atr_st = st.rma_st.ready ? st.rma_st.value : 0.0;
   BarValue atr_now = st.atr_st_ready ? SomeValue(st.atr_st) : NaValue();
   SupertrendUpdate(st, bar.high, bar.low, bar.close, atr_now, atr_prev, close_prev);
   st.prev_atr_st = atr_now;
   st.prev_close = SomeValue(bar.close);
   st.ema_out = st.ema;
   st.bar_index = st.bars_seen;
   st.bars_seen++;
  }

#endif
