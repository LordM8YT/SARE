//! glTF 2.0 models (`.glb`, or `.gltf` with external `.bin`/`.png` files),
//! the open format Blender and most 3D tools export. This lets creators make
//! SARE content without any RenderWare tooling. See docs/content-packs.md.
//!
//! Coordinates: glTF is Y-up, metres, with -Z pointing "forward". SARE's
//! runtime space is also Y-up with -Z pointing north, so a model exported
//! from Blender with the default "+Y Up" setting keeps Blender's axes:
//! Blender X = east, Blender Y = north, Blender Z = up.
//!
//! Supported: triangle meshes with node transforms, vertex colours, the base
//! colour factor and base colour texture of each material, its normal and
//! roughness/metal textures (see [`crate::surface`]; PNG or JPEG), and the
//! OPAQUE/MASK/BLEND alpha modes. Lighting is baked into vertex colours from
//! the normals, as the renderer expects pre-lit geometry. Not supported yet:
//! skins, animation, morph targets, KTX2 textures and data: URIs.
use crate::{
    lights::MusicBand,
    surface::{self, Tilt},
    Batch, Vertex,
};
use anyhow::{ensure, Context, Result};
use glam::{Mat4, Vec3};
use sa_assets::Texture;
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;

/// Largest model file read, in bytes.
pub const MAX_FILE_BYTES: u64 = 256 * 1024 * 1024;
/// Largest number of triangles one model may add.
pub const MAX_TRIANGLES: usize = 4_000_000;

/// What a mesh node is used for, from its name in the 3D tool.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Role {
    /// Drawn and solid (the default).
    Solid,
    /// `COL_…`: invisible collision only.
    CollisionOnly,
    /// `NOCOL_…`: drawn, but players and cars pass through it.
    DrawOnly,
}
impl Role {
    pub fn from_name(name: &str) -> Self {
        let upper = name.to_ascii_uppercase();
        if upper.starts_with("NOCOL_") || upper.starts_with("NOCOL.") {
            Self::DrawOnly
        } else if upper.starts_with("COL_") || upper.starts_with("COL.") {
            Self::CollisionOnly
        } else {
            Self::Solid
        }
    }
}

/// How far from the player a mesh is drawn in a big, streamed pack world,
/// from its name in the 3D tool (after any `COL_`/`NOCOL_`). Small worlds
/// are loaded whole and ignore this, except that `FAR_` stand-ins are left
/// out.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub enum Reach {
    /// Drawn and solid near the player only (the default).
    #[default]
    Near,
    /// `GROUND_…` or `TERRAIN_…`: drawn to the horizon (ground, water,
    /// mountains), solid near the player.
    Always,
    /// `FAR_…`: a cheap stand-in drawn only where the `Near` detail is not
    /// loaded. Never solid.
    Far,
}
impl Reach {
    pub fn from_name(name: &str) -> Option<Self> {
        let upper = name.to_ascii_uppercase();
        let rest = ["NOCOL_", "NOCOL.", "COL_", "COL."]
            .iter()
            .find_map(|p| upper.strip_prefix(p))
            .unwrap_or(&upper);
        if rest.starts_with("GROUND_") || rest.starts_with("TERRAIN_") {
            Some(Self::Always)
        } else if rest.starts_with("FAR_") {
            Some(Self::Far)
        } else {
            None
        }
    }
}

/// `WATER` or `WATER_…` (also after `NOCOL_`/`COL_` and `GROUND_`/`TERRAIN_`): a water
/// surface. It is drawn, never solid, and players swim below it.
pub fn is_water(name: &str) -> bool {
    let upper = name.to_ascii_uppercase();
    let rest = ["NOCOL_", "NOCOL.", "COL_", "COL."]
        .iter()
        .find_map(|p| upper.strip_prefix(p))
        .unwrap_or(&upper);
    let rest = ["GROUND_", "TERRAIN_"]
        .iter()
        .find_map(|p| rest.strip_prefix(p))
        .unwrap_or(rest);
    rest == "WATER" || rest.starts_with("WATER_") || rest.starts_with("WATER.")
}

/// How the texture key of a video screen starts; the material's name follows.
pub const SCREEN_KEY: &str = "screen:";
/// The key of a material called `VIDEO_SCREEN` or `VIDEO_SCREEN_…`: a surface
/// that players can show a video on. Surfaces with the same name show the
/// same video, all of it from UV 0,0 to 1,1.
fn screen_key(material: &str) -> Option<String> {
    let name = material.to_ascii_lowercase();
    // Blender names copies `.001`; they are the same screen.
    let name = name.split('.').next().unwrap_or_default();
    (name == "video_screen" || name.starts_with("video_screen_"))
        .then(|| format!("{SCREEN_KEY}{name}"))
}

/// How the texture key of a water surface starts: natural light lets it mirror
/// the sky.
pub const WATER_KEY: &str = "water:";
/// The start of a texture key that says how the surface is drawn, if any.
pub fn drawn_as(key: &str) -> &'static str {
    [SKY_KEY, WATER_KEY]
        .into_iter()
        .find(|start| key.starts_with(start))
        .unwrap_or("")
}
/// Water, by its mesh (`is_water`) or by a material such as `pool_water`.
fn is_water_material(material: &str) -> bool {
    let name = material.to_ascii_lowercase();
    let name = name.split('.').next().unwrap_or_default();
    name == "water" || name.starts_with("water_") || name.ends_with("_water")
}
/// How the texture key of a painted sky starts.
pub const SKY_KEY: &str = "sky:";
/// A material called `SKY` or `SKY_…`, or anything that ends in `_sky`: the
/// inside of a painted sky. Natural light has a sky of its own and hides it.
fn is_sky(material: &str) -> bool {
    let name = material.to_ascii_lowercase();
    let name = name.split('.').next().unwrap_or_default();
    name == "sky" || name.starts_with("sky_") || name.ends_with("_sky")
}

/// A loaded model in glTF space (Y up, -Z north), already lit.
#[derive(Default)]
pub struct Model {
    /// Drawn geometry, one batch per texture, alpha mode and reach.
    pub drawn: Vec<Batch>,
    /// The reach of each `drawn` batch, in the same order. Batches added
    /// later (Build Mode objects) have none and count as `Near`.
    pub reach: Vec<Reach>,
    /// Geometry that should collide: solid drawn meshes plus `COL_` meshes.
    pub collision: Vec<Batch>,
    pub textures: HashMap<String, Texture>,
    /// Drawn triangles.
    pub triangles: usize,
    /// Moving parts, when the file has node animations. `drawn` still has
    /// every part where it rests.
    pub animation: Option<Moving>,
    /// Triangles of the `WATER_` surfaces, in glTF space.
    pub water: Vec<[[f32; 3]; 3]>,
    /// Lamps of the objects placed in it, in glTF space.
    pub lamps: Vec<crate::lights::Lamp>,
}

