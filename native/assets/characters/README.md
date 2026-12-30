# SARE default characters

`sare-default.glb` holds the people of every world without its own
`characters` (built into `sa-runtime` with `include_bytes!`): a man and a
woman with eight faces each, 14 hairstyles, clothes in the slots FiveM scripts
know, uniforms, things to hold and all the animations. Made by
[`tools/characters/build.py`](../../../tools/characters/README.md) from
MakeHuman data. Everything in it is CC0.

The names in the clothes menu (`RPConfig.Looks` in `sare_rp_core`) follow the
numbers in this file; `tools/tests/test_rp_town_pack.py` checks them.
