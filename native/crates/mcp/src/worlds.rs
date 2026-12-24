//! World tools: Build Mode worlds are content pack folders (`content.json` +
//! `layout.json`). Every edit opens the world with `sa_editor::project`,
//! changes it with the same operations as the editor's buttons, validates
//! the layout and saves atomically, so a failed call changes nothing.
use crate::protocol::Tool;
use crate::Server;
use anyhow::{bail, ensure, Context, Result};
use sa_editor::catalog::{AssetProvider, AssetStatus, Builtins, Catalog, Folder};
use sa_editor::history::{Command, Document};
use sa_editor::{ops, project};
use sa_scene::content_pack;
use sa_scene::world_layout::{AssetRef, Node, NodeId, Road, Transform};
use serde_json::{json, Value};
use std::path::PathBuf;

/// Most objects one call may place, change or delete.
const MAX_PER_CALL: usize = 500;

pub fn tools() -> Vec<Tool> {
    vec![
        Tool {
            name: "list_worlds",
            description: "List the Build Mode worlds (content packs) in the SARE content folder, with their id, name and object count.",
            schema: || json!({ "type": "object", "properties": {} }),
            run: |s, _| list_worlds(s),
        },
        Tool {
            name: "create_world",
            description: "Create a new empty Build Mode world (a ground plate and a spawn point). Returns its id for the other world tools. Open it in SARE with the launcher's Build Mode or `sa-runtime --build <id>`.",
            schema: || json!({
                "type": "object",
                "properties": { "name": { "type": "string", "description": "Display name, e.g. \"Desert Race Track\"" } },
                "required": ["name"],
            }),
            run: create_world,
        },
        Tool {
            name: "get_world",
            description: "Read a world: name, spawn point and its objects (id, name, asset, transform, group). Coordinates are metres: x = east, y = north, z = up. Rotation is degrees around x, y, z (z turns left/right).",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string", "description": "World id from list_worlds" },
                    "offset": { "type": "integer", "minimum": 0, "description": "Skip this many objects" },
                    "limit": { "type": "integer", "minimum": 1, "maximum": 2000, "description": "Most objects to return (default 300)" },
                    "include_geometry": { "type": "boolean", "description": "Include full terrain height and paint arrays. Can be a large response." },
                },
                "required": ["world"],
            }),
            run: get_world,
        },
        Tool {
            name: "list_assets",
            description: "List the models that can be placed in a world: SARE's built-in shapes (builtin:...), the world's own .glb files (self:...) and models from other installed packs (pack:<id>:...). Built-in models stand on their origin; sizes are in the label.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string", "description": "World id; adds that world's own models" },
                    "search": { "type": "string", "description": "Text to look for in the name, category or source" },
                    "category": { "type": "string" },
                },
            }),
            run: list_assets,
        },
        Tool {
            name: "place_objects",
            description: "Place objects in a world and save it. Each object needs an asset from list_assets and a position [x east, y north, z up] in metres. Optional: name, rotation [x, y, z] degrees, scale [x, y, z], group (a group's id, or a name: a new group is made if none has it). All or nothing: if one object is invalid, nothing is placed.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" },
                    "objects": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": MAX_PER_CALL,
                        "items": {
                            "type": "object",
                            "properties": {
                                "asset": { "type": "string", "description": "e.g. builtin:house" },
                                "name": { "type": "string" },
                                "position": vec3_schema(),
                                "rotation": vec3_schema(),
                                "scale": vec3_schema(),
                                "group": { "type": ["string", "integer"] },
                            },
                            "required": ["asset", "position"],
                        },
                    },
                },
                "required": ["world", "objects"],
            }),
            run: place_objects,
        },
        Tool {
            name: "update_objects",
            description: "Change objects in a world by id and save it: name, position, rotation, scale, visible, collision, locked. Fields left out stay the same.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" },
                    "changes": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": MAX_PER_CALL,
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": { "type": "integer" },
                                "name": { "type": "string" },
                                "position": vec3_schema(),
                                "rotation": vec3_schema(),
                                "scale": vec3_schema(),
                                "visible": { "type": "boolean" },
                                "collision": { "type": "boolean" },
                                "locked": { "type": "boolean" },
                            },
                            "required": ["id"],
                        },
                    },
                },
                "required": ["world", "changes"],
            }),
            run: update_objects,
        },
        Tool {
            name: "delete_objects",
            description: "Delete objects from a world by id and save it. Deleting a group deletes everything in it.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" },
                    "ids": { "type": "array", "items": { "type": "integer" }, "minItems": 1, "maxItems": MAX_PER_CALL },
                },
                "required": ["world", "ids"],
            }),
            run: delete_objects,
        },
        Tool {
            name: "sculpt_terrain",
            description: "Sculpt an existing native SARE terrain node with raise, lower, flatten or smooth brushes. Center is in terrain-local X/Y metres; radius and heights are metres.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" }, "id": { "type": "integer" },
                    "brush": { "type": "string", "enum": ["raise", "lower", "flatten", "smooth"] },
                    "center": { "type": "array", "items": { "type": "number" }, "minItems": 2, "maxItems": 2 },
                    "radius": { "type": "number", "minimum": 0.1, "maximum": 1024.0 },
                    "strength": { "type": "number", "minimum": 0.0, "maximum": 200.0 },
                    "target_height": { "type": "number", "minimum": -200.0, "maximum": 200.0 }
                },
                "required": ["world", "id", "brush", "center", "radius", "strength"]
            }),
            run: sculpt_terrain,
        },
        Tool {
            name: "set_terrain_heightmap",
            description: "Replace all height samples on a native SARE terrain with a supplied row-major heightmap. Use get_world with include_geometry first to read its grid dimensions. Values are metres, rows south to north.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" }, "id": { "type": "integer" },
                    "heights": { "type": "array", "minItems": 4, "maxItems": 16641, "items": { "type": "number", "minimum": -200.0, "maximum": 200.0 } },
                    "paint": { "type": "array", "maxItems": 16384, "items": { "type": "integer", "enum": [0, 1, 2, 3, 4, 5, 255] }, "description": "Optional per-square material indices: 0 ground, 1 grass, 2 dirt, 3 sand, 4 rock, 5 snow, 255 hole." }
                },
                "required": ["world", "id", "heights"]
            }),
            run: set_terrain_heightmap,
        },
        Tool {
            name: "create_road",
            description: "Create a native editable SARE spline road from 2-256 local [x,y,z] metre control points.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" }, "name": { "type": "string" },
                    "position": vec3_schema(),
                    "points": { "type": "array", "minItems": 2, "maxItems": 256, "items": vec3_schema() },
                    "width": { "type": "number", "minimum": 1.0, "maximum": 40.0 },
                    "closed": { "type": "boolean" }, "group": { "type": ["string", "integer"] }
                },
                "required": ["world", "name", "points", "width"]
            }),
            run: create_road,
        },
        Tool {
            name: "update_road",
            description: "Replace the control points and/or width of an existing native SARE spline road. Points are local [x,y,z] metres relative to the road node.",
            schema: || json!({
                "type": "object",
                "properties": {
                    "world": { "type": "string" }, "id": { "type": "integer" },
                    "points": { "type": "array", "minItems": 2, "maxItems": 256, "items": vec3_schema() },
                    "width": { "type": "number", "minimum": 1.0, "maximum": 40.0 },
                    "closed": { "type": "boolean" }
                },
                "required": ["world", "id"]
            }),
            run: update_road,
        },
        Tool {
            name: "set_spawn",
            description: "Set where players start in a world: [x east, y north, z up] in metres, a little above the ground.",
            schema: || json!({
                "type": "object",
                "properties": { "world": { "type": "string" }, "position": vec3_schema() },
                "required": ["world", "position"],
            }),
            run: set_spawn,
        },
    ]
}

