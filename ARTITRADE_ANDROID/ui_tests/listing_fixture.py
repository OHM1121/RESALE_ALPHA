"""1.2.7 (#253): test symbols are long-listed coins.

From 1.2.7 every NEW coin entry (MA, MarketTrend, reference bar) needs a listing age of 3 months or more, read from the public daily candles;
an unknown age blocks (missing evidence is not permission). Tests that buy synthetic coins (KRW-SIM..., KRW-AAA, ...) mark those symbols as
listed long ago, exactly like the 0.4.3 MA tests did, so the result does not depend on the network."""
import buy_record_v0430 as record


def listed_long_ago(*symbols):
    for symbol in symbols:
        record._LISTING[symbol] = ("19700101", 3650)
