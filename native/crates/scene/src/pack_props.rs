//! Props of a content pack: small models (trees, lamps, benches, ...) placed
//! many times, listed in a JSON file instead of copied into the world model.
//!
//! The file names each prop's levels of detail (one `.glb` per level, most
//! detailed first) and every placed copy. Each prop is loaded once; copies
//! are only turned into triangles for the part of the world that is loaded,
//! so a big world can hold tens of thousands of trees without holding their
//! triangles in memory. In a streamed world each copy uses the level of
//! detail for its distance from the player. See docs/content-packs.md.
//!
//! ```json
//! {
//!   "lod_distances": [150, 400],
//!   "models": [
//!     {"name": "tree_birch", "lods": ["props/tree_birch-0.glb", "props/tree_birch-1.glb"]}
//!   ],
//!   "instances": [[0, 120.5, -40.0, 1.2, 0.7, 1.0]]
//! }
//! ```
//!
//! An instance is `[model, east, north, up, heading, scale]` in Blender
//! coordinates (metres; heading in radians, counter-clockwise seen from
//! above). Collision comes from the first level's `COL_` meshes (and any
//! solid meshes in it); the other levels are drawn only.
use crate::gltf_model::{self, Model};
use crate::lights::Lamp;
use crate::world_layout::PointLight;
use crate::{Batch, Vertex};
use anyhow::{ensure, Context, Result};
use glam::{Mat4, Vec3};
use serde::Deserialize;
use std::collections::HashMap;
use std::path::Path;

/// Most props one pack may list.
pub const MAX_MODELS: usize = 512;
/// Most levels of detail per prop.
pub const MAX_LODS: usize = 4;
/// A prop with more vertices than this is a building's furnished rooms.
const ROOMS: usize = 60_000;
/// Most placed copies in one pack.
pub const MAX_INSTANCES: usize = 1_000_000;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    /// Where each level after the first starts, in metres from the player.
    #[serde(default)]
    lod_distances: Vec<f32>,
    models: Vec<ModelSpec>,
    instances: Vec<[f32; 6]>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ModelSpec {
    name: String,
    lods: Vec<String>,
    /// Lamps on every copy, as an object in the layout has one.
    #[serde(default)]
    lights: Vec<PointLight>,
}

struct Prop {
    /// Drawn geometry per level of detail, in the prop's own glTF space.
    lods: Vec<Vec<Batch>>,
    /// Collision of the first level, in the prop's own glTF space.
    collision: Vec<Batch>,
    lights: Vec<PointLight>,
}

/// One placed copy.
struct Instance {
    model: u32,
    /// Position in pack glTF space (x east, z south), for distances.
    at: [f32; 2],
    matrix: Mat4,
}

fn read(folder: &Path, file: &str) -> Result<File> {
    let path = crate::content_pack::inside(folder, file)?;
    let text =
        std::fs::read_to_string(&path).with_context(|| format!("reading {}", path.display()))?;
    serde_json::from_str(text.trim_start_matches('\u{feff}'))
        .with_context(|| format!("{} is not a valid props file", path.display()))
}

/// Each prop's name and its most detailed model.
pub fn names(folder: &Path, file: &str) -> Result<Vec<(String, String)>> {
    let first = |m: ModelSpec| Some((m.name, m.lods.into_iter().next()?));
    Ok(read(folder, file)?
        .models
        .into_iter()
        .filter_map(first)
        .collect())
}

/// Every prop of a pack and where its copies are.
pub struct Props {
    props: Vec<Prop>,
    instances: Vec<Instance>,
    lod_distances: Vec<f32>,
}

