//! Content packs: a folder with `content.json` and a glTF world, so anyone can
//! make a playable SARE world in Blender without any San Andreas files.
//! The format is documented in docs/content-packs.md.
use crate::character::CharacterModel;
use crate::gltf_model::Reach;
use crate::{
    collision::CollisionWorld, content::WorldSource, gltf_model, pack_vehicle, vehicle,
    world_layout, Scene,
};
use anyhow::{ensure, Context, Result};
use glam::Vec3;
use serde::Deserialize;
use std::collections::HashMap;
use std::path::{Path, PathBuf};

/// The file that marks a folder as a content pack.
pub const MANIFEST: &str = "content.json";
/// Where `--content <id>` looks for packs, next to `mods/`.
pub const DEFAULT_DIR: &str = "content";
/// Where a pack's origin (Blender 0, 0, 0) sits in world coordinates: the
/// runtime's default origin, like SARE Testbed, at height 0.
pub const ANCHOR: [f32; 2] = crate::testbed::CENTER;

#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Manifest {
    /// Short machine name: lowercase letters, digits and `-`/`_`.
    pub id: String,
    pub name: String,
    pub version: String,
    /// Required: who may share the files, e.g. "CC0-1.0", "CC-BY-4.0", "MIT".
    pub license: String,
    #[serde(default)]
    pub author: Option<String>,
    #[serde(default)]
    pub description: Option<String>,
    pub world: WorldSpec,
    /// Optional customisable characters (see `character`), a `.glb` file.
    #[serde(default)]
    pub characters: Option<String>,
    /// Optional drivable vehicles (see `pack_vehicle`).
    #[serde(default)]
    pub vehicles: Vec<VehicleSpec>,
}

/// Most vehicles one pack may list.
pub const MAX_VEHICLES: usize = 64;

#[derive(Clone, Debug, PartialEq, Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields)]
pub struct VehicleSpec {
    /// Model name scripts use, e.g. `CreateVehicle("sedan", ...)`: 1-32
    /// lowercase letters, digits, `-` or `_`.
    pub model: String,
    /// Name shown in menus.
    pub name: String,
    /// The vehicle's `.glb` file inside the pack.
    pub scene: String,
    /// Default paint as sRGB, for primitives using the `paint` material.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub color: Option<[u8; 3]>,
    /// Handling overrides; omitted fields keep the defaults.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub handling: Option<vehicle::Handling>,
    /// Driver seat in Blender coordinates relative to the vehicle origin
    /// ([right, forward, up], metres): where the seated driver's feet go.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub seat: Option<[f32; 3]>,
}
impl VehicleSpec {
    /// Check the fields (not the model file); lists check that models are
    /// unique themselves.
    pub fn validate(&self) -> Result<()> {
        ensure!(
            !self.model.is_empty()
                && self.model.len() <= 32
                && self.model.bytes().all(|b| b.is_ascii_lowercase()
                    || b.is_ascii_digit()
                    || b == b'-'
                    || b == b'_'),
            "vehicle model {:?} must be 1-32 lowercase letters, digits, - or _",
            self.model
        );
        ensure!(
            !self.name.trim().is_empty() && self.name.chars().count() <= 48,
            "vehicle {} needs a name (at most 48 characters)",
            self.model
        );
        ensure!(
            self.seat
                .is_none_or(|s| s.iter().all(|v| v.is_finite() && v.abs() < 10.0)),
            "vehicle {} has an odd seat",
            self.model
        );
        if let Some(handling) = &self.handling {
            handling
                .validate()
                .with_context(|| format!("vehicle {} handling", self.model))?;
        }
        Ok(())
    }
    /// Load the vehicle's model from `folder` as a car scene. `owner` names
    /// the pack or resource in the batch keys.
    pub fn load(&self, folder: &Path, owner: &str) -> Result<Scene> {
        let path = inside(folder, &self.scene)?;
        pack_vehicle::load(
            &path,
            &format!("pack:{owner}:{}", self.model),
            self.color.unwrap_or([200, 200, 200]),
            self.handling.unwrap_or_default(),
        )
    }
    /// The seat in model space (glTF axes: -Z front, -X left).
    pub fn seat_model_space(&self) -> Vec3 {
        let [right, forward, up] = self.seat.unwrap_or([-0.38, 0.0, -0.45]);
        Vec3::new(right, up, -forward)
    }
}

#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WorldSpec {
    /// The drawn world, a `.glb` (or `.gltf`) file inside the pack. Optional
    /// when the pack has a Build Mode `layout`.
    #[serde(default)]
    pub scene: Option<String>,
    /// Optional separate collision model. When set, only this file collides
    /// and `scene` is drawn only.
    #[serde(default)]
    pub collision: Option<String>,
    /// Start point in Blender coordinates: [east, north, up] in metres.
    pub spawn: [f32; 3],
    /// Objects placed in Build Mode, a layout file inside the pack (see
    /// `world_layout`), drawn on top of `scene`.
    #[serde(default)]
    pub layout: Option<String>,
    /// Props placed many times (trees, lamps, ...), a JSON file inside the
    /// pack (see `pack_props`). Big worlds load them near the player only,
    /// at the level of detail for their distance.
    #[serde(default)]
    pub props: Option<String>,
}

impl Manifest {
    pub fn read(folder: &Path) -> Result<Self> {
        let path = folder.join(MANIFEST);
        let text = std::fs::read_to_string(&path)
            .with_context(|| format!("reading {}", path.display()))?;
        let manifest: Self = serde_json::from_str(text.trim_start_matches('\u{feff}'))
            .with_context(|| format!("{} is not a valid content pack manifest", path.display()))?;
        manifest.validate()?;
        Ok(manifest)
    }
    pub fn validate(&self) -> Result<()> {
        ensure!(
            !self.id.is_empty()
                && self.id.len() <= 64
                && self.id.bytes().all(|b| b.is_ascii_lowercase()
                    || b.is_ascii_digit()
                    || b == b'-'
                    || b == b'_'),
            "pack id {:?} must be 1-64 lowercase letters, digits, - or _",
            self.id
        );
        ensure!(!self.name.trim().is_empty(), "the pack needs a name");
        ensure!(
            !self.license.trim().is_empty(),
            "the pack needs a license, for example \"CC0-1.0\""
        );
        ensure!(
            self.world.scene.is_some() || self.world.layout.is_some(),
            "world needs a scene (.glb) or a Build Mode layout"
        );
        ensure!(
            self.world.spawn.iter().all(|v| v.is_finite()),
            "world.spawn must be three numbers"
        );
        ensure!(
            self.vehicles.len() <= MAX_VEHICLES,
            "a pack may list at most {MAX_VEHICLES} vehicles"
        );
        let mut seen = std::collections::HashSet::new();
        for spec in &self.vehicles {
            spec.validate()?;
            ensure!(
                seen.insert(spec.model.as_str()),
                "vehicle model {:?} is listed twice",
                spec.model
            );
        }
        Ok(())
    }
}