/// A model's moving parts, split from its still geometry.
#[derive(Default)]
pub struct Moving {
    pub animation: crate::gltf_anim::Animation,
    /// Drawn geometry that never moves.
    pub still: Vec<Batch>,
    /// Drawn geometry of each part (order of `animation.parts`), at rest.
    pub parts: Vec<Vec<Batch>>,
}
impl Model {
    /// Move every vertex by `offset` (glTF/runtime space).
    /// What is drawn close by: everything except `FAR_` stand-ins.
    pub fn near(&self) -> impl Iterator<Item = &Batch> {
        self.drawn
            .iter()
            .enumerate()
            .filter(|(i, _)| self.reach.get(*i) != Some(&Reach::Far))
            .map(|(_, b)| b)
    }
    pub fn translated(&self, offset: Vec3) -> (Vec<Batch>, Vec<Batch>) {
        let shift = |batches: &[Batch]| {
            batches
                .iter()
                .map(|b| Batch {
                    key: b.key.clone(),
                    vertices: b
                        .vertices
                        .iter()
                        .map(|v| Vertex {
                            position: (Vec3::from_array(v.position) + offset).to_array(),
                            ..*v
                        })
                        .collect(),
                    alpha: b.alpha,
                    animated: false,
                    uv_animation: None,
                    map_door: None,
                    mlo_entity: None,
                })
                .collect::<Vec<_>>()
        };
        (shift(&self.drawn), shift(&self.collision))
    }
    /// Every vertex through `matrix` (glTF space in, glTF space out).
    pub fn transformed(&self, matrix: Mat4) -> (Vec<Batch>, Vec<Batch>) {
        let flip = matrix.determinant() < 0.0;
        let apply = |batches: &[Batch]| {
            batches
                .iter()
                .map(|b| {
                    let mut vertices: Vec<Vertex> = b
                        .vertices
                        .iter()
                        .map(|v| Vertex {
                            position: matrix
                                .transform_point3(Vec3::from_array(v.position))
                                .to_array(),
                            ..*v
                        })
                        .collect();
                    if flip {
                        // A mirrored object keeps its faces pointing outwards.
                        for triangle in vertices.as_chunks_mut::<3>().0 {
                            triangle.swap(1, 2);
                        }
                    }
                    Batch {
                        key: b.key.clone(),
                        vertices,
                        alpha: b.alpha,
                        animated: false,
                        uv_animation: None,
                        map_door: None,
                        mlo_entity: None,
                    }
                })
                .collect::<Vec<_>>()
        };
        (apply(&self.drawn), apply(&self.collision))
    }
}

/// Is this path a glTF model (by extension)?
pub fn is_gltf_path(path: &str) -> bool {
    let lower = path.to_ascii_lowercase();
    lower.ends_with(".glb") || lower.ends_with(".gltf")
}

impl Model {
    /// The drawn meshes as map-model geometry for native mods: Z-up model
    /// space like a DFF (glTF -Z north becomes +Y north), one material per
    /// batch, split into pieces of at most 65535 vertices. Texture names are
    /// the part of each batch key after `key_prefix:`, so the textures are
    /// found as `<key_prefix>:<name>` in the mod texture table.
    pub fn to_geometry(&self, key_prefix: &str) -> Vec<sa_assets::Geometry> {
        let mut out = Vec::new();
        let white = format!("{key_prefix}:white");
        for batch in &self.drawn {
            let texture = (batch.key != white)
                .then(|| batch.key.strip_prefix(&format!("{key_prefix}:")))
                .flatten()
                .map(str::to_owned);
            // Alpha below 255 marks the material as see-through, which also
            // keeps it out of the visible-triangle collision fallback.
            let alpha = if batch.alpha { 254 } else { 255 };
            let surface = (self.textures.get(&batch.key)).is_some_and(|t| !surface::is_painted(t));
            for chunk in batch.vertices.chunks(65535 / 3 * 3) {
                let to_u8 = |v: f32| (v.clamp(0.0, 1.0) * 255.0).round() as u8;
                let color = |v: &Vertex| match surface {
                    // Its colours say how it leans, and how bright it is.
                    true => [v.color[2], v.color[2], v.color[2], v.color[3]],
                    false => v.color,
                };
                out.push(sa_assets::Geometry {
                    positions: chunk
                        .iter()
                        .map(|v| [v.position[0], -v.position[2], v.position[1]])
                        .collect(),
                    normals: Vec::new(),
                    uvs: chunk.iter().map(|v| v.uv).collect(),
                    colors: chunk.iter().map(|v| color(v).map(to_u8)).collect(),
                    triangles: (0..chunk.len() as u16 / 3)
                        .map(|t| [t * 3, t * 3 + 1, t * 3 + 2, 0])
                        .collect(),
                    materials: vec![sa_assets::Material {
                        color: [255, 255, 255, alpha],
                        texture: texture.clone(),
                        uv_animation: None,
                    }],
                    road_signs: Vec::new(),
                    lights: Vec::new(),
                });
            }
        }
        out
    }
}

impl Model {
    /// The solid part (`COL_` meshes plus opaque, non-`NOCOL_` meshes) as a
    /// Z-up collision model like a COL file, or `None` if nothing is solid.
    pub fn to_collision(&self, name: &str) -> Option<sa_assets::col::CollisionModel> {
        let triangles: Vec<[[f32; 3]; 3]> = self
            .collision
            .iter()
            .flat_map(|b| b.vertices.as_chunks::<3>().0)
            .map(|t| {
                std::array::from_fn(|i| {
                    let p = t[i].position;
                    [p[0], -p[2], p[1]]
                })
            })
            .collect();
        let points = || triangles.iter().flatten();
        let min = std::array::from_fn(|a| points().map(|p| p[a]).fold(f32::INFINITY, f32::min));
        let max = std::array::from_fn(|a| points().map(|p| p[a]).fold(f32::NEG_INFINITY, f32::max));
        (!triangles.is_empty()).then(|| sa_assets::col::CollisionModel {
            name: name.to_owned(),
            triangles,
            min,
            max,
        })
    }
}

/// Load a `.glb` or `.gltf` file. Texture keys start with `key_prefix`, so
/// two models never share a texture by accident.
pub fn load(path: &Path, key_prefix: &str) -> Result<Model> {
    load_with(path, key_prefix, None)
}

/// Pictures beside `.gltf` files that were read already, by path. Models read
/// with the same one get the same texture under the same key, so a building
/// kit's wall is read once, kept once and drawn together.
pub type SharedImages = HashMap<PathBuf, Texture>;
/// How the key of such a texture starts; its path follows.
pub const SHARED_KEY: &str = "file:";

