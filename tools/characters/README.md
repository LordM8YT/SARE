# Realistic characters

`build.py` makes a SARE character file (`characters.glb`) from the MakeHuman
body, skins, hair and clothes. All of that data is CC0; nothing comes from any
game. The parts are named after the clothing slots scripts know (`head`, `hair`,
`uppr` for the hands and arms, `lowr`, `feet`, `jbib` for the jacket).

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
- `build.py` holds the look (`LOOK`), and packs pictures, bumps and gloss.

See a character in the engine with `--smoke-views FILE`; a line may end with a
person: feet, degrees, body, outfit, seconds, clips (`walk+carry`) and a thing
to hold.
