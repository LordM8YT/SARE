//! Customisable characters for content packs: one glTF file with a male and
//! a female body, faces, hair, clothes and props to change one by one, and
//! shared animations (tools/characters builds SARE's own). The player's
//! [`Appearance`] picks them. See "Characters" in docs/content-packs.md.
//!
//! File layout: mesh nodes are named `<body>.<slot>.<style>.<part>` with body
//! `M` or `F`, a slot named as in [`COMPONENTS`] or [`PROPS`] (`top`, `pants`
//! and `shoes` are other names for `jbib`, `lowr` and `feet`; `base` always
//! shows) and a style number. They hang under the rig's bone nodes, or have a
//! glTF skin with up to four weights per vertex, posed on the CPU. Materials
//! named `skin`, `hair`, `top`, `pants` and `shoes` take the appearance's
//! colours; `skin` also takes the picture and colour that it has in the worn
//! `head`, so one face fits every garment. Any other material keeps its own.
//! Animations `idle`, `walk`, `run`, `sit` and `fall` move the bone nodes.
//! The character faces glTF +Z with its feet at height 0.
//!
//! Every material may have pictures of its own, at most 2048 px. An image
//! named `<body>.<slot>.<style>.<n>`, n from 1, is what texture n of that
//! style shows instead of its own.
//!
//! Outfits, styles from 1, are either meshes in the slot `outfit`, whole
//! ready-made characters that hide everything else, or lists of clothes: nodes
//! without a mesh named `<body>.outfit.<n>.<slot>.<style>.<texture>`.
//!
//! Hair in a part named `crown` does not show under a hat.
//!
//! `<body>.held.<name>.<part>` is a thing in somebody's hands ([`Doing`]).
//! A name that ends in `.lod1` or `.lod2` replaces the rest of its style for
//! who is seen from afar ([`Worn::detail`]).
use crate::surface;
use crate::{gltf_model, pack_vehicle::linear_to_srgb};
use anyhow::{ensure, Context, Result};
use glam::{Affine3A, Mat4, Quat, Vec3, Vec3A};
use sa_assets::Texture;
pub use sa_net::appearance::Appearance;
use sa_net::appearance::{Closet, Wear, COMPONENTS, DYES, PANTS, PROPS, SHOES, TOP};
pub use sa_net::doing::Doing;
use std::collections::HashMap;
use std::path::Path;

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
    Component(u8),
    Prop(u8),
    Outfit,
    Held,
}
impl Slot {
    fn parse(text: &str) -> Option<Self> {
        let of = |names: &[&str]| names.iter().position(|name| *name == text);
        Some(match text {
            "base" => Self::Base,
            "top" => Self::Component(TOP as u8),
            "pants" => Self::Component(PANTS as u8),
            "shoes" => Self::Component(SHOES as u8),
            "outfit" => Self::Outfit,
            "held" => Self::Held,
            "" => return None,
            _ => match of(&COMPONENTS) {
                Some(number) => Self::Component(number as u8),
                None => Self::Prop(of(&PROPS)? as u8),
            },
        })
    }
}
const HEAD: Slot = Slot::Component(0);

type Rgb = [u8; 3];
/// A named material takes a colour of the look.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
enum Paint {
    Own,
    Skin,
    Hair,
    Top,
    Pants,
    Shoes,
}
impl Paint {
    fn named(material: &str) -> Self {
        match material {
            "skin" => Self::Skin,
            "hair" => Self::Hair,
            "top" => Self::Top,
            "pants" => Self::Pants,
            "shoes" => Self::Shoes,
            _ => Self::Own,
        }
    }
    /// For plain white pieces, which are there to be coloured, on a look
    /// without a colour.
    fn usual(self) -> [f32; 3] {
        match self {
            Self::Own => [1.0; 3],
            Self::Skin => [0.84, 0.63, 0.47],
            Self::Hair => [0.23, 0.16, 0.11],
            Self::Top => [0.27, 0.43, 0.67],
            Self::Pants => [0.20, 0.24, 0.33],
            Self::Shoes => [0.92; 3],
        }
    }
    /// The colour that the look asks for in clothes with this texture number.
    fn dye(self, look: &Appearance, texture: u8) -> Option<Rgb> {
        match self {
            Self::Own => None,
            Self::Skin => look.skin,
            _ if texture > 0 => Some(DYES[(usize::from(texture) - 1) % DYES.len()]),
            Self::Hair => look.hair_color,
            Self::Top => look.top_color,
            Self::Pants => look.pants_color,
            Self::Shoes => look.shoes_color,
        }
    }
}