/// [`load`], sharing the pictures beside the model with others in `images`.
pub fn load_sharing(path: &Path, key_prefix: &str, images: &mut SharedImages) -> Result<Model> {
    load_with(path, key_prefix, Some(images))
}

fn load_with(path: &Path, key_prefix: &str, images: Option<&mut SharedImages>) -> Result<Model> {
    let bytes = read_file(path)?;
    let folder = path.parent().unwrap_or(Path::new("."));
    parse_sharing(&bytes, folder, key_prefix, images)
        .with_context(|| format!("loading {}", path.display()))
}

/// Read a model file, refusing files over [`MAX_FILE_BYTES`].
pub(crate) fn read_file(path: &Path) -> Result<Vec<u8>> {
    let size = fs::metadata(path)
        .with_context(|| format!("reading {}", path.display()))?
        .len();
    ensure!(
        size <= MAX_FILE_BYTES,
        "{} is larger than 256 MiB",
        path.display()
    );
    Ok(fs::read(path)?)
}

/// Read a file next to the model, refusing paths that leave its folder.
fn sibling(folder: &Path, uri: &str) -> Result<Vec<u8>> {
    ensure!(
        !uri.starts_with("data:"),
        "embedded data: URIs are not supported; export as .glb instead"
    );
    let relative = Path::new(uri);
    ensure!(
        relative
            .components()
            .all(|c| matches!(c, std::path::Component::Normal(_))),
        "{uri} must be a plain path inside the model's folder"
    );
    let path = folder.join(relative);
    ensure!(
        fs::metadata(&path)
            .with_context(|| format!("missing {}", path.display()))?
            .len()
            <= MAX_FILE_BYTES,
        "{uri} is larger than 256 MiB"
    );
    Ok(fs::read(path)?)
}

/// Read a glTF file's document and buffers, with every accessor checked to
/// stay inside its data.
pub(crate) fn open_document(bytes: &[u8], folder: &Path) -> Result<(gltf::Gltf, Vec<Vec<u8>>)> {
    let gltf = gltf::Gltf::from_slice(bytes).context("not a valid glTF 2.0 file")?;
    let mut buffers = Vec::new();
    for buffer in gltf.document.buffers() {
        let data = match buffer.source() {
            gltf::buffer::Source::Bin => gltf
                .blob
                .clone()
                .context("the .glb binary chunk is missing")?,
            gltf::buffer::Source::Uri(uri) => sibling(folder, uri)?,
        };
        ensure!(
            data.len() >= buffer.length(),
            "buffer {} is shorter than declared",
            buffer.index()
        );
        buffers.push(data);
    }

    check_ranges(&gltf.document, &buffers)?;
    Ok((gltf, buffers))
}

pub fn parse(bytes: &[u8], folder: &Path, key_prefix: &str) -> Result<Model> {
    parse_sharing(bytes, folder, key_prefix, None)
}

