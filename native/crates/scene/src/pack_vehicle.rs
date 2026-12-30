//! Drivable vehicles from content packs: one glTF file per vehicle, made in
//! Blender like the pack world (tools/blender/make_rp_vehicles.py builds the
//! SARE RP Town set). See "Vehicles" in docs/content-packs.md.
//!
//! The model's nose points along glTF -Z (Blender +Y) and its origin is the
//! point the car simulation moves; the lowest vertex sets the ground
//! clearance. Mesh nodes named `wheel_lf`, `wheel_rf`, `wheel_lb` and
//! `wheel_rb` (left is -X; `lr`/`rr` also work for the back) are wheels:
//! their node origin is the hub, front wheels steer and all of them roll.
//! Primitives using a material named `paint` take the vehicle's colour.
//! Nodes whose name ends in `.lod1` or `.lod2` replace the others further away.
use crate::surface::{palette, Plain};
use crate::vehicle::{Handling, RigPiece, VehiclePart};
use crate::{gltf_model, Batch, Scene, Vertex};
use anyhow::{ensure, Context, Result};
use glam::{Mat4, Vec3};
use std::collections::HashMap;
use std::path::Path;

/// Marks the batch holding painted panels; the default colour follows as
/// six hex digits, e.g. `pack:sedan:paint#3c5a96`.
pub const PAINT_TAG: &str = ":paint#";

/// The default paint of a painted batch, from its key.
pub fn paint_default(key: &str) -> Option<[u8; 3]> {
    let hex = &key[key.find(PAINT_TAG)? + PAINT_TAG.len()..];
    let value = u32::from_str_radix(hex.get(..6)?, 16).ok()?;
    Some([(value >> 16) as u8, (value >> 8) as u8, value as u8])
}

/// A colour as the shader reads it from a car's corner, where others keep their
/// opacity: below 0, so that it cannot be one.
pub fn coat([r, g, b]: [u8; 3]) -> f32 {
    -1.0 - f32::from(r) * 65536.0 - f32::from(g) * 256.0 - f32::from(b)
}

/// How simple a shape is, from a node's name or a batch's key: 0 up close.
pub fn level(name: &str) -> u8 {
    match name.find(".lod").map(|at| name.as_bytes().get(at + 4)) {
        Some(Some(b'1')) => 1,
        Some(Some(b'2')) => 2,
        _ => 0,
    }
}

/// A wheel node: its lowercase name, front, left.
type Wheel = (String, bool, bool);

fn wheel(name: &str) -> Option<(bool, bool)> {
    let lower = name.to_ascii_lowercase();
    let tag = lower.strip_prefix("wheel_")?.get(..2)?;
    match tag {
        "lf" => Some((true, true)),
        "rf" => Some((true, false)),
        "lb" | "lr" => Some((false, true)),
        "rb" | "rr" => Some((false, false)),
        _ => None,
    }
}

/// Linear colour channel to sRGB, as materials store linear values.
pub fn linear_to_srgb(c: f32) -> f32 {
    let c = c.clamp(0.0, 1.0);
    if c <= 0.003_130_8 {
        c * 12.92
    } else {
        1.055 * c.powf(1.0 / 2.4) - 0.055
    }
}

/// Load one pack vehicle as a car scene: body batches by material kind, one
/// batch per wheel with its rig piece, the given default paint and handling.
pub fn load(path: &Path, key: &str, paint: [u8; 3], handling: Handling) -> Result<Scene> {
    let bytes = gltf_model::read_file(path)?;
    let folder = path.parent().unwrap_or(Path::new("."));
    parse(&bytes, folder, key, paint, handling)
        .with_context(|| format!("loading vehicle {}", path.display()))
}