fn vec3_schema() -> Value {
    json!({ "type": "array", "items": { "type": "number" }, "minItems": 3, "maxItems": 3 })
}

pub fn text<'a>(args: &'a Value, key: &str) -> Result<&'a str> {
    args[key]
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .with_context(|| format!("{key} is required"))
}
fn vec3(value: &Value, key: &str) -> Result<Option<[f32; 3]>> {
    if value.is_null() {
        return Ok(None);
    }
    let parts = value
        .as_array()
        .filter(|a| a.len() == 3)
        .with_context(|| format!("{key} must be [x, y, z]"))?;
    let mut out = [0.0; 3];
    for (slot, part) in out.iter_mut().zip(parts) {
        let number = part
            .as_f64()
            .with_context(|| format!("{key} must hold numbers"))?;
        ensure!(number.is_finite(), "{key} must hold finite numbers");
        *slot = number as f32;
    }
    Ok(Some(out))
}

/// The folder of the world whose id (or folder name) is `world`.
fn world_folder(server: &Server, world: &str) -> Result<PathBuf> {
    let dir = server.content_dir()?;
    content_pack::list(dir)
        .into_iter()
        .find(|(folder, manifest)| {
            manifest.id == world || folder.file_name().is_some_and(|n| n == world)
        })
        .map(|(folder, _)| folder)
        .with_context(|| format!("no world {world:?}; call list_worlds to see the ids"))
}

fn open(server: &Server, args: &Value) -> Result<(project::Project, Document)> {
    project::Project::open(&world_folder(server, text(args, "world")?)?)
}

