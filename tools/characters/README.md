# Realistic characters

`build.py` makes a SARE character file (`characters.glb`) from the MakeHuman
body, skins, hair and clothes. All of that data is CC0; nothing comes from any
game. The parts are named after the clothing slots scripts know (`head`, `hair`,
`uppr` for the hands, `lowr`, `feet`, `jbib` for the top).

```
git clone --depth 1 https://github.com/makehumancommunity/mpfb2
git clone --depth 1 https://github.com/abdulrehman043/humanforge
pip install numpy scipy pillow bpy
python tools/characters/build.py --mpfb mpfb2/src/mpfb/data \
    --wardrobe humanforge/assets/human --clips <folder with walking.glb ...> \
    --out characters.glb
```

- `human.py` shapes the body and fits hair and clothes to it.
- `motion.py` moves walk, run and sit clips over from another skeleton.
- `gestures.py` makes what hands do (working, carrying, picking up …) and the
  standing clip, from places for hands and feet.
- `held.py` puts things in the hands, most of them from `tools/furniture/models`.
- `wardrobe.py` lists the faces, hair, clothes, uniforms and outfits, in the
  order of their numbers. A new garment goes at the end of its list, as looks are
  saved by number, and into `RPConfig.Looks`.
- `cloth.py` cuts, dyes and prints on clothes.
- `build.py` packs it all; `--only jbib.3,head` makes a few pieces for a look.

See a character in the engine with `--smoke-views FILE`; a line may end with a
person: feet, degrees, body, outfit, seconds, clips (`walk+carry`), a thing to
hold (`-` for none) and a look as JSON without spaces.