fn parse_sharing(
    bytes: &[u8],
    folder: &Path,
    key_prefix: &str,
    mut shared: Option<&mut SharedImages>,
) -> Result<Model> {
    let (gltf, buffers) = open_document(bytes, folder)?;
    // A broken animation never stops the model itself from loading.
    let animation =
        crate::gltf_anim::Animation::read(&gltf.document, &buffers).unwrap_or_else(|error| {
            eprintln!("glTF: animations ignored: {error:#}");
            None
        });
    let part_of: HashMap<usize, usize> = animation
        .as_ref()
        .map(|a| a.parts.iter().enumerate().map(|(i, &n)| (n, i)).collect())
        .unwrap_or_default();
    let mut moving = animation.map(|animation| Moving {
        parts: (0..animation.parts.len()).map(|_| Vec::new()).collect(),
        animation,
        still: Vec::new(),
    });

    let mut images: HashMap<usize, Option<String>> = HashMap::new();
    let mut model = Model::default();
    let white = format!("{key_prefix}:white");
    model.textures.insert(
        white.clone(),
        Texture {
            width: 1,
            height: 1,
            rgba: vec![255; 4].into(),
            has_alpha: false,
            surface: Default::default(),
        },
    );
    // (texture key, alpha) -> batch index, separately for drawn/collision.
    let mut drawn_slots: HashMap<(String, bool, Reach), usize> = HashMap::new();
    let mut collision_vertices: Vec<Vertex> = Vec::new();

    let scene = gltf
        .document
        .default_scene()
        .or_else(|| gltf.document.scenes().next())
        .context("the file has no scene")?;
    // (node, parent's matrix, role, reach, water, the part it moves with)
    let mut stack: Vec<(gltf::Node, Mat4, Role, Reach, bool, Option<usize>)> = scene
        .nodes()
        .map(|n| (n, Mat4::IDENTITY, Role::Solid, Reach::Near, false, None))
        .collect();
    let light = Vec3::new(0.35, 1.0, 0.25).normalize();
    let mut read_triangles = 0;
    while let Some((node, parent, parent_role, parent_reach, parent_water, parent_part)) =
        stack.pop()
    {
        ensure!(stack.len() < 100_000, "the node tree is too large");
        let transform = parent * Mat4::from_cols_array_2d(&node.transform().matrix());
        let mut role = Role::from_name(node.name().unwrap_or(""));
        if role == Role::Solid {
            role = parent_role;
        }
        let mut reach = Reach::from_name(node.name().unwrap_or("")).unwrap_or(parent_reach);
        let water = parent_water || is_water(node.name().unwrap_or(""));
        let part = part_of.get(&node.index()).copied().or(parent_part);
        for child in node.children() {
            stack.push((child, transform, role, reach, water, part));
        }
        let Some(mesh) = node.mesh() else { continue };
        if role == Role::Solid {
            role = Role::from_name(mesh.name().unwrap_or(""));
        }
        if reach == Reach::Near {
            reach = Reach::from_name(mesh.name().unwrap_or("")).unwrap_or(reach);
        }
        let water = water || is_water(mesh.name().unwrap_or(""));
        // Far stand-ins and water are never solid.
        if (reach == Reach::Far || water) && role != Role::CollisionOnly {
            role = Role::DrawOnly;
        }
        let normal_matrix = transform.inverse().transpose();
        for primitive in mesh.primitives() {
            if primitive.mode() != gltf::mesh::Mode::Triangles {
                eprintln!(
                    "glTF: skipping a non-triangle primitive in {:?}",
                    mesh.name()
                );
                continue;
            }
            let reader = primitive.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
            let Some(positions) = reader.read_positions() else {
                continue;
            };
            let positions: Vec<Vec3> = positions
                .map(|p| transform.transform_point3(Vec3::from_array(p)))
                .collect();
            let indices: Vec<u32> = match reader.read_indices() {
                Some(i) => i.into_u32().collect(),
                None => (0..positions.len() as u32).collect(),
            };
            ensure!(
                indices.iter().all(|&i| (i as usize) < positions.len()),
                "a mesh index is out of range"
            );
            let triangles = indices.len() / 3;
            if water {
                model.water.extend(
                    indices
                        .as_chunks::<3>()
                        .0
                        .iter()
                        .map(|t| t.map(|i| positions[i as usize].to_array())),
                );
            }
            read_triangles += triangles;
            ensure!(
                read_triangles <= MAX_TRIANGLES,
                "the model has more than {MAX_TRIANGLES} triangles"
            );
            let alpha = match primitive.material().alpha_mode() {
                gltf::material::AlphaMode::Opaque => false,
                gltf::material::AlphaMode::Mask | gltf::material::AlphaMode::Blend => true,
            };
            // See-through materials (glass, leaves) are drawn but not solid,
            // like alpha batches in the original map; COL_ is always solid.
            if role == Role::CollisionOnly || (role == Role::Solid && !alpha) {
                collision_vertices.extend(indices.iter().map(|&i| Vertex {
                    position: positions[i as usize].to_array(),
                    uv: [0.0, 0.0],
                    color: [1.0; 4],
                }));
            }
            if role == Role::CollisionOnly {
                continue;
            }
            model.triangles += triangles;

            let material = primitive.material();
            let pbr = material.pbr_metallic_roughness();
            let mut factor = pbr.base_color_factor();
            // A surface that follows the music gives its own light: the
            // colour it shines with in Blender, when it does.
            let music = material.name().and_then(MusicBand::of_material);
            let shine = material.emissive_factor();
            if music.is_some() && shine.iter().any(|v| *v > 0.0) {
                factor[..3].copy_from_slice(&shine);
            }
            let mut uv_set = 0;
            let mut key = white.clone();
            if let Some(info) = pbr.base_color_texture() {
                uv_set = info.tex_coord();
                let image = info.texture().source();
                let entry = images.entry(image.index()).or_insert_with(|| {
                    let beside = match (&shared, image.source()) {
                        (Some(_), gltf::image::Source::Uri { uri, .. }) => Some(folder.join(uri)),
                        _ => None,
                    };
                    let known = match (&shared, &beside) {
                        (Some(shared), Some(path)) => shared.get(path).cloned(),
                        _ => None,
                    };
                    match known.map_or_else(|| decode_image(&image, &buffers, folder), Ok) {
                        Ok(texture) => {
                            let mut key = format!("{key_prefix}:image{}", image.index());
                            if let (Some(shared), Some(path)) = (&mut shared, beside) {
                                key = format!("{SHARED_KEY}{}", path.display());
                                shared.insert(path, texture.clone());
                            }
                            model.textures.insert(key.clone(), texture);
                            Some(key)
                        }
                        Err(error) => {
                            eprintln!("glTF: texture {} ignored: {error:#}", image.index());
                            None
                        }
                    }
                });
                if let Some(k) = entry {
                    key = k.clone();
                }
            }
            let normals: Option<Vec<Vec3>> = reader.read_normals().map(|n| {
                n.map(|n| {
                    normal_matrix
                        .transform_vector3(Vec3::from_array(n))
                        .normalize_or_zero()
                })
                .collect()
            });
            let colors: Option<Vec<[f32; 4]>> =
                reader.read_colors(0).map(|c| c.into_rgba_f32().collect());
            // The vertices of a surface use their colour for how it leans,
            // unless they are painted and have no normals that could lean.
            let painted = normals.is_none() && colors.is_some();
            let mut surfaced = false;
            if music.is_none() && material.name().and_then(screen_key).is_none() {
                // The tint is painted into the picture.
                let own = format!(
                    "{key_prefix}:material{}{}",
                    material.index().unwrap_or(usize::MAX),
                    if painted { "painted" } else { "" }
                );
                let files = match &shared {
                    Some(_) => surface_files(&material, folder, painted),
                    None => None,
                };
                let own = files.as_ref().map_or(own, |f| format!("{SHARED_KEY}{f}"));
                let known = model.textures.get(&own).cloned().or_else(|| {
                    let files = Path::new(files.as_ref()?);
                    shared.as_ref()?.get(files).cloned()
                });
                let texture = known.or_else(|| {
                    let surface = surface_of(&material, &buffers, folder, painted)?;
                    let picture = (key != white).then(|| model.textures[&key].clone());
                    Some(surface.onto(picture))
                });
                if let Some(texture) = texture {
                    if let (Some(shared), Some(files)) = (&mut shared, files) {
                        shared
                            .entry(files.into())
                            .or_insert_with(|| texture.clone());
                    }
                    model.textures.entry(own.clone()).or_insert(texture);
                    key = own;
                    surfaced = true;
                }
            }
            if let Some(screen) = material.name().and_then(screen_key) {
                // Its own picture is what the screen shows when it is off.
                let picture = model.textures[&key].clone();
                model.textures.insert(screen.clone(), picture);
                key = screen;
            }
            let drawn_as = if key.starts_with(SCREEN_KEY) || music.is_some() {
                ""
            } else if material.name().is_some_and(is_sky) {
                SKY_KEY
            } else if water || material.name().is_some_and(is_water_material) {
                WATER_KEY
            } else {
                ""
            };
            if !drawn_as.is_empty() {
                let own = format!("{drawn_as}{key}");
                if !model.textures.contains_key(&own) {
                    let picture = model.textures[&key].clone();
                    model.textures.insert(own.clone(), picture);
                }
                key = own;
            }
            let uvs: Option<Vec<[f32; 2]>> = reader
                .read_tex_coords(uv_set)
                .map(|t| t.into_f32().collect());

            let slot = *drawn_slots
                .entry((key.clone(), alpha, reach))
                .or_insert_with(|| {
                    model.reach.push(reach);
                    model.drawn.push(Batch {
                        key: key.clone(),
                        vertices: Vec::new(),
                        alpha,
                        animated: false,
                        uv_animation: None,
                        map_door: None,
                        mlo_entity: None,
                    });
                    model.drawn.len() - 1
                });
            let mut out = Vec::with_capacity(indices.len());
            for tri in indices.as_chunks::<3>().0 {
                let [a, b, c] = tri.map(|i| i as usize);
                let face = (positions[b] - positions[a])
                    .cross(positions[c] - positions[a])
                    .normalize_or_zero();
                let tilt = (surfaced && !painted).then_some(()).and_then(|()| {
                    let uvs = uvs.as_ref()?;
                    let uv = [*uvs.get(a)?, *uvs.get(b)?, *uvs.get(c)?];
                    Tilt::new([positions[a], positions[b], positions[c]], uv)
                });
                for i in [a, b, c] {
                    let n = normals
                        .as_ref()
                        .and_then(|n| n.get(i).copied())
                        .filter(|n| *n != Vec3::ZERO)
                        .unwrap_or(face);
                    // Soft sky light plus one sun-like direction.
                    let shade = match music {
                        Some(_) => 1.0,
                        None => 0.6 + 0.4 * n.dot(light).max(0.0),
                    };
                    let vc = colors
                        .as_ref()
                        .and_then(|c| c.get(i).copied())
                        .unwrap_or([1.0; 4]);
                    let opacity = factor[3] * vc[3];
                    out.push(Vertex {
                        position: positions[i].to_array(),
                        uv: uvs
                            .as_ref()
                            .and_then(|u| u.get(i).copied())
                            .unwrap_or([0.0; 2]),
                        color: if surfaced && painted {
                            vc.map(|v| v.min(1.0))
                        } else if surfaced {
                            let [along, up] = tilt.as_ref().map_or([0.0; 2], |t| t.of(n));
                            let bright = vc[0] * 0.2126 + vc[1] * 0.7152 + vc[2] * 0.0722;
                            [along, up, bright, opacity]
                        } else {
                            [
                                factor[0] * vc[0] * shade,
                                factor[1] * vc[1] * shade,
                                factor[2] * vc[2] * shade,
                                music.map_or(opacity, |band| band.alpha(opacity)),
                            ]
                        },
                    });
                }
            }
            if let Some(moving) = &mut moving {
                let batches = match part {
                    Some(part) => &mut moving.parts[part],
                    None => &mut moving.still,
                };
                match batches
                    .iter_mut()
                    .find(|b| b.key == key && b.alpha == alpha)
                {
                    Some(batch) => batch.vertices.extend_from_slice(&out),
                    None => batches.push(Batch {
                        key: key.clone(),
                        vertices: out.clone(),
                        alpha,
                        animated: false,
                        uv_animation: None,
                        map_door: None,
                        mlo_entity: None,
                    }),
                }
            }
            model.drawn[slot].vertices.extend(out);
        }
    }
    model.animation = moving;
    let (drawn, reach): (Vec<_>, Vec<_>) = std::mem::take(&mut model.drawn)
        .into_iter()
        .zip(std::mem::take(&mut model.reach))
        .filter(|(b, _)| !b.vertices.is_empty())
        .unzip();
    model.drawn = drawn;
    model.reach = reach;
    if !collision_vertices.is_empty() {
        model.collision.push(Batch {
            key: white,
            vertices: collision_vertices,
            alpha: false,
            animated: false,
            uv_animation: None,
            map_door: None,
            mlo_entity: None,
        });
    }
    Ok(model)
}

