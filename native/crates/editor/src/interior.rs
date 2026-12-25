//! Interiors made outside SARE Studio: the ZIP the SARE Interiors add-on for
//! Blender exports (docs/blender-interiors.md), brought into a world as a
//! saved model ("My Models") with its doors and lamps.
use crate::project::{sanitize, Project};
use anyhow::{bail, ensure, Context, Result};
use sa_scene::content_pack::inside;
use sa_scene::saved_model::{SavedModel, DIR, EXTENSION};
use sa_scene::world_layout::AssetRef;
use serde::Deserialize;
use std::collections::BTreeMap;
use std::io::Read;
use std::path::Path;

/// `format` in an interior's `interior.json`.
pub const FORMAT: &str = "sare-interior";
/// Newest interior version this SARE reads.
pub const VERSION: u32 = 1;
/// Most files in an interior.
const MAX_FILES: usize = 512;
/// Largest interior, unpacked.
const MAX_BYTES: u64 = 256 * 1024 * 1024;

/// `interior.json`: what the interior is and who made it.
#[derive(Clone, Debug, Deserialize)]
pub struct Info {
    pub format: String,
    pub version: u32,
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub author: String,
    #[serde(default)]
    pub licence: String,
    /// The saved model inside the ZIP.
    pub model: String,
}

/// An interior brought into a world.
#[derive(Debug)]
pub struct Imported {
    pub info: Info,
    /// The saved model, ready to place.
    pub asset: AssetRef,
}

/// Is this path an interior (by extension)?
pub fn is_interior_path(path: &Path) -> bool {
    path.extension()
        .is_some_and(|e| e.eq_ignore_ascii_case("zip"))
}

/// The ZIP's files by name. Sizes are counted while unpacking, never taken
/// from the ZIP's own word.
fn unpack(source: &Path) -> Result<BTreeMap<String, Vec<u8>>> {
    let file =
        std::fs::File::open(source).with_context(|| format!("reading {}", source.display()))?;
    let mut archive = zip::ZipArchive::new(std::io::BufReader::new(file))
        .context("this file is not a valid ZIP")?;
    ensure!(
        archive.len() <= MAX_FILES,
        "it has more than {MAX_FILES} files"
    );
    let mut files = BTreeMap::new();
    let mut left = MAX_BYTES;
    for index in 0..archive.len() {
        let entry = archive.by_index(index)?;
        if entry.is_dir() {
            continue;
        }
        let name = entry.name().to_owned();
        let mut data = Vec::new();
        entry
            .take(left + 1)
            .read_to_end(&mut data)
            .with_context(|| format!("unpacking {name}"))?;
        left = left
            .checked_sub(data.len() as u64)
            .context("it is over 256 MiB unpacked")?;
        files.insert(name, data);
    }
    Ok(files)
}