/// What one draw call of a character shows: a picture and the colour it is
/// dyed in. No picture is plain white, for vertices with colours of their own.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub struct Cloth {
    picture: Option<u16>,
    dye: Option<Rgb>,
}
/// Where others keep their opacity, vertices that keep the way they face in
/// their colour (as long as they are bright) have this. See shader.wgsl.
pub const OWN_NORMAL: f32 = 1.5;
/// What one draw call of a posed character draws.
#[derive(Default)]
pub struct Part {
    pub cloth: Cloth,
    /// `[position, uv, rgba]` floats like uploaded batches.
    pub raw: Vec<f32>,
    /// For [`CharacterModel::triangles`]: they stay the same while it moves.
    pub pieces: Vec<u32>,
}
/// A posed character: a part for each cloth it wears.
#[derive(Default)]
pub struct Posed {
    /// Parts that nothing uses now are empty, and kept for their room.
    pub parts: Vec<Part>,
}
impl Posed {
    fn part(&mut self, cloth: Cloth) -> &mut Part {
        let used = |p: &Part| !p.raw.is_empty();
        let known = self.parts.iter().position(|p| used(p) && p.cloth == cloth);
        let free = || self.parts.iter().position(|p| !used(p));
        let at = known.or_else(free).unwrap_or(self.parts.len());
        if at == self.parts.len() {
            self.parts.push(Default::default());
        }
        self.parts[at].cloth = cloth;
        &mut self.parts[at]
    }
    pub fn vertices(&self) -> usize {
        self.parts.iter().map(|p| p.raw.len() / 9).sum()
    }
}