/// Refuse buffer views and accessors that point outside their data, so a
/// broken or hostile file is an error instead of a crash while reading.
fn check_ranges(document: &gltf::Document, buffers: &[Vec<u8>]) -> Result<()> {
    for view in document.views() {
        let end = view.offset().checked_add(view.length());
        ensure!(
            end.is_some_and(|end| end <= buffers[view.buffer().index()].len()),
            "buffer view {} is out of range",
            view.index()
        );
    }
    for accessor in document.accessors() {
        ensure!(
            accessor.sparse().is_none(),
            "sparse accessors are not supported"
        );
        let Some(view) = accessor.view() else {
            continue;
        };
        let element = accessor.size();
        let stride = view.stride().unwrap_or(element);
        ensure!(
            stride >= element,
            "accessor {} has a too small stride",
            accessor.index()
        );
        let needed = match accessor.count() {
            0 => Some(0),
            count => (count - 1)
                .checked_mul(stride)
                .and_then(|n| n.checked_add(element))
                .and_then(|n| n.checked_add(accessor.offset())),
        };
        ensure!(
            needed.is_some_and(|n| n <= view.length()),
            "accessor {} reads past its buffer view",
            accessor.index()
        );
    }
    Ok(())
}

/// The files beside the model that make up a material's surface, and its
/// numbers: the same for every model that uses the same surface. None if it
/// has none or brings its pictures inside.
fn surface_files(material: &gltf::Material, folder: &Path, painted: bool) -> Option<String> {
    let pbr = material.pbr_metallic_roughness();
    let bump = material.normal_texture();
    let scale = bump.as_ref().map_or(1.0, |t| t.scale());
    let bump = bump.map(|t| t.texture());
    let rough = pbr.metallic_roughness_texture().map(|t| t.texture());
    let glow = material.emissive_texture().map(|t| t.texture());
    if bump.is_none() && rough.is_none() && !(painted && glow.is_some()) {
        return None;
    }
    let mut out = folder.display().to_string();
    for texture in [
        pbr.base_color_texture().map(|t| t.texture()),
        bump,
        rough,
        glow,
    ] {
        out.push('|');
        if let Some(texture) = texture {
            let gltf::image::Source::Uri { uri, .. } = texture.source().source() else {
                return None;
            };
            out.push_str(uri);
        }
    }
    let numbers = (
        scale,
        pbr.roughness_factor(),
        pbr.metallic_factor(),
        pbr.base_color_factor(),
        painted,
    );
    Some(format!("{out}|{numbers:?}"))
}

/// How a material's surface takes light, when it brings pictures of that. One
/// without them is drawn flat, whatever its roughness says: most modelling
/// programs write a roughness nobody chose.
pub(crate) fn surface_of(
    material: &gltf::Material,
    buffers: &[Vec<u8>],
    folder: &Path,
    painted: bool,
) -> Option<surface::Material> {
    let pbr = material.pbr_metallic_roughness();
    let read = |image: gltf::Image| match decode_image(&image, buffers, folder) {
        Ok(picture) => Some(picture),
        Err(error) => {
            eprintln!("glTF: texture {} ignored: {error:#}", image.index());
            None
        }
    };
    let bump = material.normal_texture();
    let normal_scale = bump.as_ref().map_or(1.0, |t| t.scale());
    let normal = bump.and_then(|t| read(t.texture().source()));
    let rough_metal = pbr
        .metallic_roughness_texture()
        .and_then(|t| read(t.texture().source()));
    let glow = material
        .emissive_texture()
        .filter(|_| painted)
        .and_then(|t| read(t.texture().source()));
    if normal.is_none() && rough_metal.is_none() && glow.is_none() {
        return None;
    }
    let [r, g, b, _] = pbr.base_color_factor();
    Some(surface::Material {
        normal,
        normal_scale,
        rough_metal,
        roughness: pbr.roughness_factor(),
        metallic: pbr.metallic_factor(),
        tint: [r, g, b],
        glow,
        painted,
    })
}