/// What a loaded vehicle model has, for creators importing one.
#[derive(Clone, Debug, PartialEq)]
pub struct Report {
    /// Meshes recognised as wheels (`wheel_lf`, ...).
    pub wheels: usize,
    /// Size in metres: width, height, length.
    pub size: [f32; 3],
    /// Has parts with the `paint` material.
    pub painted: bool,
    pub triangles: usize,
}
impl Report {
    pub fn of(scene: &Scene) -> Self {
        let (mut low, mut high) = (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY));
        for vertex in scene.batches.iter().flat_map(|b| &b.vertices) {
            let p = Vec3::from_array(vertex.position);
            low = low.min(p);
            high = high.max(p);
        }
        let extent = if low.is_finite() {
            high - low
        } else {
            Vec3::ZERO
        };
        Self {
            wheels: scene
                .vehicle_pieces
                .iter()
                .filter(|(key, p)| level(key) == 0 && matches!(p.part, VehiclePart::Wheel { .. }))
                .count(),
            size: [extent.x, extent.y, extent.z],
            painted: scene.batches.iter().any(|b| b.key.contains(PAINT_TAG)),
            // Up close, where it has the most.
            triangles: scene
                .batches
                .iter()
                .filter(|b| level(&b.key) == 0)
                .map(|b| b.vertices.len() / 3)
                .sum(),
        }
    }
    /// Things a creator likely wants to fix, in plain words.
    pub fn warnings(&self) -> Vec<String> {
        let mut out = Vec::new();
        if self.wheels == 0 {
            out.push("No wheels found: name the wheel meshes wheel_lf, wheel_rf, wheel_lb and wheel_rb so they turn and steer.".into());
        } else if self.wheels < 4 {
            out.push(format!(
                "Only {} wheel(s) found: wheel_lf, wheel_rf, wheel_lb and wheel_rb are expected.",
                self.wheels
            ));
        }
        let longest = self.size.iter().copied().fold(0.0, f32::max);
        if longest > 25.0 {
            out.push(format!(
                "It is {longest:.0} m long: check the scale (1 Blender unit = 1 metre)."
            ));
        } else if longest < 0.5 {
            out.push(format!(
                "It is only {longest:.2} m long: check the scale (1 Blender unit = 1 metre)."
            ));
        }
        if self.size[0] > self.size[2] * 1.3 {
            out.push("It is wider than it is long: the nose must point along Blender +Y.".into());
        }
        if !self.painted {
            out.push("No material named paint: its colour cannot be changed.".into());
        }
        if self.triangles > 100_000 {
            out.push(format!(
                "{} triangles is heavy for weak PCs; aim for under 100000.",
                self.triangles
            ));
        }
        out
    }
}

