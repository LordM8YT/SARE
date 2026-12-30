//! How a surface takes light: glossy or dull, metal or not, and its small
//! bumps. Only for glTF materials that bring pictures of it (a normal map or a
//! roughness and metal map), so worlds made before keep their look.
//!
//! A surface is a second picture, as large as the first or halved once or more. Red and green hold the
//! bump direction, blue the roughness, and alpha 128 to 255 how much of it is
//! metal; alpha 0 means a plain picture. Its vertices use their colour in
//! another way: see [`Tilt`]. A mesh with painted vertices and no normals of
//! its own is flat, so it keeps its colours: then alpha is 51 to 102, and below
//! that, down to 15, how much the spot shines at night.
use anyhow::{ensure, Context, Result};
use glam::Vec3;
use sa_assets::Texture;
use std::sync::Arc;

/// What a glTF material says about its surface.
pub(crate) struct Material {
    pub normal: Option<Texture>,
    pub normal_scale: f32,
    /// Green is roughness and blue is metal, as in glTF.
    pub rough_metal: Option<Texture>,
    pub roughness: f32,
    pub metallic: f32,
    /// The colour the picture is multiplied by (linear).
    pub tint: [f32; 3],
    /// What shines at night (painted surfaces only): red.
    pub glow: Option<Texture>,
    /// The vertices keep their colours, see the top of this file.
    pub painted: bool,
}

/// Do the vertices drawn with this picture hold colours, not a lean?
pub(crate) fn is_painted(texture: &Texture) -> bool {
    texture.surface.get(3).is_none_or(|a| *a < 128)
}

impl Material {
    /// The picture with its tint painted in and its surface attached.
    pub fn onto(&self, picture: Option<Texture>) -> Texture {
        let mut texture = picture.unwrap_or_else(|| {
            let size = self.normal.as_ref().or(self.rough_metal.as_ref());
            let (width, height) = size.map_or((1, 1), |t| (t.width, t.height));
            Texture {
                width,
                height,
                rgba: vec![255; (width * height * 4) as usize].into(),
                has_alpha: false,
                surface: Default::default(),
            }
        });
        if self.tint != [1.0; 3] {
            let tables = self.tint.map(|tint| {
                std::array::from_fn::<u8, 256, _>(|v| {
                    from_linear(to_linear(v as f32 / 255.0) * tint)
                })
            });
            for pixel in texture.rgba.as_chunks_mut::<4>().0 {
                for (value, table) in pixel.iter_mut().zip(&tables) {
                    *value = table[usize::from(*value)];
                }
            }
        }
        // No larger than its own pictures need: often half the colours' size.
        let (mut width, mut height) = (texture.width, texture.height);
        let maps = [&self.normal, &self.rough_metal, &self.glow];
        let fits = |w, h| {
            let mut maps = maps.iter().filter_map(|m| m.as_ref());
            maps.all(|m| m.width <= w && m.height <= h)
        };
        while width % 2 == 0 && height % 2 == 0 && fits(width / 2, height / 2) {
            (width, height) = (width / 2, height / 2);
        }
        let (least, most) = if self.painted {
            (51.0, 51.0)
        } else {
            (128.0, 127.0)
        };
        let mut surface = Vec::with_capacity((width * height * 4 * 4 / 3) as usize + 4);
        for y in 0..height {
            for x in 0..width {
                let at = |t: &Texture| {
                    let (x, y) = (x * t.width / width, y * t.height / height);
                    let i = ((y * t.width + x) * 4) as usize;
                    [t.rgba[i], t.rgba[i + 1], t.rgba[i + 2]]
                };
                let bump = self.normal.as_ref().map_or([128, 128, 255], at);
                let bend =
                    |v: u8| ((f32::from(v) - 128.0) * self.normal_scale + 128.0).clamp(0.0, 255.0);
                let [_, rough, metal] = self.rough_metal.as_ref().map_or([255; 3], at);
                let glow = match &self.glow {
                    Some(glow) if self.painted => f32::from(at(glow)[0]) * 36.0 / 255.0,
                    _ => 0.0,
                };
                let metal = if glow > 0.0 { 0.0 } else { f32::from(metal) };
                surface.extend([
                    bend(bump[0]) as u8,
                    bend(bump[1]) as u8,
                    (f32::from(rough) * self.roughness) as u8,
                    (least - glow + metal * self.metallic * most / 255.0) as u8,
                ]);
            }
        }
        add_smaller(&mut surface, width as usize, height as usize);
        texture.surface = surface.into();
        texture
    }
}