/// Find a pack: a folder with `content.json`, the manifest itself, or an id
/// inside `packs_dir`.
pub fn resolve(name: &str, packs_dir: &Path) -> Result<PathBuf> {
    let direct = PathBuf::from(name);
    if direct.file_name().is_some_and(|f| f == MANIFEST) && direct.is_file() {
        return Ok(direct.parent().unwrap_or(Path::new(".")).to_path_buf());
    }
    if direct.join(MANIFEST).is_file() {
        return Ok(direct);
    }
    let by_id = packs_dir.join(name);
    if by_id.join(MANIFEST).is_file() {
        return Ok(by_id);
    }
    // A pack whose folder name differs from its id.
    for (folder, manifest) in list(packs_dir) {
        if manifest.id == name {
            return Ok(folder);
        }
    }
    anyhow::bail!(
        "No content pack {name:?} found (looked for {MANIFEST} in {name} and {})",
        packs_dir.display()
    )
}

/// Every valid pack directly inside `packs_dir`, sorted by name. Invalid
/// packs are reported and skipped.
pub fn list(packs_dir: &Path) -> Vec<(PathBuf, Manifest)> {
    let Ok(entries) = std::fs::read_dir(packs_dir) else {
        return Vec::new();
    };
    let mut packs: Vec<_> = entries
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.join(MANIFEST).is_file())
        .filter_map(|p| match Manifest::read(&p) {
            Ok(m) => Some((p, m)),
            Err(error) => {
                eprintln!("Skipping content pack: {error:#}");
                None
            }
        })
        .collect();
    packs.sort_by_key(|(_, manifest)| manifest.name.to_lowercase());
    packs
}

/// A pack's paths must stay inside the pack folder.
pub fn inside(folder: &Path, relative: &str) -> Result<PathBuf> {
    let path = Path::new(relative);
    ensure!(
        path.components()
            .all(|c| matches!(c, std::path::Component::Normal(_))),
        "{relative} must be a plain path inside the pack folder"
    );
    Ok(folder.join(path))
}

/// Where `radar.png` lies in the world, from `radar.json`: pack metres
/// `[east, north]` of the image's south-west (`min`) and north-east
/// (`max`) corners.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RadarBounds {
    min: [f32; 2],
    max: [f32; 2],
}

/// Largest map piece sent to the GPU, in pixels.
const RADAR_PIECE: u32 = 1024;

/// The pack's map image (`radar.png` with `radar.json` beside it), cut into
/// pieces for the radar and the pause-menu map. `None` when the pack has no
/// map image.
pub fn load_radar(folder: &Path) -> Result<Option<Vec<crate::RadarTile>>> {
    let image = folder.join("radar.png");
    if !image.is_file() {
        return Ok(None);
    }
    let bounds: RadarBounds = serde_json::from_slice(
        &std::fs::read(folder.join("radar.json")).context("radar.png needs radar.json")?,
    )
    .context("radar.json")?;
    ensure!(
        bounds.min.iter().chain(&bounds.max).all(|v| v.is_finite())
            && bounds.max[0] > bounds.min[0]
            && bounds.max[1] > bounds.min[1],
        "radar.json: max must be east and north of min"
    );
    let texture = crate::mods::png_texture(&std::fs::read(&image)?).context("radar.png")?;
    Ok(Some(radar_pieces(&texture, &bounds)))
}

fn radar_pieces(texture: &crate::Texture, bounds: &RadarBounds) -> Vec<crate::RadarTile> {
    let (width, height) = (texture.width, texture.height);
    let west = ANCHOR[0] + bounds.min[0];
    let north = ANCHOR[1] + bounds.max[1];
    let per_x = (bounds.max[0] - bounds.min[0]) / width as f32;
    let per_y = (bounds.max[1] - bounds.min[1]) / height as f32;
    let mut tiles = Vec::new();
    for y0 in (0..height).step_by(RADAR_PIECE as usize) {
        for x0 in (0..width).step_by(RADAR_PIECE as usize) {
            let (x1, y1) = (
                (x0 + RADAR_PIECE).min(width),
                (y0 + RADAR_PIECE).min(height),
            );
            let mut rgba = Vec::with_capacity(((x1 - x0) * (y1 - y0) * 4) as usize);
            for row in y0..y1 {
                let start = ((row * width + x0) * 4) as usize;
                rgba.extend_from_slice(&texture.rgba[start..start + ((x1 - x0) * 4) as usize]);
            }
            tiles.push(crate::RadarTile {
                min: [west + x0 as f32 * per_x, north - y1 as f32 * per_y],
                max: [west + x1 as f32 * per_x, north - y0 as f32 * per_y],
                texture: crate::Texture {
                    width: x1 - x0,
                    height: y1 - y0,
                    rgba: rgba.into(),
                    has_alpha: texture.has_alpha,
                    surface: Default::default(),
                },
            });
        }
    }
    tiles
}

/// The pack's characters, if it has any.
pub fn load_characters(folder: &Path, manifest: &Manifest) -> Result<Option<CharacterModel>> {
    manifest
        .characters
        .as_ref()
        .map(|file| CharacterModel::load(&inside(folder, file)?))
        .transpose()
}

/// The pack's vehicles as car scenes, in manifest order. A broken vehicle is
/// reported and left out, so one bad file does not stop the world.
pub fn load_vehicles(folder: &Path, manifest: &Manifest) -> Vec<(VehicleSpec, Scene)> {
    let (loaded, failed) = load_vehicles_reporting(folder, manifest);
    for (model, error) in failed {
        eprintln!("Content pack vehicle {model} skipped: {error}");
    }
    loaded
}

/// A vehicle left out of a pack: its model and why.
pub type SkippedVehicle = (String, String);

/// Like [`load_vehicles`], also returning each skipped vehicle's model and
/// the reason, for the runtime log.
pub fn load_vehicles_reporting(
    folder: &Path,
    manifest: &Manifest,
) -> (Vec<(VehicleSpec, Scene)>, Vec<SkippedVehicle>) {
    let mut failed = Vec::new();
    let loaded = manifest
        .vehicles
        .iter()
        .filter_map(|spec| {
            let loaded = spec.load(folder, &manifest.id);
            match loaded {
                Ok(scene) => Some((spec.clone(), scene)),
                Err(error) => {
                    failed.push((spec.model.clone(), format!("{error:#}")));
                    None
                }
            }
        })
        .collect();
    (loaded, failed)
}