fn save(project: &project::Project, doc: &Document) -> Result<()> {
    doc.layout.validate()?;
    project.save(doc)
}

fn list_worlds(server: &Server) -> Result<Value> {
    let dir = server.content_dir()?;
    let worlds: Vec<Value> = content_pack::list(dir)
        .into_iter()
        .map(|(folder, manifest)| {
            let objects = project::Project::open(&folder)
                .map(|(_, doc)| json!(doc.layout.nodes.iter().filter(|n| !n.is_group()).count()))
                .unwrap_or_else(|e| json!(format!("cannot open: {e:#}")));
            json!({
                "id": manifest.id,
                "name": manifest.name,
                "description": manifest.description,
                "folder": folder.file_name().map(|n| n.to_string_lossy().into_owned()),
                "objects": objects,
                "has_base_model": manifest.world.scene.is_some(),
            })
        })
        .collect();
    Ok(json!({ "content_dir": dir.display().to_string(), "worlds": worlds }))
}

fn create_world(server: &Server, args: &Value) -> Result<Value> {
    let dir = server.content_dir()?;
    let name = text(args, "name")?.trim();
    ensure!(
        name.len() <= 64,
        "the name is too long (64 characters at most)"
    );
    let id = project::new_id(name, dir);
    let (project, doc) = project::Project::create(&dir.join(&id), &id, name)?;
    Ok(json!({
        "id": project.id,
        "name": doc.info.name,
        "spawn": doc.info.spawn,
        "objects": doc.layout.nodes.len(),
        "next": "Place objects with place_objects. Open it in SARE with Build Mode (launcher) or `sa-runtime --build <id>`.",
    }))
}

fn node_json(node: &Node, include_geometry: bool) -> Value {
    let mut value = json!({
        "id": node.id,
        "name": node.name,
        "position": node.transform.position,
        "rotation": node.transform.rotation,
        "scale": node.transform.scale,
    });
    match &node.asset {
        Some(asset) => value["asset"] = json!(asset.to_string()),
        None => value["group"] = json!(true),
    }
    if let Some(parent) = node.parent {
        value["parent"] = json!(parent);
    }
    if let Some(terrain) = &node.terrain {
        value["terrain"] = json!({
            "size": terrain.size, "cells": terrain.cells,
            "min_height": terrain.heights.iter().copied().fold(f32::INFINITY, f32::min),
            "max_height": terrain.heights.iter().copied().fold(f32::NEG_INFINITY, f32::max),
            "painted_squares": terrain.paint.iter().filter(|m| **m != 0).count()
        });
        if include_geometry {
            value["terrain"]["heights"] = json!(terrain.heights);
            value["terrain"]["paint"] = json!(terrain.paint);
        }
    }
    if let Some(road) = &node.road {
        value["road"] =
            json!({ "points": road.points, "width": road.width, "closed": road.closed });
    }
    for (key, on, default) in [
        ("visible", node.visible, true),
        ("collision", node.collision, true),
        ("locked", node.locked, false),
    ] {
        if on != default {
            value[key] = json!(on);
        }
    }
    value
}

fn get_world(server: &Server, args: &Value) -> Result<Value> {
    let (project, doc) = open(server, args)?;
    let offset = args["offset"].as_u64().unwrap_or(0) as usize;
    let limit = args["limit"].as_u64().unwrap_or(300).clamp(1, 2000) as usize;
    let nodes: Vec<Value> = doc
        .layout
        .nodes
        .iter()
        .skip(offset)
        .take(limit)
        .map(|node| node_json(node, args["include_geometry"].as_bool() == Some(true)))
        .collect();
    Ok(json!({
        "id": project.id,
        "name": doc.info.name,
        "description": doc.info.description,
        "spawn": doc.info.spawn,
        "total_nodes": doc.layout.nodes.len(),
        "offset": offset,
        "nodes": nodes,
    }))
}

fn catalog(server: &Server, world: Option<&(project::Project, Document)>) -> Result<Catalog> {
    let dir = server.content_dir()?;
    let providers: Vec<Box<dyn AssetProvider>> = match world {
        Some((project, _)) => {
            Catalog::providers_for(&project.folder, &project.id, &[dir.to_path_buf()])
        }
        None => {
            let mut providers: Vec<Box<dyn AssetProvider>> = vec![Box::new(Builtins)];
            for (folder, manifest) in content_pack::list(dir) {
                providers.push(Box::new(Folder {
                    root: folder,
                    pack_id: Some(manifest.id.clone()),
                    source: manifest.name.clone(),
                }));
            }
            providers
        }
    };
    Ok(Catalog::scan(&providers))
}