impl Project {
    /// Bring the interior in the ZIP `source` into the world: its models to
    /// `assets/interiors/<id>/` and the saved model to `models/`. Everything
    /// is checked before anything is written. The same interior again is the
    /// same saved model; a changed one is added beside it with a number, so
    /// what is already in the world stays as it is.
    pub fn import_interior(&self, source: &Path) -> Result<Imported> {
        let mut files = unpack(source)?;
        let about = files.remove("interior.json").context(
            "this ZIP is not a SARE interior (no interior.json): export it with the SARE Interiors add-on for Blender",
        )?;
        let info: Info =
            serde_json::from_slice(&about).context("its interior.json is not readable")?;
        ensure!(info.format == FORMAT, "this ZIP is not a SARE interior");
        ensure!(
            info.version <= VERSION,
            "this interior needs a newer SARE (interior version {})",
            info.version
        );
        ensure!(
            !info.id.is_empty() && sanitize(&info.id) == info.id,
            "its id {:?} is not valid",
            info.id
        );
        let text = files
            .remove(&info.model)
            .with_context(|| format!("{} is missing from the ZIP", info.model))?;
        let saved = SavedModel::from_json(std::str::from_utf8(&text)?)
            .with_context(|| format!("in {}", info.model))?;

        ensure!(
            saved.layout.nodes.iter().all(|n| n.scripts.is_empty()),
            "it holds scripts, which an interior may not bring along"
        );

        // Only the models it uses are taken, from its own folder.
        let folder = format!("assets/interiors/{}/", info.id);
        let mut models = BTreeMap::new();
        for node in &saved.layout.nodes {
            let path = match &node.asset {
                None | Some(AssetRef::Builtin(_)) => continue,
                Some(AssetRef::Own(path)) => path,
                Some(other) => bail!("{} uses {other}, which is not in the ZIP", node.name),
            };
            let name = path
                .strip_prefix(&folder)
                .filter(|name| !name.contains('/') && name.to_ascii_lowercase().ends_with(".glb"))
                .with_context(|| format!("{path} must be a .glb file in {folder}"))?;
            if let Some(data) = files.remove(path) {
                sa_scene::gltf_model::parse(&data, Path::new("."), "import-check")
                    .with_context(|| format!("{path} cannot be used"))?;
                models.insert(name.to_owned(), data);
            }
            ensure!(models.contains_key(name), "{path} is missing from the ZIP");
        }

        for number in 1.. {
            let id = match number {
                1 => info.id.clone(),
                n => format!("{}-{n}", info.id),
            };
            let mut copy = saved.clone();
            for node in &mut copy.layout.nodes {
                if let Some(AssetRef::Own(path)) = &mut node.asset {
                    *path = format!("assets/interiors/{id}/{}", &path[folder.len()..]);
                }
            }
            let relative = format!("{DIR}/{id}{EXTENSION}");
            let model_file = inside(&self.folder, &relative)?;
            let assets = inside(&self.folder, &format!("assets/interiors/{id}"))?;
            let imported = Imported {
                info: info.clone(),
                asset: AssetRef::Own(relative),
            };
            if model_file.exists() || assets.exists() {
                let same = SavedModel::read(&model_file).is_ok_and(|there| there == copy)
                    && models.iter().all(|(name, data)| {
                        std::fs::read(assets.join(name)).is_ok_and(|there| there == *data)
                    });
                if same {
                    return Ok(imported);
                }
                continue;
            }
            std::fs::create_dir_all(&assets)
                .with_context(|| format!("creating {}", assets.display()))?;
            for (name, data) in &models {
                std::fs::write(assets.join(name), data)
                    .with_context(|| format!("writing {name} into the world"))?;
            }
            copy.write(&model_file)?;
            return Ok(imported);
        }
        unreachable!("some number is free")
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sa_scene::world_logic::Component;
    use std::io::Write;
    use std::path::PathBuf;

    /// Exported by the add-on itself (Example interior, then Export).
    fn example() -> PathBuf {
        Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/data/example-office.zip")
    }
    fn world(name: &str) -> (PathBuf, Project) {
        let root =
            std::env::temp_dir().join(format!("sare-interior-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        let (project, _) = Project::create(&root.join("world"), "test", "Test").unwrap();
        (root, project)
    }
    fn rezip(change: impl Fn(&str, Vec<u8>) -> Vec<u8>, to: &Path) {
        let mut zip = zip::ZipWriter::new(std::fs::File::create(to).unwrap());
        for (name, data) in unpack(&example()).unwrap() {
            zip.start_file(&name, zip::write::SimpleFileOptions::default())
                .unwrap();
            zip.write_all(&change(&name, data)).unwrap();
        }
        zip.finish().unwrap();
    }

    #[test]
    fn an_interior_from_blender_becomes_a_saved_model() {
        let (root, project) = world("import");
        let done = project.import_interior(&example()).unwrap();
        assert_eq!(done.info.name, "Example office");
        let AssetRef::Own(path) = &done.asset else {
            panic!("it is the world's own")
        };
        let saved = SavedModel::read(&project.folder.join(path)).unwrap();
        let nodes = &saved.layout.nodes;
        let doors = nodes
            .iter()
            .filter(|n| {
                matches!(
                    n.gameplay.as_ref().and_then(|g| g.known()),
                    Some(Component::Interact(_))
                )
            })
            .count();
        assert_eq!(doors, 2);
        let opening = sa_scene::world_logic::switchable(&saved.layout);
        assert_eq!(opening.len(), 2, "the game opens and closes them");
        assert_eq!(nodes.iter().filter(|n| n.light.is_some()).count(), 3);
        // Every model is there and loads, and the rooms are solid.
        let mut assets =
            sa_scene::content_pack::AssetResolver::with_dirs(&project.folder, Vec::new());
        let model = assets.model(&done.asset).unwrap();
        assert!(model.triangles > 300 && !model.collision.is_empty());
        // It can be placed.
        let (_, mut doc) = Project::create(&root.join("other"), "other", "Other").unwrap();
        crate::ops::place_saved(&mut doc, &saved, path, Default::default(), None).unwrap();
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn the_same_interior_is_kept_once_and_a_changed_one_beside_it() {
        let (root, project) = world("again");
        let first = project.import_interior(&example()).unwrap().asset;
        assert_eq!(project.import_interior(&example()).unwrap().asset, first);
        let changed = root.join("changed.zip");
        rezip(
            |name, data| match name.ends_with(".model.json") {
                true => String::from_utf8(data)
                    .unwrap()
                    .replace("Open / close the door", "Knock knock")
                    .into_bytes(),
                false => data,
            },
            &changed,
        );
        let second = project.import_interior(&changed).unwrap().asset;
        assert_ne!(second, first);
        assert_eq!(project.import_interior(&changed).unwrap().asset, second);
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_broken_or_harmful_interior_writes_nothing() {
        let (root, project) = world("broken");
        let bad = root.join("bad.zip");
        let replace = |from: &'static str, to: &'static str| {
            move |name: &str, data: Vec<u8>| match name.ends_with(".json") {
                true => String::from_utf8(data)
                    .unwrap()
                    .replace(from, to)
                    .into_bytes(),
                false => data,
            }
        };
        for (from, to) in [
            ("self:assets/interiors", "self:../interiors"),
            (
                "sare-example-office/door.glb",
                "sare-example-office/gone.glb",
            ),
            (
                "self:assets/interiors/sare-example-office",
                "pack:other:assets",
            ),
            ("\"id\": \"sare-example-office\"", "\"id\": \"../x\""),
            ("\"version\": 1,", "\"version\": 99,"),
            ("sare-interior", "something"),
        ] {
            rezip(replace(from, to), &bad);
            assert!(project.import_interior(&bad).is_err(), "{from} -> {to}");
        }
        std::fs::write(&bad, b"not a zip").unwrap();
        assert!(project.import_interior(&bad).is_err());
        assert!(!project.folder.join("assets/interiors").exists());
        assert!(!project.folder.join("models").exists());
        std::fs::remove_dir_all(root).unwrap();
    }
}
