//! Customisable characters for content packs: one glTF file with a male and
//! a female rig, interchangeable hair and clothes, and shared animations
//! (tools/blender/make_rp_characters.py builds the SARE RP Town set). The
//! player's [`Appearance`] picks the body, the styles and their colours.
//! See "Characters" in docs/content-packs.md.
//!
//! File layout: mesh nodes are named `<body>.<slot>.<style>.<part>` with
//! body `M` or `F`, slot `base`, `hair`, `top`, `pants` or `shoes`, and a
//! style number. They hang under the rig's bone nodes (rigid skinning, no
//! skin weights). Materials named `skin`, `hair`, `top`, `pants` and `shoes`
//! take the appearance colours; any other material keeps its own colour.
//! Animations `idle`, `walk`, `run`, `sit` and `fall` move the bone nodes.
//! The character faces glTF +Z with its feet at height 0.
//!
//! Outfits (slot `outfit`, styles from 1) are whole ready-made characters,
//! such as rigged and textured scans or AI models: a look with `outfit` N
//! shows only `<body>.outfit.N.*` and hides the modular slots. Outfit meshes
//! may be skinned (glTF skins with up to four weights per vertex, posed on
//! the CPU) and textured; every textured material in the file shares one
//! base colour image (an atlas, PNG, at most 2048 px).
//!
//! `<body>.held.<name>.<part>` is a thing in somebody's hands ([`Doing`]).
//! A name that ends in `.lod1` or `.lod2` replaces the rest of its style for
//! who is seen from afar ([`Worn::detail`]).
use crate::{gltf_model, surface::Tilt, Batch, Scene, Vertex};
use anyhow::{ensure, Context, Result};
use glam::{Mat4, Quat, Vec3};
use sa_assets::Texture;
pub use sa_net::appearance::Appearance;
pub use sa_net::doing::Doing;
use std::collections::HashMap;
use std::path::Path;

/// Batch and texture key of a posed character.
pub const KEY: &str = "pack:character";
/// Clips the animator plays; files may contain more.
pub const CLIPS: [&str; 5] = ["idle", "walk", "run", "sit", "fall"];
/// Metres covered by one walk and one run cycle at the clip's own pace.
const WALK_STRIDE: f32 = 1.6;
const RUN_STRIDE: f32 = 2.64;
/// Locomotion speeds the walk and run clips were made for, m/s.
const WALK_SPEED: f32 = 1.6;
const RUN_SPEED: f32 = 4.4;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Slot {
    Base,
    Hair,
    Top,
    Pants,
    Shoes,
    Outfit,
    Held,
}
impl Slot {
    fn parse(text: &str) -> Option<Self> {
        Some(match text {
            "base" => Self::Base,
            "hair" => Self::Hair,
            "top" => Self::Top,
            "pants" => Self::Pants,
            "shoes" => Self::Shoes,
            "outfit" => Self::Outfit,
            "held" => Self::Held,
            _ => return None,
        })
    }
    fn style(self, look: &Appearance) -> u8 {
        match self {
            Self::Base | Self::Held => 0,
            Self::Hair => look.hair,
            Self::Top => look.top,
            Self::Pants => look.pants,
            Self::Shoes => look.shoes,
            Self::Outfit => look.outfit,
        }
    }
}

#[derive(Clone, Copy, Debug)]
enum Paint {
    Fixed([f32; 3]),
    Skin,
    Hair,
    Top,
    Pants,
    Shoes,
}
impl Paint {
    fn color(self, look: &Appearance) -> [f32; 3] {
        let srgb = |c: [u8; 3]| c.map(|v| v as f32 / 255.0);
        match self {
            Self::Fixed(c) => c,
            Self::Skin => srgb(look.skin),
            Self::Hair => srgb(look.hair_color),
            Self::Top => srgb(look.top_color),
            Self::Pants => srgb(look.pants_color),
            Self::Shoes => srgb(look.shoes_color),
        }
    }
}

#[derive(Clone, Copy, Debug)]
struct Trs {
    t: Vec3,
    r: Quat,
    s: Vec3,
}
impl Trs {
    fn matrix(&self) -> Mat4 {
        Mat4::from_scale_rotation_translation(self.s, self.r, self.t)
    }
}

struct Node {
    parent: Option<usize>,
    rest: Trs,
}

struct Piece {
    node: usize,
    body: u8,
    slot: Slot,
    /// For what is held, its number in `CharacterModel::held`.
    style: u8,
    /// 0 is for who stands near.
    detail: u8,
    /// Node-space positions and normals, three per triangle (bind space
    /// for skinned pieces).
    positions: Vec<Vec3>,
    normals: Vec<Vec3>,
    paints: Vec<Paint>,
    /// Texture coordinates in the final texture, one per vertex.
    uvs: Vec<[f32; 2]>,
    /// The lean of the smooth normal and the brightness of each vertex, when
    /// the texture says how its surface takes light (see [`crate::surface`]).
    /// Taken from the bind pose: a bone turns a triangle and its normals alike.
    leans: Vec<[f32; 3]>,
    skin: Option<Skin>,
}

/// Linear blend skinning of one piece: joint nodes with their inverse bind
/// matrices, and up to four (joint slot, weight) pairs per vertex.
struct Skin {
    joints: Vec<usize>,
    inverse_bind: Vec<Mat4>,
    influences: Vec<[(u16, f32); 4]>,
}

/// Where untextured vertices sample: a white strip under the atlas.
const NO_UV: [f32; 2] = [f32::NAN, f32::NAN];

enum Track {
    Rotation(Vec<Quat>),
    Translation(Vec<Vec3>),
    Scale(Vec<Vec3>),
}
struct Channel {
    node: usize,
    times: Vec<f32>,
    track: Track,
}
struct Clip {
    name: String,
    duration: f32,
    channels: Vec<Channel>,
}

/// How a clip goes together with the others.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Over {
    /// Mixed with the others that are.
    #[default]
    Mixed,
    /// Laid over them from the waist up; the legs do this share of it.
    Laid(f32),
}
/// One clip to blend in: its name, time in seconds and weight.
#[derive(Clone, Debug, PartialEq)]
pub struct Play<'a> {
    pub clip: &'a str,
    pub time: f32,
    pub weight: f32,
    pub over: Over,
}
/// Everything of a character that shows.
#[derive(Clone, Copy, Debug, Default)]
pub struct Worn<'a> {
    pub look: Appearance,
    /// The thing in its hands; empty for none.
    pub held: &'a str,
    /// 0 up close; 1 and 2 are simpler, where the file has them.
    pub detail: u8,
}
impl Worn<'_> {
    /// How much detail somebody `metres` away needs.
    pub fn detail_at(metres: f32) -> u8 {
        u8::from(metres > 8.0) + u8::from(metres > 25.0)
    }
}