/// A material's pictures as they are in the file, to unpack later.
pub(crate) fn packed(
    material: &gltf::Material,
    buffers: &[Vec<u8>],
    folder: &Path,
) -> Result<surface::Packed> {
    let pbr = material.pbr_metallic_roughness();
    let read = |texture: gltf::Texture| image_bytes(&texture.source(), buffers, folder);
    let file = |texture: Option<gltf::Texture>| -> Result<Option<Arc<[u8]>>> {
        Ok(texture.map(read).transpose()?.map(Into::into))
    };
    let [r, g, b, _] = pbr.base_color_factor();
    Ok(surface::Packed {
        color: file(pbr.base_color_texture().map(|t| t.texture()))?,
        normal: file(material.normal_texture().map(|t| t.texture()))?,
        rough_metal: file(pbr.metallic_roughness_texture().map(|t| t.texture()))?,
        normal_scale: material.normal_texture().map_or(1.0, |t| t.scale()),
        roughness: pbr.roughness_factor(),
        metallic: pbr.metallic_factor(),
        tint: [r, g, b],
    })
}

pub(crate) fn image_bytes(
    image: &gltf::Image,
    buffers: &[Vec<u8>],
    folder: &Path,
) -> Result<Vec<u8>> {
    match image.source() {
        gltf::image::Source::View { view, .. } => {
            let buffer = buffers
                .get(view.buffer().index())
                .context("image buffer missing")?;
            let end = view.offset().checked_add(view.length());
            let end = end.filter(|&end| end <= buffer.len());
            let end = end.context("image data is out of range")?;
            Ok(buffer[view.offset()..end].to_vec())
        }
        gltf::image::Source::Uri { uri, .. } => sibling(folder, uri),
    }
}

