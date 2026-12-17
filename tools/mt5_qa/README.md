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