/// A loaded character file.
pub struct CharacterModel {
    nodes: Vec<Node>,
    pieces: Vec<Piece>,
    clips: Vec<Clip>,
    /// Which nodes move with the spine.
    upper: Vec<bool>,
    /// Names of the things to hold.
    held: Vec<String>,
    /// The simplest version of each style.
    details: HashMap<(u8, Slot, u8), u8>,
    vertex_count: usize,
    /// Styles available per body and slot, to fall back to style 0.
    styles: HashMap<(u8, Slot), Vec<u8>>,
    /// The shared base colour image with a white strip added below it, or
    /// a white pixel when nothing is textured.
    texture: Texture,
}

fn lerp_index(times: &[f32], t: f32) -> (usize, usize, f32) {
    let last = times.len() - 1;
    if t <= times[0] {
        return (0, 0, 0.0);
    }
    if t >= times[last] {
        return (last, last, 0.0);
    }
    let next = times.partition_point(|&x| x <= t).min(last);
    let prev = next.saturating_sub(1);
    let span = (times[next] - times[prev]).max(1e-6);
    (prev, next, ((t - times[prev]) / span).clamp(0.0, 1.0))
}

/// Add a white strip below the atlas for untextured vertices and move every
/// vertex's texture coordinates into the final image.
fn finish_texture(atlas: Option<Texture>, pieces: &mut [Piece]) -> Texture {
    let Some(mut texture) = atlas else {
        for piece in pieces.iter_mut() {
            piece.uvs.iter_mut().for_each(|uv| *uv = [0.0, 0.0]);
        }
        return Texture {
            width: 1,
            height: 1,
            rgba: vec![255; 4].into(),
            has_alpha: false,
            surface: Default::default(),
        };
    };
    if !texture.surface.is_empty() {
        // Every vertex is on the picture: see `CharacterModel::parse`.
        return texture;
    }
    let height = texture.height;
    // Tall enough that mipmaps keep some pure white.
    let strip = (height / 16).max(4);
    texture
        .rgba
        .resize(texture.width as usize * (height + strip) as usize * 4, 255);
    texture.height = height + strip;
    texture.has_alpha = false;
    let scale = height as f32 / texture.height as f32;
    let white = [
        0.5,
        (height as f32 + strip as f32 * 0.5) / texture.height as f32,
    ];
    for piece in pieces.iter_mut() {
        for uv in &mut piece.uvs {
            *uv = if uv[0].is_finite() && uv[1].is_finite() {
                [uv[0].clamp(0.0, 1.0), uv[1].clamp(0.0, 1.0) * scale]
            } else {
                white
            };
        }
    }
    texture
}

/// The most vertices that any one look can show.
fn most_shown(pieces: &[Piece]) -> usize {
    let mut styles: HashMap<(u8, Slot, u8, u8), usize> = HashMap::new();
    for p in pieces {
        *styles
            .entry((p.body, p.slot, p.style, p.detail))
            .or_default() += p.positions.len();
    }
    let most = |body: u8, slot: Slot| {
        let of_slot = styles.iter().filter(|(k, _)| (k.0, k.1) == (body, slot));
        of_slot.map(|(_, count)| *count).max().unwrap_or(0)
    };
    let look = |body: u8| {
        use Slot::*;
        let modular: usize = [Base, Hair, Top, Pants, Shoes]
            .iter()
            .map(|slot| most(body, *slot))
            .sum();
        modular.max(most(body, Outfit)) + most(body, Held)
    };
    look(0).max(look(1))
}

impl CharacterModel {
    pub fn load(path: &Path) -> Result<Self> {
        let bytes = gltf_model::read_file(path)?;
        let folder = path.parent().unwrap_or(Path::new("."));
        Self::parse(&bytes, folder)
            .with_context(|| format!("loading characters {}", path.display()))
    }