/// A material whose pictures are still packed as files.
#[derive(Clone, Default)]
pub(crate) struct Packed {
    pub color: Option<Arc<[u8]>>,
    pub normal: Option<Arc<[u8]>>,
    pub rough_metal: Option<Arc<[u8]>>,
    pub normal_scale: f32,
    pub roughness: f32,
    pub metallic: f32,
    pub tint: [f32; 3],
}
impl Packed {
    /// Does it say how its surface takes light?
    pub fn glossy(&self) -> bool {
        self.normal.is_some() || self.rough_metal.is_some()
    }
    pub fn unpack(&self) -> Result<Texture> {
        let open = |file: &Option<Arc<[u8]>>| -> Result<Option<Texture>> {
            file.as_ref().map(|data| picture(data)).transpose()
        };
        let color = open(&self.color)?;
        if !self.glossy() {
            return color.context("a material without a picture");
        }
        let material = Material {
            glow: None,
            normal: open(&self.normal)?,
            normal_scale: self.normal_scale,
            rough_metal: open(&self.rough_metal)?,
            roughness: self.roughness,
            metallic: self.metallic,
            tint: self.tint,
            painted: false,
        };
        Ok(material.onto(color))
    }
}

/// Unpack a PNG or JPEG file.
pub(crate) fn picture(data: &[u8]) -> Result<Texture> {
    if data.starts_with(b"\x89PNG") {
        return crate::mods::png_texture(data);
    }
    ensure!(
        data.starts_with(&[0xff, 0xd8]),
        "only PNG and JPEG textures are supported"
    );
    use zune_jpeg::zune_core::{
        bytestream::ZCursor, colorspace::ColorSpace, options::DecoderOptions,
    };
    let options = DecoderOptions::default()
        .jpeg_set_out_colorspace(ColorSpace::RGBA)
        .set_max_width(4096)
        .set_max_height(4096);
    let mut decoder = zune_jpeg::JpegDecoder::new_with_options(ZCursor::new(data), options);
    let rgba = decoder.decode().context("broken JPEG")?;
    let (width, height) = decoder.dimensions().context("JPEG without a size")?;
    ensure!(rgba.len() == width * height * 4, "broken JPEG");
    Ok(Texture {
        width: width as u32,
        height: height as u32,
        rgba: rgba.into(),
        has_alpha: false,
        surface: Default::default(),
    })
}

/// Give a picture another colour on average, and keep its light and shade.
/// Skin also keeps where it is redder or paler; cloth takes the one colour.
pub(crate) fn dye(texture: &mut Texture, color: [u8; 3], skin: bool) {
    let linear: [f32; 256] = std::array::from_fn(|v| to_linear(v as f32 / 255.0));
    let light = |c: Vec3| c.dot(Vec3::new(0.2126, 0.7152, 0.0722));
    let open = |c: [u8; 3]| Vec3::from_array(c.map(|v| linear[usize::from(v)]));
    let pixels = texture.rgba.as_chunks_mut::<4>().0;
    let seen = |p: &&mut [u8; 4]| p[3] >= 128;
    let mut sum = Vec3::ZERO;
    let mut count = 0.0;
    for p in pixels.iter_mut().filter(seen) {
        sum += open([p[0], p[1], p[2]]);
        count += 1.0;
    }
    let average = (sum / f32::max(count, 1.0)).max(Vec3::splat(1e-3));
    let asked = open(color);
    let closed: Vec<u8> = (0..=4096).map(|v| from_linear(v as f32 / 4096.0)).collect();
    for p in pixels {
        let own = open([p[0], p[1], p[2]]);
        let new = if skin {
            own / average * asked
        } else {
            asked * (light(own) / light(average)).min(3.0)
        };
        for (value, new) in p.iter_mut().zip(new.to_array()) {
            *value = closed[(new.min(1.0) * 4096.0) as usize];
        }
    }
}

