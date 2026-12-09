#property copyright "Portfolio sample"
#property version   "1.00"
#property description "Creates the custom symbol EURUSD_OANDA and loads outputs/EURUSD_H1_mt5_import.csv into it."
#property script_show_inputs

// Each H1 bar is written as one M1 bar stamped at the H1 open. MT5 builds H1 from M1,
// so every H1 bar comes out with exactly the CSV open, high, low and close.
input string InpSymbol   = "EURUSD_OANDA";
input string InpTemplate = "EURUSD";                 // symbol to copy digits, contract size and so on from
input string InpFile     = "EURUSD_H1_mt5_import.csv"; // in MQL5/Files, tab-separated, header row
input int    InpSpreadPoints = 80;                   // 0.8 pip on a 6-digit symbol, the Python reference spread

void OnStart()
  {
   if(!SymbolSelect(InpTemplate, true))
      PrintFormat("template %s not selectable, err %d", InpTemplate, GetLastError());
   bool exists = SymbolSelect(InpSymbol, true);
   if(!exists)
     {
      if(!CustomSymbolCreate(InpSymbol, "Custom\\Showcase6", InpTemplate))
        {
         PrintFormat("CustomSymbolCreate failed, err %d", GetLastError());
         return;
        }
      SymbolSelect(InpSymbol, true);
     }
   // The Oanda file has half-pip prices (6 decimals). A 5-digit symbol would round them,
   // so the custom symbol gets 6 digits and tick size 1e-6.
   // EURUSD: quote currency USD, contract 100,000, so one 1e-6 tick is worth 0.10 USD per lot.
   double tv = 0.10, tvp = 0.10, tvl = 0.10;
   bool ok = CustomSymbolSetInteger(InpSymbol, SYMBOL_DIGITS, 6);
   ok = CustomSymbolSetDouble(InpSymbol, SYMBOL_POINT, 0.000001) && ok;
   ok = CustomSymbolSetDouble(InpSymbol, SYMBOL_TRADE_TICK_SIZE, 0.000001) && ok;
   ok = CustomSymbolSetDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE, tv) && ok;
   ok = CustomSymbolSetDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE_PROFIT, tvp) && ok;
   ok = CustomSymbolSetDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE_LOSS, tvl) && ok;
   PrintFormat("custom symbol props set ok=%d digits=%d point=%.6f tick=%.6f tickvalue=%.6f contract=%.0f", (int)ok,
               (int)SymbolInfoInteger(InpSymbol, SYMBOL_DIGITS), SymbolInfoDouble(InpSymbol, SYMBOL_POINT),
               SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_SIZE), SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE),
               SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_CONTRACT_SIZE));
   // The Oanda timestamps are UTC and the bars include the Sunday open. The template's broker
   // sessions would reject orders on those bars ("market closed"), so open all sessions 24h.
   for(int d = 0; d < 7; d++)
     {
      ENUM_DAY_OF_WEEK day = (ENUM_DAY_OF_WEEK)d;
      CustomSymbolSetSessionQuote(InpSymbol, day, 0, 0, 86400);
      CustomSymbolSetSessionTrade(InpSymbol, day, 0, 0, 86400);
     }
   int h = FileOpen(InpFile, FILE_READ | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
     {
      PrintFormat("cannot open %s, err %d", InpFile, GetLastError());
      return;
     }
   MqlRates rates[];
   int n = 0;
   ArrayResize(rates, 40000);
   bool header = true;
   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      if(header)
        {
         header = false;
         continue;
        }
      StringTrimRight(line);
      if(StringLen(line) < 10)
         continue;
      string p[];
      if(StringSplit(line, '\t', p) < 6)
         continue;
      StringReplace(p[0], ".", "-");
      rates[n].time = StringToTime(p[0] + " " + p[1]);
      rates[n].open = StringToDouble(p[2]);
      rates[n].high = StringToDouble(p[3]);
      rates[n].low = StringToDouble(p[4]);
      rates[n].close = StringToDouble(p[5]);
      rates[n].tick_volume = (long)MathMax(1, StringToInteger(p[6]));
      rates[n].spread = InpSpreadPoints;
      rates[n].real_volume = 0;
      n++;
     }
   FileClose(h);
   ArrayResize(rates, n);
   PrintFormat("read %d bars, first %s last %s", n, TimeToString(rates[0].time), TimeToString(rates[n - 1].time));
   int r = CustomRatesReplace(InpSymbol, 0, LONG_MAX, rates);
   PrintFormat("CustomRatesReplace returned %d, err %d", r, GetLastError());
   MqlRates chk[];
   int c = CopyRates(InpSymbol, PERIOD_H1, 0, 5, chk);
   PrintFormat("H1 check: copied %d", c);
   Print("IMPORT_DONE");
  }
