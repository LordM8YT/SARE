//! Building fronts for Studio parts: a Block part with a facade material
//! (Apartment, Office glass, Wooden house, ...) is drawn as a building.
//!
//! Its walls show windows in whole bays and floors, whatever the part's
//! size: a wall is split into as many bays as fit, and floors count up from
//! the part's base. "+ shops" materials put shop fronts in the ground floor.
//! The top is a flat concrete roof. Textures are made here in code (no
//! image files); the part's colour is painted over them, so the plaster is
//! drawn near white and windows dark.
use crate::world_layout::PartMaterial;
use crate::Vertex;
use glam::Vec3;
use sa_assets::Texture;

/// Pixels along each side of a facade picture (one bay of one floor).
const PIXELS: usize = 128;

/// How one facade material looks and measures.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Facade {
    /// Texture of one bay of one floor above the ground floor.
    pub style: Style,
    /// Width of one window bay, metres.
    pub bay: f32,
    /// Height of one floor, metres.
    pub floor: f32,
    /// Shop fronts in the ground floor.
    pub shops: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Style {
    Apartment,
    Brick,
    Office,
    Flats,
    Warehouse,
    House,
    Shopfront,
}

impl Style {
    pub const ALL: [Self; 7] = [
        Self::Apartment,
        Self::Brick,
        Self::Office,
        Self::Flats,
        Self::Warehouse,
        Self::House,
        Self::Shopfront,
    ];
    fn name(self) -> &'static str {
        match self {
            Self::Apartment => "apartment",
            Self::Brick => "brick",
            Self::Office => "office",
            Self::Flats => "flats",
            Self::Warehouse => "warehouse",
            Self::House => "house",
            Self::Shopfront => "shopfront",
        }
    }
    /// Texture key of this style's picture.
    pub fn key(self) -> String {
        format!("builtin:facade/{}", self.name())
    }
}

/// Height of a ground floor with shops, metres.
pub const SHOP_FLOOR: f32 = 4.2;
/// Width of one shop front, metres.
pub const SHOP_BAY: f32 = 3.4;
/// Texture key of the flat roof.
pub const ROOF_KEY: &str = "builtin:material/concrete";

impl Facade {
    /// The facade a material draws, if it is a building material.
    pub fn of(material: &PartMaterial) -> Option<Self> {
        let f = |style, bay, floor, shops| {
            Some(Self {
                style,
                bay,
                floor,
                shops,
            })
        };
        match material {
            PartMaterial::Apartment => f(Style::Apartment, 3.4, 3.2, false),
            PartMaterial::ApartmentShops => f(Style::Apartment, 3.4, 3.2, true),
            PartMaterial::BrickApartment => f(Style::Brick, 3.2, 3.2, false),
            PartMaterial::BrickShops => f(Style::Brick, 3.2, 3.2, true),
            PartMaterial::Office => f(Style::Office, 1.8, 3.6, false),
            PartMaterial::Flats => f(Style::Flats, 4.2, 3.0, false),
            PartMaterial::Warehouse => f(Style::Warehouse, 6.0, 6.0, false),
            PartMaterial::House => f(Style::House, 3.0, 2.8, false),
            _ => None,
        }
    }
}

/// One drawn piece of a building: texture key and corners (Blender axes:
/// x east, y north, z up, origin in the middle of the base) with UVs.
pub struct Piece {
    pub key: String,
    /// Triangles: position, outward normal, uv.
    pub triangles: Vec<[(Vec3, Vec3, [f32; 2]); 3]>,
}

