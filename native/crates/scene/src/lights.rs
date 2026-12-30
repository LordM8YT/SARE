//! Night light decoration from original 2DFX lights: camera-facing coronas
//! and soft light pools on the ground below each lamp. They travel through
//! streaming as ordinary batches; the runtime draws them additively.
use super::{place, Batch, Placement, Vertex};
use sa_assets::Geometry;
use std::collections::HashMap;

/// The part of a song a light follows.
#[derive(Clone, Copy, Debug, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MusicBand {
    Bass,
    /// Low mids.
    Low,
    /// High mids.
    High,
    Treble,
    /// Follows nothing: shines evenly day and night.
    #[serde(skip)]
    Steady,
}
impl MusicBand {
    pub const ALL: [Self; 4] = [Self::Bass, Self::Low, Self::High, Self::Treble];
    pub fn name(self) -> &'static str {
        match self {
            Self::Bass => "Bass",
            Self::Low => "Low mids",
            Self::High => "High mids",
            Self::Treble => "Treble",
            Self::Steady => "Always on",
        }
    }
    /// The band of a material called `MUSIC_BASS`, `MUSIC_LOW`, `MUSIC_HIGH`
    /// or `MUSIC_TREBLE`, or that and `_…`: a surface that glows with it. One
    /// called `GLOW` or `GLOW_…` glows evenly, day and night.
    pub fn of_material(name: &str) -> Option<Self> {
        let name = name.to_ascii_uppercase();
        if name.split(['_', '.', ' ']).next() == Some("GLOW") {
            return Some(Self::Steady);
        }
        let rest = name.strip_prefix("MUSIC_")?;
        let band = rest.split(['_', '.', ' ']).next()?;
        Some(match band {
            "BASS" => Self::Bass,
            "LOW" => Self::Low,
            "HIGH" => Self::High,
            "TREBLE" => Self::Treble,
            _ => return None,
        })
    }
    /// The colour alpha that tells the shader about the band, for a surface
    /// that is this opaque: from 2.25 for bass, 4.25 for low mids and so on
    /// (`music_alpha` in shader.wgsl reads it back).
    pub fn alpha(self, opacity: f32) -> f32 {
        2.25 + 2.0 * self as u8 as f32 + opacity.clamp(0.0, 1.0)
    }
}

/// A lamp of the world that lights what is around it per pixel.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Lamp {
    /// In glTF space (x east, y up, z south), metres.
    pub position: glam::Vec3,
    /// How far its light gets.
    pub reach: f32,
    pub color: [f32; 3],
    /// What it follows; `None` for one that is lit from dusk to dawn.
    pub follows: Option<MusicBand>,
}
impl Lamp {
    /// `light` on an object that `matrix` places. `None` if it lights nothing.
    pub fn of(light: &crate::world_layout::PointLight, matrix: glam::Mat4) -> Option<Self> {
        if light.radius <= 0.1 {
            return None;
        }
        let scale = [matrix.x_axis, matrix.y_axis, matrix.z_axis].map(|a| a.truncate().length());
        let widest = scale.into_iter().fold(0.01, f32::max);
        let pool = light
            .radius
            .min(crate::world_layout::PointLight::MAX_RADIUS);
        // A little past the painted pool (scaled with the object, as the pool
        // is), plus the lamp's height, so a lamp up a pole still lights the
        // ground under it.
        let height = (light.offset[2] * scale[1]).max(0.0);
        Some(Self {
            position: matrix.transform_point3(crate::world_layout::blender_to_gltf(light.offset)),
            reach: pool * widest * 1.6 + height,
            color: light.color,
            follows: light.follows(),
        })
    }
    /// The same lamp on an object that `matrix` places.
    pub fn placed(&self, matrix: glam::Mat4) -> Self {
        let axes = [matrix.x_axis, matrix.y_axis, matrix.z_axis];
        let widest = axes.iter().map(|a| a.truncate().length());
        Self {
            position: matrix.transform_point3(self.position),
            reach: self.reach * widest.fold(0.01, f32::max),
            ..*self
        }
    }
}