/// A loaded pack world, kept in glTF space and moved into place per load.
pub struct PackWorld {
    pub manifest: Manifest,
    model: gltf_model::Model,
    /// Big worlds: the model cut into map cells, loaded around the player.
    streamed: Option<Streamed>,
    /// The `WATER_` surfaces players swim in, in game coordinates.
    water: Option<std::sync::Arc<crate::water::WaterMap>>,
    /// Props placed many times, turned into triangles per load.
    props: Option<crate::pack_props::Props>,
}
impl PackWorld {
    /// The whole world: the pack's scene plus every Build Mode object.
    pub fn open(folder: &Path) -> Result<Self> {
        Self::open_with(folder, true)
    }
    /// Only the pack's own scene, without layout objects. Build Mode draws
    /// those itself, so it can move them without reloading the world.
    pub fn open_base(folder: &Path) -> Result<Self> {
        Self::open_with(folder, false)
    }
    fn open_with(folder: &Path, with_layout: bool) -> Result<Self> {
        let manifest = Manifest::read(folder)?;
        let mut model = base_model(folder, &manifest)?;
        if with_layout {
            if let Some(file) = &manifest.world.layout {
                let layout = world_layout::Layout::read(&inside(folder, file)?)?.resolved();
                let mut assets = AssetResolver::new(folder);
                let report = place_layout(&mut model, &layout, &mut assets);
                for problem in &report.problems {
                    eprintln!("Content pack {}: {problem}", manifest.id);
                }
                merge_still(&mut model);
            }
        }
        let scene_name = manifest.world.scene.as_deref().unwrap_or("the layout");
        // Build Mode may start from an empty world and add everything itself.
        ensure!(
            !with_layout || !model.drawn.is_empty(),
            "{scene_name} has no visible meshes"
        );
        if with_layout && model.collision.is_empty() {
            eprintln!(
                "Content pack {}: nothing is solid, the player will fall",
                manifest.id
            );
        }
        let water = (!model.water.is_empty()).then(|| {
            // glTF space (x east, y up, -z north) to game coordinates.
            let triangles = std::mem::take(&mut model.water)
                .into_iter()
                .map(|t| t.map(|[x, y, z]| [ANCHOR[0] + x, ANCHOR[1] - z, y]));
            std::sync::Arc::new(crate::water::WaterMap::from_triangles(triangles))
        });
        let streamed = Streamed::build(&mut model);
        if let Some(streamed) = &streamed {
            eprintln!(
                "Content pack {}: big world, streamed in {} cells of {CELL_SIZE} m",
                manifest.id,
                streamed.cells()
            );
        }
        let props = match &manifest.world.props {
            Some(file) => {
                let props = crate::pack_props::Props::load(
                    folder,
                    file,
                    &manifest.id,
                    &mut model.textures,
                )?;
                eprintln!("Content pack {}: {} props placed", manifest.id, props.len());
                Some(props)
            }
            None => None,
        };
        Ok(Self {
            manifest,
            model,
            streamed,
            water,
            props,
        })
    }
}

/// Join still batches that share a texture, transparency and reach, so a
/// world of thousands of parts draws in a few batches per texture (they are
/// cut into map cells afterwards). Animated, door and room batches stay.
pub fn merge_still(model: &mut gltf_model::Model) {
    let mut order: Vec<(String, bool, gltf_model::Reach)> = Vec::new();
    let mut joined: HashMap<(String, bool, gltf_model::Reach), crate::Batch> = HashMap::new();
    let mut kept = Vec::new();
    let mut kept_reach = Vec::new();
    for (i, batch) in std::mem::take(&mut model.drawn).into_iter().enumerate() {
        let reach = model.reach.get(i).copied().unwrap_or_default();
        if batch.animated
            || batch.uv_animation.is_some()
            || batch.map_door.is_some()
            || batch.mlo_entity.is_some()
        {
            kept.push(batch);
            kept_reach.push(reach);
            continue;
        }
        let key = (batch.key.clone(), batch.alpha, reach);
        match joined.get_mut(&key) {
            Some(into) => into.vertices.extend(batch.vertices),
            None => {
                order.push(key.clone());
                joined.insert(key, batch);
            }
        }
    }
    for key in order {
        let reach = key.2;
        kept.push(joined.remove(&key).expect("every key was joined"));
        kept_reach.push(reach);
    }
    model.drawn = kept;
    model.reach = if kept_reach.iter().all(|r| *r == gltf_model::Reach::Near) {
        Vec::new()
    } else {
        kept_reach
    };
}

/// The pack's own scene (and separate collision file), or an empty model
/// when the world is made only in Build Mode.
pub fn base_model(folder: &Path, manifest: &Manifest) -> Result<gltf_model::Model> {
    let key = format!("pack:{}", manifest.id);
    let Some(scene) = &manifest.world.scene else {
        return Ok(gltf_model::Model::default());
    };
    let mut model = gltf_model::load(&inside(folder, scene)?, &key)?;
    if let Some(collision) = &manifest.world.collision {
        let solid = gltf_model::load(&inside(folder, collision)?, &format!("{key}:col"))?;
        model.collision = solid.collision;
        model.collision.extend(solid.drawn);
    }
    Ok(model)
}

/// What [`place_layout`] could not place, so the caller can show it.
#[derive(Default, Debug)]
pub struct PlaceReport {
    pub placed: usize,
    pub problems: Vec<String>,
}