/// The walls and roof of a block `size` (east, north, up) as `facade`.
pub fn block(facade: &Facade, size: [f32; 3]) -> Vec<Piece> {
    let [x, y, z] = size;
    let (hx, hy) = (x / 2.0, y / 2.0);
    // Counter-clockwise seen from above: each wall runs left to right as
    // seen from outside, so pictures are not mirrored.
    let corners = [
        Vec3::new(-hx, -hy, 0.0),
        Vec3::new(hx, -hy, 0.0),
        Vec3::new(hx, hy, 0.0),
        Vec3::new(-hx, hy, 0.0),
    ];
    let shops = facade.shops && z > SHOP_FLOOR + 0.5;
    let ground = if shops { SHOP_FLOOR } else { 0.0 };
    let mut walls = Piece {
        key: facade.style.key(),
        triangles: Vec::new(),
    };
    let mut fronts = Piece {
        key: Style::Shopfront.key(),
        triangles: Vec::new(),
    };
    for i in 0..4 {
        let (a, b) = (corners[i], corners[(i + 1) % 4]);
        let length = (b - a).length();
        let outward = (b - a).cross(Vec3::Z).normalize_or_zero();
        if shops {
            let n = (length / SHOP_BAY).round().max(1.0);
            quad(&mut fronts, a, b, 0.0, ground, outward, n, 0.0, 1.0);
        }
        let n = (length / facade.bay).round().max(1.0);
        let floors = (z - ground) / facade.floor;
        quad(&mut walls, a, b, ground, z, outward, n, 0.0, floors);
    }
    let mut roof = Piece {
        key: ROOF_KEY.into(),
        triangles: Vec::new(),
    };
    let top = corners.map(|c| c + Vec3::Z * z);
    let uv = |p: Vec3| [p.x / 2.0, -p.y / 2.0];
    for [a, b, c] in [[top[0], top[1], top[2]], [top[0], top[2], top[3]]] {
        roof.triangles.push([
            (a, Vec3::Z, uv(a)),
            (b, Vec3::Z, uv(b)),
            (c, Vec3::Z, uv(c)),
        ]);
    }
    let mut out = vec![walls, roof];
    if shops {
        out.push(fronts);
    }
    out
}

/// A wall from `a` to `b` between heights `z0` and `z1`: `bays` across and
/// `v0`..`v1` floors up (picture tops at floor tops).
#[allow(clippy::too_many_arguments)]
fn quad(
    piece: &mut Piece,
    a: Vec3,
    b: Vec3,
    z0: f32,
    z1: f32,
    n: Vec3,
    bays: f32,
    v0: f32,
    v1: f32,
) {
    let p = |c: Vec3, z: f32| c + Vec3::Z * z;
    let (a0, b0, b1, a1) = (p(a, z0), p(b, z0), p(b, z1), p(a, z1));
    let (ua0, ub0, ub1, ua1) = ([0.0, -v0], [bays, -v0], [bays, -v1], [0.0, -v1]);
    piece
        .triangles
        .push([(a0, n, ua0), (b0, n, ub0), (b1, n, ub1)]);
    piece
        .triangles
        .push([(a0, n, ua0), (b1, n, ub1), (a1, n, ua1)]);
}

/// Turn pieces into vertices with `color` shaded by `shade(normal)`.
pub fn vertices(
    piece: &Piece,
    color: [f32; 3],
    alpha: f32,
    shade: impl Fn(Vec3) -> f32,
    to_gltf: impl Fn(Vec3) -> Vec3,
) -> Vec<Vertex> {
    let mut out = Vec::with_capacity(piece.triangles.len() * 3);
    for triangle in &piece.triangles {
        for &(position, normal, uv) in triangle {
            let s = shade(normal);
            out.push(Vertex {
                position: to_gltf(position).to_array(),
                uv,
                color: [color[0] * s, color[1] * s, color[2] * s, alpha],
            });
        }
    }
    out
}