fn list_assets(server: &Server, args: &Value) -> Result<Value> {
    let world = match args["world"].as_str() {
        Some(_) => Some(open(server, args)?),
        None => None,
    };
    let catalog = catalog(server, world.as_ref())?;
    let search = args["search"].as_str().unwrap_or_default();
    let category = args["category"].as_str();
    let assets: Vec<Value> = catalog
        .search(search, category)
        .filter(|e| e.status == AssetStatus::Ready)
        .take(500)
        .map(|e| {
            json!({
                "asset": e.reference.to_string(),
                "label": e.label,
                "category": e.category,
                "source": e.source,
            })
        })
        .collect();
    Ok(json!({ "categories": catalog.categories(), "assets": assets }))
}

fn apply(doc: &mut Document, command: Command) -> Result<()> {
    command.apply(doc)
}

/// A group's id from an id or a name; a new group is made for a new name.
fn group_for(doc: &mut Document, group: &Value) -> Result<Option<NodeId>> {
    match group {
        Value::Null => Ok(None),
        Value::Number(n) => {
            let id = n.as_u64().context("group ids are whole numbers")?;
            ensure!(
                doc.layout.node(id).is_some_and(Node::is_group),
                "{id} is not a group"
            );
            Ok(Some(id))
        }
        Value::String(name) => {
            let name = name.trim();
            ensure!(!name.is_empty(), "a group name cannot be empty");
            if let Some(node) = doc
                .layout
                .nodes
                .iter()
                .find(|n| n.is_group() && n.name == name)
            {
                return Ok(Some(node.id));
            }
            let id = doc.layout.allocate_id();
            let node = Node::group(id, ops::unique_name(doc, name));
            apply(doc, Command::Insert(vec![(doc.layout.nodes.len(), node)]))?;
            Ok(Some(id))
        }
        _ => bail!("group must be a group id or a name"),
    }
}

fn place_objects(server: &Server, args: &Value) -> Result<Value> {
    let world = open(server, args)?;
    let catalog = catalog(server, Some(&world))?;
    let (project, mut doc) = world;
    let objects = args["objects"]
        .as_array()
        .filter(|a| !a.is_empty())
        .context("objects must be a list of objects to place")?;
    ensure!(
        objects.len() <= MAX_PER_CALL,
        "place at most {MAX_PER_CALL} objects per call"
    );
    let mut placed = Vec::new();
    for (index, object) in objects.iter().enumerate() {
        let at = || format!("object {index}");
        let asset = AssetRef::parse(text(object, "asset").with_context(at)?).with_context(at)?;
        match catalog.find(&asset) {
            Some(entry) if entry.status == AssetStatus::Ready => {}
            _ => bail!("{}: there is no asset {asset}; call list_assets", at()),
        }
        let transform = Transform {
            position: vec3(&object["position"], "position")
                .with_context(at)?
                .with_context(|| format!("{}: position is required", at()))?,
            rotation: vec3(&object["rotation"], "rotation")
                .with_context(at)?
                .unwrap_or([0.0; 3]),
            scale: vec3(&object["scale"], "scale")
                .with_context(at)?
                .unwrap_or([1.0; 3]),
        };
        ensure!(
            transform.is_valid(),
            "{}: position must be within 20 km of the origin and scale between 0.001 and 1000",
            at()
        );
        let name = match object["name"].as_str().map(str::trim) {
            Some(name) if !name.is_empty() => name.to_owned(),
            _ => catalog
                .find(&asset)
                .map_or_else(|| asset.to_string(), |e| e.label.clone()),
        };
        let parent = group_for(&mut doc, &object["group"]).with_context(at)?;
        let (command, id) = ops::place(&mut doc, asset, &name, transform, parent)?;
        apply(&mut doc, command)?;
        placed.push(json!({ "id": id, "name": doc.layout.node(id).map(|n| n.name.clone()) }));
    }
    save(&project, &doc)?;
    Ok(json!({ "world": project.id, "placed": placed, "total_nodes": doc.layout.nodes.len() }))
}