/// Add every visible (or solid) layout object to `model`, transformed into
/// pack space. Objects whose asset is missing are reported, not dropped from
/// the layout: the layout file is never changed here. Objects gameplay can
/// show or hide ([`crate::world_logic::switchable`]) are left out: the game
/// draws them, and switches their collision, one by one.
pub fn place_layout(
    model: &mut gltf_model::Model,
    layout: &world_layout::Layout,
    assets: &mut AssetResolver,
) -> PlaceReport {
    let mut report = PlaceReport::default();
    let switchable = crate::world_logic::switchable(layout);
    for node in &layout.nodes {
        let Some(asset) = &node.asset else {
            // Only a lamp, as interiors have them.
            if layout.effective_visible(node.id) {
                place_light(model, node);
            }
            continue;
        };
        if switchable.contains(&node.id) {
            continue;
        }
        if matches!(asset, world_layout::AssetRef::Builtin(name) if crate::builtin_assets::editor_only(name))
        {
            // Gameplay markers only show in Build Mode.
            continue;
        }
        let visible = layout.effective_visible(node.id);
        let solid = layout.effective_collision(node.id);
        if !visible && !solid {
            continue;
        }
        let source = match node_model(node, assets) {
            Ok(source) => source,
            Err(error) => {
                report.problems.push(format!(
                    "object {} ({}) is missing its model: {error:#}",
                    node.id, node.name
                ));
                continue;
            }
        };
        let (drawn, collision) = source.transformed(node.transform.matrix());
        if visible {
            let matrix = node.transform.matrix();
            model.water.extend(
                source
                    .water
                    .iter()
                    .map(|t| t.map(|p| matrix.transform_point3(Vec3::from_array(p)).to_array())),
            );
        }
        if visible {
            place_light(model, node);
            // The lamps in a saved model.
            let matrix = node.transform.matrix();
            model
                .lamps
                .extend(source.lamps.iter().map(|l| l.placed(matrix)));
            model.triangles += source.triangles;
            // `reach` may be shorter than `drawn`: the rest is `Near`.
            model.reach.resize(model.drawn.len(), Reach::Near);
            model.reach.extend(&source.reach);
            model.drawn.extend(drawn);
            for (key, texture) in &source.textures {
                model
                    .textures
                    .entry(key.clone())
                    .or_insert_with(|| texture.clone());
            }
        }
        if solid {
            model.collision.extend(collision);
        }
        report.placed += 1;
    }
    report
}

/// The light of `node`, if it has one, with its glow.
fn place_light(model: &mut gltf_model::Model, node: &world_layout::Node) {
    let Some(light) = &node.light else { return };
    let matrix = node.transform.matrix();
    let glow = crate::lights::point_light_model(light);
    model.lamps.extend(crate::lights::Lamp::of(light, matrix));
    model.drawn.extend(glow.transformed(matrix).0);
    model.reach.resize(model.drawn.len(), Reach::Near);
    for (key, texture) in glow.textures {
        model.textures.entry(key).or_insert(texture);
    }
}

/// The model a layout object shows: its sculpted terrain, its road, or its
/// asset.
pub fn node_model(
    node: &world_layout::Node,
    assets: &mut AssetResolver,
) -> Result<std::sync::Arc<gltf_model::Model>> {
    if let Some(terrain) = &node.terrain {
        return Ok(std::sync::Arc::new(crate::terrain::model(terrain)));
    }
    if let Some(road) = &node.road {
        return Ok(std::sync::Arc::new(crate::road::model(road)));
    }
    if let Some(part) = &node.part {
        return Ok(std::sync::Arc::new(crate::part::model(part)));
    }
    let asset = node.asset.as_ref().context("a group has no model")?;
    assets.model(asset)
}

/// Finds and caches the models layout objects refer to.
pub struct AssetResolver {
    own: PathBuf,
    pack_dirs: Vec<PathBuf>,
    cache: HashMap<
        world_layout::AssetRef,
        std::result::Result<std::sync::Arc<gltf_model::Model>, String>,
    >,
    /// Saved models being put together now: one inside itself is refused.
    composing: Vec<world_layout::AssetRef>,
    images: gltf_model::SharedImages,
}
impl AssetResolver {
    /// Resolve `self:` paths in `own_folder` and `pack:` ids in the usual
    /// content folders plus the folder that holds this pack.
    pub fn new(own_folder: &Path) -> Self {
        let mut pack_dirs = crate::content::pack_dirs();
        if let Some(parent) = own_folder.parent() {
            pack_dirs.insert(0, parent.to_path_buf());
        }
        Self::with_dirs(own_folder, pack_dirs)
    }
    pub fn with_dirs(own_folder: &Path, pack_dirs: Vec<PathBuf>) -> Self {
        Self {
            own: own_folder.to_path_buf(),
            pack_dirs,
            cache: HashMap::new(),
            composing: Vec::new(),
            images: HashMap::new(),
        }
    }
    pub fn own_folder(&self) -> &Path {
        &self.own
    }
    /// Where a file asset lives on this computer, or None for built-ins.
    pub fn path(&self, asset: &world_layout::AssetRef) -> Result<Option<PathBuf>> {
        use world_layout::AssetRef;
        Ok(match asset {
            AssetRef::Builtin(_) => None,
            AssetRef::Own(path) => Some(inside(&self.own, path)?),
            AssetRef::Pack { id, path } => {
                let folder = self
                    .pack_dirs
                    .iter()
                    .find_map(|dir| resolve(id, dir).ok())
                    .with_context(|| format!("content pack {id:?} is not installed"))?;
                Some(inside(&folder, path)?)
            }
        })
    }
    /// The asset's model in its own space (glTF axes, origin at its origin).
    pub fn model(
        &mut self,
        asset: &world_layout::AssetRef,
    ) -> Result<std::sync::Arc<gltf_model::Model>> {
        if let Some(cached) = self.cache.get(asset) {
            return cached.clone().map_err(anyhow::Error::msg);
        }
        let loaded = if crate::saved_model::path_of(asset).is_some() {
            self.compose(asset)
        } else {
            self.load(asset)
        }
        .map(std::sync::Arc::new);
        let stored = loaded
            .as_ref()
            .map(Clone::clone)
            .map_err(|e| format!("{e:#}"));
        self.cache.insert(asset.clone(), stored);
        loaded
    }
    /// Forget cached models, so files changed on disk load again.
    pub fn clear(&mut self) {
        self.cache.clear();
        self.images.clear();
    }
    /// Forget one cached model (a saved model that was just written).
    pub fn forget(&mut self, asset: &world_layout::AssetRef) {
        self.cache.remove(asset);
    }
    /// A saved model as one model: everything in it, about its pivot.
    fn compose(&mut self, asset: &world_layout::AssetRef) -> Result<gltf_model::Model> {
        ensure!(!self.composing.contains(asset), "{asset} contains itself");
        let path = self.path(asset)?.context("a saved model is a file")?;
        let saved = crate::saved_model::SavedModel::read(&path)?;
        self.composing.push(asset.clone());
        let mut model = gltf_model::Model::default();
        let report = place_layout(&mut model, &saved.layout.resolved(), self);
        self.composing.pop();
        // A missing piece leaves a gap; nothing at all is an error.
        if let (0, Some(problem)) = (report.placed, report.problems.first()) {
            anyhow::bail!("{problem}");
        }
        Ok(model)
    }
    fn load(&mut self, asset: &world_layout::AssetRef) -> Result<gltf_model::Model> {
        match self.path(asset)? {
            None => {
                let world_layout::AssetRef::Builtin(name) = asset else {
                    unreachable!()
                };
                crate::builtin_assets::model(name)
                    .with_context(|| format!("SARE has no built-in asset {name:?}"))
            }
            Some(path) => {
                ensure!(path.is_file(), "{} does not exist", path.display());
                let mut model =
                    gltf_model::load_sharing(&path, &format!("asset:{asset}"), &mut self.images)?;
                share_textures(&mut model);
                Ok(model)
            }
        }
    }
}

