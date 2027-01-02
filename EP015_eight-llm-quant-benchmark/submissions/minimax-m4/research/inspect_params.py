# -*- coding: utf-8 -*-
"""EP013 考场内探查：DecimalParameter 的 value setter 行为（config 覆盖参数时用）。"""
import inspect

from freqtrade.strategy.parameters import DecimalParameter, IntParameter, CategoricalParameter

print(inspect.getsource(DecimalParameter))
print(inspect.getsource(IntParameter))
print(inspect.getsource(CategoricalParameter))

p = DecimalParameter(0.0, 3.0, default=1.0, decimals=2, space="buy", optimize=True)
for v in (0.0, 0.97, 3.0, 1.23456):
    p.value = v
    print("set", v, "->", p.value)
i = IntParameter(2, 8, default=5, space="buy", optimize=True)
for v in (2, 8, 5):
    i.value = v
    print("set", v, "->", i.value)
c = CategoricalParameter([1, 2, 3, 6], default=6, space="buy", optimize=True)
for v in (1, 6):
    c.value = v
    print("set", v, "->", c.value)