fn update_objects(server: &Server, args: &Value) -> Result<Value> {
    let (project, mut doc) = open(server, args)?;
    let changes = args["changes"]
        .as_array()
        .filter(|a| !a.is_empty())
        .context("changes must be a list")?;
    ensure!(
        changes.len() <= MAX_PER_CALL,
        "change at most {MAX_PER_CALL} objects per call"
    );
    for change in changes {
        let id = change["id"].as_u64().context("each change needs an id")?;
        ensure!(
            doc.layout.node(id).is_some(),
            "no object {id}; call get_world"
        );
        let position = vec3(&change["position"], "position")?;
        let rotation = vec3(&change["rotation"], "rotation")?;
        let scale = vec3(&change["scale"], "scale")?;
        let name = match change["name"].as_str() {
            Some(name) => {
                let name = name.trim();
                ensure!(
                    !name.is_empty() && name.len() <= 256,
                    "{id}: names are 1-256 characters"
                );
                Some(name.to_owned())
            }
            None => None,
        };
        let flag = |key: &str| change[key].as_bool();
        let (visible, collision, locked) = (flag("visible"), flag("collision"), flag("locked"));
        let command = ops::modify(&doc, "Edit", &[id], |node| {
            if let Some(p) = position {
                node.transform.position = p;
            }
            if let Some(r) = rotation {
                node.transform.rotation = r;
            }
            if let Some(s) = scale {
                node.transform.scale = s;
            }
            if let Some(name) = &name {
                node.name = name.clone();
            }
            if let Some(v) = visible {
                node.visible = v;
            }
            if let Some(c) = collision {
                node.collision = c;
            }
            if let Some(l) = locked {
                node.locked = l;
            }
        })?;
        apply(&mut doc, command)?;
        ensure!(
            doc.layout.node(id).is_some_and(|n| n.transform.is_valid()),
            "{id}: position must be within 20 km of the origin and scale between 0.001 and 1000"
        );
    }
    save(&project, &doc)?;
    Ok(json!({ "world": project.id, "changed": changes.len() }))
}

fn delete_objects(server: &Server, args: &Value) -> Result<Value> {
    let (project, mut doc) = open(server, args)?;
    let ids: Vec<NodeId> = args["ids"]
        .as_array()
        .context("ids must be a list of object ids")?
        .iter()
        .map(|v| v.as_u64().context("ids are whole numbers"))
        .collect::<Result<_>>()?;
    ensure!(
        !ids.is_empty() && ids.len() <= MAX_PER_CALL,
        "delete 1-{MAX_PER_CALL} ids per call"
    );
    for id in &ids {
        ensure!(
            doc.layout.node(*id).is_some(),
            "no object {id}; call get_world"
        );
    }
    let before = doc.layout.nodes.len();
    let command = ops::delete(&doc, &ids)?;
    apply(&mut doc, command)?;
    save(&project, &doc)?;
    Ok(json!({ "world": project.id, "deleted": before - doc.layout.nodes.len() }))
}

fn point_list(value: &Value, key: &str) -> Result<Vec<[f32; 3]>> {
    let points = value
        .as_array()
        .context(format!("{key} must be a list of [x, y, z] points"))?;
    ensure!(
        (2..=Road::MAX_POINTS).contains(&points.len()),
        "{key} must contain 2-{} points",
        Road::MAX_POINTS
    );
    points
        .iter()
        .enumerate()
        .map(|(i, point)| vec3(point, &format!("{key}[{i}]"))?.context("each point is required"))
        .collect()
}

fn sculpt_terrain(server: &Server, args: &Value) -> Result<Value> {
    let (project, doc) = open(server, args)?;
    let id = args["id"].as_u64().context("id is required")?;
    let brush = text(args, "brush")?;
    let center = args["center"]
        .as_array()
        .filter(|v| v.len() == 2)
        .context("center must be [x, y]")?;
    let x = center[0].as_f64().context("center x must be a number")? as f32;
    let y = center[1].as_f64().context("center y must be a number")? as f32;
    ensure!(x.is_finite() && y.is_finite(), "center must be finite");
    let radius = args["radius"].as_f64().context("radius is required")? as f32;
    let strength = args["strength"].as_f64().context("strength is required")? as f32;
    ensure!(
        radius.is_finite() && (0.1..=1024.0).contains(&radius),
        "radius must be 0.1-1024 metres"
    );
    ensure!(strength.is_finite(), "strength must be finite");
    let target = args["target_height"]
        .as_f64()
        .map(|v| v as f32)
        .unwrap_or(0.0);
    ensure!(
        target.is_finite() && target.abs() <= sa_scene::world_layout::Terrain::MAX_HEIGHT,
        "target_height must be within +/-200 metres"
    );
    let terrain_node = doc
        .layout
        .node(id)
        .context(format!("no node {id}; call get_world"))?;
    let terrain = terrain_node
        .terrain
        .as_ref()
        .context(format!("node {id} is not a terrain"))?;
    ensure!(
        terrain.is_valid(),
        "terrain {id} is invalid; refusing to edit it"
    );
    match brush {
        "raise" | "lower" => ensure!(
            (0.0..=200.0).contains(&strength),
            "raise/lower strength must be 0-200 metres"
        ),
        "flatten" | "smooth" => ensure!(
            (0.0..=1.0).contains(&strength),
            "flatten/smooth strength must be 0-1"
        ),
        _ => bail!("brush must be raise, lower, flatten or smooth"),
    }
    let command = ops::modify(&doc, "Sculpt terrain", &[id], |node| {
        if let Some(terrain) = &mut node.terrain {
            let center = glam::Vec2::new(x, y);
            match brush {
                "raise" => {
                    sa_scene::terrain::raise(terrain, center, radius, strength);
                }
                "lower" => {
                    sa_scene::terrain::raise(terrain, center, radius, -strength);
                }
                "flatten" => {
                    sa_scene::terrain::flatten(terrain, center, radius, target, strength);
                }
                "smooth" => {
                    sa_scene::terrain::smooth(terrain, center, radius, strength);
                }
                _ => unreachable!(),
            }
        }
    })?;
    let mut changed = doc.clone();
    apply(&mut changed, command)?;
    let updated = changed
        .layout
        .node(id)
        .and_then(|n| n.terrain.as_ref())
        .context("terrain edit did not produce terrain data")?;
    ensure!(
        updated.is_valid(),
        "sculpting produced invalid terrain; nothing saved"
    );
    let min = updated
        .heights
        .iter()
        .copied()
        .fold(f32::INFINITY, f32::min);
    let max = updated
        .heights
        .iter()
        .copied()
        .fold(f32::NEG_INFINITY, f32::max);
    let center_height = updated.height_at(x, y);
    save(&project, &changed)?;
    Ok(
        json!({ "world": project.id, "id": id, "brush": brush, "min_height": min, "max_height": max, "center_height": center_height }),
    )
}