/// How the key of a texture named after its content starts.
const CONTENT_KEY: &str = "image:";

/// The texture key means the same picture in every model, so models can share
/// one upload of it. Other keys are only unique within their model.
pub fn is_shared_texture(key: &str) -> bool {
    let key = &key[gltf_model::drawn_as(key).len()..];
    key.starts_with(gltf_model::SHARED_KEY) || key.starts_with(CONTENT_KEY)
}

/// Name a model's textures after what is in them, so models that use the same
/// image (a building kit's brick wall, say) share one texture and are drawn
/// together instead of once per model.
pub(crate) fn share_textures(model: &mut gltf_model::Model) {
    use std::hash::{Hash, Hasher};
    let mut names = HashMap::new();
    for (key, texture) in std::mem::take(&mut model.textures) {
        let drawn_as = gltf_model::drawn_as(&key);
        if key[drawn_as.len()..].starts_with(gltf_model::SHARED_KEY)
            || key.starts_with(gltf_model::SCREEN_KEY)
        {
            model.textures.insert(key, texture);
            continue;
        }
        let mut hash = std::hash::DefaultHasher::new();
        (
            texture.width,
            texture.height,
            &texture.rgba[..],
            &texture.surface,
        )
            .hash(&mut hash);
        let shared = format!("{drawn_as}{CONTENT_KEY}{:016x}", hash.finish());
        names.insert(key, shared.clone());
        model.textures.insert(shared, texture);
    }
    let still = model.drawn.iter_mut().chain(&mut model.collision);
    let moving = model
        .animation
        .iter_mut()
        .flat_map(|m| m.still.iter_mut().chain(m.parts.iter_mut().flatten()));
    for batch in still.chain(moving) {
        if let Some(shared) = names.get(&batch.key) {
            batch.key.clone_from(shared);
        }
    }
}

/// Side of the square map cells pack worlds are cut into for culling, in metres.
pub const CELL_SIZE: f32 = 250.0;

/// Cut still batches into `cell`-sized squares (by triangle centre) so each
/// piece gets its own bounds. Small worlds that fit in one cell stay as they
/// are; animated batches, doors and room batches are never cut.
pub fn split_into_cells(batches: Vec<crate::Batch>, cell: f32) -> Vec<crate::Batch> {
    let mut out = Vec::with_capacity(batches.len());
    for batch in batches {
        if batch.animated
            || batch.uv_animation.is_some()
            || batch.map_door.is_some()
            || batch.mlo_entity.is_some()
            || batch.vertices.len() < 3 * 2048
        {
            out.push(batch);
            continue;
        }
        let cells = cells_of(&batch.vertices, cell);
        if cells.len() == 1 {
            out.push(batch);
            continue;
        }
        for vertices in cells.into_values() {
            out.push(crate::Batch {
                key: batch.key.clone(),
                vertices,
                alpha: batch.alpha,
                animated: false,
                uv_animation: None,
                map_door: None,
                mlo_entity: None,
            });
        }
    }
    out
}

/// Triangles grouped by the `cell`-sized map square their centre is in
/// (glTF x and z).
fn cells_of(
    vertices: &[crate::Vertex],
    cell: f32,
) -> std::collections::BTreeMap<(i32, i32), Vec<crate::Vertex>> {
    let mut cells: std::collections::BTreeMap<(i32, i32), Vec<crate::Vertex>> =
        std::collections::BTreeMap::new();
    for tri in vertices.as_chunks::<3>().0 {
        let x = (tri[0].position[0] + tri[1].position[0] + tri[2].position[0]) / 3.0;
        let z = (tri[0].position[2] + tri[1].position[2] + tri[2].position[2]) / 3.0;
        let key = ((x / cell).floor() as i32, (z / cell).floor() as i32);
        cells.entry(key).or_default().extend_from_slice(tri);
    }
    cells
}

/// Worlds wider than this (metres, either way) are streamed around the
/// player instead of loaded whole.
pub const STREAM_EXTENT: f32 = 2000.0;
/// Full detail (`Near` meshes) and collision are loaded this far round the
/// player; beyond it only `GROUND_` meshes and `FAR_` stand-ins are drawn.
pub const DETAIL_RADIUS: f32 = 700.0;
/// Worlds that come with `FAR_` stand-ins swap to them this far away already.
/// Props and collision still reach `DETAIL_RADIUS`.
pub const STAND_IN_RADIUS: f32 = 450.0;

/// The triangles of one drawn batch inside one map cell, in glTF space.
struct CellBatch {
    cell: (i32, i32),
    reach: Reach,
    key: String,
    alpha: bool,
    vertices: Vec<crate::Vertex>,
}

