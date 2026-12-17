# Dataset I reference (public subset)

`reference_adjudicated.json` here contains the frozen documentation-derived reference for 9 of the 12 pairs.
The entries for I_01, I_09, I_12 are withheld because the redistribution terms of their sources are unresolved
(SKAB: GPL-3.0 repository without a data licence; HAI and Soliterm: CC BY-SA 4.0). The processed files of these pairs can be
rebuilt from the public sources with `scripts/data_prep/fetch_fresh_industrial_raw.py` and `build_fresh_industrial.py`.

SHA-256 of the complete frozen reference used in the paper: `cff1d65841d02a625e6a51173e90db2433d594b85a78f6b4ce05cda8dffa9612`.
The file name is fixed by the frozen loader (`src/vista/pairs.py`). The reference was derived from provider documentation by
an AI research assistant under pre-specified rules and spot-checked by the author; it is not independently annotated.
