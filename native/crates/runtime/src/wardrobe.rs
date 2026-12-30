//! The clothes that people wear, on the graphics card. A character file holds
//! many more pictures than anybody wears, so each is unpacked (beside the
//! game, as that takes a while) when somebody first wears it, and thrown out
//! when nobody has for some time.
use crate::{mipmaps, GpuBatch, Picture, State};
use sa_scene::character::{CharacterModel, Cloth, Posed};
use std::collections::HashMap;
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::Arc;
use std::time::{Duration, Instant};
use wgpu::util::{BufferInitDescriptor, DeviceExt};

/// How long clothes stay after somebody last wore them.
const KEPT: Duration = Duration::from_secs(60);

/// What it takes to put things on the graphics card.
pub struct Card<'a> {
    pub device: &'a wgpu::Device,
    pub queue: &'a wgpu::Queue,
    pub image_layout: &'a wgpu::BindGroupLayout,
    pub sampler: &'a wgpu::Sampler,
    pub mipmaps: &'a mipmaps::Generator,
}
impl State {
    /// The wardrobe and the card, for use while other parts are borrowed.
    pub(super) fn card(&self) -> Card<'_> {
        Card {
            device: &self.device,
            queue: &self.queue,
            image_layout: &self.image_layout,
            sampler: &self.sampler,
            mipmaps: &self.mipmaps,
        }
    }
}

struct Hung {
    /// None while it is being unpacked.
    picture: Option<Picture>,
    worn: Instant,
}
/// Its picture, and whether that has no holes.
type Unpacked = (Cloth, sa_assets::Texture, bool);
pub struct Wardrobe {
    clothes: HashMap<Cloth, Hung>,
    wanted: Sender<Cloth>,
    unpacked: Receiver<Unpacked>,
    model: Arc<CharacterModel>,
    /// Unpack on the spot, for pictures of the game.
    pub at_once: bool,
}
impl Wardrobe {
    pub fn new(model: Arc<CharacterModel>) -> Self {
        let (wanted, asked) = channel::<Cloth>();
        let (done, unpacked) = channel();
        let from = model.clone();
        // It ends when the wardrobe is gone.
        std::thread::spawn(move || {
            for cloth in asked {
                if done.send(unpack(&from, cloth)).is_err() {
                    break;
                }
            }
        });
        Self {
            clothes: HashMap::new(),
            wanted,
            unpacked,
            model,
            at_once: false,
        }
    }
    /// Take in what was unpacked and throw out what nobody wears, once a frame.
    pub fn tidy(&mut self, card: &Card) {
        while let Ok(done) = self.unpacked.try_recv() {
            self.hang(card, done);
        }
        self.clothes.retain(|_, hung| hung.worn.elapsed() < KEPT);
    }
    fn hang(&mut self, card: &Card, (cloth, picture, solid): Unpacked) {
        let key = "pack:character";
        let texture = mipmaps::texture(card.device, key, picture.width, picture.height);
        State::write_picture(card.queue, &texture, &picture);
        card.mipmaps.generate(card.device, card.queue, &texture);
        let group = card.mipmaps.group(
            card.device,
            key,
            card.image_layout,
            card.sampler,
            &texture.create_view(&Default::default()),
            mipmaps::surface(card.device, card.queue, &picture).as_ref(),
        );
        if let Some(hung) = self.clothes.get_mut(&cloth) {
            hung.picture = Some(Picture { group, solid });
        }
    }
    fn picture(&mut self, card: &Card, cloth: Cloth) -> Option<Picture> {
        let known = self.clothes.contains_key(&cloth);
        let new = || Hung {
            picture: None,
            worn: Instant::now(),
        };
        self.clothes.entry(cloth).or_insert_with(new).worn = Instant::now();
        // Plain white takes no time at all.
        if !known && (self.at_once || cloth == Cloth::default()) {
            self.hang(card, unpack(&self.model, cloth));
        } else if !known {
            let _ = self.wanted.send(cloth);
        }
        self.clothes[&cloth].picture.clone()
    }
    /// Draw `posed` with `batches` from now on. What has no picture yet shows
    /// when it does.
    pub fn dress(&mut self, card: &Card, batches: &mut Vec<GpuBatch>, posed: &Posed) {
        let parts = posed.parts.iter().filter(|part| !part.raw.is_empty());
        let mut used = 0;
        for part in parts {
            let Some(picture) = self.picture(card, part.cloth) else {
                continue;
            };
            let raw: &[u8] = bytemuck::cast_slice(&part.raw);
            if batches
                .get(used)
                .is_none_or(|batch| batch.buffer.size() < raw.len() as u64)
            {
                let batch = GpuBatch {
                    bounds: None,
                    texture_key: "pack:character".into(),
                    buffer: card.device.create_buffer(&wgpu::BufferDescriptor {
                        label: Some("character"),
                        // Some room, so that the next pose fits too.
                        size: (raw.len() + raw.len() / 4).next_multiple_of(36) as u64,
                        usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
                        mapped_at_creation: false,
                    }),
                    count: 0,
                    index: None,
                    texture: picture.group.clone(),
                    solid: picture.solid,
                    alpha: false,
                    animated: true,
                    uv_animation: None,
                    base: Vec::new(),
                    place: None,
                    piece: None,
                    level: 0,
                    map_door: None,
                    pieces: Vec::new(),
                };
                match batches.get_mut(used) {
                    Some(small) => *small = batch,
                    None => batches.push(batch),
                }
            }
            let batch = &mut batches[used];
            card.queue.write_buffer(&batch.buffer, 0, raw);
            if batch.pieces != part.pieces {
                let triangles = self.model.triangles(&part.pieces);
                let contents = bytemuck::cast_slice(&triangles);
                batch.index = Some(card.device.create_buffer_init(&BufferInitDescriptor {
                    label: Some("character"),
                    contents,
                    usage: wgpu::BufferUsages::INDEX,
                }));
                batch.count = triangles.len() as u32;
                batch.pieces.clone_from(&part.pieces);
            }
            (batch.texture, batch.solid) = (picture.group, picture.solid);
            used += 1;
        }
        batches.truncate(used);
    }
}

fn unpack(model: &CharacterModel, cloth: Cloth) -> Unpacked {
    let picture = model.picture(cloth).unwrap_or_else(|error| {
        crate::runtime_log::line(format!("A character picture FAILED: {error:#}"));
        sa_assets::Texture {
            width: 1,
            height: 1,
            rgba: vec![255; 4].into(),
            has_alpha: false,
            surface: Default::default(),
        }
    });
    let whole = crate::mesh::is_whole(&picture);
    (cloth, picture, whole)
}