pub const CORONA_KEY: &str = "runtime:corona";
pub const POOL_KEY: &str = "runtime:lightpool";
const CORNERS: [[f32; 2]; 6] = [
    [-1.0, -1.0],
    [1.0, -1.0],
    [1.0, 1.0],
    [-1.0, -1.0],
    [1.0, 1.0],
    [-1.0, 1.0],
];

fn batch<'a>(batches: &'a mut HashMap<String, Batch>, key: &str) -> &'a mut Batch {
    batches.entry(key.into()).or_insert_with(|| Batch {
        key: key.into(),
        vertices: Vec::new(),
        alpha: true,
        animated: false,
        uv_animation: None,
        map_door: None,
        mlo_entity: None,
    })
}

/// Coronas store the lamp centre in every vertex and the corner times the
/// corona size in the UV; the vertex shader expands them towards the camera.
/// Colour alpha is 1 for night-only lights and 0.5 for always-lit ones; pools
/// that stay where lamps light per pixel have less than 1.
pub(super) fn add(
    batches: &mut HashMap<String, Batch>,
    geometries: &[Geometry],
    r: &Placement,
    origin: [f32; 2],
) {
    for light in geometries.iter().flat_map(|g| &g.lights) {
        let centre = place(light.position, r, origin);
        let mut color = light.color.map(|c| f32::from(c) / 255.0);
        color[3] = if light.always { 0.5 } else { 1.0 };
        if light.corona {
            let size = light.corona_size.clamp(0.2, 6.0);
            batch(batches, CORONA_KEY)
                .vertices
                .extend(CORNERS.map(|[x, y]| Vertex {
                    position: centre,
                    uv: [x * size, y * size],
                    color,
                }));
        }
        let radius = if light.shadow_size > 0.0 {
            light.shadow_size
        } else {
            light.range * 0.35
        }
        .min(12.0);
        if radius > 0.5 && light.shadow_distance > 0.0 {
            let ground = centre[1] - light.shadow_distance + 0.05;
            // The map's own lights never light per pixel: keep the pool.
            let color = [color[0], color[1], color[2], color[3].min(0.9)];
            batch(batches, POOL_KEY)
                .vertices
                .extend(CORNERS.map(|[x, z]| Vertex {
                    position: [centre[0] + x * radius, ground, centre[2] + z * radius],
                    uv: [x, z],
                    color,
                }));
        }
    }
}