pub fn parse(
    bytes: &[u8],
    folder: &Path,
    key: &str,
    paint: [u8; 3],
    handling: Handling,
) -> Result<Scene> {
    handling.validate()?;
    let (gltf, buffers) = gltf_model::open_document(bytes, folder)?;
    let scene = gltf
        .document
        .default_scene()
        .or_else(|| gltf.document.scenes().next())
        .context("the file has no scene")?;
    let paint_tag = format!(
        "{PAINT_TAG}{:02x}{:02x}{:02x}",
        paint[0], paint[1], paint[2]
    );
    let mut batches: Vec<Batch> = Vec::new();
    let mut slots: HashMap<String, usize> = HashMap::new();
    let mut pieces = HashMap::new();
    // The materials of each batch: one row each in its picture.
    let mut plain: Vec<Vec<Plain>> = Vec::new();
    let mut stack: Vec<(gltf::Node, Mat4, Option<Wheel>, &str)> = scene
        .nodes()
        .map(|n| (n, Mat4::IDENTITY, None, ""))
        .collect();
    let mut triangles = 0;
    while let Some((node, parent, parent_wheel, parent_level)) = stack.pop() {
        ensure!(stack.len() < 10_000, "the node tree is too large");
        let transform = parent * Mat4::from_cols_array_2d(&node.transform().matrix());
        let name = node.name().unwrap_or("");
        let this_wheel = wheel(name).map(|(front, left)| (name.to_ascii_lowercase(), front, left));
        let level = match level(name) {
            1 => ".lod1",
            2 => ".lod2",
            _ => parent_level,
        };
        let wheel_of = this_wheel.clone().or(parent_wheel);
        if let Some((wheel_name, front, left)) = &this_wheel {
            let wheel_key = format!("{key}{level}:{wheel_name}");
            pieces.insert(
                wheel_key,
                RigPiece {
                    part: VehiclePart::Wheel {
                        front: *front,
                        left: *left,
                    },
                    damaged: false,
                    pivot: transform.transform_point3(Vec3::ZERO),
                    radius: 0.0,
                },
            );
        }
        for child in node.children() {
            stack.push((child, transform, wheel_of.clone(), level));
        }
        let Some(mesh) = node.mesh() else { continue };
        let normal_matrix = transform.inverse().transpose();
        for primitive in mesh.primitives() {
            if primitive.mode() != gltf::mesh::Mode::Triangles {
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
            triangles += indices.len() / 3;
            ensure!(
                triangles <= 200_000,
                "the vehicle has over 200000 triangles"
            );
            let normals: Option<Vec<Vec3>> = reader.read_normals().map(|n| {
                n.map(|n| {
                    normal_matrix
                        .transform_vector3(Vec3::from_array(n))
                        .normalize_or_zero()
                })
                .collect()
            });
            // Corners may be darker, such as beside a gap or under the car.
            let shade: Option<Vec<[f32; 4]>> =
                reader.read_colors(0).map(|c| c.into_rgba_f32().collect());
            let material = primitive.material();
            let painted = material.name() == Some("paint");
            let alpha = !matches!(material.alpha_mode(), gltf::material::AlphaMode::Opaque);
            let pbr = material.pbr_metallic_roughness();
            let color = pbr.base_color_factor();
            let look = Plain {
                color: std::array::from_fn(|i| {
                    let shown = if i < 3 {
                        linear_to_srgb(color[i])
                    } else if alpha {
                        color[i]
                    } else {
                        1.0
                    };
                    (shown * 255.0).round() as u8
                }),
                rough: pbr.roughness_factor(),
                metal: pbr.metallic_factor(),
            };
            let batch_key = match (&wheel_of, painted, alpha) {
                (Some((wheel_name, ..)), _, _) => format!("{key}{level}:{wheel_name}"),
                (None, true, _) => format!("{key}{level}{paint_tag}"),
                (None, false, true) => format!("{key}{level}:glass"),
                (None, false, false) => format!("{key}{level}:body"),
            };
            let slot = *slots.entry(batch_key.clone()).or_insert_with(|| {
                batches.push(Batch {
                    key: batch_key,
                    vertices: Vec::new(),
                    alpha,
                    // Moved every frame, so the engine keeps its vertices.
                    animated: true,
                    uv_animation: None,
                    map_door: None,
                    mlo_entity: None,
                });
                plain.push(Vec::new());
                batches.len() - 1
            });
            let rows = &mut plain[slot];
            let row = rows.iter().position(|p| *p == look).unwrap_or(rows.len());
            if row == rows.len() {
                rows.push(look);
            }
            let out = &mut batches[slot].vertices;
            for tri in indices.as_chunks::<3>().0 {
                let [a, b, c] = tri.map(|i| i as usize);
                let face = (positions[b] - positions[a])
                    .cross(positions[c] - positions[a])
                    .normalize_or_zero();
                for i in [a, b, c] {
                    let n = normals
                        .as_ref()
                        .and_then(|n| n.get(i).copied())
                        .filter(|n| *n != Vec3::ZERO)
                        .unwrap_or(face);
                    let bright = shade.as_ref().and_then(|s| s.get(i)).map_or(1.0, |s| s[1]);
                    out.push(Vertex {
                        position: positions[i].to_array(),
                        // V picks the row, once it is known how many there are.
                        uv: [bright, row as f32 + 0.5],
                        color: [n.x, n.y, n.z, coat(if painted { paint } else { [255; 3] })],
                    });
                }
            }
        }
    }
    ensure!(!batches.is_empty(), "the vehicle has no meshes");
    // Tyre radius: how far the wheel mesh reaches below its hub.
    for batch in &batches {
        if let Some(piece) = pieces.get_mut(&batch.key) {
            let low = batch
                .vertices
                .iter()
                .map(|v| v.position[1])
                .fold(f32::INFINITY, f32::min);
            piece.radius = (piece.pivot.y - low).max(0.1);
        }
    }
    pieces.retain(|k, _| batches.iter().any(|b| &b.key == k));
    let mut textures = HashMap::new();
    for (batch, plain) in batches.iter_mut().zip(&plain) {
        for vertex in &mut batch.vertices {
            vertex.uv[1] /= plain.len() as f32;
        }
        textures.insert(batch.key.clone(), palette(plain));
    }
    Ok(Scene {
        vehicle_handling: handling,
        water: None,
        lamps: Vec::new(),
        triangles,
        batches,
        textures,
        placements: 1,
        animation: None,
        collision: None,
        vehicle_pieces: pieces,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::content_pack::{load_vehicles, Manifest};
    #[test]
    fn town_vehicles_load_with_four_wheels_paint_and_glass() {
        let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../content/sare-rp-town");
        let manifest = Manifest::read(&folder).unwrap();
        let vehicles = load_vehicles(&folder, &manifest);
        let models: Vec<&str> = vehicles.iter().map(|(s, _)| s.model.as_str()).collect();
        assert_eq!(
            models,
            [
                "sedan",
                "compact",
                "suv",
                "pickup",
                "sports",
                "police",
                "taxi",
                "ambulance",
                "towtruck"
            ]
        );
        for (spec, scene) in &vehicles {
            let wheels: Vec<_> = scene.vehicle_pieces.values().collect();
            assert_eq!(Report::of(scene).wheels, 4, "{}", spec.model);
            for piece in wheels {
                let VehiclePart::Wheel { front, left } = piece.part else {
                    panic!("not a wheel")
                };
                // Left is -X, the nose is -Z.
                assert_eq!(left, piece.pivot.x < 0.0, "{}", spec.model);
                assert_eq!(front, piece.pivot.z < 0.0, "{}", spec.model);
                assert!(
                    (0.25..0.5).contains(&piece.radius),
                    "{} {}",
                    spec.model,
                    piece.radius
                );
            }
            let paint = scene
                .batches
                .iter()
                .find_map(|b| paint_default(&b.key))
                .expect("painted batch");
            assert_eq!(Some(paint), spec.color, "{}", spec.model);
            assert!(
                scene.batches.iter().any(|b| b.alpha),
                "{} glass",
                spec.model
            );
            assert_eq!(scene.vehicle_handling, spec.handling.unwrap());
            // A batch that is not animated stays where it was built: the car
            // drives off and nothing is drawn.
            assert!(scene.batches.iter().all(|b| b.animated));
            for batch in &scene.batches {
                assert!(scene.textures.contains_key(&batch.key));
            }
            // Wheels touch the ground at the lowest point of the model.
            let low = scene
                .batches
                .iter()
                .flat_map(|b| &b.vertices)
                .map(|v| v.position[1])
                .fold(f32::MAX, f32::min);
            let wheel_low = scene
                .vehicle_pieces
                .values()
                .map(|p| p.pivot.y - p.radius)
                .fold(f32::MAX, f32::min);
            assert!((low - wheel_low).abs() < 0.02, "{}", spec.model);
        }
    }
    #[test]
    fn a_painted_batch_tells_its_colour() {
        assert_eq!(
            paint_default("pack:x:sedan:paint#3c5a96"),
            Some([60, 90, 150])
        );
        assert_eq!(paint_default("pack:x:sedan:body"), None);
        assert_eq!(coat([0, 1, 2]), -259.0);
    }
}