/// The picture of one bay of one floor (row 0 is the top of the floor).
pub fn texture(style: Style) -> Texture {
    let mut img = Img::new(0.94);
    match style {
        Style::Apartment => {
            img.noise(0.02, 1);
            img.window(36, 26, 92, 104, [0.99, 0.99, 0.97]);
            img.fill(30, 108, 98, 114, [0.80, 0.80, 0.78]); // sill
            img.fill(30, 14, 98, 20, [0.84, 0.84, 0.82]); // lintel
            img.fill(0, 122, 128, 128, [0.82, 0.82, 0.80]); // band between floors
        }
        Style::Brick => {
            for py in 0..PIXELS {
                let course = py / 8;
                let shift = (course % 2) * 8;
                for px in 0..PIXELS {
                    let mortar = py % 8 == 0 || (px + shift) % 16 == 0;
                    let tone = 0.05 * (hash(((px + shift) / 16) as u32, course as u32, 3) - 0.5);
                    img.set(
                        px,
                        py,
                        if mortar {
                            [0.80, 0.78, 0.74]
                        } else {
                            [0.66 + tone, 0.34 + tone, 0.26 + tone]
                        },
                    );
                }
            }
            img.window(36, 26, 92, 102, [0.96, 0.96, 0.94]);
            img.fill(30, 106, 98, 112, [0.72, 0.70, 0.66]);
        }
        Style::Office => {
            for py in 0..PIXELS {
                let t = py as f32 / PIXELS as f32;
                img.row(
                    py,
                    0,
                    PIXELS,
                    [0.30 + 0.12 * t, 0.42 + 0.10 * t, 0.52 + 0.06 * t],
                );
            }
            img.fill(0, 0, 6, 128, [0.72, 0.74, 0.76]); // mullion
            img.fill(0, 100, 128, 128, [0.56, 0.60, 0.64]); // spandrel at the slab
            img.fill(0, 100, 128, 104, [0.74, 0.76, 0.78]);
        }
        Style::Flats => {
            img.noise(0.015, 2);
            img.fill(10, 22, 118, 92, [0.18, 0.22, 0.27]); // wide window
            img.fill(44, 22, 48, 92, [0.88, 0.88, 0.88]);
            img.fill(80, 22, 84, 92, [0.88, 0.88, 0.88]);
            img.fill(4, 72, 124, 92, [0.55, 0.62, 0.66]); // balcony glass
            img.fill(4, 70, 124, 73, [0.85, 0.85, 0.85]);
            img.fill(0, 92, 128, 104, [0.70, 0.70, 0.70]); // balcony slab
        }
        Style::Warehouse => {
            for px in 0..PIXELS {
                let rib =
                    0.80 + 0.10 * (px as f32 / PIXELS as f32 * std::f32::consts::TAU * 16.0).cos();
                for py in 0..PIXELS {
                    img.set(px, py, [rib; 3]);
                }
            }
            img.fill(0, 14, 128, 34, [0.25, 0.30, 0.34]); // high windows
            for x in (0..PIXELS).step_by(32) {
                img.fill(x, 14, x + 3, 34, [0.70, 0.70, 0.70]);
            }
            img.fill(0, 120, 128, 128, [0.45, 0.45, 0.45]);
        }
        Style::House => {
            for py in (0..PIXELS).step_by(10) {
                img.row(py, 0, PIXELS, [0.72; 3]); // panel joints
            }
            img.window(38, 30, 90, 92, [1.0, 1.0, 1.0]);
            img.fill(34, 96, 94, 100, [1.0, 1.0, 1.0]);
            img.fill(0, 0, 6, 128, [0.98, 0.98, 0.98]); // corner board
        }
        Style::Shopfront => {
            img = Img::new(0.88);
            img.fill(0, 0, 128, 22, [0.22, 0.24, 0.26]); // sign band
            img.fill(8, 30, 120, 128, [0.86, 0.86, 0.84]);
            for py in 34..PIXELS {
                let t = (PIXELS - py) as f32 / (PIXELS - 34) as f32;
                img.row(
                    py,
                    12,
                    116,
                    [0.24 + 0.12 * t, 0.30 + 0.10 * t, 0.34 + 0.08 * t],
                );
            }
            img.fill(62, 34, 66, 128, [0.86, 0.86, 0.84]);
        }
    }
    img.texture()
}

struct Img(Vec<[f32; 3]>);

