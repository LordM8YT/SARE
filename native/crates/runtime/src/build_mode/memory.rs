//! How much graphics memory a world needs: counted from what `gpu` uploads
//! for it, shown in the status bar and under Workspace, with a warning
//! before the world gets too heavy for players' PCs.
use super::panels::{section, ERROR, WARNING};
use super::BuildMode;
use crate::ui_theme::{MUTED, SUCCESS};
use egui::{RichText, Ui};
use sa_scene::content_pack::is_shared_texture;
use sa_scene::gltf_model::Model;
use sa_scene::world_layout::NodeId;
use std::collections::HashMap;
use std::sync::Arc;
use std::time::{Duration, Instant};

const GB: u64 = 1 << 30;
/// How often the count is made again.
const EVERY: Duration = Duration::from_secs(1);
/// Models listed under Workspace › Memory.
const LISTED: usize = 5;

/// What one uploaded model takes, in bytes.
#[derive(Default)]
pub struct Cost {
    /// Pictures other models may use too, by texture key.
    shared: Vec<(String, u64)>,
    /// Pictures only this model has.
    pictures: u64,
    /// Its shape. Every placed copy has its own.
    shape: u64,
}

impl Cost {
    pub fn of(model: &Model) -> Self {
        let mut cost = Self {
            shape: model
                .near()
                .map(|b| size_of_val(b.vertices.as_slice()) as u64)
                .sum(),
            ..Self::default()
        };
        for (key, picture) in &model.textures {
            let bytes = picture_bytes(picture.width, picture.height) + picture.surface.len() as u64;
            if is_shared_texture(key) {
                cost.shared.push((key.clone(), bytes));
            } else {
                cost.pictures += bytes;
            }
        }
        cost
    }
}

/// A picture on the graphics card: 4 bytes a pixel, and a third more for its
/// smaller versions.
fn picture_bytes(width: u32, height: u32) -> u64 {
    u64::from(width) * u64::from(height) * 4 * 4 / 3
}

/// A model and all its copies in the world.
pub struct Heavy {
    pub ids: Vec<NodeId>,
    /// What the world would save without them.
    pub bytes: u64,
}

#[derive(Default)]
pub struct Usage {
    pub pictures: u64,
    pub shapes: u64,
    /// The models that take the most, heaviest first.
    pub heaviest: Vec<Heavy>,
}

impl Usage {
    /// Count `objects`, and the world's own scene in `base`.
    pub fn count<'a>(objects: impl Iterator<Item = (NodeId, &'a Arc<Cost>)>, base: &Cost) -> Self {
        let mut models: HashMap<*const Cost, (&Cost, Vec<NodeId>)> = HashMap::new();
        for (id, cost) in objects {
            let entry = models.entry(Arc::as_ptr(cost));
            entry.or_insert((cost, Vec::new())).1.push(id);
        }
        // Shared pictures: their size and how many models use them.
        let mut shared: HashMap<&str, (u64, usize)> = HashMap::new();
        for (key, bytes) in models.values().flat_map(|(cost, _)| &cost.shared) {
            shared.entry(key).or_insert((*bytes, 0)).1 += 1;
        }
        let mut usage = Self {
            pictures: base.pictures + base.shared.iter().map(|(_, bytes)| bytes).sum::<u64>(),
            shapes: base.shape,
            heaviest: Vec::new(),
        };
        usage.pictures += shared.values().map(|(bytes, _)| bytes).sum::<u64>();
        for (cost, ids) in models.into_values() {
            // The model itself, and each copy of it.
            let shapes = cost.shape * (ids.len() as u64 + 1);
            usage.pictures += cost.pictures;
            usage.shapes += shapes;
            let alone = cost.shared.iter().filter(|(key, _)| shared[&**key].1 == 1);
            let bytes = shapes + cost.pictures + alone.map(|(_, bytes)| bytes).sum::<u64>();
            usage.heaviest.push(Heavy { ids, bytes });
        }
        usage
            .heaviest
            .sort_by_key(|h| (std::cmp::Reverse(h.bytes), h.ids.iter().min().copied()));
        usage.heaviest.truncate(LISTED);
        usage
    }
    pub fn total(&self) -> u64 {
        self.pictures + self.shapes
    }
    pub fn level(&self) -> Level {
        match self.total() {
            bytes if bytes < 2 * GB => Level::Fine,
            bytes if bytes < 4 * GB => Level::Heavy,
            _ => Level::TooHeavy,
        }
    }
    /// What is wrong and what to do about it, when the world is heavy.
    pub fn warning(&self) -> Option<String> {
        let what = match self.level() {
            Level::Fine => return None,
            Level::Heavy => "This world is getting heavy",
            Level::TooHeavy => "This world is too heavy for many players",
        };
        let cards = match self.level() {
            Level::TooHeavy => "6 GB or less",
            _ => "4 GB or less",
        };
        Some(format!(
            "{what}: it needs {} of graphics memory. On a graphics card with {cards} it can run slowly or stop with \"Out of Memory\". {} Workspace › Memory lists what takes the most.",
            size(self.total()),
            self.advice()
        ))
    }
    fn advice(&self) -> &'static str {
        if self.pictures >= self.shapes {
            "Make the pictures on your models smaller: 1024 × 1024 is enough for most things, and 4096 × 4096 takes 16 times as much."
        } else {
            "Use simpler models or fewer copies of the detailed ones."
        }
    }
}