    pub fn parse(bytes: &[u8], folder: &Path) -> Result<Self> {
        let (gltf, buffers) = gltf_model::open_document(bytes, folder)?;
        let document = &gltf.document;
        ensure!(document.nodes().len() <= 4096, "too many nodes");
        let mut nodes: Vec<Node> = document
            .nodes()
            .map(|n| {
                let (t, r, s) = n.transform().decomposed();
                Node {
                    parent: None,
                    rest: Trs {
                        t: Vec3::from_array(t),
                        r: Quat::from_array(r).normalize(),
                        s: Vec3::from_array(s),
                    },
                }
            })
            .collect();
        for node in document.nodes() {
            for child in node.children() {
                nodes[child.index()].parent = Some(node.index());
            }
        }
        // Parents must come first for one-pass posing; refuse cycles.
        for start in 0..nodes.len() {
            let mut depth = 0;
            let mut at = nodes[start].parent;
            while let Some(p) = at {
                depth += 1;
                ensure!(depth < 64, "the node tree is too deep or has a cycle");
                at = nodes[p].parent;
            }
        }

        let names: Vec<&str> = document.nodes().map(|n| n.name().unwrap_or("")).collect();
        let upper = (0..nodes.len())
            .map(|node| {
                let mut line = std::iter::successors(Some(node), |&n| nodes[n].parent);
                line.any(|n| names[n].ends_with("Spine"))
            })
            .collect();

        let mut pieces: Vec<Piece> = Vec::new();
        let mut held: Vec<String> = Vec::new();
        let mut details = HashMap::new();
        let mut total = 0;
        let mut styles: HashMap<(u8, Slot), Vec<u8>> = HashMap::new();
        // The one base colour image textured materials may use.
        let mut atlas: Option<(usize, Texture)> = None;
        let mut glossy = None;
        for node in document.nodes() {
            let Some(mesh) = node.mesh() else { continue };
            let name = node.name().unwrap_or("");
            let mut parts = name.split('.');
            let body = match parts.next() {
                Some("M") => 0,
                Some("F") => 1,
                _ => continue,
            };
            let Some(slot) = parts.next().and_then(Slot::parse) else {
                continue;
            };
            let Some(style) = parts.next().and_then(|style| {
                if slot != Slot::Held {
                    return style.parse::<u8>().ok();
                }
                let known = held.iter().position(|name| name == style);
                let number = known.unwrap_or_else(|| {
                    held.push(style.to_string());
                    held.len() - 1
                });
                u8::try_from(number).ok()
            }) else {
                continue;
            };
            let detail = match parts.next_back() {
                Some("lod1") => 1,
                Some("lod2") => 2,
                _ => 0,
            };
            let simplest = details.entry((body, slot, style)).or_insert(detail);
            *simplest = detail.max(*simplest);
            let mut piece = Piece {
                node: node.index(),
                body,
                slot,
                style,
                detail,
                positions: Vec::new(),
                normals: Vec::new(),
                paints: Vec::new(),
                uvs: Vec::new(),
                leans: Vec::new(),
                skin: None,
            };
            let skin = node.skin().map(|skin| {
                let joints: Vec<usize> = skin.joints().map(|j| j.index()).collect();
                let reader = skin.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
                let mut inverse_bind: Vec<Mat4> = reader
                    .read_inverse_bind_matrices()
                    .map(|m| m.map(|c| Mat4::from_cols_array_2d(&c)).collect())
                    .unwrap_or_default();
                inverse_bind.resize(joints.len(), Mat4::IDENTITY);
                Skin {
                    joints,
                    inverse_bind,
                    influences: Vec::new(),
                }
            });
            let mut skinned = skin.is_some();
            for primitive in mesh.primitives() {
                if primitive.mode() != gltf::mesh::Mode::Triangles {
                    continue;
                }
                let reader = primitive.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
                let Some(positions) = reader.read_positions() else {
                    continue;
                };
                let positions: Vec<Vec3> = positions.map(Vec3::from_array).collect();
                let normals: Option<Vec<Vec3>> = reader
                    .read_normals()
                    .map(|n| n.map(Vec3::from_array).collect());
                let indices: Vec<u32> = match reader.read_indices() {
                    Some(i) => i.into_u32().collect(),
                    None => (0..positions.len() as u32).collect(),
                };
                ensure!(
                    indices.iter().all(|&i| (i as usize) < positions.len()),
                    "a mesh index is out of range"
                );
                let material = primitive.material();
                let factor = material.pbr_metallic_roughness().base_color_factor();
                let mut uvs: Option<Vec<[f32; 2]>> = None;
                if let Some(info) = material.pbr_metallic_roughness().base_color_texture() {
                    let image = info.texture().source();
                    match &atlas {
                        Some((index, _)) => ensure!(
                            *index == image.index(),
                            "characters must share one base colour image (an atlas)"
                        ),
                        None => {
                            let texture = gltf_model::decode_image(&image, &buffers, folder)?;
                            ensure!(
                                texture.width <= 2048 && texture.height <= 2048,
                                "the character texture is larger than 2048 px"
                            );
                            glossy = gltf_model::surface_of(&material, &buffers, folder, false);
                            atlas = Some((image.index(), texture));
                        }
                    }
                    uvs = reader
                        .read_tex_coords(info.tex_coord())
                        .map(|t| t.into_f32().collect());
                }
                // Joints and weights per vertex, when this piece is skinned.
                let influences: Option<Vec<[(u16, f32); 4]>> =
                    match (skinned, reader.read_joints(0), reader.read_weights(0)) {
                        (true, Some(joints), Some(weights)) => Some(
                            joints
                                .into_u16()
                                .zip(weights.into_f32())
                                .map(|(j, w)| std::array::from_fn(|i| (j[i], w[i])))
                                .collect(),
                        ),
                        _ => None,
                    };
                if skinned
                    && influences
                        .as_ref()
                        .is_none_or(|i| i.len() != positions.len())
                {
                    // A skin without usable weights: pose it rigidly.
                    skinned = false;
                }
                let brightness: Option<Vec<f32>> = reader
                    .read_colors(0)
                    .map(|c| c.into_rgb_f32().map(|c| c[0]).collect());
                let paint = match material.name().unwrap_or("") {
                    "skin" => Paint::Skin,
                    "hair" => Paint::Hair,
                    "top" => Paint::Top,
                    "pants" => Paint::Pants,
                    "shoes" => Paint::Shoes,
                    _ => Paint::Fixed(std::array::from_fn(|i| {
                        crate::pack_vehicle::linear_to_srgb(factor[i])
                    })),
                };
                for tri in indices.as_chunks::<3>().0 {
                    let [a, b, c] = tri.map(|i| i as usize);
                    let face = (positions[b] - positions[a])
                        .cross(positions[c] - positions[a])
                        .normalize_or_zero();
                    let corners = [a, b, c];
                    let tilt = uvs.as_ref().and_then(|t| {
                        let at = |i: usize| t.get(i).copied().unwrap_or_default();
                        Tilt::new(corners.map(|i| positions[i]), corners.map(at))
                    });
                    for i in corners {
                        let normal = normals.as_ref().and_then(|n| n.get(i));
                        let [along, up] = match (&tilt, normal) {
                            (Some(tilt), Some(normal)) => tilt.of(*normal),
                            _ => [0.0; 2],
                        };
                        let bright = brightness.as_ref().and_then(|b| b.get(i));
                        piece
                            .leans
                            .push([along, up, bright.copied().unwrap_or(1.0)]);
                        piece.positions.push(positions[i]);
                        piece.normals.push(
                            normals
                                .as_ref()
                                .and_then(|n| n.get(i).copied())
                                .unwrap_or(face),
                        );
                        piece.paints.push(paint);
                        piece.uvs.push(
                            uvs.as_ref()
                                .and_then(|t| t.get(i).copied())
                                .unwrap_or(NO_UV),
                        );
                        if let (Some(skin), Some(influences)) = (&skin, &influences) {
                            let mut v = influences[i];
                            for (joint, weight) in &mut v {
                                if usize::from(*joint) >= skin.joints.len() || !weight.is_finite() {
                                    *weight = 0.0;
                                    *joint = 0;
                                }
                            }
                            piece.skin.get_or_insert_with(|| Skin {
                                joints: skin.joints.clone(),
                                inverse_bind: skin.inverse_bind.clone(),
                                influences: Vec::new(),
                            });
                            if let Some(s) = &mut piece.skin {
                                s.influences.push(v);
                            }
                        }
                    }
                }
            }
            if !skinned
                || piece
                    .skin
                    .as_ref()
                    .is_some_and(|s| s.influences.len() != piece.positions.len())
            {
                piece.skin = None;
            }
            total += piece.positions.len();
            ensure!(total <= 600_000, "the characters have too many triangles");
            let list = styles.entry((body, slot)).or_default();
            if !list.contains(&style) {
                list.push(style);
            }
            pieces.push(piece);
        }
        ensure!(
            !pieces.is_empty(),
            "no character meshes (named like M.base.0.head) found"
        );
        for list in styles.values_mut() {
            list.sort_unstable();
        }
        // A picture that says how it takes light changes what vertex colours
        // mean, so it only works when nothing is left untextured.
        let textured = pieces
            .iter()
            .flat_map(|p| &p.uvs)
            .all(|uv| uv[0].is_finite());
        let atlas = atlas.map(|(_, texture)| match glossy {
            Some(material) if textured => material.onto(Some(texture)),
            _ => texture,
        });
        let texture = finish_texture(atlas, &mut pieces);

        let mut clips = Vec::new();
        for animation in document.animations() {
            let mut clip = Clip {
                name: animation.name().unwrap_or("").to_string(),
                duration: 0.0,
                channels: Vec::new(),
            };
            for channel in animation.channels() {
                let reader = channel.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
                let Some(times) = reader.read_inputs() else {
                    continue;
                };
                let times: Vec<f32> = times.collect();
                let Some(outputs) = reader.read_outputs() else {
                    continue;
                };
                let cubic = channel.sampler().interpolation()
                    == gltf::animation::Interpolation::CubicSpline;
                // Cubic splines store in-tangent, value, out-tangent per key.
                fn values<T: Copy>(all: Vec<T>, cubic: bool) -> Vec<T> {
                    if cubic {
                        all.as_chunks::<3>().0.iter().map(|c| c[1]).collect()
                    } else {
                        all
                    }
                }
                use gltf::animation::util::ReadOutputs;
                let track = match outputs {
                    ReadOutputs::Rotations(r) => Track::Rotation(values(
                        r.into_f32()
                            .map(|q| Quat::from_array(q).normalize())
                            .collect(),
                        cubic,
                    )),
                    ReadOutputs::Translations(t) => {
                        Track::Translation(values(t.map(Vec3::from_array).collect(), cubic))
                    }
                    ReadOutputs::Scales(s) => {
                        Track::Scale(values(s.map(Vec3::from_array).collect(), cubic))
                    }
                    ReadOutputs::MorphTargetWeights(_) => continue,
                };
                let len = match &track {
                    Track::Rotation(v) => v.len(),
                    Track::Translation(v) | Track::Scale(v) => v.len(),
                };
                if times.is_empty() || len != times.len() || times.iter().any(|t| !t.is_finite()) {
                    continue;
                }
                clip.duration = clip.duration.max(*times.last().unwrap_or(&0.0));
                clip.channels.push(Channel {
                    node: channel.target().node().index(),
                    times,
                    track,
                });
            }
            clips.push(clip);
        }
        let vertex_count = most_shown(&pieces);
        Ok(Self {
            nodes,
            pieces,
            clips,
            upper,
            held,
            details,
            vertex_count,
            styles,
            texture,
        })
    }