/// Import a complete height grid. Samples are row-major: west-to-east, then south-to-north.
fn set_terrain_heightmap(server: &Server, args: &Value) -> Result<Value> {
    let (project, doc) = open(server, args)?;
    let id = args["id"].as_u64().context("id is required")?;
    let node = doc
        .layout
        .node(id)
        .context(format!("no node {id}; call get_world"))?;
    let current = node
        .terrain
        .as_ref()
        .context(format!("node {id} is not a terrain"))?;
    let heights: Vec<f32> = args["heights"]
        .as_array()
        .context("heights must be an array")?
        .iter()
        .enumerate()
        .map(|(i, v)| {
            let n = v
                .as_f64()
                .with_context(|| format!("height sample {i} must be a number"))?
                as f32;
            ensure!(
                n.is_finite() && n.abs() <= sa_scene::world_layout::Terrain::MAX_HEIGHT,
                "height sample {i} must be within +/-200 metres"
            );
            Ok(n)
        })
        .collect::<Result<_>>()?;
    let expected = (usize::from(current.cells) + 1).pow(2);
    ensure!(
        heights.len() == expected,
        "terrain has {} cells per side and needs exactly {expected} height samples, got {}",
        current.cells,
        heights.len()
    );
    let paint = if args["paint"].is_null() {
        None
    } else {
        let values: Vec<u8> = args["paint"]
            .as_array()
            .context("paint must be an array")?
            .iter()
            .enumerate()
            .map(|(i, v)| {
                let n = v
                    .as_u64()
                    .with_context(|| format!("paint sample {i} must be an integer"))?;
                ensure!(n <= 5 || n == 255, "paint sample {i} must be 0-5 or 255");
                Ok(n as u8)
            })
            .collect::<Result<_>>()?;
        ensure!(
            values.len() == usize::from(current.cells).pow(2),
            "paint needs exactly {} samples",
            usize::from(current.cells).pow(2)
        );
        Some(values)
    };
    let command = ops::modify(&doc, "Import terrain heightmap", &[id], |node| {
        if let Some(terrain) = &mut node.terrain {
            terrain.heights = heights.clone();
            if let Some(paint) = &paint {
                terrain.paint = paint.clone();
            }
        }
    })?;
    let mut changed = doc.clone();
    apply(&mut changed, command)?;
    let updated = changed
        .layout
        .node(id)
        .and_then(|n| n.terrain.as_ref())
        .context("terrain vanished")?;
    ensure!(
        updated.is_valid(),
        "heightmap failed SARE terrain validation; nothing saved"
    );
    let min = updated
        .heights
        .iter()
        .copied()
        .fold(f32::INFINITY, f32::min);
    let max = updated
        .heights
        .iter()
        .copied()
        .fold(f32::NEG_INFINITY, f32::max);
    save(&project, &changed)?;
    Ok(
        json!({ "world": project.id, "id": id, "samples": heights.len(), "min_height": min, "max_height": max, "painted": updated.paint.len() }),
    )
}