/// How a world does on players' graphics cards. Windows and SARE itself
/// need 1 to 2 GB of the card too.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, PartialOrd, Ord)]
pub enum Level {
    /// Runs on a 4 GB card.
    #[default]
    Fine,
    /// Needs a 6 GB card.
    Heavy,
    /// Needs an 8 GB card or bigger.
    TooHeavy,
}

fn size(bytes: u64) -> String {
    if bytes < GB {
        format!("{} MB", bytes.div_ceil(1 << 20))
    } else {
        format!("{:.1} GB", bytes as f64 / GB as f64)
    }
}

/// The last count.
#[derive(Default)]
pub struct Watch {
    next: Option<Instant>,
    usage: Usage,
    /// The highest level warned about since the world was lighter.
    warned: Level,
}

/// Count again when it is time, and warn when the world became heavier.
pub fn poll(build: &mut BuildMode) {
    let now = Instant::now();
    if build.playtesting || build.memory.next.is_some_and(|next| now < next) {
        return;
    }
    let usage = build.memory_usage();
    let level = usage.level();
    let warning = usage.warning().filter(|_| level > build.memory.warned);
    build.memory = Watch {
        next: Some(now + EVERY),
        usage,
        warned: level,
    };
    if let Some(warning) = warning {
        build.warn(warning);
    }
}

/// The status bar's "Graphics memory"; click it for the details.
pub fn status(build: &mut BuildMode, ui: &mut Ui) {
    let usage = &build.memory.usage;
    let text = RichText::new(format!("Graphics memory {}", size(usage.total())));
    let text = match usage.level() {
        Level::Fine => text,
        Level::Heavy => text.color(WARNING),
        Level::TooHeavy => text.color(ERROR),
    };
    let hover = usage.warning().unwrap_or_else(|| {
        "What this world needs on a player's graphics card. Under 2 GB is fine on nearly every PC. Click to see what takes the most.".into()
    });
    if ui
        .add(egui::Button::new(text).frame(false))
        .on_hover_text(hover)
        .clicked()
    {
        build.show_workspace();
    }
}