    /// Room that any posed character needs, in vertices.
    pub fn vertex_count(&self) -> usize {
        self.vertex_count
    }
    pub fn clip_names(&self) -> Vec<&str> {
        self.clips.iter().map(|c| c.name.as_str()).collect()
    }
    pub fn clip_duration(&self, name: &str) -> Option<f32> {
        self.clips
            .iter()
            .find(|c| c.name == name)
            .map(|c| c.duration)
    }
    /// How many styles a slot offers for a body (highest index + 1).
    pub fn style_count(&self, body: u8, slot: Slot) -> usize {
        self.styles
            .get(&(body, slot))
            .and_then(|s| s.last())
            .map_or(0, |&s| s as usize + 1)
    }

    /// Where one clip has every node.
    fn sample(&self, play: &Play) -> Vec<Trs> {
        let mut sample: Vec<Trs> = self.nodes.iter().map(|n| n.rest).collect();
        let Some(clip) = self.clips.iter().find(|c| c.name == play.clip) else {
            return sample;
        };
        let time = if clip.duration <= 0.0 {
            0.0
        } else if play.over == Over::Mixed {
            play.time.rem_euclid(clip.duration)
        } else {
            // The animator takes these round itself.
            play.time
        };
        for channel in &clip.channels {
            let Some(target) = sample.get_mut(channel.node) else {
                continue;
            };
            let (a, b, f) = lerp_index(&channel.times, time);
            match &channel.track {
                Track::Rotation(v) => target.r = v[a].slerp(v[b], f),
                Track::Translation(v) => target.t = v[a].lerp(v[b], f),
                Track::Scale(v) => target.s = v[a].lerp(v[b], f),
            }
        }
        sample
    }

    fn local_poses(&self, plays: &[Play]) -> Vec<Trs> {
        let mut out: Vec<Trs> = self.nodes.iter().map(|n| n.rest).collect();
        let mixed = || plays.iter().filter(|p| p.over == Over::Mixed);
        let total: f32 = mixed().map(|p| p.weight.max(0.0)).sum();
        if total > 1e-4 {
            // Weighted sums per node, seeded from the rest pose for clips
            // that do not animate a node.
            let mut t = vec![Vec3::ZERO; out.len()];
            let mut s = vec![Vec3::ZERO; out.len()];
            let mut r = vec![glam::Vec4::ZERO; out.len()];
            for play in mixed() {
                let w = play.weight.max(0.0) / total;
                if w <= 0.0 {
                    continue;
                }
                for (i, pose) in self.sample(play).iter().enumerate() {
                    t[i] += pose.t * w;
                    s[i] += pose.s * w;
                    let q = glam::Vec4::from(pose.r);
                    // Keep quaternions in one hemisphere before summing.
                    let sign = if r[i].dot(q) < 0.0 { -1.0 } else { 1.0 };
                    r[i] += q * (w * sign);
                }
            }
            for (i, pose) in out.iter_mut().enumerate() {
                let q = r[i];
                pose.t = t[i];
                pose.s = s[i];
                pose.r = if q.length_squared() > 1e-8 {
                    Quat::from_vec4(q).normalize()
                } else {
                    pose.r
                };
            }
        }
        for play in plays {
            let Over::Laid(legs) = play.over else {
                continue;
            };
            for (i, pose) in self.sample(play).iter().enumerate() {
                let share = if self.upper[i] { 1.0 } else { legs };
                let w = (play.weight * share).clamp(0.0, 1.0);
                out[i].t = out[i].t.lerp(pose.t, w);
                out[i].s = out[i].s.lerp(pose.s, w);
                out[i].r = out[i].r.slerp(pose.r, w);
            }
        }
        out
    }