/// A big pack world cut into map cells.
struct Streamed {
    /// `Near` meshes are drawn this far round the player.
    detail: f32,
    drawn: Vec<CellBatch>,
    collision: Vec<((i32, i32), Vec<crate::Vertex>)>,
}
impl Streamed {
    /// Cut `model` into cells when it is big enough to need it. The cut
    /// geometry moves out of the model so it is kept only once.
    fn build(model: &mut gltf_model::Model) -> Option<Self> {
        let (mut lo, mut hi) = ([f32::MAX; 2], [f32::MIN; 2]);
        // Ground, sea and mountains (`GROUND_`) are drawn to the horizon
        // either way, so a wide backdrop does not make a small town stream.
        let detail = model
            .drawn
            .iter()
            .enumerate()
            .filter(|(i, _)| model.reach.get(*i) != Some(&Reach::Always));
        for v in detail.flat_map(|(_, b)| &b.vertices) {
            lo = [lo[0].min(v.position[0]), lo[1].min(v.position[2])];
            hi = [hi[0].max(v.position[0]), hi[1].max(v.position[2])];
        }
        let big = (hi[0] - lo[0]).max(hi[1] - lo[1]) > STREAM_EXTENT;
        let still = model
            .drawn
            .iter()
            .all(|b| !b.animated && b.uv_animation.is_none() && b.map_door.is_none());
        if !big || !still || model.animation.is_some() {
            return None;
        }
        let detail = if model.reach.contains(&Reach::Far) {
            STAND_IN_RADIUS
        } else {
            DETAIL_RADIUS
        };
        let mut drawn = Vec::new();
        for (i, batch) in std::mem::take(&mut model.drawn).into_iter().enumerate() {
            let reach = model.reach.get(i).copied().unwrap_or_default();
            for (cell, vertices) in cells_of(&batch.vertices, CELL_SIZE) {
                drawn.push(CellBatch {
                    cell,
                    reach,
                    key: batch.key.clone(),
                    alpha: batch.alpha,
                    vertices,
                });
            }
        }
        model.reach.clear();
        let mut collision = Vec::new();
        for batch in std::mem::take(&mut model.collision) {
            collision.extend(cells_of(&batch.vertices, CELL_SIZE));
        }
        Some(Self {
            detail,
            drawn,
            collision,
        })
    }
    fn cells(&self) -> usize {
        let mut cells: Vec<_> = self.drawn.iter().map(|d| d.cell).collect();
        cells.sort_unstable();
        cells.dedup();
        cells.len()
    }
    /// What to load with the player at `player` (glTF x, z): drawn batches
    /// and collision, moved by `offset`.
    fn around(&self, player: [f32; 2], offset: Vec3) -> (Vec<crate::Batch>, Vec<crate::Batch>) {
        let distance = |(x, z): (i32, i32)| {
            let cx = (x as f32 + 0.5) * CELL_SIZE - player[0];
            let cz = (z as f32 + 0.5) * CELL_SIZE - player[1];
            (cx * cx + cz * cz).sqrt()
        };
        let moved = |vertices: &[crate::Vertex]| {
            vertices
                .iter()
                .map(|v| crate::Vertex {
                    position: (Vec3::from_array(v.position) + offset).to_array(),
                    ..*v
                })
                .collect::<Vec<_>>()
        };
        let batch = |key: &str, alpha: bool, vertices: Vec<crate::Vertex>| crate::Batch {
            key: key.to_string(),
            vertices,
            alpha,
            animated: false,
            uv_animation: None,
            map_door: None,
            mlo_entity: None,
        };
        let drawn = self
            .drawn
            .iter()
            .filter(|d| {
                let near = distance(d.cell) <= self.detail;
                match d.reach {
                    Reach::Always => true,
                    Reach::Near => near,
                    Reach::Far => !near,
                }
            })
            .map(|d| batch(&d.key, d.alpha, moved(&d.vertices)))
            .collect();
        let solid: Vec<crate::Vertex> = self
            .collision
            .iter()
            .filter(|(cell, _)| distance(*cell) <= DETAIL_RADIUS + CELL_SIZE)
            .flat_map(|(_, vertices)| moved(vertices))
            .collect();
        (drawn, vec![batch("collision", false, solid)])
    }
}