/// Workspace › Memory: the total, and the models that take the most.
pub fn workspace_section(build: &mut BuildMode, ui: &mut Ui) {
    section(ui, "Memory");
    let usage = &build.memory.usage;
    let (verdict, color) = match usage.level() {
        Level::Fine => ("fine on nearly every PC", SUCCESS),
        Level::Heavy => ("getting heavy", WARNING),
        Level::TooHeavy => ("too heavy for many players", ERROR),
    };
    ui.label(RichText::new(format!("{}: {verdict}", size(usage.total()))).color(color));
    let mut note = format!(
        "Graphics memory this world needs. Pictures {}, shapes {}.",
        size(usage.pictures),
        size(usage.shapes)
    );
    if usage.level() != Level::Fine {
        note = format!("{note} {}", usage.advice());
    }
    ui.label(RichText::new(note).small().color(MUTED));
    let mut select = None;
    let mut list = |ui: &mut Ui| {
        for heavy in &usage.heaviest {
            let first = heavy.ids.iter().min();
            let Some(node) = first.and_then(|id| build.doc.layout.node(*id)) else {
                continue;
            };
            ui.horizontal(|ui| {
                ui.label(RichText::new(size(heavy.bytes)).color(MUTED));
                let name = match heavy.ids.len() {
                    1 => node.name.clone(),
                    copies => format!("{} ({copies} copies)", node.name),
                };
                if ui
                    .link(name)
                    .on_hover_text("Select it in the world")
                    .clicked()
                {
                    select = Some(heavy.ids.clone());
                }
            });
        }
    };
    if usage.level() == Level::Fine {
        egui::CollapsingHeader::new("What takes the most").show(ui, list);
    } else {
        ui.label("What takes the most:");
        list(ui);
    }
    if let Some(ids) = select {
        build.selection = ids;
        build.focus_selection();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const MB: u64 = 1 << 20;

    fn cost(shared: &[(&str, u64)], pictures: u64, shape: u64) -> Arc<Cost> {
        Arc::new(Cost {
            shared: shared.iter().map(|(k, b)| ((*k).into(), *b)).collect(),
            pictures,
            shape,
        })
    }

    #[test]
    fn shared_pictures_count_once_and_copies_only_add_their_shape() {
        let wall = cost(&[("brick", 100 * MB)], 0, 2 * MB);
        let house = cost(&[("brick", 100 * MB), ("roof", 30 * MB)], 5 * MB, MB);
        let objects = [(1, &wall), (2, &wall), (3, &wall), (4, &house)];
        let usage = Usage::count(objects.into_iter(), &Cost::default());
        assert_eq!(usage.pictures, 135 * MB);
        assert_eq!(usage.shapes, (2 * 4 + 2) * MB);
        // Without the house, its own roof and picture go; the brick stays.
        assert_eq!(usage.heaviest[0].ids, [4]);
        assert_eq!(usage.heaviest[0].bytes, 37 * MB);
        assert_eq!(usage.heaviest[1].bytes, 8 * MB);
        assert_eq!(usage.level(), Level::Fine);
        assert_eq!(usage.warning(), None);
    }

    #[test]
    fn a_heavy_world_says_what_to_do_about_it() {
        let big = cost(&[], 3 * GB, MB);
        let warning = |usage: Usage| usage.warning().unwrap();
        let text = warning(Usage::count([(1, &big)].into_iter(), &Cost::default()));
        assert!(
            text.contains("3.0 GB") && text.contains("4 GB or less"),
            "{text}"
        );
        assert!(text.contains("pictures on your models smaller"), "{text}");
        // The world's own scene counts too.
        let base = cost(&[("ground", GB)], GB, 0);
        let usage = Usage::count([(1, &big)].into_iter(), &base);
        assert_eq!(usage.level(), Level::TooHeavy);
        // Many copies of a detailed model: other advice.
        let detailed = cost(&[], 0, 50 * MB);
        let text = warning(Usage::count(
            (0..60).map(|i| (i, &detailed)),
            &Cost::default(),
        ));
        assert!(text.contains("fewer copies"), "{text}");
    }

    #[test]
    fn a_picture_counts_with_its_smaller_versions() {
        assert_eq!(picture_bytes(1024, 1024).div_ceil(1 << 10), 5462);
        assert_eq!(size(250 * MB), "250 MB");
        assert_eq!(size(22 * GB), "22.0 GB");
    }
}