fn to_linear(v: f32) -> f32 {
    if v <= 0.04045 {
        v / 12.92
    } else {
        ((v + 0.055) / 1.055).powf(2.4)
    }
}

fn from_linear(v: f32) -> u8 {
    let v = v.clamp(0.0, 1.0);
    let v = if v <= 0.003_130_8 {
        v * 12.92
    } else {
        1.055 * v.powf(1.0 / 2.4) - 0.055
    };
    (v * 255.0).round() as u8
}

/// Append every smaller version of the picture, each half as large, down to
/// one pixel.
fn add_smaller(bytes: &mut Vec<u8>, mut width: usize, mut height: usize) {
    let mut from = 0;
    while width > 1 || height > 1 {
        let (w, h) = ((width / 2).max(1), (height / 2).max(1));
        for y in 0..h {
            for x in 0..w {
                let (x1, y1) = ((x * 2 + 1).min(width - 1), (y * 2 + 1).min(height - 1));
                for c in 0..4 {
                    let at = |x: usize, y: usize| u32::from(bytes[from + (y * width + x) * 4 + c]);
                    let (x, y) = ((x * 2).min(x1), (y * 2).min(y1));
                    let sum = at(x, y) + at(x1, y) + at(x, y1) + at(x1, y1);
                    bytes.push(((sum + 2) / 4) as u8);
                }
            }
        }
        from += width * height * 4;
        (width, height) = (w, h);
    }
}

/// One plain material: its colour (sRGB), roughness and metal.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Plain {
    pub color: [u8; 4],
    pub rough: f32,
    pub metal: f32,
}
/// A picture one pixel wide with a material in each row, for shapes that have
/// no picture of their own.
pub(crate) fn palette(plain: &[Plain]) -> Texture {
    let height = plain.len().max(1);
    let mut surface = Vec::with_capacity(height * 8);
    for p in plain {
        surface.extend([
            128,
            128,
            (p.rough * 255.0) as u8,
            128 + (p.metal * 127.0) as u8,
        ]);
    }
    surface.resize(height * 4, 0);
    add_smaller(&mut surface, 1, height);
    let mut rgba: Vec<u8> = plain.iter().flat_map(|p| p.color).collect();
    rgba.resize(height * 4, 255);
    Texture {
        width: 1,
        height: height as u32,
        rgba: rgba.into(),
        has_alpha: plain.iter().any(|p| p.color[3] < 255),
        surface: surface.into(),
    }
}

/// How a corner's smooth normal leans away from its flat triangle, along the
/// directions the picture's u and v grow in. It is the same however the model
/// is turned, so it travels in the vertex colour: red and green are the lean,
/// blue the brightness. `shader.wgsl` finds the same directions per pixel.
pub(crate) struct Tilt {
    along: Vec3,
    up: Vec3,
    face: Vec3,
}

impl Tilt {
    pub fn new(corners: [Vec3; 3], uv: [[f32; 2]; 3]) -> Option<Self> {
        let (e1, e2) = (corners[1] - corners[0], corners[2] - corners[0]);
        let face = e1.cross(e2).try_normalize()?;
        let d = |i: usize, c: usize| uv[i][c] - uv[0][c];
        let (r1, r2) = (e2.cross(face), face.cross(e1));
        let along = (r1 * d(1, 0) + r2 * d(2, 0)).try_normalize()?;
        let down = r1 * d(1, 1) + r2 * d(2, 1);
        let up = face.cross(along);
        let up = if up.dot(down) > 0.0 { -up } else { up };
        Some(Self { along, up, face })
    }