    fn world_matrices(&self, plays: &[Play]) -> Vec<Mat4> {
        let local = self.local_poses(plays);
        let mut world: Vec<Option<Mat4>> = vec![None; self.nodes.len()];
        fn resolve(i: usize, nodes: &[Node], local: &[Trs], world: &mut Vec<Option<Mat4>>) -> Mat4 {
            if let Some(m) = world[i] {
                return m;
            }
            let own = local[i].matrix();
            let m = match nodes[i].parent {
                Some(p) => resolve(p, nodes, local, world) * own,
                None => own,
            };
            world[i] = Some(m);
            m
        }
        (0..self.nodes.len())
            .map(|i| resolve(i, &self.nodes, &local, &mut world))
            .collect()
    }

    /// Does the file have outfit `style` for `body`?
    fn has_outfit(&self, body: u8, style: u8) -> bool {
        style > 0
            && self
                .styles
                .get(&(body, Slot::Outfit))
                .is_some_and(|s| s.contains(&style))
    }
    /// Outfits available for a body, in order (style numbers from 1).
    pub fn outfits(&self, body: u8) -> Vec<u8> {
        self.styles
            .get(&(body, Slot::Outfit))
            .map(|s| s.iter().copied().filter(|&n| n > 0).collect())
            .unwrap_or_default()
    }
    /// The shared texture of the character batch.
    pub fn texture(&self) -> &Texture {
        &self.texture
    }

    fn shown(&self, piece: &Piece, worn: &Worn) -> bool {
        let look = &worn.look;
        if piece.body != look.body.min(1) {
            return false;
        }
        let simplest = self.details.get(&(piece.body, piece.slot, piece.style));
        if piece.detail != worn.detail.min(simplest.copied().unwrap_or(0)) {
            return false;
        }
        if piece.slot == Slot::Held {
            return self.held[usize::from(piece.style)] == worn.held;
        }
        // A whole outfit replaces the modular slots; a missing one shows
        // the modular look instead.
        let outfit = self.has_outfit(piece.body, look.outfit);
        if piece.slot == Slot::Outfit || outfit {
            return outfit && piece.slot == Slot::Outfit && piece.style == look.outfit;
        }
        let wanted = piece.slot.style(look);
        let available = self
            .styles
            .get(&(piece.body, piece.slot))
            .is_some_and(|s| s.contains(&wanted));
        piece.style == if available { wanted } else { 0 }
    }

    /// Posed vertices in model space (feet at 0, facing +Z), lit and
    /// coloured, as `[position, uv, rgba]` floats like uploaded batches.
    /// The shown pieces come first; the rest is zeros (invisible) so the
    /// length is always [`Self::vertex_count`].
    pub fn pose_into(&self, plays: &[Play], look: &Appearance, out: &mut Vec<f32>) {
        let worn = Worn {
            look: *look,
            ..Default::default()
        };
        self.pose_shown_into(plays, &worn, out);
        out.resize(self.vertex_count * 9, 0.0);
    }

    /// Only the shown pieces of [`Self::pose_into`]: a short buffer to upload
    /// and draw (`out.len() / 9` vertices), so the pieces a look does not
    /// wear cost nothing per frame.
    pub fn pose_shown_into(&self, plays: &[Play], worn: &Worn, out: &mut Vec<f32>) {
        out.clear();
        let world = self.world_matrices(plays);
        let light = Vec3::new(0.35, 1.0, 0.25).normalize();
        let glossy = !self.texture.surface.is_empty();
        let mut joints: Vec<Mat4> = Vec::new();
        for piece in &self.pieces {
            if !self.shown(piece, worn) {
                continue;
            }
            out.reserve(piece.positions.len() * 9);
            let matrix = match &piece.skin {
                Some(skin) => skin.joints.first().map_or(Mat4::IDENTITY, |&j| world[j]),
                None => world[piece.node],
            };
            if let Some(skin) = &piece.skin {
                joints.clear();
                joints.extend(
                    skin.joints
                        .iter()
                        .zip(&skin.inverse_bind)
                        .map(|(&j, inverse)| {
                            world.get(j).copied().unwrap_or(Mat4::IDENTITY) * *inverse
                        }),
                );
            }
            for (i, ((position, normal), paint)) in piece
                .positions
                .iter()
                .zip(&piece.normals)
                .zip(&piece.paints)
                .enumerate()
            {
                let (p, n) = match &piece.skin {
                    Some(skin) => {
                        let mut m = Mat4::ZERO;
                        let mut total = 0.0;
                        for &(joint, weight) in &skin.influences[i] {
                            if weight > 0.0 {
                                m += joints[usize::from(joint)] * weight;
                                total += weight;
                            }
                        }
                        let m = if total > 1e-4 {
                            m * (1.0 / total)
                        } else {
                            matrix
                        };
                        (m.transform_point3(*position), m.transform_vector3(*normal))
                    }
                    None => (
                        matrix.transform_point3(*position),
                        matrix.transform_vector3(*normal),
                    ),
                };
                let c = if glossy {
                    piece.leans[i]
                } else {
                    let shade = 0.62 + 0.38 * n.normalize_or_zero().dot(light).max(0.0);
                    paint.color(&worn.look).map(|c| c * shade)
                };
                let uv = piece.uvs[i];
                out.extend_from_slice(&[p.x, p.y, p.z, uv[0], uv[1], c[0], c[1], c[2], 1.0]);
            }
        }
    }

    /// A character standing idle in `look`, as an uploadable scene with one
    /// animated batch; the runtime rewrites its vertices every frame.
    pub fn scene(&self, look: &Appearance) -> Scene {
        let mut raw = Vec::new();
        self.pose_into(
            &[Play {
                clip: "idle",
                time: 0.0,
                weight: 1.0,
                over: Over::Mixed,
            }],
            look,
            &mut raw,
        );
        let vertices = raw
            .as_chunks::<9>()
            .0
            .iter()
            .map(|v| Vertex {
                position: [v[0], v[1], v[2]],
                uv: [v[3], v[4]],
                color: [v[5], v[6], v[7], v[8]],
            })
            .collect();
        Scene {
            vehicle_handling: Default::default(),
            water: None,
            triangles: self.vertex_count / 3,
            batches: vec![Batch {
                key: KEY.to_string(),
                vertices,
                alpha: false,
                animated: true,
                uv_animation: None,
                map_door: None,
                mlo_entity: None,
            }],
            textures: HashMap::from([(KEY.to_string(), self.texture.clone())]),
            placements: 1,
            animation: None,
            collision: None,
            vehicle_pieces: HashMap::new(),
        }
    }
}

/// What a character is doing, for the animator.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Motion {
    /// Ground speed, m/s.
    pub speed: f32,
    pub airborne: bool,
    pub seated: bool,
}