/// The pictures of a material, still packed: a file holds many more than
/// anybody wears.
#[derive(Clone)]
struct Picture {
    material: surface::Packed,
    skin: bool,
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

/// The triangles of one mesh that share a material.
struct Piece {
    node: usize,
    body: u8,
    slot: Slot,
    /// For what is held, its number in `CharacterModel::held`.
    style: u16,
    /// 0 is for who stands near.
    detail: u8,
    /// Hair that a hat takes the place of.
    crown: bool,
    paint: Paint,
    /// The material's colour, for vertices without a picture.
    color: [f32; 3],
    picture: Option<u16>,
    /// Vertices in node space, or bind space for skinned pieces.
    vertices: Vec<Corner>,
    /// Three per triangle.
    corners: Vec<u32>,
    skin: Option<Skin>,
}
struct Corner {
    position: Vec3A,
    normal: Vec3A,
    uv: [f32; 2],
    color: Rgb,
}
/// Linear blend skinning of one piece: joint nodes with their inverse bind
/// matrices, and up to four (joint slot, weight) pairs per vertex.
struct Skin {
    joints: Vec<usize>,
    inverse_bind: Vec<Affine3A>,
    influences: Vec<Influence>,
}
/// The bones that move a vertex, the heaviest first, and their shares of it.
#[derive(Clone, Copy)]
struct Influence {
    joints: [u16; 4],
    shares: [f32; 4],
}
impl Influence {
    fn new(joints: [u16; 4], weights: [u8; 4]) -> Self {
        let mut pairs: [_; 4] = std::array::from_fn(|i| (weights[i], joints[i]));
        pairs.sort_unstable_by_key(|(weight, _)| std::cmp::Reverse(*weight));
        let total = weights.iter().map(|w| f32::from(*w)).sum::<f32>().max(1.0);
        Self {
            joints: pairs.map(|(_, joint)| joint),
            shares: pairs.map(|(weight, _)| f32::from(weight) / total),
        }
    }
    /// None without any weight.
    fn blend(&self, joints: &[Affine3A]) -> Option<Affine3A> {
        let mut sum = Affine3A::ZERO;
        for (joint, share) in self.joints.iter().zip(self.shares) {
            if share == 0.0 {
                break;
            }
            let bone = &joints[usize::from(*joint)];
            sum.matrix3 += bone.matrix3 * share;
            sum.translation += bone.translation * share;
        }
        (self.shares[0] > 0.0).then_some(sum)
    }
}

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
    details: HashMap<(u8, Slot, u16), u8>,
    /// Styles available per body and slot, to fall back to style 0.
    styles: HashMap<(u8, Slot), Vec<u16>>,
    pictures: Vec<Picture>,
    /// The pictures of textures 1, 2, 3... of the styles that have them.
    textures: HashMap<(u8, Slot, u16), Vec<u16>>,
    /// Picture and colour of the skin in each head.
    skins: HashMap<(u8, u16), (Option<u16>, [f32; 3])>,
    /// Outfits that are lists of clothes.
    sets: HashMap<(u8, u8), Vec<(Slot, Wear)>>,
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
        let mut styles: HashMap<(u8, Slot), Vec<u16>> = HashMap::new();
        let mut pictures: Vec<Picture> = Vec::new();
        // The picture of each material that has one.
        let mut painted: HashMap<Option<usize>, u16> = HashMap::new();
        let mut sets: HashMap<(u8, u8), Vec<(Slot, Wear)>> = HashMap::new();
        let (mut vertices, mut corners) = (0, 0);
        for node in document.nodes() {
            let mut parts = node.name().unwrap_or("").split('.');
            let Some((body, slot)) = place(&mut parts) else {
                continue;
            };
            let Some(style) = parts.next().and_then(|style| {
                if slot != Slot::Held {
                    return style.parse::<u16>().ok();
                }
                let known = held.iter().position(|name| name == style);
                let number = known.unwrap_or_else(|| {
                    held.push(style.to_string());
                    held.len() - 1
                });
                u16::try_from(number).ok()
            }) else {
                continue;
            };
            let Some(mesh) = node.mesh() else {
                let slot_of = parts.next().and_then(Slot::parse);
                let mut number = || parts.next()?.parse::<u16>().ok();
                if let (Slot::Outfit, Ok(outfit), Some(worn), Some(drawable)) =
                    (slot, u8::try_from(style), slot_of, number())
                {
                    let texture = number().unwrap_or(0) as u8;
                    let list = sets.entry((body, outfit)).or_default();
                    list.push((worn, Wear { drawable, texture }));
                }
                continue;
            };
            let crown = parts.clone().next() == Some("crown");
            let detail = match parts.next_back() {
                Some("lod1") => 1,
                Some("lod2") => 2,
                _ => 0,
            };
            let simplest = details.entry((body, slot, style)).or_insert(detail);
            *simplest = detail.max(*simplest);
            let list = styles.entry((body, slot)).or_default();
            if !list.contains(&style) {
                list.push(style);
            }
            let skin = node.skin().map(|skin| {
                let joints: Vec<usize> = skin.joints().map(|j| j.index()).collect();
                let reader = skin.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
                let mut inverse_bind: Vec<Affine3A> = reader
                    .read_inverse_bind_matrices()
                    .map(|m| {
                        m.map(|c| Affine3A::from_mat4(Mat4::from_cols_array_2d(&c)))
                            .collect()
                    })
                    .unwrap_or_default();
                inverse_bind.resize(joints.len(), Affine3A::IDENTITY);
                (joints, inverse_bind)
            });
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
                let pbr = material.pbr_metallic_roughness();
                let factor = pbr.base_color_factor();
                let paint = Paint::named(material.name().unwrap_or(""));
                let mut uvs: Option<Vec<[f32; 2]>> = None;
                let mut picture = None;
                if let Some(info) = pbr.base_color_texture() {
                    uvs = reader
                        .read_tex_coords(info.tex_coord())
                        .map(|t| t.into_f32().collect())
                        .filter(|t: &Vec<_>| t.len() == positions.len());
                    if uvs.is_some() {
                        let known = painted.get(&material.index()).copied();
                        picture = Some(match known {
                            Some(known) => known,
                            None => {
                                let material_pictures =
                                    gltf_model::packed(&material, &buffers, folder)?;
                                pictures.push(Picture {
                                    material: material_pictures,
                                    skin: paint == Paint::Skin,
                                });
                                let number = pictures.len() as u16 - 1;
                                painted.insert(material.index(), number);
                                number
                            }
                        });
                    }
                }
                let tints: Option<Vec<Rgb>> = reader
                    .read_colors(0)
                    .map(|c| c.into_rgb_u8().collect())
                    .filter(|c: &Vec<_>| c.len() == positions.len());
                // Joints and weights per vertex, when this piece is skinned; one
                // without usable weights is posed rigidly.
                let mut influences = Vec::new();
                if let (Some((joints, _)), Some(slots), Some(weights)) =
                    (&skin, reader.read_joints(0), reader.read_weights(0))
                {
                    let pairs = slots.into_u16().zip(weights.into_u8());
                    influences.extend(pairs.map(|(mut slots, mut weights)| {
                        for (joint, weight) in slots.iter_mut().zip(&mut weights) {
                            if usize::from(*joint) >= joints.len() {
                                (*joint, *weight) = (0, 0);
                            }
                        }
                        Influence::new(slots, weights)
                    }));
                }
                let skinned = influences.len() == positions.len();
                let blank = picture.is_none() && tints.is_none() && factor[..3] == [1.0; 3];
                let mut piece = Piece {
                    node: node.index(),
                    body,
                    slot,
                    style,
                    detail,
                    crown,
                    paint,
                    color: if blank {
                        paint.usual()
                    } else {
                        std::array::from_fn(|i| linear_to_srgb(factor[i]))
                    },
                    picture,
                    vertices: Vec::new(),
                    corners: Vec::with_capacity(indices.len()),
                    skin: skin
                        .as_ref()
                        .filter(|_| skinned)
                        .map(|(joints, inverse_bind)| Skin {
                            joints: joints.clone(),
                            inverse_bind: inverse_bind.clone(),
                            influences: Vec::new(),
                        }),
                };
                let add = |piece: &mut Piece, i: usize, normal: Vec3| {
                    piece.vertices.push(Corner {
                        position: positions[i].into(),
                        normal: normal.into(),
                        uv: uvs.as_ref().map_or([0.0; 2], |t| t[i]),
                        color: tints.as_ref().map_or([255; 3], |c| c[i]),
                    });
                    if let Some(skin) = &mut piece.skin {
                        skin.influences.push(influences[i]);
                    }
                };
                let normals = normals.filter(|n| n.len() == positions.len());
                if let Some(normals) = &normals {
                    for (i, normal) in normals.iter().enumerate() {
                        add(&mut piece, i, *normal);
                    }
                }
                for tri in indices.as_chunks::<3>().0 {
                    let corners = tri.map(|i| i as usize);
                    let at = corners.map(|i| positions[i]);
                    // Without normals every triangle is flat and has its own
                    // vertices.
                    let first = piece.vertices.len() as u32;
                    if normals.is_none() {
                        let face = (at[1] - at[0]).cross(at[2] - at[0]).normalize_or_zero();
                        for i in corners {
                            add(&mut piece, i, face);
                        }
                    }
                    match normals {
                        Some(_) => piece.corners.extend(tri),
                        None => piece.corners.extend([first, first + 1, first + 2]),
                    }
                }
                vertices += piece.vertices.len();
                corners += piece.corners.len();
                ensure!(
                    vertices <= 1_500_000 && corners <= 4_500_000,
                    "the characters have too many triangles"
                );
                pieces.push(piece);
            }
        }
        ensure!(
            !pieces.is_empty(),
            "no character meshes (named like M.head.0.face) found"
        );
        for list in styles.values_mut() {
            list.sort_unstable();
        }
        let mut skins = HashMap::new();
        for piece in &pieces {
            if (piece.slot, piece.paint) == (HEAD, Paint::Skin) {
                let skin = skins
                    .entry((piece.body, piece.style))
                    .or_insert((None, piece.color));
                match piece.picture {
                    Some(_) => skin.0 = piece.picture,
                    None => skin.1 = piece.color,
                }
            }
        }
        // More textures: the same material with another base colour picture.
        let mut more: Vec<_> = document
            .images()
            .filter_map(|image| {
                let mut parts = image.name()?.split('.');
                let (body, slot) = place(&mut parts)?;
                let mut number = || parts.next()?.parse::<u16>().ok();
                Some(((body, slot, number()?), number()?, image))
            })
            .collect();
        more.sort_by_key(|(_, number, _)| *number);
        let mut textures: HashMap<_, Vec<u16>> = HashMap::new();
        for (style, _, image) in more {
            let own = pieces.iter().find(|p| {
                (p.body, p.slot, p.style) == style && p.picture.is_some() && p.paint != Paint::Skin
            });
            let Some(own) = own.and_then(|p| p.picture) else {
                continue;
            };
            let mut picture = pictures[usize::from(own)].clone();
            picture.material.color =
                Some(gltf_model::image_bytes(&image, &buffers, folder)?.into());
            pictures.push(picture);
            let list = textures.entry(style).or_default();
            list.push(pictures.len() as u16 - 1);
        }
        ensure!(pictures.len() < 4096, "too many character pictures");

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
        Ok(Self {
            nodes,
            pieces,
            clips,
            upper,
            held,
            details,
            styles,
            pictures,
            textures,
            skins,
            sets,
        })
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
            .map_or(0, |&s| usize::from(s) + 1)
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

    /// Does the file have outfit meshes `style` for `body`?
    fn has_outfit(&self, body: u8, style: u8) -> bool {
        let whole = self.styles.get(&(body, Slot::Outfit));
        style > 0 && whole.is_some_and(|s| s.contains(&u16::from(style)))
    }
    /// Outfits available for a body, in order (style numbers from 1).
    pub fn outfits(&self, body: u8) -> Vec<u8> {
        let sets = self.sets.keys().filter(|(of, _)| *of == body);
        let mut all: Vec<u8> = sets.map(|(_, outfit)| *outfit).collect();
        all.extend((1..=u8::MAX).filter(|n| self.has_outfit(body, *n)));
        all.sort_unstable();
        all.dedup();
        all
    }
    /// How many textures a style has to pick from.
    pub fn texture_count(&self, body: u8, slot: Slot, style: u16) -> usize {
        let key = (body, slot, style);
        if let Some(own) = self.textures.get(&key) {
            return own.len() + 1;
        }
        let of_style = |p: &&Piece| (p.body, p.slot, p.style) == key;
        let mut pieces = self.pieces.iter().filter(of_style);
        let mut paints = pieces.by_ref().map(|p| p.paint);
        if paints.any(|p| p != Paint::Own && p != Paint::Skin) {
            DYES.len() + 1
        } else {
            1
        }
    }

    /// Everything there is to put on, for scripts that ask.
    pub fn closet(&self) -> Closet {
        let mut closet = Closet::new();
        for (&(body, slot), styles) in &self.styles {
            let (prop, place) = match slot {
                Slot::Component(place) => (false, place),
                Slot::Prop(place) => (true, place),
                _ => continue,
            };
            let last = styles.last().copied().unwrap_or(0);
            let textures = |style| {
                let there = styles.contains(&style);
                there.then(|| self.texture_count(body, slot, style) as u8)
            };
            let counts = (0..=last).map(|style| textures(style).unwrap_or(0));
            closet.insert((body, prop, place), counts.collect());
        }
        closet
    }

    /// What a cloth looks like. Slow: it unpacks pictures.
    pub fn picture(&self, cloth: Cloth) -> Result<Texture> {
        let picture = cloth
            .picture
            .and_then(|number| self.pictures.get(usize::from(number)));
        let Some(picture) = picture else {
            return Ok(Texture {
                width: 1,
                height: 1,
                rgba: vec![255; 4].into(),
                has_alpha: false,
                surface: Default::default(),
            });
        };
        let mut texture = picture.material.unpack()?;
        ensure!(
            texture.width <= 2048 && texture.height <= 2048,
            "a character picture is larger than 2048 px"
        );
        if let Some(dye) = cloth.dye {
            surface::dye(&mut texture, dye, picture.skin);
        }
        Ok(texture)
    }

    /// The styles that show, each with its texture.
    fn shown(&self, worn: &Worn) -> Vec<(Slot, u16, u8)> {
        let look = &worn.look;
        let body = look.body.min(1);
        let mut shown = Vec::new();
        if let Some(held) = self.held.iter().position(|name| name == worn.held) {
            shown.push((Slot::Held, held as u16, 0));
        }
        if self.has_outfit(body, look.outfit) {
            shown.push((Slot::Outfit, look.outfit.into(), 0));
            return shown;
        }
        let components = look.components.iter().enumerate();
        let mut list = vec![(Slot::Base, Wear::default())];
        list.extend(components.map(|(i, wear)| (Slot::Component(i as u8), *wear)));
        if let Some(set) = self.sets.get(&(body, look.outfit)) {
            list.retain(|(slot, _)| set.iter().all(|(other, _)| other != slot));
            list.extend(set);
        }
        for (i, wear) in look.props.iter().enumerate() {
            if let Some(wear) = wear {
                let slot = Slot::Prop(i as u8);
                list.retain(|(other, _)| *other != slot);
                list.push((slot, *wear));
            }
        }
        for (slot, wear) in list {
            let has = |style| {
                let styles = self.styles.get(&(body, slot));
                styles.is_some_and(|s: &Vec<u16>| s.contains(&style))
            };
            if has(wear.drawable) {
                shown.push((slot, wear.drawable, wear.texture));
            } else if has(0) && !matches!(slot, Slot::Prop(_)) {
                shown.push((slot, 0, 0));
            }
        }
        shown
    }

    /// The pieces that `worn` shows, moved by `at` from model space (feet at 0,
    /// facing +Z).
    pub fn pose(&self, plays: &[Play], worn: &Worn, at: Affine3A, out: &mut Posed) {
        for part in &mut out.parts {
            part.raw.clear();
            part.pieces.clear();
        }
        let world = self.world_matrices(plays);
        let world: Vec<_> = world.into_iter().map(Affine3A::from_mat4).collect();
        let light = Vec3A::new(0.35, 1.0, 0.25).normalize();
        let light = at.transform_vector3a(light);
        let look = &worn.look;
        let body = look.body.min(1);
        let shown = self.shown(worn);
        let head = shown.iter().find(|(slot, ..)| *slot == HEAD);
        let face = head.and_then(|(_, style, _)| self.skins.get(&(body, *style)));
        let hat = shown.iter().any(|(slot, ..)| *slot == Slot::Prop(0));
        let mut joints: Vec<Affine3A> = Vec::new();
        for (number, piece) in self.pieces.iter().enumerate() {
            if piece.body != body {
                continue;
            }
            let style = shown
                .iter()
                .find(|s| (s.0, s.1) == (piece.slot, piece.style));
            let Some((.., texture)) = style else {
                continue;
            };
            let key = (body, piece.slot, piece.style);
            let simplest = self.details.get(&key).copied().unwrap_or(0);
            if piece.detail != worn.detail.min(simplest) || (piece.crown && hat) {
                continue;
            }
            let mut dye = piece.paint.dye(look, *texture);
            let (mut picture, mut own) = (piece.picture, piece.color);
            if let (Paint::Skin, Some((of_face, color))) = (piece.paint, face) {
                picture = picture.and(of_face.or(picture));
                own = *color;
            } else if let (Some(_), Some(more)) = (picture, self.textures.get(&key)) {
                if piece.paint != Paint::Skin && *texture > 0 {
                    picture = Some(more[(usize::from(*texture) - 1) % more.len()]);
                    dye = None;
                }
            }
            let glossy = picture.is_some_and(|p| self.pictures[usize::from(p)].material.glossy());
            let whole = match &piece.skin {
                Some(skin) => skin.joints.first().map_or(at, |&j| at * world[j]),
                None => at * world[piece.node],
            };
            if let Some(skin) = &piece.skin {
                joints.clear();
                let bones = skin.joints.iter().zip(&skin.inverse_bind);
                joints.extend(bones.map(|(&j, inverse)| at * world[j] * *inverse));
            }
            let asked = dye.map_or(own, |c| c.map(|v| f32::from(v) / 255.0));
            let asked = Vec3A::from_array(asked) / 255.0;
            let part = out.part(Cloth {
                picture,
                dye: dye.filter(|_| glossy),
            });
            part.pieces.push(number as u32);
            part.raw.reserve(piece.vertices.len() * 9);
            for (i, v) in piece.vertices.iter().enumerate() {
                let m = match &piece.skin {
                    Some(skin) => skin.influences[i].blend(&joints).unwrap_or(whole),
                    None => whole,
                };
                let p = m.transform_point3a(v.position);
                let n = m.transform_vector3a(v.normal).normalize_or_zero();
                let (c, alpha) = if glossy {
                    // Its picture says how it takes light, its corners which
                    // way they face and how bright they are.
                    (n * (f32::from(v.color[0].max(1)) / 255.0), OWN_NORMAL)
                } else {
                    let shade = 0.62 + 0.38 * n.dot(light).max(0.0);
                    (
                        asked * Vec3A::from_array(v.color.map(f32::from)) * shade,
                        1.0,
                    )
                };
                let raw = [p.x, p.y, p.z, v.uv[0], v.uv[1], c.x, c.y, c.z, alpha];
                part.raw.extend_from_slice(&raw);
            }
        }
    }
    /// The triangles of a [`Part`]'s pieces, as numbers of its vertices.
    pub fn triangles(&self, pieces: &[u32]) -> Vec<u32> {
        let mut out = Vec::new();
        let mut first = 0;
        for &piece in pieces {
            let piece = &self.pieces[piece as usize];
            out.extend(piece.corners.iter().map(|corner| first + corner));
            first += piece.vertices.len() as u32;
        }
        out
    }
}

