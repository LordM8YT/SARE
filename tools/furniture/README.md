# SARE's own furniture

Free to use: made for SARE under its licence (MIT), or from
[Poly Haven](https://polyhaven.com) (CC0). Nothing here comes from GTA V.

- `models/` has one GLB for each piece. It stands on its origin and its front is
  towards -Y in Blender. Drop one on SARE Studio to use it.
- `make.py` makes them in Blender: shape, wear, dirt and shadow, baked into one
  set of pictures (colour, roughness and metal, bumps).
  `pip install bpy`, then `python tools/furniture/make.py desk`, or no name for
  all of them. The desk takes about a minute.
- `models/office-chair.glb` is the exception: its shape and colour were made with
  Meshy (paid plan, so SARE owns it).
- `polyhaven.py` fetches the pieces in its list from Poly Haven and makes them
  light enough: at most 5,000 triangles and small PNG pictures.
- `slim.py` makes the pictures inside a piece small; the scripts above use it.
- `surfaces.py` fetches the pictures of floors and walls in `surfaces/`.
- `swaps.json` says which piece `tools/import-mlo.py` uses instead of which GTA V
  prop. `origin` is how high above its foot GTA V's prop has its origin, in
  metres; `scale` makes SARE's piece smaller or bigger. It holds names only.