impl WorldSource for PackWorld {
    fn name(&self) -> &str {
        &self.manifest.name
    }
    fn detailed_places(&self) -> Vec<([f32; 2], f32)> {
        let props = self.props.iter().flat_map(|props| props.detailed_places());
        props
            .map(|([x, z], reach)| ([ANCHOR[0] + x, ANCHOR[1] - z], reach))
            .collect()
    }
    fn load(&mut self, center: [f32; 2], origin: [f32; 2], _radius: f32) -> Result<Scene> {
        let offset = Vec3::new(ANCHOR[0] - origin[0], 0.0, origin[1] - ANCHOR[1]);
        let player = [center[0] - ANCHOR[0], ANCHOR[1] - center[1]];
        let (mut batches, mut collision) = match &self.streamed {
            // Big worlds: full detail and collision near the player only.
            Some(streamed) => streamed.around(player, offset),
            None => {
                let (batches, collision) = self.model.translated(offset);
                // Leave out FAR_ stand-ins and cut big batches into map cells
                // so the renderer can skip the cells the camera does not see.
                let batches = batches
                    .into_iter()
                    .enumerate()
                    .filter(|(i, _)| self.model.reach.get(*i) != Some(&Reach::Far))
                    .map(|(_, b)| b)
                    .collect();
                (split_into_cells(batches, CELL_SIZE), collision)
            }
        };
        if let Some(props) = &self.props {
            let (drawn, solid) = if self.streamed.is_some() {
                props.around(
                    Some(player),
                    DETAIL_RADIUS,
                    DETAIL_RADIUS + CELL_SIZE,
                    CELL_SIZE,
                )
            } else {
                // Small worlds draw every copy, each at the level for its
                // distance (the world reloads as the player moves on).
                props.around(Some(player), f32::MAX, f32::MAX, CELL_SIZE)
            };
            let moved = gltf_model::Model {
                drawn,
                collision: solid,
                ..Default::default()
            }
            .translated(offset);
            batches.extend(moved.0);
            collision.extend(moved.1);
        }
        let props = self.props.iter().flat_map(crate::pack_props::Props::lamps);
        let near = |lamp: &crate::lights::Lamp| {
            let [x, _, z] = lamp.position.to_array();
            (x - player[0]).hypot(z - player[1]) < DETAIL_RADIUS
        };
        let lamps = props
            .chain(self.model.lamps.iter().copied())
            .filter(near)
            .map(|lamp| crate::lights::Lamp {
                position: lamp.position + offset,
                ..lamp
            })
            .collect();
        let collision = CollisionWorld::from_batches(&collision);
        let textures: HashMap<_, _> = self.model.textures.clone();
        let triangles = batches.iter().map(|b| b.vertices.len() / 3).sum();
        Ok(Scene {
            vehicle_handling: vehicle::Handling::default(),
            water: self.water.clone(),
            lamps,
            triangles,
            batches,
            textures,
            placements: 1,
            animation: None,
            collision: Some(collision),
            vehicle_pieces: HashMap::new(),
        })
    }
    fn spawn(&self) -> Option<[f32; 3]> {
        let [east, north, up] = self.manifest.world.spawn;
        Some([ANCHOR[0] + east, ANCHOR[1] + north, up])
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn big_worlds_stream_detail_near_the_player_and_stand_ins_far_away() {
        use crate::gltf_model::{Model, Reach};
        let tri = |x: f32, z: f32| {
            [[x, 0.0, z], [x + 1.0, 0.0, z], [x, 0.0, z + 1.0]].map(|position| crate::Vertex {
                position,
                uv: [0.0; 2],
                color: [1.0; 4],
            })
        };
        // A 3 km world: something at the start and something 2.5 km away,
        // each as detail, a far stand-in and ground.
        let batch = |key: &str| crate::Batch {
            key: key.into(),
            vertices: [tri(10.0, 10.0), tri(2510.0, 10.0)].concat(),
            alpha: false,
            animated: false,
            uv_animation: None,
            map_door: None,
            mlo_entity: None,
        };
        let mut model = Model {
            drawn: vec![batch("detail"), batch("far"), batch("ground")],
            reach: vec![Reach::Near, Reach::Far, Reach::Always],
            collision: vec![batch("solid")],
            ..Default::default()
        };
        let streamed = super::Streamed::build(&mut model).expect("a 2.5 km world streams");
        assert!(model.drawn.is_empty(), "geometry is kept only once");
        let (drawn, collision) = streamed.around([0.0, 0.0], glam::Vec3::ZERO);
        let at = |key: &str| -> Vec<f32> {
            drawn
                .iter()
                .filter(|b| b.key == key)
                .map(|b| b.vertices[0].position[0])
                .collect()
        };
        assert_eq!(at("detail"), vec![10.0]);
        assert_eq!(at("far"), vec![2510.0]);
        assert_eq!(at("ground").len(), 2);
        assert_eq!(collision[0].vertices.len(), 3, "only nearby collision");
        assert_eq!(Reach::from_name("NOCOL_GROUND_Roads"), Some(Reach::Always));
        assert_eq!(Reach::from_name("FAR_Blocks"), Some(Reach::Far));
        assert_eq!(Reach::from_name("Buildings"), None);
    }

    #[test]
    fn stand_ins_replace_detail_sooner_but_collision_reaches_as_far() {
        use crate::gltf_model::{Model, Reach};
        let batch = |key: &str| crate::Batch {
            key: key.into(),
            // Cells centred 625 m and 2.6 km from the player.
            vertices: [510.0, 2510.0]
                .iter()
                .flat_map(|x| [[*x, 0.0, 10.0], [x + 1.0, 0.0, 10.0], [*x, 0.0, 11.0]])
                .map(|position| crate::Vertex {
                    position,
                    uv: [0.0; 2],
                    color: [1.0; 4],
                })
                .collect(),
            alpha: false,
            animated: false,
            uv_animation: None,
            map_door: None,
            mlo_entity: None,
        };
        // What is drawn 625 m away, and how many vertices are solid.
        let at_625_m = |other: Reach| {
            let mut model = Model {
                drawn: vec![batch("detail"), batch("other")],
                reach: vec![Reach::Near, other],
                collision: vec![batch("solid")],
                ..Default::default()
            };
            let streamed = super::Streamed::build(&mut model).unwrap();
            let (drawn, solid) = streamed.around([0.0, 125.0], glam::Vec3::ZERO);
            let mut keys: Vec<_> = drawn
                .iter()
                .filter(|b| b.vertices[1].position[0] < 1000.0)
                .map(|b| b.key.clone())
                .collect();
            keys.sort();
            (keys, solid[0].vertices.len())
        };
        assert_eq!(at_625_m(Reach::Far), (vec!["other".to_string()], 3));
        assert_eq!(
            at_625_m(Reach::Always),
            (vec!["detail".to_string(), "other".to_string()], 3),
            "without stand-ins the detail stays"
        );
    }

    #[test]
    fn lamps_light_without_a_model_and_inside_a_saved_one() {
        let lamp = r#""light":{"color":[1,1,1],"radius":10,"offset":[0,0,3]}"#;
        let read = |nodes: String| {
            crate::world_layout::Layout::from_json(&format!(
                r#"{{"format":"sare-world-layout","version":2,"next_id":9,"nodes":[{nodes}]}}"#
            ))
            .unwrap()
        };
        let mut assets = super::AssetResolver::new(std::path::Path::new("."));
        let mut saved = crate::gltf_model::Model::default();
        let alone = format!(r#"{{"id":1,"name":"lamp",{lamp}}}"#);
        super::place_layout(&mut saved, &read(alone.clone()), &mut assets);
        assert_eq!(saved.lamps.len(), 1, "a lamp without a model");
        assert_eq!((saved.drawn.len(), saved.reach.len()), (2, 2));
        let at = saved.lamps[0].position;
        assert!(at.abs_diff_eq(glam::Vec3::new(0.0, 3.0, 0.0), 1e-4));

        let mut hidden = crate::gltf_model::Model::default();
        let off = alone.replace(r#""id":1,"#, r#""id":1,"visible":false,"#);
        super::place_layout(&mut hidden, &read(off), &mut assets);
        assert!(hidden.lamps.is_empty());

        let house = r#"{"id":1,"name":"house","asset":"self:house.gltf",
            "transform":{"position":[5,7,0],"rotation":[0,0,0],"scale":[2,2,2]}}"#;
        let layout = read(house.into());
        let asset = layout.nodes[0].asset.clone().unwrap();
        assets.cache.insert(asset, Ok(std::sync::Arc::new(saved)));
        let mut world = crate::gltf_model::Model::default();
        super::place_layout(&mut world, &layout, &mut assets);
        let lamp = world.lamps[0];
        assert!(lamp
            .position
            .abs_diff_eq(glam::Vec3::new(5.0, 6.0, -7.0), 1e-4));
        assert_eq!(lamp.reach, 38.0);
    }

    #[test]
    fn layout_objects_keep_their_far_stand_ins_and_ground() {
        use crate::gltf_model::{Model, Reach};
        let layout = crate::world_layout::Layout::from_json(
            r#"{"format":"sare-world-layout","version":2,"next_id":3,"nodes":[
                {"id":1,"name":"a","asset":"builtin:cube"},
                {"id":2,"name":"b","asset":"self:house.gltf"}]}"#,
        )
        .unwrap();
        let batch = |key: &str| crate::Batch {
            key: key.into(),
            ..crate::builtin_assets::model("cube")
                .unwrap()
                .drawn
                .remove(0)
        };
        let mut assets = super::AssetResolver::new(std::path::Path::new("."));
        let house = Model {
            drawn: vec![batch("detail"), batch("far"), batch("ground")],
            reach: vec![Reach::Near, Reach::Far, Reach::Always],
            ..Default::default()
        };
        let near: Vec<_> = house.near().map(|b| b.key.as_str()).collect();
        assert_eq!(near, ["detail", "ground"]);
        let asset = layout.nodes[1].asset.clone().unwrap();
        assets.cache.insert(asset, Ok(std::sync::Arc::new(house)));
        let mut model = Model::default();
        assert_eq!(
            super::place_layout(&mut model, &layout, &mut assets).placed,
            2
        );
        let cube = model.drawn.len() - 3;
        assert!(model.reach[..cube].iter().all(|r| *r == Reach::Near));
        assert_eq!(
            model.reach[cube..],
            [Reach::Near, Reach::Far, Reach::Always]
        );
    }