impl Img {
    fn new(level: f32) -> Self {
        Self(vec![[level; 3]; PIXELS * PIXELS])
    }
    fn set(&mut self, x: usize, y: usize, c: [f32; 3]) {
        if x < PIXELS && y < PIXELS {
            self.0[y * PIXELS + x] = c;
        }
    }
    fn row(&mut self, y: usize, x0: usize, x1: usize, c: [f32; 3]) {
        for x in x0..x1 {
            self.set(x, y, c);
        }
    }
    fn fill(&mut self, x0: usize, y0: usize, x1: usize, y1: usize, c: [f32; 3]) {
        for y in y0..y1 {
            self.row(y, x0, x1, c);
        }
    }
    fn noise(&mut self, amount: f32, seed: u32) {
        for (i, p) in self.0.iter_mut().enumerate() {
            let n = amount * (hash((i % PIXELS) as u32, (i / PIXELS) as u32, seed) - 0.5) * 2.0;
            *p = p.map(|c| c + n);
        }
    }
    /// Dark glass with a frame round it and a cross of glazing bars.
    fn window(&mut self, x0: usize, y0: usize, x1: usize, y1: usize, frame: [f32; 3]) {
        self.fill(x0 - 4, y0 - 4, x1 + 4, y1 + 4, frame);
        for y in y0..y1 {
            let t = (y1 - y) as f32 / (y1 - y0) as f32;
            self.row(y, x0, x1, [0.16 + 0.1 * t, 0.22 + 0.1 * t, 0.30 + 0.1 * t]);
        }
        let mx = (x0 + x1) / 2;
        self.fill(mx - 2, y0, mx + 2, y1, frame);
        let my = y0 + (y1 - y0) / 3;
        self.fill(x0, my - 2, x1, my + 2, frame);
    }
    fn texture(&self) -> Texture {
        let rgba = self
            .0
            .iter()
            .flat_map(|c| {
                let [r, g, b] = c.map(|v| (v.clamp(0.0, 1.0) * 255.0).round() as u8);
                [r, g, b, 255]
            })
            .collect::<Vec<_>>()
            .into();
        Texture {
            width: PIXELS as u32,
            height: PIXELS as u32,
            rgba,
            has_alpha: false,
            surface: Default::default(),
        }
    }
}

/// Repeatable noise 0-1.
fn hash(x: u32, y: u32, seed: u32) -> f32 {
    let mut h =
        x.wrapping_mul(0x9E37_79B1) ^ y.wrapping_mul(0x85EB_CA77) ^ seed.wrapping_mul(0xC2B2_AE3D);
    h ^= h >> 15;
    h = h.wrapping_mul(0x2C1B_3C6D);
    h ^= h >> 12;
    (h & 0xFFFF) as f32 / 65535.0
}

#[cfg(test)]
mod tests {
    use super::*;

    fn span(piece: &Piece, axis: usize) -> (f32, f32) {
        piece
            .triangles
            .iter()
            .flatten()
            .map(|c| c.2[axis])
            .fold((f32::MAX, f32::MIN), |(lo, hi), v| (lo.min(v), hi.max(v)))
    }

    #[test]
    fn walls_hold_whole_bays_and_count_floors_from_the_base() {
        let facade = Facade::of(&PartMaterial::Apartment).unwrap();
        // 20.4 m holds 6 bays of 3.4 m; 12.8 m is 4 floors of 3.2 m.
        let pieces = block(&facade, [20.4, 10.0, 12.8]);
        assert_eq!(pieces.len(), 2, "walls and roof");
        let walls = &pieces[0];
        assert_eq!(walls.key, "builtin:facade/apartment");
        let (u0, u1) = span(walls, 0);
        assert_eq!((u0, u1), (0.0, 6.0));
        let (v0, v1) = span(walls, 1);
        assert!((v0 + 4.0).abs() < 1e-4 && v1 == 0.0, "{v0} {v1}");
        // Odd sizes still end on whole bays.
        let odd = block(&facade, [21.9, 10.0, 12.8]);
        assert_eq!(span(&odd[0], 0).1, 6.0);
    }

    #[test]
    fn shops_fill_the_ground_floor_of_tall_enough_blocks() {
        let facade = Facade::of(&PartMaterial::ApartmentShops).unwrap();
        let pieces = block(&facade, [10.0, 10.0, SHOP_FLOOR + 3.2 * 3.0]);
        let keys: Vec<_> = pieces.iter().map(|p| p.key.as_str()).collect();
        assert_eq!(
            keys,
            [
                "builtin:facade/apartment",
                ROOF_KEY,
                "builtin:facade/shopfront"
            ]
        );
        let (v0, _) = span(&pieces[0], 1);
        assert!(
            (v0 + 3.0).abs() < 1e-4,
            "three floors above the shops: {v0}"
        );
        // Too low for a floor above: no shops.
        assert_eq!(block(&facade, [10.0, 10.0, 4.0]).len(), 2);
    }

    #[test]
    fn every_style_has_a_picture() {
        for style in Style::ALL {
            let t = texture(style);
            assert_eq!(t.rgba.len(), PIXELS * PIXELS * 4, "{style:?}");
        }
        assert!(Facade::of(&PartMaterial::Brick).is_none());
    }
}