fn create_road(server: &Server, args: &Value) -> Result<Value> {
    let (project, mut doc) = open(server, args)?;
    let name = text(args, "name")?.trim();
    ensure!(
        name.len() <= 128,
        "road name is too long (128 characters at most)"
    );
    let points = point_list(&args["points"], "points")?;
    let width = args["width"].as_f64().context("width is required")? as f32;
    let closed = if args["closed"].is_null() {
        false
    } else {
        args["closed"]
            .as_bool()
            .context("closed must be a boolean")?
    };
    let position = vec3(&args["position"], "position")?.unwrap_or([0.0; 3]);
    let transform = Transform::at(position);
    ensure!(transform.is_valid(), "road position is outside the world");
    let road = Road {
        points,
        width,
        closed,
        extra: Default::default(),
    };
    ensure!(
        road.is_valid(),
        "road geometry is invalid: use 2-256 distinct points, width 1-40 m and points within 2 km"
    );
    let parent = group_for(&mut doc, &args["group"])?;
    let (command, id) = ops::place(
        &mut doc,
        AssetRef::Builtin("spline-road".into()),
        name,
        transform,
        parent,
    )?;
    apply(&mut doc, command)?;
    let command = ops::modify(&doc, "Shape road", &[id], |node| {
        node.road = Some(road.clone())
    })?;
    apply(&mut doc, command)?;
    save(&project, &doc)?;
    Ok(
        json!({ "world": project.id, "id": id, "name": doc.layout.node(id).map(|n| &n.name), "road": road }),
    )
}

fn update_road(server: &Server, args: &Value) -> Result<Value> {
    let (project, doc) = open(server, args)?;
    let id = args["id"].as_u64().context("id is required")?;
    let node = doc
        .layout
        .node(id)
        .context(format!("no node {id}; call get_world"))?;
    let current = node
        .road
        .as_ref()
        .context(format!("node {id} is not a spline road"))?;
    let points = if args["points"].is_null() {
        current.points.clone()
    } else {
        point_list(&args["points"], "points")?
    };
    let width = if args["width"].is_null() {
        current.width
    } else {
        args["width"].as_f64().context("width must be a number")? as f32
    };
    let closed = if args["closed"].is_null() {
        current.closed
    } else {
        args["closed"]
            .as_bool()
            .context("closed must be a boolean")?
    };
    let road = Road {
        points,
        width,
        closed,
        extra: current.extra.clone(),
    };
    ensure!(
        road.is_valid(),
        "road geometry is invalid: use 2-256 distinct points, width 1-40 m and points within 2 km"
    );
    let command = ops::modify(&doc, "Edit road", &[id], |node| {
        node.road = Some(road.clone())
    })?;
    let mut changed = doc.clone();
    apply(&mut changed, command)?;
    save(&project, &changed)?;
    Ok(json!({ "world": project.id, "id": id, "road": road }))
}