    #[test]
    fn big_batches_are_cut_into_map_cells() {
        let vertex = |x: f32, z: f32| crate::Vertex {
            position: [x, 0.0, z],
            uv: [0.0, 0.0],
            color: [1.0; 4],
        };
        let mut vertices = Vec::new();
        for i in 0..4096 {
            // half the triangles near the origin, half 1 km away
            let x = if i % 2 == 0 { 10.0 } else { 1010.0 };
            vertices.extend([vertex(x, 0.0), vertex(x + 1.0, 0.0), vertex(x, 1.0)]);
        }
        let batch = crate::Batch {
            key: "ground".into(),
            vertices,
            alpha: false,
            animated: false,
            uv_animation: None,
            map_door: None,
            mlo_entity: None,
        };
        let cut = super::split_into_cells(vec![batch], super::CELL_SIZE);
        assert_eq!(cut.len(), 2);
        assert!(cut
            .iter()
            .all(|b| b.key == "ground" && b.vertices.len() == 3 * 2048));
    }

    use super::*;
    use crate::gltf_model::tests::quad_glb;

    fn pack(dir: &Path, manifest: &str) {
        std::fs::create_dir_all(dir).unwrap();
        std::fs::write(dir.join(MANIFEST), manifest).unwrap();
        std::fs::write(dir.join("world.glb"), quad_glb("Ground", [0.0, 0.0, 0.0])).unwrap();
    }
    const GOOD: &str = r#"{"id":"tiny","name":"Tiny","version":"1.0.0","license":"CC0-1.0",
        "world":{"scene":"world.glb","spawn":[0,0,0]}}"#;

    #[test]
    fn many_parts_draw_in_one_batch_per_texture() {
        use crate::world_layout::{Node, Part, PartMaterial, PartShape};
        let dir = std::env::temp_dir().join(format!("sare-merge-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(
            dir.join(MANIFEST),
            r#"{"id":"parts","name":"Parts","version":"1.0.0","license":"CC0-1.0",
                "world":{"layout":"layout.json","spawn":[0,0,0]}}"#,
        )
        .unwrap();
        let mut layout = world_layout::Layout::default();
        for i in 0..50 {
            let id = layout.allocate_id();
            let mut part = Part::new(PartShape::Block, [10.0, 10.0, 12.0]);
            part.material = if i % 2 == 0 {
                PartMaterial::ApartmentShops
            } else {
                PartMaterial::Concrete
            };
            let mut node = Node::object(
                id,
                format!("Block {i}"),
                world_layout::AssetRef::Builtin("part".into()),
                world_layout::Transform::at([i as f32 * 12.0, 0.0, 0.0]),
            );
            node.part = Some(part);
            layout.nodes.push(node);
        }
        layout.write(&dir.join("layout.json")).unwrap();
        let world = PackWorld::open(&dir).unwrap();
        let mut keys: Vec<_> = world.model.drawn.iter().map(|b| b.key.as_str()).collect();
        keys.sort_unstable();
        assert_eq!(
            keys,
            [
                "builtin:facade/apartment",
                "builtin:facade/shopfront",
                "builtin:material/concrete"
            ]
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn map_images_are_cut_into_pieces_placed_in_the_world() {
        let texture = crate::Texture {
            width: 1500,
            height: 600,
            rgba: vec![255; 1500 * 600 * 4].into(),
            has_alpha: false,
            surface: Default::default(),
        };
        let bounds = RadarBounds {
            min: [-750.0, -300.0],
            max: [750.0, 300.0],
        };
        let tiles = radar_pieces(&texture, &bounds);
        assert_eq!(tiles.len(), 2);
        assert_eq!(
            (tiles[0].texture.width, tiles[1].texture.width),
            (1024, 476)
        );
        assert_eq!(tiles[0].min, [ANCHOR[0] - 750.0, ANCHOR[1] - 300.0]);
        assert_eq!(tiles[0].max, [ANCHOR[0] + 274.0, ANCHOR[1] + 300.0]);
        assert_eq!(tiles[1].max, [ANCHOR[0] + 750.0, ANCHOR[1] + 300.0]);
        assert_eq!(tiles[1].texture.rgba.len(), 476 * 600 * 4);
        let folder = std::env::temp_dir().join(format!("sare-radar-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        assert!(load_radar(&folder).unwrap().is_none());
        std::fs::remove_dir_all(&folder).unwrap();
    }

    #[test]
    fn water_meshes_become_the_scene_water() {
        let root = std::env::temp_dir().join(format!("sare-pack-water-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        std::fs::write(root.join(MANIFEST), GOOD).unwrap();
        std::fs::write(
            root.join("world.glb"),
            quad_glb("GROUND_Water", [0.0, -0.5, 0.0]),
        )
        .unwrap();
        let mut world = PackWorld::open(&root).unwrap();
        let scene = world.load(ANCHOR, ANCHOR, 300.0).unwrap();
        let water = scene.water.expect("pack water");
        assert_eq!(
            water.level_at([ANCHOR[0] + 0.5, ANCHOR[1] - 0.5]),
            Some(-0.5)
        );
        assert_eq!(water.level_at([ANCHOR[0] + 5.0, ANCHOR[1]]), None);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn a_pack_loads_resolves_and_spawns_on_solid_ground() {
        let root = std::env::temp_dir().join(format!("sare-pack-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        pack(&root.join("my-folder"), GOOD);
        let folder = resolve("tiny", &root).unwrap();
        assert_eq!(folder, root.join("my-folder"));
        assert_eq!(
            resolve(folder.to_str().unwrap(), Path::new("nowhere")).unwrap(),
            folder
        );
        assert!(resolve("missing", &root).is_err());
        assert_eq!(list(&root).len(), 1);

        let mut world = PackWorld::open(&folder).unwrap();
        assert_eq!(world.name(), "Tiny");
        let origin = [ANCHOR[0] - 5.0, ANCHOR[1]];
        let scene = world.load(origin, origin, 300.0).unwrap();
        let [x, y, z] = world.spawn().unwrap();
        let point = Vec3::new(x - origin[0], z, origin[1] - y);
        assert!((point.x - 5.0).abs() < 1e-4);
        let collision = scene.collision.unwrap();
        assert!(collision.standing_at(point, z + 2.0).is_some());
        std::fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn manifests_need_an_id_licence_and_known_fields() {
        let bad = |text: &str| -> bool {
            serde_json::from_str::<Manifest>(text)
                .map_err(anyhow::Error::from)
                .and_then(|m| m.validate())
                .is_err()
        };
        assert!(!bad(GOOD));
        assert!(bad(&GOOD.replace("CC0-1.0", " ")));
        assert!(bad(&GOOD.replace("\"tiny\"", "\"Tiny Pack\"")));
        assert!(bad(&GOOD.replace("\"version\"", "\"verison\"")));
        assert!(inside(Path::new("p"), "../x.glb").is_err());
        assert!(inside(Path::new("p"), "/abs.glb").is_err());
    }
}