impl Props {
    /// Read the props file `file` inside `folder`, loading each model once.
    /// Their textures are added to `textures`.
    pub fn load(
        folder: &Path,
        file: &str,
        pack_id: &str,
        textures: &mut HashMap<String, sa_assets::Texture>,
    ) -> Result<Self> {
        let spec = read(folder, file)?;
        ensure!(
            spec.models.len() <= MAX_MODELS,
            "a pack may list at most {MAX_MODELS} props"
        );
        ensure!(
            spec.instances.len() <= MAX_INSTANCES,
            "a pack may place at most {MAX_INSTANCES} props"
        );
        ensure!(
            spec.lod_distances.iter().all(|d| d.is_finite() && *d > 0.0)
                && spec.lod_distances.windows(2).all(|w| w[0] < w[1]),
            "lod_distances must be growing positive numbers"
        );
        let mut images = gltf_model::SharedImages::default();
        let mut props = Vec::with_capacity(spec.models.len());
        for model in &spec.models {
            ensure!(
                !model.lods.is_empty() && model.lods.len() <= MAX_LODS,
                "prop {:?} needs 1-{MAX_LODS} levels of detail",
                model.name
            );
            ensure!(
                model.lights.iter().all(PointLight::is_valid),
                "prop {:?} has a light with an invalid colour, size, radius or position",
                model.name
            );
            let mut lods = Vec::with_capacity(model.lods.len());
            let mut collision = Vec::new();
            for (level, lod) in model.lods.iter().enumerate() {
                let key = format!("pack:{pack_id}:prop:{}:{level}", model.name);
                let file = crate::content_pack::inside(folder, lod)?;
                let mut loaded: Model = gltf_model::load_sharing(&file, &key, &mut images)
                    .with_context(|| format!("prop {:?}", model.name))?;
                // Levels, props and the world's own models with the same
                // picture draw with one texture.
                crate::content_pack::share_textures(&mut loaded);
                textures.extend(loaded.textures);
                if level == 0 {
                    collision = loaded.collision;
                }
                lods.push(loaded.drawn);
            }
            // The glow is drawn with every copy, at any distance.
            for light in &model.lights {
                let glow = crate::lights::point_light_model(light);
                for lod in &mut lods {
                    lod.extend(glow.drawn.iter().cloned());
                }
                textures.extend(glow.textures);
            }
            props.push(Prop {
                lods,
                collision,
                lights: model.lights.clone(),
            });
        }
        let mut instances = Vec::with_capacity(spec.instances.len());
        for (i, [model, east, north, up, heading, scale]) in spec.instances.into_iter().enumerate()
        {
            ensure!(
                [model, east, north, up, heading, scale]
                    .iter()
                    .all(|v| v.is_finite())
                    && model >= 0.0
                    && (model as usize) < props.len()
                    && model.fract() == 0.0
                    && scale > 0.0,
                "props instance {i} is not [model, east, north, up, heading, scale]"
            );
            // Blender (x east, y north, z up) to glTF (x east, y up, z south).
            let matrix = Mat4::from_translation(Vec3::new(east, up, -north))
                * Mat4::from_rotation_y(heading)
                * Mat4::from_scale(Vec3::splat(scale));
            instances.push(Instance {
                model: model as u32,
                at: [east, -north],
                matrix,
            });
        }
        Ok(Self {
            props,
            instances,
            lod_distances: spec.lod_distances,
        })
    }

    pub fn len(&self) -> usize {
        self.instances.len()
    }
    pub fn is_empty(&self) -> bool {
        self.instances.is_empty()
    }