    pub fn of(&self, normal: Vec3) -> [f32; 2] {
        // A normal behind its own triangle cannot be told apart: leave it flat.
        if normal.dot(self.face) <= 0.0 {
            return [0.0; 2];
        }
        [normal.dot(self.along), normal.dot(self.up)]
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dot(rgba: [u8; 4]) -> Texture {
        Texture {
            width: 1,
            height: 1,
            rgba: rgba.to_vec().into(),
            has_alpha: false,
            surface: Default::default(),
        }
    }

    #[test]
    fn a_surface_is_no_larger_than_its_own_pictures() {
        let square = |size: u32| Texture {
            width: size,
            height: size,
            rgba: vec![128; (size * size * 4) as usize].into(),
            has_alpha: false,
            surface: Default::default(),
        };
        for (normal, rough, size) in [(4, 1, 4), (2, 4, 4), (8, 8, 8), (16, 1, 8), (1, 1, 1)] {
            let material = Material {
                normal: Some(square(normal)),
                normal_scale: 1.0,
                rough_metal: Some(square(rough)),
                roughness: 1.0,
                metallic: 0.0,
                tint: [1.0; 3],
                glow: None,
                painted: true,
            };
            let texture = material.onto(Some(square(8)));
            assert_eq!(texture.surface_size(), (size, size));
            assert_eq!(texture.width, 8);
        }
    }

    #[test]
    fn a_material_becomes_one_surface_picture() {
        let material = Material {
            normal: None,
            normal_scale: 1.0,
            rough_metal: Some(dot([0, 128, 255, 255])),
            roughness: 0.5,
            metallic: 1.0,
            tint: [1.0, 0.0, 1.0],
            glow: Some(dot([255; 4])),
            painted: false,
        };
        let texture = material.onto(Some(dot([255; 4])));
        assert_eq!(texture.surface[..], [128, 128, 64, 255]);
        assert_eq!(texture.rgba[..], [255, 0, 255, 255]);
        assert!(!is_painted(&texture) && is_painted(&dot([255; 4])));
        let painted = Material {
            painted: true,
            ..material
        };
        let texture = painted.onto(Some(dot([255; 4])));
        assert_eq!(
            texture.surface[..],
            [128, 128, 64, 15],
            "it shines at night"
        );
        assert!(is_painted(&texture));
        let dark = Material {
            glow: None,
            ..painted
        };
        assert_eq!(dark.onto(None).surface[..], [128, 128, 64, 102]);
    }

    #[test]
    fn smaller_versions_end_at_one_pixel() {
        let mut bytes = vec![100; 8 * 2 * 4];
        add_smaller(&mut bytes, 8, 2);
        assert_eq!(bytes.len(), (16 + 4 + 2 + 1) * 4);
        assert!(bytes.iter().all(|b| *b == 100));
    }

    #[test]
    fn a_lean_is_the_same_when_the_model_is_turned() {
        let corners = [Vec3::ZERO, Vec3::X, Vec3::Y];
        let uv = [[0.0, 1.0], [1.0, 1.0], [0.0, 0.0]];
        let normal = Vec3::new(0.3, 0.2, 0.9).normalize();
        let lean = Tilt::new(corners, uv).unwrap().of(normal);
        assert!((lean[0] - normal.x).abs() < 1e-6 && (lean[1] - normal.y).abs() < 1e-6);
        let turn = glam::Quat::from_rotation_y(1.1) * glam::Quat::from_rotation_x(0.4);
        let turned = Tilt::new(corners.map(|c| turn * c), uv)
            .unwrap()
            .of(turn * normal);
        assert!((lean[0] - turned[0]).abs() < 1e-5 && (lean[1] - turned[1]).abs() < 1e-5);
        assert!(Tilt::new(corners, [[0.0; 2]; 3]).is_none());
    }
}