pub(crate) fn decode_image(
    image: &gltf::Image,
    buffers: &[Vec<u8>],
    folder: &Path,
) -> Result<Texture> {
    surface::picture(&image_bytes(image, buffers, folder)?)
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    #[test]
    fn painted_skies_are_known_by_their_material() {
        for name in ["SKY", "sky_evening", "bd_sky", "Sky.001"] {
            assert!(is_sky(name), "{name}");
        }
        for name in ["skylight", "sky-blue wall", "whisky", "skyline_glass"] {
            assert!(!is_sky(name), "{name}");
        }
        for name in ["water", "gr_water", "Water_pool.002"] {
            assert!(is_water_material(name), "{name}");
        }
        assert!(!is_water_material("watermelon") && !is_water_material("waterproof_roof"));
    }

    /// Build a tiny .glb in memory: one quad, optionally named.
    pub(crate) fn quad_glb(node_name: &str, translation: [f32; 3]) -> Vec<u8> {
        quad_glb_edited(node_name, translation, |json| json)
    }

    /// The quad, with its JSON changed by `edit` before packing.
    pub(crate) fn quad_glb_edited(
        node_name: &str,
        translation: [f32; 3],
        edit: impl Fn(String) -> String,
    ) -> Vec<u8> {
        let positions: [[f32; 3]; 4] = [
            [-1.0, 0.0, -1.0],
            [1.0, 0.0, -1.0],
            [1.0, 0.0, 1.0],
            [-1.0, 0.0, 1.0],
        ];
        let indices: [u16; 6] = [0, 3, 2, 0, 2, 1];
        let mut bin: Vec<u8> = bytemuck::cast_slice(&positions).to_vec();
        bin.extend_from_slice(bytemuck::cast_slice(&indices));
        let json = format!(
            r#"{{"asset":{{"version":"2.0"}},"scene":0,"scenes":[{{"nodes":[0]}}],
            "nodes":[{{"name":"{node_name}","mesh":0,"translation":[{},{},{}]}}],
            "meshes":[{{"primitives":[{{"attributes":{{"POSITION":0}},"indices":1,"material":0}}]}}],
            "materials":[{{"pbrMetallicRoughness":{{"baseColorFactor":[1,0,0,1]}}}}],
            "buffers":[{{"byteLength":{}}}],
            "bufferViews":[{{"buffer":0,"byteOffset":0,"byteLength":48}},{{"buffer":0,"byteOffset":48,"byteLength":12}}],
            "accessors":[
              {{"bufferView":0,"componentType":5126,"count":4,"type":"VEC3","min":[-1,0,-1],"max":[1,0,1]}},
              {{"bufferView":1,"componentType":5123,"count":6,"type":"SCALAR"}}]}}"#,
            translation[0],
            translation[1],
            translation[2],
            bin.len()
        );
        glb(edit(json).as_bytes(), &bin)
    }

    #[test]
    fn a_music_material_tells_the_shader_which_band_it_follows() {
        for (name, alpha) in [
            ("MUSIC_BASS", 3.25),
            ("Music_Low.001", 5.25),
            ("MUSIC_TREBLE_WALL", 9.25),
            ("MUSIC_BASSOON", 1.0),
            ("Music", 1.0),
        ] {
            let bytes = quad_glb_edited("Lamp", [0.0; 3], |json| {
                json.replace(
                    r#""materials":[{"#,
                    &format!(r#""materials":[{{"name":"{name}","#),
                )
            });
            let model = parse(&bytes, Path::new("."), "m").unwrap();
            assert_eq!(model.drawn[0].vertices[0].color[3], alpha, "{name}");
        }
    }

    #[test]
    fn a_video_screen_material_gives_the_surface_its_own_texture() {
        let named = |name: &str| {
            let bytes = quad_glb_edited("Board", [0.0; 3], |json| {
                json.replace(
                    r#""materials":[{"#,
                    &format!(r#""materials":[{{"name":"{name}","#),
                )
            });
            let mut model = parse(&bytes, Path::new("."), "m").unwrap();
            assert!(model.textures.contains_key(&model.drawn[0].key));
            let key = model.drawn[0].key.clone();
            // Screens keep their name when a world shares its textures.
            crate::content_pack::share_textures(&mut model);
            assert_eq!(key.starts_with(SCREEN_KEY), model.drawn[0].key == key);
            assert!(model.textures.contains_key(&model.drawn[0].key));
            // Models share one upload of every other picture.
            assert_eq!(
                crate::content_pack::is_shared_texture(&model.drawn[0].key),
                !key.starts_with(SCREEN_KEY)
            );
            key
        };
        assert_eq!(named("MUSIC_BASS"), "m:white");
        assert_eq!(named("VIDEO_SCREEN"), "screen:video_screen");
        assert_eq!(named("Video_Screen_Bar.001"), "screen:video_screen_bar");
        assert_eq!(named("VIDEO_SCREENSHOT"), "m:white");
        assert_eq!(named("Screen"), "m:white");
    }

    #[test]
    fn a_material_with_a_normal_map_gets_a_surface() {
        let dir = std::env::temp_dir().join(format!("sare-surface-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let mut encoder = png::Encoder::new(fs::File::create(dir.join("bumps.png")).unwrap(), 2, 1);
        encoder.set_color(png::ColorType::Rgb);
        let mut writer = encoder.write_header().unwrap();
        writer
            .write_image_data(&[128, 128, 255, 228, 128, 200])
            .unwrap();
        writer.finish().unwrap();
        let load = |material: &str| {
            let bytes = quad_glb_edited("Board", [0.0; 3], |json| {
                json.replace(r#""materials":[{"#, &format!(r#""images":[{{"uri":"bumps.png"}}],"textures":[{{"source":0}}],"materials":[{{{material}"#))
            });
            let model = parse(&bytes, &dir, "m").unwrap();
            let batch = &model.drawn[0];
            (model.textures[&batch.key].clone(), batch.vertices[0].color)
        };
        let (plain, color) = load("");
        assert!(plain.surface.is_empty() && color[0] > 0.5);
        let (bumpy, color) = load(r#""normalTexture":{"index":0},"#);
        // Two pixels and the smaller version, with the red painted in.
        assert_eq!((bumpy.width, bumpy.surface.len()), (2, 3 * 4));
        assert_eq!(bumpy.surface[4], 228);
        assert_eq!(bumpy.rgba[..4], [255, 0, 0, 255]);
        // No picture coordinates: the surface does not lean.
        assert_eq!(color, [0.0, 0.0, 1.0, 1.0]);
        let mut images = SharedImages::default();
        let mut keys = Vec::new();
        for _ in 0..2 {
            let bytes = quad_glb_edited("Board", [0.0; 3], |json| {
                json.replace(r#""materials":[{"#, r#""images":[{"uri":"bumps.png"}],"textures":[{"source":0}],"materials":[{"normalTexture":{"index":0},"#)
            });
            let model = parse_sharing(&bytes, &dir, "m", Some(&mut images)).unwrap();
            keys.push(model.drawn[0].key.clone());
        }
        assert!(
            keys[0] == keys[1] && keys[0].starts_with(SHARED_KEY),
            "{keys:?}"
        );
        assert_eq!(images.len(), 1, "the surface is made once");
        std::fs::remove_dir_all(&dir).unwrap();
    }

    pub(crate) fn glb(json: &[u8], bin: &[u8]) -> Vec<u8> {
        let pad = |mut v: Vec<u8>, with: u8| {
            while !v.len().is_multiple_of(4) {
                v.push(with);
            }
            v
        };
        let json = pad(json.to_vec(), b' ');
        let bin = pad(bin.to_vec(), 0);
        let total = 12 + 8 + json.len() + 8 + bin.len();
        let mut out = Vec::new();
        out.extend_from_slice(b"glTF");
        out.extend_from_slice(&2u32.to_le_bytes());
        out.extend_from_slice(&(total as u32).to_le_bytes());
        out.extend_from_slice(&(json.len() as u32).to_le_bytes());
        out.extend_from_slice(b"JSON");
        out.extend_from_slice(&json);
        out.extend_from_slice(&(bin.len() as u32).to_le_bytes());
        out.extend_from_slice(b"BIN\0");
        out.extend_from_slice(&bin);
        out
    }

    /// A windmill: a still base and a sail on a rotor that turns 180°
    /// about the up axis over two seconds.
    pub(crate) fn windmill_glb() -> Vec<u8> {
        windmill_glb_edited(|json| json)
    }

    fn windmill_glb_edited(edit: impl Fn(String) -> String) -> Vec<u8> {
        let positions: [[f32; 3]; 4] = [
            [-1.0, 0.0, -1.0],
            [1.0, 0.0, -1.0],
            [1.0, 0.0, 1.0],
            [-1.0, 0.0, 1.0],
        ];
        let indices: [u16; 6] = [0, 3, 2, 0, 2, 1];
        let s = std::f32::consts::FRAC_1_SQRT_2;
        let times: [f32; 3] = [0.0, 1.0, 2.0];
        let rotations: [[f32; 4]; 3] =
            [[0.0, 0.0, 0.0, 1.0], [0.0, s, 0.0, s], [0.0, 1.0, 0.0, 0.0]];
        let mut bin: Vec<u8> = bytemuck::cast_slice(&positions).to_vec();
        bin.extend_from_slice(bytemuck::cast_slice(&indices));
        bin.extend_from_slice(&[0; 4]);
        bin.extend_from_slice(bytemuck::cast_slice(&times));
        bin.extend_from_slice(bytemuck::cast_slice(&rotations));
        let json = format!(
            r#"{{"asset":{{"version":"2.0"}},"scene":0,"scenes":[{{"nodes":[0,1]}}],
            "nodes":[{{"name":"Base","mesh":0}},{{"name":"Rotor","translation":[0,2,0],"children":[2]}},
              {{"name":"Sail","mesh":0,"translation":[1,0,0]}}],
            "meshes":[{{"primitives":[{{"attributes":{{"POSITION":0}},"indices":1,"material":0}}]}}],
            "materials":[{{"pbrMetallicRoughness":{{"baseColorFactor":[1,1,1,1]}}}}],
            "animations":[{{"name":"spin","channels":[{{"sampler":0,"target":{{"node":1,"path":"rotation"}}}}],
              "samplers":[{{"input":2,"output":3,"interpolation":"LINEAR"}}]}}],
            "buffers":[{{"byteLength":{}}}],
            "bufferViews":[{{"buffer":0,"byteOffset":0,"byteLength":48}},{{"buffer":0,"byteOffset":48,"byteLength":12}},
              {{"buffer":0,"byteOffset":64,"byteLength":12}},{{"buffer":0,"byteOffset":76,"byteLength":48}}],
            "accessors":[
              {{"bufferView":0,"componentType":5126,"count":4,"type":"VEC3","min":[-1,0,-1],"max":[1,0,1]}},
              {{"bufferView":1,"componentType":5123,"count":6,"type":"SCALAR"}},
              {{"bufferView":2,"componentType":5126,"count":3,"type":"SCALAR","min":[0],"max":[2]}},
              {{"bufferView":3,"componentType":5126,"count":3,"type":"VEC4"}}]}}"#,
            bin.len()
        );
        glb(edit(json).as_bytes(), &bin)
    }

    #[test]
    fn moving_parts_are_split_from_still_geometry_and_posed() {
        let model = parse(&windmill_glb(), Path::new("."), "t").unwrap();
        // Everything is still drawn where it rests.
        assert_eq!(
            model.drawn.iter().map(|b| b.vertices.len()).sum::<usize>(),
            12
        );
        let moving = model.animation.as_ref().expect("the windmill moves");
        assert_eq!(moving.animation.parts, vec![1], "the rotor node");
        assert_eq!(moving.still[0].vertices.len(), 6, "the base");
        assert_eq!(moving.parts[0][0].vertices.len(), 6, "the sail");
        let clip = moving.animation.clip(Some("spin")).unwrap();
        assert_eq!(moving.animation.clips[clip].duration, 2.0);
        let near = |a: Vec3, b: Vec3| (a - b).length() < 1e-4;
        let sail = Vec3::new(1.0, 2.0, 0.0);
        let at = |t: f32| moving.animation.pose(clip, t)[0].transform_point3(sail);
        assert!(near(at(0.0), sail));
        assert!(near(at(1.0), Vec3::new(0.0, 2.0, -1.0)), "{:?}", at(1.0));
        let half = std::f32::consts::FRAC_1_SQRT_2;
        assert!(near(at(0.5), Vec3::new(half, 2.0, -half)), "{:?}", at(0.5));
        assert!(near(at(2.0), sail), "loops");
        assert!(
            near(at(-1.0), Vec3::new(0.0, 2.0, -1.0)),
            "negative time loops too"
        );
        // A model without animations has none.
        let still = parse(&quad_glb("Floor", [0.0; 3]), Path::new("."), "t").unwrap();
        assert!(still.animation.is_none());
    }

    #[test]
    fn broken_animation_data_leaves_the_model_still() {
        let bytes = windmill_glb_edited(|json| {
            json.replace(r#""count":3,"type":"VEC4""#, r#""count":2,"type":"VEC4""#)
        });
        let model = parse(&bytes, Path::new("."), "t").unwrap();
        assert!(model.animation.is_none());
        assert_eq!(
            model.drawn.iter().map(|b| b.vertices.len()).sum::<usize>(),
            12
        );
        let document = gltf::Gltf::from_slice(&bytes).unwrap();
        let (_, buffers) = open_document(&bytes, Path::new(".")).unwrap();
        let err = crate::gltf_anim::Animation::read(&document.document, &buffers).unwrap_err();
        assert!(format!("{err:#}").contains("keys"), "{err:#}");
    }

    #[test]
    fn a_quad_loads_lit_coloured_and_solid() {
        let model = parse(&quad_glb("Floor", [0.0, 2.0, 0.0]), Path::new("."), "t").unwrap();
        assert_eq!(model.triangles, 2);
        assert_eq!(model.drawn.len(), 1);
        let v = &model.drawn[0].vertices;
        assert_eq!(v.len(), 6);
        assert!(v.iter().all(|v| v.position[1] == 2.0));
        // Red base colour, facing up: fully lit by the sky term and the sun.
        assert!(v[0].color[0] > 0.9 && v[0].color[1] == 0.0);
        assert_eq!(model.collision[0].vertices.len(), 6);
        let (drawn, _) = model.translated(Vec3::new(10.0, 0.0, 0.0));
        assert!(drawn[0].vertices.iter().all(|v| v.position[0].abs() >= 9.0));
    }

    #[test]
    fn mod_geometry_is_z_up_with_textures_by_name() {
        assert!(is_gltf_path("models/Chair.GLB") && !is_gltf_path("chair.dff"));
        let model = parse(
            &quad_glb("Sign", [1.0, 2.0, -3.0]),
            Path::new("."),
            "mod_x_1",
        )
        .unwrap();
        let geometry = model.to_geometry("mod_x_1");
        assert_eq!(geometry.len(), 1);
        let g = &geometry[0];
        // glTF (1, 2, -3) is 1 m east, 3 m north and 2 m up.
        assert!(g.positions.iter().all(|p| p[2] == 2.0));
        assert!(g.positions.iter().any(|p| (p[1] - 4.0).abs() < 1e-5));
        assert_eq!(g.triangles, vec![[0, 1, 2, 0], [3, 4, 5, 0]]);
        assert!(g.materials[0].texture.is_none() && g.materials[0].color[3] == 255);
        assert!(g.colors[0][0] > 240 && g.colors[0][1] == 0);
        let col = model.to_collision("x").unwrap();
        assert_eq!(col.triangles.len(), 2);
        assert_eq!((col.min[2], col.max[2]), (2.0, 2.0));
        assert_eq!((col.min[1], col.max[1]), (2.0, 4.0));
        let deco = parse(&quad_glb("NOCOL_x", [0.0; 3]), Path::new("."), "m").unwrap();
        assert!(deco.to_collision("m").is_none());
    }

    #[test]
    fn name_prefixes_choose_collision_roles() {
        let col = parse(&quad_glb("COL_wall", [0.0; 3]), Path::new("."), "t").unwrap();
        assert!(col.drawn.is_empty() && col.collision.len() == 1);
        let deco = parse(&quad_glb("nocol_flowers", [0.0; 3]), Path::new("."), "t").unwrap();
        assert!(deco.drawn.len() == 1 && deco.collision.is_empty());
        assert_eq!(Role::from_name("Collider"), Role::Solid);
    }

    #[test]
    fn water_surfaces_are_drawn_never_solid_and_kept_for_swimming() {
        for name in [
            "WATER_sea",
            "NOCOL_GROUND_Water",
            "GROUND_water_lake",
            "water.001",
        ] {
            assert!(is_water(name), "{name}");
        }
        for name in ["Waterfront", "GROUND_Roads", "NOCOL_shore"] {
            assert!(!is_water(name), "{name}");
        }
        let model = parse(
            &quad_glb("NOCOL_GROUND_Water", [0.0, -0.5, 0.0]),
            Path::new("."),
            "w",
        )
        .unwrap();
        assert_eq!(model.drawn.len(), 1);
        assert!(model.collision.is_empty());
        assert_eq!(model.water.len(), 2);
        assert!(model.water.iter().flatten().all(|p| p[1] == -0.5));
        let solid = parse(&quad_glb("Floor", [0.0; 3]), Path::new("."), "f").unwrap();
        assert!(solid.water.is_empty());
    }

    #[test]
    fn out_of_range_accessors_are_errors_not_crashes() {
        // Claim 400 positions in a 48-byte view.
        let bad = quad_glb_edited("Floor", [0.0; 3], |json| {
            json.replace(r#""count":4,"type":"VEC3""#, r#""count":400,"type":"VEC3""#)
        });
        let error = parse(&bad, Path::new("."), "t").err().unwrap();
        assert!(format!("{error:#}").contains("reads past"), "{error:#}");
        // A material that blends is drawn but not solid.
        let glass = quad_glb_edited("Window", [0.0; 3], |json| {
            json.replace(r#""materials":[{"#, r#""materials":[{"alphaMode":"BLEND","#)
        });
        let glass = parse(&glass, Path::new("."), "t").unwrap();
        assert!(glass.drawn[0].alpha && glass.collision.is_empty());
    }

    #[test]
    fn garbage_and_escaping_uris_are_refused() {
        assert!(parse(b"not a model", Path::new("."), "t").is_err());
        assert!(sibling(Path::new("."), "../secret.bin").is_err());
        assert!(sibling(Path::new("."), "data:application/octet-stream;base64,AA").is_err());
    }
}