/// Body and slot, the first two parts of a name.
fn place<'a>(parts: &mut impl Iterator<Item = &'a str>) -> Option<(u8, Slot)> {
    let body = match parts.next()? {
        "M" => 0,
        "F" => 1,
        _ => return None,
    };
    Some((body, Slot::parse(parts.next()?)?))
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
                    // Only cars seat people this way; older files have no
                    // clip for the wheel.
                    clip: if clip == "sit" && model.clip_duration("drive").is_some() {
                        "drive"
                    } else {
                        clip
                    },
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
    use sa_net::appearance::HAIR;
    fn sares() -> CharacterModel {
        let path =
            Path::new(env!("CARGO_MANIFEST_DIR")).join("../../assets/characters/sare-default.glb");
        CharacterModel::load(&path).unwrap()
    }
    fn posed(model: &CharacterModel, plays: &[Play], look: &Appearance) -> Posed {
        let mut out = Posed::default();
        let look = *look;
        let worn = Worn {
            look,
            ..Default::default()
        };
        model.pose(plays, &worn, Affine3A::IDENTITY, &mut out);
        out
    }
    fn wearing(slot: usize, drawable: u16, texture: u8) -> Appearance {
        let mut look = Appearance::default();
        look.components[slot] = Wear { drawable, texture };
        look
    }
    fn vertices(posed: &Posed) -> Vec<[f32; 9]> {
        let parts = posed.parts.iter();
        parts
            .flat_map(|p| p.raw.as_chunks::<9>().0)
            .copied()
            .collect()
    }
    fn bounds(posed: &Posed) -> (Vec3, Vec3) {
        let start = (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN));
        vertices(posed).iter().fold(start, |(lo, hi), v| {
            let p = Vec3::new(v[0], v[1], v[2]);
            (lo.min(p), hi.max(p))
        })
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
    fn sares_people_stand_dressed_in_every_clip() {
        let model = sares();
        for clip in CLIPS {
            assert!(model.clip_duration(clip).unwrap() > 0.1, "{clip}");
        }
        for body in 0..2 {
            for (slot, least) in [(0, 5), (HAIR, 7), (PANTS, 4), (SHOES, 3), (TOP, 6)] {
                let count = model.style_count(body, Slot::Component(slot as u8));
                assert!(count >= least, "{body} {slot} {count}");
            }
            assert!(model.outfits(body).len() >= 3);
            for outfit in std::iter::once(0).chain(model.outfits(body)) {
                let look = Appearance {
                    body,
                    outfit,
                    ..Default::default()
                };
                for clip in ["idle", "walk", "run", "fall"] {
                    let posed = posed(&model, &play(clip, 0.3), &look);
                    let (lo, hi) = bounds(&posed);
                    assert!(lo.y.abs() < 0.12, "{body} {outfit} {clip} {lo}");
                    assert!((1.55..2.0).contains(&hi.y), "{body} {outfit} {clip} {hi}");
                    assert!(lo.x > -0.7 && hi.x < 0.7, "{body} {outfit} {clip}");
                }
            }
        }
        for number in 0..model.pictures.len() as u16 {
            let picture = Some(number);
            model.picture(Cloth { picture, dye: None }).unwrap();
        }
    }
    #[test]
    fn colours_styles_and_clips_change_the_pose() {
        let model = sares();
        let idle = play("idle", 0.0);
        let stands = |look: &Appearance| posed(&model, &idle, look);
        let cloths = |p: &Posed| p.parts.iter().map(|p| p.cloth).collect::<Vec<_>>();
        let base = Appearance::default();
        let red = Appearance {
            top_color: Some([255, 0, 0]),
            ..base
        };
        assert_ne!(cloths(&stands(&base)), cloths(&stands(&red)));
        // Styles that are not there fall back to style 0 instead of vanishing.
        let none = vertices(&stands(&wearing(TOP, 900, 0)));
        assert_eq!(none, vertices(&stands(&wearing(TOP, 0, 0))));
        // Sitting lowers the hips by about 0.4 m; walking moves the legs.
        let top = |plays: &[Play]| bounds(&posed(&model, plays, &base)).1.y;
        assert!(top(&play("sit", 0.0)) < top(&idle) - 0.3);
        let walk = |at: f32| vertices(&posed(&model, &play("walk", at), &base));
        assert_ne!(walk(0.25), walk(0.75));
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
        let picture =
            |posed: &Posed| model.picture(posed.parts[0].cloth).unwrap().rgba[..4].to_vec();
        let look = |outfit| Appearance {
            outfit,
            ..Default::default()
        };
        // Outfit 0 (and an outfit the file lacks) shows the modular body,
        // which has no picture.
        let modular = posed(&model, &play("idle", 0.0), &look(0));
        assert_eq!(modular.vertices(), 6);
        assert_eq!(picture(&modular), [255; 4]);
        let absent = posed(&model, &play("idle", 0.0), &look(7));
        assert_eq!(vertices(&modular), vertices(&absent));
        // Outfit 1 hides the modular body and brings its own picture.
        let dressed = posed(&model, &play("idle", 0.0), &look(1));
        assert_eq!(dressed.vertices(), 6);
        assert_eq!(picture(&dressed), [200, 0, 0, 255]);
        assert!((bounds(&dressed).1.y - 2.0).abs() < 1e-4);
        // Bending the knee 90 degrees lays the upper half flat: its corners
        // land at 0.5 and 1.5 m, a metre out to the side.
        let (lo, hi) = bounds(&posed(&model, &play("walk", 0.5), &look(1)));
        assert!((hi.y - 1.5).abs() < 1e-3, "{hi}");
        assert!((lo.x + 1.0).abs() < 1e-3);
    }
    #[test]
    fn a_ped_wears_one_thing_in_each_place() {
        let json = r#"{"asset":{"version":"2.0"},"scene":0,"scenes":[{"nodes":[]}],
            "nodes":[{"name":"M.head.0.face","mesh":0},{"name":"M.head.1.face","mesh":1},
              {"name":"M.top.0.body","mesh":2},{"name":"M.jbib.1.body","mesh":3},
              {"name":"M.task.1.vest","mesh":4},{"name":"M.hair.1.crown","mesh":4},{"name":"M.p_head.0.cap","mesh":4},
              {"name":"M.outfit.2.jbib.1.3"},{"name":"M.outfit.2.p_head.0"}],
            "materials":[{"name":"skin","pbrMetallicRoughness":{"baseColorFactor":[1,0,0,1]}},
              {"name":"skin","pbrMetallicRoughness":{"baseColorFactor":[0,1,0,1]}},
              {"name":"top","pbrMetallicRoughness":{"baseColorFactor":[0,0,1,1]}},{"name":"badge"}],
            "meshes":[MESH0,MESH1,{"primitives":[PRIM0,PRIM2]},MESH2,MESH3],
            "buffers":[{"byteLength":36}],"bufferViews":[{"buffer":0,"byteLength":36}],
            "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3",
              "min":[0,0,0],"max":[1,1,0]}]}"#;
        let mut json = json.to_string();
        for n in 0..4 {
            let primitive = format!(r#"{{"attributes":{{"POSITION":0}},"material":{n}}}"#);
            let mesh = format!(r#"{{"primitives":[{primitive}]}}"#);
            json = json.replace(&format!("MESH{n}"), &mesh);
            json = json.replace(&format!("PRIM{n}"), &primitive);
        }
        let corners: [[f32; 3]; 3] = [[0.0; 3], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]];
        let bin = bytemuck::cast_slice(&corners);
        let file = crate::gltf_model::tests::glb(json.as_bytes(), bin);
        let model = CharacterModel::parse(&file, Path::new(".")).unwrap();
        // The colours of the triangles, without the shade of facing +Z.
        let shade = 0.62 + 0.38 * Vec3::new(0.35, 1.0, 0.25).normalize().z;
        let colors = |look: &Appearance| -> Vec<[u8; 3]> {
            let posed = vertices(&posed(&model, &[], look));
            let of = |v: &[f32; 9]| [v[5], v[6], v[7]].map(|c| (c / shade * 255.0).round() as u8);
            posed.iter().step_by(3).map(of).collect()
        };
        let (red, green, blue, white) = ([255, 0, 0], [0, 255, 0], [0, 0, 255], [255; 3]);
        assert_eq!(colors(&Appearance::default()), [red, red, blue, white]);
        // Bare skin follows the face.
        assert_eq!(colors(&wearing(0, 1, 0)), [green, green, blue, white]);
        // Texture numbers dye clothes, a vest goes on top, a cap on the head.
        assert_eq!(colors(&wearing(TOP, 1, 7)), [red, DYES[6], white]);
        assert_eq!(colors(&wearing(9, 1, 0)), [red, red, blue, white, white]);
        let mut capped = Appearance::default();
        capped.props[0] = Some(Wear::default());
        assert_eq!(colors(&capped), [red, red, blue, white]);
        // An outfit is a list of clothes and leaves the rest alone.
        let outfit = Appearance {
            outfit: 2,
            ..wearing(0, 1, 0)
        };
        assert_eq!(colors(&outfit), [green, DYES[2], white]);
        assert_eq!(model.outfits(0), [2]);
        let count = |slot, style| model.texture_count(0, slot, style);
        assert_eq!(count(Slot::Component(TOP as u8), 1), DYES.len() + 1);
        assert_eq!(count(Slot::Component(9), 1), 1);
    }
    #[test]
    fn hands_do_one_thing_while_the_legs_walk() {
        let mut model = sares();
        // Sitting stands in for a gesture.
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
        let model = sares();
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
        assert_eq!(clips(&anim), ["drive"]);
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