/// Blends idle, walk, run, sit and fall from a character's motion, with the
/// walk and run cycles kept in step with the ground speed.
#[derive(Clone, Debug)]
pub struct Animator {
    clock: f32,
    /// Shared walk/run cycle position, 0..1.
    phase: f32,
    weights: [f32; 5],
    /// What the hands do, and after it what they did, until it faded.
    acts: Vec<Act>,
}
#[derive(Clone, Debug)]
struct Act {
    doing: Doing,
    time: f32,
    weight: f32,
}
/// Seconds that hands take to get to what they do, and back.
const REACH: f32 = 0.22;
impl Default for Animator {
    fn default() -> Self {
        Self {
            clock: 0.0,
            phase: 0.0,
            weights: [1.0, 0.0, 0.0, 0.0, 0.0],
            acts: Vec::new(),
        }
    }
}
impl Animator {
    pub fn update(&mut self, motion: Motion, dt: f32) {
        let dt = dt.clamp(0.0, 0.25);
        self.clock += dt;
        let speed = motion.speed.abs().min(12.0);
        let run = ((speed - WALK_SPEED) / (RUN_SPEED - WALK_SPEED)).clamp(0.0, 1.0);
        let moving = (speed / 0.5).clamp(0.0, 1.0);
        let target = if motion.seated {
            [0.0, 0.0, 0.0, 1.0, 0.0]
        } else if motion.airborne {
            [0.0, 0.0, 0.0, 0.0, 1.0]
        } else {
            [1.0 - moving, moving * (1.0 - run), moving * run, 0.0, 0.0]
        };
        // Quick blends; seat changes snap so nobody slides into a car.
        let rate = if motion.seated || self.weights[3] > 0.0 {
            1.0
        } else {
            (dt * 10.0).min(1.0)
        };
        for (w, t) in self.weights.iter_mut().zip(target) {
            *w += (t - *w) * rate;
        }
        let stride = WALK_STRIDE + (RUN_STRIDE - WALK_STRIDE) * run;
        // Walk in place a little when nearly stopped, so feet settle.
        self.phase = (self.phase + dt * speed.max(0.3 * moving) / stride).rem_euclid(1.0);
    }
    /// What the hands do from now on, `dt` seconds after the last time.
    /// Clips that the file does not have are left out.
    pub fn act(&mut self, doing: Option<&Doing>, model: &CharacterModel, dt: f32) {
        let doing = doing.filter(|d| model.clip_duration(&d.clip).is_some());
        for act in &mut self.acts {
            act.time += dt;
            let on = doing == Some(&act.doing);
            let step = if on { dt } else { -dt };
            act.weight = (act.weight + step / REACH).clamp(0.0, 1.0);
        }
        self.acts
            .retain(|act| act.weight > 0.0 || doing == Some(&act.doing));
        if let Some(doing) = doing.filter(|d| self.acts.iter().all(|act| act.doing != **d)) {
            self.acts.push(Act {
                doing: doing.clone(),
                time: 0.0,
                weight: 0.0,
            });
        }
    }
    /// Clips to blend now.
    pub fn plays<'a>(&'a self, model: &CharacterModel) -> Vec<Play<'a>> {
        let acts = self.acts.iter().map(|act| {
            let duration = model.clip_duration(&act.doing.clip).unwrap_or(0.0);
            Play {
                clip: &act.doing.clip,
                time: if act.doing.repeat && duration > 0.0 {
                    act.time % duration
                } else {
                    act.time
                },
                weight: act.weight * act.weight * (3.0 - 2.0 * act.weight),
                // Legs that walk or sit have their own to do.
                over: Over::Laid(if act.doing.upper {
                    0.0
                } else {
                    self.weights[0]
                }),
            }
        });
        CLIPS
            .iter()
            .zip(self.weights)
            .filter(|(_, w)| *w > 0.01)
            .map(|(&clip, weight)| {
                let duration = model.clip_duration(clip).unwrap_or(1.0);
                let time = match clip {
                    "walk" | "run" => self.phase * duration,
                    _ => self.clock,
                };
                Play {
                    clip,
                    time,
                    weight,
                    over: Over::Mixed,
                }
            })
            .chain(acts)
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn town() -> CharacterModel {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../../content/sare-rp-town/characters.glb");
        CharacterModel::load(&path).unwrap()
    }
    fn bounds(raw: &[f32]) -> (Vec3, Vec3) {
        raw.as_chunks::<9>().0.iter().filter(|v| v[8] > 0.0).fold(
            (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN)),
            |(lo, hi), v| {
                let p = Vec3::new(v[0], v[1], v[2]);
                (lo.min(p), hi.max(p))
            },
        )
    }
    fn play(clip: &str, time: f32) -> Vec<Play<'_>> {
        vec![Play {
            clip,
            time,
            weight: 1.0,
            over: Over::Mixed,
        }]
    }
    #[test]
    fn town_characters_have_both_bodies_all_slots_and_clips() {
        let model = town();
        for clip in CLIPS {
            assert!(model.clip_duration(clip).unwrap() > 0.1, "{clip}");
        }
        for body in 0..2 {
            assert!(model.style_count(body, Slot::Hair) >= 6);
            assert!(model.style_count(body, Slot::Top) >= 5);
            assert!(model.style_count(body, Slot::Pants) >= 3);
            assert!(model.style_count(body, Slot::Shoes) >= 3);
        }
        let mut raw = Vec::new();
        model.pose_into(&play("idle", 0.0), &Appearance::default(), &mut raw);
        assert_eq!(raw.len(), model.vertex_count() * 9);
        let (lo, hi) = bounds(&raw);
        // Feet on the ground, about 1.8 m tall, facing +Z (the nose).
        assert!(lo.y.abs() < 0.06, "{lo}");
        assert!((1.6..2.0).contains(&hi.y), "{hi}");
        let female = Appearance {
            body: 1,
            ..Default::default()
        };
        let mut other = Vec::new();
        model.pose_into(&play("idle", 0.0), &female, &mut other);
        assert_eq!(other.len(), raw.len());
        assert!(bounds(&other).1.y < hi.y);
        // Three ready-made outfits per body (the Meshy characters), standing
        // on the ground at a person's height in every clip.
        for body in 0..2 {
            assert_eq!(model.outfits(body), [1, 2, 3]);
            for outfit in 1..=3 {
                let look = Appearance {
                    body,
                    outfit,
                    ..Default::default()
                };
                for clip in ["idle", "walk", "run", "fall"] {
                    model.pose_into(&play(clip, 0.3), &look, &mut raw);
                    let (lo, hi) = bounds(&raw);
                    assert!(lo.y.abs() < 0.1, "{body} {outfit} {clip} {lo}");
                    assert!((1.55..1.9).contains(&hi.y), "{body} {outfit} {clip} {hi}");
                    assert!(lo.x > -0.6 && hi.x < 0.6, "{body} {outfit} {clip}");
                }
            }
        }
        assert_eq!(model.texture().width, 2048);
    }
    #[test]
    fn colours_styles_and_clips_change_the_pose() {
        let model = town();
        let base = Appearance::default();
        let mut a = Vec::new();
        let mut b = Vec::new();
        model.pose_into(&play("idle", 0.0), &base, &mut a);
        let red = Appearance {
            top_color: [255, 0, 0],
            ..base
        };
        model.pose_into(&play("idle", 0.0), &red, &mut b);
        assert_ne!(a, b);
        // Out-of-range styles fall back to style 0 instead of vanishing.
        let odd = Appearance { hair: 30, ..base };
        model.pose_into(&play("idle", 0.0), &odd, &mut b);
        let zero = Appearance { hair: 0, ..base };
        model.pose_into(&play("idle", 0.0), &zero, &mut a);
        assert_eq!(a, b);
        // Sitting lowers the hips by about 0.4 m; walking moves the legs.
        model.pose_into(&play("sit", 0.0), &base, &mut b);
        let (_, sit_top) = bounds(&b);
        assert!(sit_top.y < bounds(&a).1.y - 0.3, "{sit_top}");
        model.pose_into(&play("walk", 0.25), &base, &mut a);
        model.pose_into(&play("walk", 0.75), &base, &mut b);
        assert_ne!(a, b);
    }
    /// A tiny file with a modular `M.base.0.body` and a skinned, textured
    /// `M.outfit.1.body`: a 1 x 2 m quad on a hip and a knee joint, and a
    /// `walk` clip that bends the knee 90 degrees.
    fn outfit_glb() -> Vec<u8> {
        let positions: [[f32; 3]; 4] = [
            [-0.5, 0.0, 0.0],
            [0.5, 0.0, 0.0],
            [-0.5, 2.0, 0.0],
            [0.5, 2.0, 0.0],
        ];
        let uvs: [[f32; 2]; 4] = [[0.0, 1.0], [1.0, 1.0], [0.0, 0.0], [1.0, 0.0]];
        let joints: [[u8; 4]; 4] = [[0, 0, 0, 0], [0, 0, 0, 0], [1, 0, 0, 0], [1, 0, 0, 0]];
        let weights: [[f32; 4]; 4] = [
            [1.0, 0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0, 0.0],
        ];
        let indices: [u16; 6] = [0, 1, 2, 1, 3, 2];
        let inverse_bind: [[f32; 16]; 2] = [
            Mat4::IDENTITY.to_cols_array(),
            Mat4::from_translation(Vec3::new(0.0, -1.0, 0.0)).to_cols_array(),
        ];
        let s = std::f32::consts::FRAC_1_SQRT_2;
        let times: [f32; 2] = [0.0, 1.0];
        let rotations: [[f32; 4]; 2] = [[0.0, 0.0, s, s], [0.0, 0.0, s, s]];
        let mut png = Vec::new();
        {
            let mut encoder = ::png::Encoder::new(&mut png, 2, 2);
            encoder.set_color(::png::ColorType::Rgba);
            let mut writer = encoder.write_header().unwrap();
            writer
                .write_image_data(&[200, 0, 0, 255].repeat(4))
                .unwrap();
        }
        let mut bin: Vec<u8> = bytemuck::cast_slice(&positions).to_vec();
        bin.extend_from_slice(bytemuck::cast_slice(&uvs));
        bin.extend_from_slice(bytemuck::cast_slice(&joints));
        bin.extend_from_slice(bytemuck::cast_slice(&weights));
        bin.extend_from_slice(bytemuck::cast_slice(&indices));
        bin.extend_from_slice(&[0; 4]);
        bin.extend_from_slice(bytemuck::cast_slice(&inverse_bind));
        bin.extend_from_slice(bytemuck::cast_slice(&times));
        bin.extend_from_slice(bytemuck::cast_slice(&rotations));
        assert_eq!(bin.len(), 344);
        bin.extend_from_slice(&png);
        let json = format!(
            r#"{{"asset":{{"version":"2.0"}},"scene":0,"scenes":[{{"nodes":[0]}}],
            "nodes":[{{"name":"Armature","children":[1,3,4]}},{{"name":"hip","children":[2]}},
              {{"name":"knee","translation":[0,1,0]}},
              {{"name":"M.outfit.1.body","mesh":0,"skin":0}},{{"name":"M.base.0.body","mesh":1}}],
            "skins":[{{"joints":[1,2],"inverseBindMatrices":5}}],
            "meshes":[{{"primitives":[{{"attributes":{{"POSITION":0,"TEXCOORD_0":1,"JOINTS_0":2,"WEIGHTS_0":3}},"indices":4,"material":0}}]}},
              {{"primitives":[{{"attributes":{{"POSITION":0}},"indices":4,"material":1}}]}}],
            "materials":[{{"name":"outfit","pbrMetallicRoughness":{{"baseColorTexture":{{"index":0}}}}}},
              {{"name":"skin","pbrMetallicRoughness":{{"baseColorFactor":[1,1,1,1]}}}}],
            "textures":[{{"source":0}}],
            "images":[{{"bufferView":9,"mimeType":"image/png"}}],
            "animations":[{{"name":"walk","channels":[{{"sampler":0,"target":{{"node":2,"path":"rotation"}}}}],
              "samplers":[{{"input":6,"output":7,"interpolation":"LINEAR"}}]}}],
            "buffers":[{{"byteLength":{}}}],
            "bufferViews":[{{"buffer":0,"byteOffset":0,"byteLength":48}},{{"buffer":0,"byteOffset":48,"byteLength":32}},
              {{"buffer":0,"byteOffset":80,"byteLength":16}},{{"buffer":0,"byteOffset":96,"byteLength":64}},
              {{"buffer":0,"byteOffset":160,"byteLength":12}},{{"buffer":0,"byteOffset":176,"byteLength":128}},
              {{"buffer":0,"byteOffset":304,"byteLength":8}},{{"buffer":0,"byteOffset":312,"byteLength":32}},
              {{"buffer":0,"byteOffset":0,"byteLength":4}},{{"buffer":0,"byteOffset":344,"byteLength":{}}}],
            "accessors":[
              {{"bufferView":0,"componentType":5126,"count":4,"type":"VEC3","min":[-0.5,0,0],"max":[0.5,2,0]}},
              {{"bufferView":1,"componentType":5126,"count":4,"type":"VEC2"}},
              {{"bufferView":2,"componentType":5121,"count":4,"type":"VEC4"}},
              {{"bufferView":3,"componentType":5126,"count":4,"type":"VEC4"}},
              {{"bufferView":4,"componentType":5123,"count":6,"type":"SCALAR"}},
              {{"bufferView":5,"componentType":5126,"count":2,"type":"MAT4"}},
              {{"bufferView":6,"componentType":5126,"count":2,"type":"SCALAR","min":[0],"max":[1]}},
              {{"bufferView":7,"componentType":5126,"count":2,"type":"VEC4"}}]}}"#,
            bin.len(),
            png.len()
        );
        crate::gltf_model::tests::glb(json.as_bytes(), &bin)
    }
    #[test]
    fn outfits_are_skinned_textured_and_replace_the_modular_look() {
        let model = CharacterModel::parse(&outfit_glb(), Path::new(".")).unwrap();
        assert_eq!(model.outfits(0), [1]);
        assert!(model.outfits(1).is_empty());
        // A white strip of 4 rows goes under the 2 x 2 image.
        let texture = model.texture();
        assert_eq!((texture.width, texture.height), (2, 6));
        assert_eq!(&texture.rgba[..4], &[200, 0, 0, 255]);
        assert_eq!(&texture.rgba[texture.rgba.len() - 4..], &[255; 4]);
        let visible = |raw: &[f32]| -> Vec<[f32; 9]> {
            raw.as_chunks::<9>()
                .0
                .iter()
                .filter(|v| v[8] > 0.0)
                .copied()
                .collect()
        };
        let modular = Appearance::default();
        let dressed = Appearance {
            outfit: 1,
            ..modular
        };
        let mut raw = Vec::new();
        // Outfit 0 (and an outfit the file lacks) shows the modular body,
        // sampling the white strip.
        model.pose_into(&play("idle", 0.0), &modular, &mut raw);
        let shown = visible(&raw);
        assert_eq!(shown.len(), 6);
        assert!(shown.iter().all(|v| v[4] > 2.0 / 6.0));
        let mut missing = Vec::new();
        let absent = Appearance {
            outfit: 7,
            ..modular
        };
        model.pose_into(&play("idle", 0.0), &absent, &mut missing);
        assert_eq!(raw, missing);
        // Outfit 1 hides the modular body; its UVs land in the image part.
        model.pose_into(&play("idle", 0.0), &dressed, &mut raw);
        let shown = visible(&raw);
        assert_eq!(shown.len(), 6);
        assert!(shown.iter().all(|v| v[4] <= 2.0 / 6.0 + 1e-6));
        assert!((bounds(&raw).1.y - 2.0).abs() < 1e-4);
        // Uploads only carry what a look wears.
        let mut shown = Vec::new();
        let worn = Worn {
            look: dressed,
            ..Default::default()
        };
        model.pose_shown_into(&play("idle", 0.0), &worn, &mut shown);
        assert_eq!(shown.len(), 6 * 9);
        // Bending the knee 90 degrees lays the upper half flat: its corners
        // land at 0.5 and 1.5 m, a metre out to the side.
        model.pose_into(&play("walk", 0.5), &dressed, &mut raw);
        let top = visible(&raw).iter().map(|v| v[1]).fold(f32::MIN, f32::max);
        assert!((top - 1.5).abs() < 1e-3, "{top}");
        assert!((bounds(&raw).0.x + 1.0).abs() < 1e-3);
    }
    #[test]
    fn hands_do_one_thing_while_the_legs_walk() {
        let mut model = town();
        // The town's file has no gestures: sitting stands in for one.
        let upper = model.nodes.iter().position(|n| n.parent.is_none());
        model.upper = (0..model.nodes.len()).map(|n| Some(n) != upper).collect();
        let doing = Doing {
            clip: "sit".into(),
            upper: true,
            ..Default::default()
        };
        let mut anim = Animator::default();
        for _ in 0..10 {
            anim.act(Some(&doing), &model, 0.05);
        }
        let laid = |anim: &Animator| -> Vec<(f32, Over)> {
            let mut plays = anim.plays(&model);
            plays.retain(|p| p.clip == "sit");
            plays.iter().map(|p| (p.weight, p.over)).collect()
        };
        assert_eq!(laid(&anim), [(1.0, Over::Laid(0.0))]);
        let poses = model.local_poses(&anim.plays(&model));
        let sits = model.local_poses(&play("sit", 0.45));
        let same = |i: usize| poses[i].r.dot(sits[i].r).abs() > 0.999;
        assert!((0..poses.len()).all(same));
        // It fades when it is over, and a clip the file lacks does nothing.
        anim.act(None, &model, 0.1);
        assert!(laid(&anim)[0].0 < 1.0);
        anim.act(None, &model, 0.2);
        assert_eq!(laid(&anim), []);
        let missing = Doing {
            clip: "juggle".into(),
            ..doing
        };
        anim.act(Some(&missing), &model, 0.1);
        assert_eq!(anim.plays(&model).len(), 1);
    }
    #[test]
    fn the_animator_follows_speed_seat_and_air() {
        let model = town();
        let mut anim = Animator::default();
        let clips = |anim: &Animator| -> Vec<String> {
            let mut plays = anim.plays(&model);
            plays.sort_by(|a, b| b.weight.total_cmp(&a.weight));
            plays.into_iter().map(|p| p.clip.to_string()).collect()
        };
        assert_eq!(clips(&anim)[0], "idle");
        for _ in 0..30 {
            anim.update(
                Motion {
                    speed: 1.6,
                    ..Default::default()
                },
                1.0 / 30.0,
            );
        }
        assert_eq!(clips(&anim)[0], "walk");
        for _ in 0..30 {
            anim.update(
                Motion {
                    speed: 6.0,
                    ..Default::default()
                },
                1.0 / 30.0,
            );
        }
        assert_eq!(clips(&anim)[0], "run");
        anim.update(
            Motion {
                seated: true,
                ..Default::default()
            },
            1.0 / 30.0,
        );
        assert_eq!(clips(&anim), ["sit"]);
        for _ in 0..30 {
            anim.update(
                Motion {
                    airborne: true,
                    ..Default::default()
                },
                1.0 / 30.0,
            );
        }
        assert_eq!(clips(&anim)[0], "fall");
    }
}