    /// The lamps on every copy, in the pack's glTF space.
    pub fn lamps(&self) -> impl Iterator<Item = Lamp> + '_ {
        self.instances.iter().flat_map(|instance| {
            let lights = &self.props[instance.model as usize].lights;
            lights
                .iter()
                .filter_map(|light| Lamp::of(light, instance.matrix))
        })
    }

    /// Copies of props as big as furnished rooms (glTF x, z), and how near
    /// the world must have been loaded for all of them to be drawn.
    pub fn detailed_places(&self) -> impl Iterator<Item = ([f32; 2], f32)> + '_ {
        let reach = self.lod_distances.first().copied();
        self.instances.iter().filter_map(move |instance| {
            let lods = &self.props[instance.model as usize].lods;
            let vertices: usize = lods[0].iter().map(|b| b.vertices.len()).sum();
            (lods.len() > 1 && vertices > ROOMS).then_some((instance.at, reach?))
        })
    }

    /// The level of detail for a copy `distance` metres away.
    fn level(&self, prop: &Prop, distance: f32) -> usize {
        let wanted = self
            .lod_distances
            .iter()
            .filter(|d| distance >= **d)
            .count();
        wanted.min(prop.lods.len() - 1)
    }

    /// Triangles of the copies within `radius` of `player` (glTF x, z), drawn
    /// at the level for their distance, and the collision of those within
    /// `solid_radius`, grouped into `cell`-sized map squares so the renderer
    /// can skip what the camera does not see. `None` for `player` gives every
    /// copy at full detail (small worlds loaded whole).
    pub fn around(
        &self,
        player: Option<[f32; 2]>,
        radius: f32,
        solid_radius: f32,
        cell: f32,
    ) -> (Vec<Batch>, Vec<Batch>) {
        let mut drawn: HashMap<((i32, i32), String, bool), Vec<Vertex>> = HashMap::new();
        let mut solid: Vec<Vertex> = Vec::new();
        for instance in &self.instances {
            let distance = player.map_or(0.0, |p| {
                ((instance.at[0] - p[0]).powi(2) + (instance.at[1] - p[1]).powi(2)).sqrt()
            });
            if distance > radius.max(solid_radius) {
                continue;
            }
            let prop = &self.props[instance.model as usize];
            // Props are grouped in squares twice the map cell size: fewer,
            // bigger batches (one per prop texture per square).
            let cell_key = (
                (instance.at[0] / (2.0 * cell)).floor() as i32,
                (instance.at[1] / (2.0 * cell)).floor() as i32,
            );
            let flip = instance.matrix.determinant() < 0.0;
            let place = |vertices: &[Vertex], out: &mut Vec<Vertex>| {
                let start = out.len();
                out.extend(vertices.iter().map(|v| {
                    Vertex {
                        position: instance
                            .matrix
                            .transform_point3(Vec3::from_array(v.position))
                            .to_array(),
                        ..*v
                    }
                }));
                if flip {
                    for triangle in out[start..].as_chunks_mut::<3>().0 {
                        triangle.swap(1, 2);
                    }
                }
            };
            if distance <= radius {
                let level = if player.is_some() {
                    self.level(prop, distance)
                } else {
                    0
                };
                for batch in &prop.lods[level] {
                    let out = drawn
                        .entry((cell_key, batch.key.clone(), batch.alpha))
                        .or_default();
                    place(&batch.vertices, out);
                }
            }
            if distance <= solid_radius {
                for batch in &prop.collision {
                    place(&batch.vertices, &mut solid);
                }
            }
        }
        let batch = |key: String, alpha: bool, vertices: Vec<Vertex>| Batch {
            key,
            vertices,
            alpha,
            animated: false,
            uv_animation: None,
            map_door: None,
            mlo_entity: None,
        };
        let mut drawn: Vec<Batch> = drawn
            .into_iter()
            .map(|((_, key, alpha), vertices)| batch(key, alpha, vertices))
            .collect();
        // Same order every load.
        drawn.sort_by(|a, b| {
            a.key
                .cmp(&b.key)
                .then_with(|| a.vertices[0].position[0].total_cmp(&b.vertices[0].position[0]))
        });
        let solid = if solid.is_empty() {
            Vec::new()
        } else {
            vec![batch("collision".into(), false, solid)]
        };
        (drawn, solid)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gltf_model::tests::{quad_glb, quad_glb_edited};

    fn pack(name: &str, props: &str) -> std::path::PathBuf {
        let dir = std::env::temp_dir().join(format!("sare-props-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("props")).unwrap();
        // Level 0: a solid quad. Level 1: a drawn-only quad raised by 5 m, so
        // the tests can tell the levels apart.
        std::fs::write(
            dir.join("props/lamp-0.glb"),
            quad_glb("Lamp", [0.0, 0.0, 0.0]),
        )
        .unwrap();
        std::fs::write(
            dir.join("props/lamp-1.glb"),
            quad_glb("NOCOL_Lamp", [0.0, 5.0, 0.0]),
        )
        .unwrap();
        std::fs::write(dir.join("props.json"), props).unwrap();
        dir
    }

    const PROPS: &str = r#"{"lod_distances":[100],
        "models":[{"name":"lamp","lods":["props/lamp-0.glb","props/lamp-1.glb"]}],
        "instances":[[0, 10, 0, 0, 0, 1], [0, 500, 0, 0, 0.7854, 2], [0, 3000, 0, 0, 0, 1]]}"#;

    #[test]
    fn every_copy_of_a_lamp_shines() {
        let lit = |radius: &str| {
            let light = r#","lights":[{"color":[1,0.5,0],"radius":RADIUS,"offset":[2,0,8]}]}]"#;
            PROPS.replace("}],", &(light.replace("RADIUS", radius) + ","))
        };
        let dir = pack("lit", &lit("10"));
        let mut textures = HashMap::new();
        let props = Props::load(&dir, "props.json", "test", &mut textures).unwrap();
        let lamps: Vec<Lamp> = props.lamps().collect();
        assert_eq!(lamps.len(), 3);
        assert!(lamps[0]
            .position
            .abs_diff_eq(Vec3::new(12.0, 8.0, 0.0), 1e-3));
        // The second is turned an eighth and twice as big.
        let turned = Vec3::new(500.0 + 8f32.sqrt(), 16.0, -8f32.sqrt());
        assert!(lamps[1].position.abs_diff_eq(turned, 1e-2));
        assert_eq!((lamps[0].reach, lamps[1].reach), (24.0, 48.0));
        // Its glow and its pool of light come along at every level.
        let (drawn, _) = props.around(Some([0.0, 0.0]), 700.0, 100.0, 250.0);
        for key in [crate::lights::CORONA_KEY, crate::lights::POOL_KEY] {
            assert_eq!(drawn.iter().filter(|b| b.key == key).count(), 2);
            assert!(textures.contains_key(key));
        }
        let dir = pack("bad-lamp", &lit("-1"));
        assert!(Props::load(&dir, "props.json", "test", &mut textures).is_err());
    }

    #[test]
    fn copies_load_near_the_player_with_the_level_for_their_distance() {
        let dir = pack("lod", PROPS);
        let mut textures = HashMap::new();
        let props = Props::load(&dir, "props.json", "test", &mut textures).unwrap();
        assert_eq!(props.len(), 3);
        let (drawn, solid) = props.around(Some([0.0, 0.0]), 700.0, 100.0, 250.0);
        let heights: Vec<f32> = drawn
            .iter()
            .map(|b| {
                b.vertices
                    .iter()
                    .map(|v| v.position[1])
                    .fold(f32::MIN, f32::max)
            })
            .collect();
        // the near copy at level 0, the one 500 m away at level 1, the one
        // 3 km away not at all
        assert_eq!(drawn.len(), 2);
        assert!(heights.iter().any(|h| *h < 1.0) && heights.iter().any(|h| *h > 4.0));
        // only the near copy is solid
        assert_eq!(solid.len(), 1);
        assert!(solid[0].vertices.iter().all(|v| v.position[0] < 50.0));
        // the far copy is scaled by 2 and turned 45 degrees: the 2 m square
        // spans 4 m on a side, 5.66 m corner to corner along x
        let far = drawn
            .iter()
            .find(|b| b.vertices[0].position[0] > 400.0)
            .unwrap();
        let (lo, hi) = far
            .vertices
            .iter()
            .fold((f32::MAX, f32::MIN), |(lo, hi), v| {
                (lo.min(v.position[0]), hi.max(v.position[0]))
            });
        assert!(
            (hi - lo - 4.0 * 2f32.sqrt()).abs() < 0.01,
            "copy spans {}",
            hi - lo
        );
        // a lamp is no furnished building
        assert_eq!(props.detailed_places().count(), 0);
        // a small world loads every copy at full detail
        let (all, _) = props.around(None, f32::MAX, f32::MAX, 250.0);
        assert_eq!(all.iter().map(|b| b.vertices.len()).sum::<usize>(), 3 * 6);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn levels_with_different_pictures_keep_their_own() {
        let dir = pack("pictures", PROPS);
        for (level, name) in ["near", "far"].into_iter().enumerate() {
            let file = std::fs::File::create(dir.join(format!("props/{name}.png"))).unwrap();
            let mut encoder = png::Encoder::new(file, 1, 1);
            encoder.set_color(png::ColorType::Rgba);
            let mut writer = encoder.write_header().unwrap();
            writer
                .write_image_data(&[level as u8 * 200, 0, 0, 255])
                .unwrap();
            drop(writer);
            // Both files call their picture number 0.
            let mesh = quad_glb_edited("NOCOL_Lamp", [0.0; 3], |json| {
                let picture = format!(
                    r#""images":[{{"uri":"{name}.png"}}],"textures":[{{"source":0}}],"materials""#
                );
                json.replace(r#""materials""#, &picture).replace(
                    r#""baseColorFactor":[1,0,0,1]"#,
                    r#""baseColorTexture":{"index":0}"#,
                )
            });
            std::fs::write(dir.join(format!("props/lamp-{level}.glb")), mesh).unwrap();
        }
        let mut textures = HashMap::new();
        let props = Props::load(&dir, "props.json", "test", &mut textures).unwrap();
        let red = |level: usize| textures[&props.props[0].lods[level][0].key].rgba[0];
        assert_eq!([red(0), red(1)], [0, 200]);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn bad_props_files_are_refused() {
        let bad = |text: &str| {
            let dir = pack("bad", text);
            let result = Props::load(&dir, "props.json", "test", &mut HashMap::new());
            std::fs::remove_dir_all(&dir).unwrap();
            result.is_err()
        };
        assert!(!bad(PROPS));
        assert!(bad(
            &PROPS.replace("[0, 10, 0, 0, 0, 1]", "[1, 10, 0, 0, 0, 1]")
        ));
        assert!(bad(
            &PROPS.replace("[0, 10, 0, 0, 0, 1]", "[0, 10, 0, 0, 0, 0]")
        ));
        assert!(bad(&PROPS.replace("[100]", "[100, 50]")));
        assert!(bad(&PROPS.replace("props/lamp-1.glb", "../lamp-1.glb")));
        assert!(bad(&PROPS.replace("\"lods\"", "\"lod\"")));
    }
}
