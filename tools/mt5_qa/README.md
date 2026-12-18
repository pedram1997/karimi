# MetaTrader 5 port: test tools

These tools test `PK_DowJones_Levels.mq5` without a MetaTrader terminal. They compile the MQL5 code
as C++ against an emulation of the MQL5 functions it uses, run it on real Dow futures data (YM=F),
and compare every chart object with an independent Python version of the original Pine logic.

Layout expected by the scripts (copy the indicator to `src/pk_levels.mq5`):

    <work>/src/pk_levels.mq5
    <work>/ref/   fetch.py  prep.py  pk_ref.py
    <work>/test/  conv.py  shim.h  harness.cpp  parity.py  tz_test.py  test_levels.py  mutate.py
    <work>/data/  (downloaded)    <work>/cases/  (built)

Steps:

    python3 ref/fetch.py data                    # 1m / 5m / daily YM=F candles from Yahoo
    python3 -I ref/prep.py data cases            # broker charts for 7 server clocks
    python3 -I ref/prep.py data cases gaps       # cases with minutes without ticks
    cd test
    python3 conv.py ../src/pk_levels.mq5 pk_levels_gen.h
    g++ -std=c++17 -O2 -Wall -Wextra -Wconversion -Wno-unused-parameter -Werror -o harness harness.cpp
    python3 tz_test.py        # time zones, DST, broker clock, trading day
    python3 parity.py         # MQL5 objects == Python reference (full rebuild and live ticks)
    python3 test_levels.py    # reference levels == plain high / low of the raw data
    python3 mutate.py         # deliberate bugs must be caught

- `conv.py` turns the .mq5 file into a C++ header and rejects constructs MQL5 does not accept.
- `shim.h` emulates the MQL5 functions (series, iBarShift, objects, clocks, terminal globals).
- `harness.cpp` runs the indicator: full rebuild, live ticks / timers / new bars with forming
  candles that change, chart reloads, data still loading, no connection, Strategy Tester.
- `pk_ref.py` is the reference (Pine semantics, broker clock model through Python zoneinfo).

Real MetaTrader 5 test (on the user's PC, Strategy Tester only, nothing is traded):

    MetaTrader5\pk_dowjones_Levels_15m-1Y\tests\mt5_tester\PKL_TestEA.mq5      probe EA (no trading functions)
    MetaTrader5\pk_dowjones_Levels_15m-1Y\tests\mt5_tester\run_mt5_tester.ps1  runs A-E (M5 / M1 / M15 / H1, both bases)
    python -I test/compare_tester.py <results dir> PKL_A <work dir>                  MT5 objects == reference, bar by bar

- `compare_tester.py` rebuilds the reference input from the broker candles the EA wrote and compares
  every bar's objects. `tz/` holds the time zone files for Windows Python (it has none).
- MT5 keeps at most 63 characters of an object's text; `shim.h` does the same.