/// The glow of a Build Mode [`PointLight`], in the object's own glTF space
/// (the node's transform places it): a corona at the lamp and a pool on the
/// ground at the object's base, in the corona/pool encoding above.
///
/// [`PointLight`]: crate::world_layout::PointLight
pub fn point_light_model(light: &crate::world_layout::PointLight) -> crate::gltf_model::Model {
    use crate::world_layout::PointLight;
    let centre = crate::world_layout::blender_to_gltf(light.offset).to_array();
    let alpha = light.follows().map_or(1.0, |band| band.alpha(1.0));
    let color = [light.color[0], light.color[1], light.color[2], alpha];
    let size = light.size.clamp(0.1, PointLight::MAX_SIZE);
    let mut batches = HashMap::new();
    batch(&mut batches, CORONA_KEY)
        .vertices
        .extend(CORNERS.map(|[x, y]| Vertex {
            position: centre,
            uv: [x * size, y * size],
            color,
        }));
    let radius = light.radius.min(PointLight::MAX_RADIUS);
    // One that follows music always lights what is near it per pixel.
    if radius > 0.1 && light.follows().is_none() {
        batch(&mut batches, POOL_KEY)
            .vertices
            .extend(CORNERS.map(|[x, z]| Vertex {
                position: [centre[0] + x * radius, 0.05, centre[2] + z * radius],
                uv: [x, z],
                color,
            }));
    }
    let mut drawn: Vec<Batch> = batches.into_values().collect();
    drawn.sort_by(|a, b| a.key.cmp(&b.key));
    crate::gltf_model::Model {
        textures: drawn
            .iter()
            .map(|b| (b.key.clone(), crate::builtin_assets::white()))
            .collect(),
        drawn,
        reach: Vec::new(),
        water: Vec::new(),
        lamps: Vec::new(),
        collision: Vec::new(),
        triangles: 0,
        animation: None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sa_assets::light::Light;
    #[test]
    fn materials_called_glow_shine_day_and_night() {
        for name in ["GLOW", "GLOW_neon", "glow_tube.001", "Glow.002"] {
            assert_eq!(MusicBand::of_material(name), Some(MusicBand::Steady));
        }
        for name in ["Glowing", "GLOWWORM", "neon_glow", "MUSIC_GLOW"] {
            assert_eq!(MusicBand::of_material(name), None);
        }
    }
    #[test]
    fn a_lamp_that_is_always_on_keeps_saying_so() {
        let mut light = crate::world_layout::PointLight::lamp();
        assert!(!serde_json::to_string(&light).unwrap().contains("always"));
        light.always = true;
        let text = serde_json::to_string(&light).unwrap();
        assert!(text.contains(r#""always":true"#));
        let light: crate::world_layout::PointLight = serde_json::from_str(&text).unwrap();
        assert_eq!(light.follows(), Some(MusicBand::Steady));
    }
    #[test]
    fn build_mode_lights_glow_at_their_lamp_and_pool_on_the_ground() {
        let mut light = crate::world_layout::PointLight::lamp();
        light.offset = [0.0, 1.0, 4.0];
        let model = point_light_model(&light);
        assert!(model.collision.is_empty(), "lights are never solid");
        let corona = model.drawn.iter().find(|b| b.key == CORONA_KEY).unwrap();
        // Blender (0, 1, 4) is glTF (0, 4, -1).
        assert_eq!(corona.vertices[0].position, [0.0, 4.0, -1.0]);
        assert_eq!(corona.vertices[2].uv, [1.0, 1.0]);
        let pool = model.drawn.iter().find(|b| b.key == POOL_KEY).unwrap();
        assert!(pool.vertices.iter().all(|v| v.position[1] == 0.05));
        assert!(model.textures.contains_key(CORONA_KEY));
        assert!(model.textures.contains_key(POOL_KEY));
        light.music = Some(MusicBand::Treble);
        let model = point_light_model(&light);
        assert_eq!(model.drawn.len(), 1, "no painted pool");
        assert_eq!(model.drawn[0].vertices[0].color[3], 9.25);
        light.music = None;
        light.always = true;
        let model = point_light_model(&light);
        assert_eq!(model.drawn.len(), 1, "it lights the room per pixel");
        assert_eq!(model.drawn[0].vertices[0].color[3], 11.25);
        light.always = false;
        light.radius = 0.0;
        assert_eq!(point_light_model(&light).drawn.len(), 1, "no pool");
    }

    #[test]
    fn lamp_gets_a_corona_and_a_ground_pool() {
        let geometry = Geometry {
            positions: Vec::new(),
            normals: Vec::new(),
            uvs: Vec::new(),
            colors: Vec::new(),
            triangles: Vec::new(),
            materials: Vec::new(),
            road_signs: Vec::new(),
            lights: vec![Light {
                position: [0.0, 0.0, 8.0],
                color: [255, 220, 150, 255],
                range: 15.0,
                corona_size: 1.5,
                shadow_size: 5.0,
                shadow_distance: 8.0,
                corona: true,
                always: false,
            }],
        };
        let r = Placement {
            id: 0,
            scale: 1.0,
            solid: true,
            interior: 0,
            lod: -1,
            is_lod: false,
            uid: 0,
            parent: 0,
            pos: [10.0, 20.0, 5.0],
            quat: [0.0, 0.0, 0.0, 1.0],
            mlo_entity: None,
        };
        let mut batches = HashMap::new();
        add(&mut batches, &[geometry], &r, [0.0, 0.0]);
        let corona = &batches[CORONA_KEY].vertices;
        assert_eq!(corona.len(), 6);
        assert_eq!(corona[0].position, [10.0, 13.0, -20.0]);
        assert_eq!(corona[2].uv, [1.5, 1.5]);
        let pool = &batches[POOL_KEY].vertices;
        assert!(pool.iter().all(|v| (v.position[1] - 5.05).abs() < 1e-4));
        assert_eq!(pool[1].position[0], 15.0);
    }
}