fn set_spawn(server: &Server, args: &Value) -> Result<Value> {
    let (project, mut doc) = open(server, args)?;
    let position = vec3(&args["position"], "position")?.context("position is required")?;
    ensure!(
        Transform::at(position).is_valid(),
        "the spawn must be within 20 km of the origin"
    );
    doc.info.spawn = position;
    save(&project, &doc)?;
    Ok(json!({ "world": project.id, "spawn": position }))
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("sare-mcp-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }
    fn run(server: &Server, name: &str, args: Value) -> Result<Value> {
        let tool = tools().into_iter().find(|t| t.name == name).unwrap();
        (tool.run)(server, &args)
    }

    #[test]
    fn build_a_world_that_opens_in_build_mode() {
        let dir = temp("worlds");
        let server = Server {
            content: Some(dir.clone()),
            resources: None,
        };
        let made = run(&server, "create_world", json!({ "name": "Race Track" })).unwrap();
        assert_eq!(made["id"], "race-track");
        let again = run(&server, "create_world", json!({ "name": "Race Track" })).unwrap();
        assert_eq!(again["id"], "race-track-2", "never overwrites a world");
        let assets = run(&server, "list_assets", json!({ "search": "house" })).unwrap();
        assert!(assets["assets"]
            .as_array()
            .unwrap()
            .iter()
            .any(|a| a["asset"] == "builtin:house"));

        let placed = run(
            &server,
            "place_objects",
            json!({ "world": "race-track", "objects": [
                { "asset": "builtin:house", "position": [10, 5, 0], "rotation": [0, 0, 90], "group": "Town" },
                { "asset": "builtin:tree", "name": "Oak", "position": [14, 5, 0], "group": "Town" },
                { "asset": "builtin:road", "position": [0, 20, 0], "scale": [1, 2, 1] },
            ]}),
        )
        .unwrap();
        let ids: Vec<u64> = placed["placed"]
            .as_array()
            .unwrap()
            .iter()
            .map(|p| p["id"].as_u64().unwrap())
            .collect();
        assert_eq!(ids.len(), 3);

        // All or nothing: an unknown asset places nothing.
        let error = run(
            &server,
            "place_objects",
            json!({ "world": "race-track", "objects": [
                { "asset": "builtin:crate", "position": [0, 0, 0] },
                { "asset": "builtin:spaceship", "position": [0, 0, 0] },
            ]}),
        )
        .unwrap_err();
        assert!(format!("{error:#}").contains("list_assets"));
        let bad = run(
            &server,
            "place_objects",
            json!({ "world": "race-track", "objects": [{ "asset": "builtin:crate", "position": [1e9, 0, 0] }]}),
        );
        assert!(bad.is_err());

        run(
            &server,
            "update_objects",
            json!({ "world": "race-track", "changes": [{ "id": ids[1], "position": [20, 5, 0], "collision": false }]}),
        )
        .unwrap();
        run(
            &server,
            "set_spawn",
            json!({ "world": "race-track", "position": [0, -5, 1] }),
        )
        .unwrap();
        run(
            &server,
            "delete_objects",
            json!({ "world": "race-track", "ids": [ids[2]] }),
        )
        .unwrap();

        // The saved world is what Build Mode opens.
        let (_, doc) = project::Project::open(&dir.join("race-track")).unwrap();
        doc.layout.validate().unwrap();
        assert_eq!(doc.info.spawn, [0.0, -5.0, 1.0]);
        let oak = doc.layout.node(ids[1]).unwrap();
        assert_eq!(
            (oak.name.as_str(), oak.transform.position, oak.collision),
            ("Oak", [20.0, 5.0, 0.0], false)
        );
        let town = doc.layout.node(oak.parent.unwrap()).unwrap();
        assert!(town.is_group() && town.name == "Town");
        assert_eq!(
            doc.layout.node(ids[0]).unwrap().parent,
            oak.parent,
            "same group"
        );
        assert!(doc.layout.node(ids[2]).is_none());
        // ground + group + house + oak
        assert_eq!(doc.layout.nodes.len(), 4);

        let world = run(&server, "get_world", json!({ "world": "race-track" })).unwrap();
        assert_eq!(world["total_nodes"], 4);
        let listed = run(&server, "list_worlds", json!({})).unwrap();
        assert_eq!(listed["worlds"].as_array().unwrap().len(), 2);
        assert!(run(&server, "get_world", json!({ "world": "nope" })).is_err());
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn ai_can_sculpt_native_terrain_and_shape_spline_roads() {
        let dir = temp("terrain-road");
        let server = Server {
            content: Some(dir.clone()),
            resources: None,
        };
        let made = run(&server, "create_world", json!({ "name": "AI Landscape" })).unwrap();
        let world = made["id"].as_str().unwrap();
        run(&server, "place_objects", json!({
            "world": world,
            "objects": [{ "asset": "builtin:terrain", "name": "Main Terrain", "position": [0, 0, 0] }]
        })).unwrap();
        let before = run(&server, "get_world", json!({ "world": world })).unwrap();
        let terrain_id = before["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| !n["terrain"].is_null())
            .unwrap()["id"]
            .as_u64()
            .unwrap();
        let sculpted = run(
            &server,
            "sculpt_terrain",
            json!({
                "world": world, "id": terrain_id, "brush": "raise",
                "center": [0, 0], "radius": 12, "strength": 8
            }),
        )
        .unwrap();
        assert!(sculpted["max_height"].as_f64().unwrap() > 7.9);
        let geometry = run(
            &server,
            "get_world",
            json!({ "world": world, "include_geometry": true }),
        )
        .unwrap();
        let samples = geometry["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["id"] == terrain_id)
            .unwrap()["terrain"]["heights"]
            .as_array()
            .unwrap()
            .len();
        let imported = run(
            &server,
            "set_terrain_heightmap",
            json!({
                "world": world, "id": terrain_id, "heights": vec![3.0; samples]
            }),
        )
        .unwrap();
        assert_eq!(imported["max_height"], 3.0);
        let road = run(
            &server,
            "create_road",
            json!({
                "world": world, "name": "Coastal Road", "width": 7,
                "points": [[-20, 0, 0], [0, 8, 1], [20, 0, 0]]
            }),
        )
        .unwrap();
        let road_id = road["id"].as_u64().unwrap();
        assert_eq!(road["road"]["points"].as_array().unwrap().len(), 3);
        run(
            &server,
            "update_road",
            json!({
                "world": world, "id": road_id, "width": 9,
                "points": [[-20, 0, 0], [0, 12, 2], [20, 0, 0]]
            }),
        )
        .unwrap();
        let after = run(&server, "get_world", json!({ "world": world })).unwrap();
        let road_node = after["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .find(|n| n["id"] == road_id)
            .unwrap();
        assert_eq!(road_node["road"]["width"].as_f64(), Some(9.0));
        assert_eq!(road_node["road"]["points"][1][1].as_f64(), Some(12.0));
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
