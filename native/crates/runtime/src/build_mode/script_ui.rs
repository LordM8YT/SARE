//! World scripts in SARE Studio: adding scripts from examples, the Explorer's
//! script rows, the Scripts page (every script in the world) and the
//! Scripts section of an object's Properties, with ready-made examples to
//! start from. Scripts are kept in the layout (see
//! `sa_scene::world_layout::Script`) and run when the world is played
//! (`sa_scene::world_scripts`).
use super::panels::{section, ERROR};
use super::BuildMode;
use crate::ui_theme::{MUTED, TEXT};
use egui::{RichText, Ui};
use sa_editor::history::Command;
use sa_scene::world_layout::{Layout, Node, NodeId, Script};

/// Where a script is: the world's own list, or an object's.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ScriptAt {
    World(usize),
    Object(NodeId, usize),
}
impl ScriptAt {
    fn of(owner: Option<NodeId>, index: usize) -> Self {
        match owner {
            None => Self::World(index),
            Some(id) => Self::Object(id, index),
        }
    }
}

/// A ready-made script to start from.
pub struct Example {
    pub name: &'static str,
    pub about: &'static str,
    pub javascript: bool,
    pub source: &'static str,
}

pub const EXAMPLES: &[Example] = &[
    Example {
        name: "Empty",
        about: "Runs when the world starts",
        javascript: false,
        source: "-- Runs once when the world starts. Open Help for what scripts can do.\nprint('Hello from ' .. script.name)\n",
    },
    Example {
        name: "Door that opens on E",
        about: "Give the object an Interaction behaviour: E opens it for 5 seconds",
        javascript: false,
        source: r#"-- Give this object an Interaction behaviour (Gameplay in its Properties).
-- Pressing E there opens it for a few seconds.
local door = script.object

door:on('use', function(player)
  door:hide()
  player:message('The door is open for 5 seconds')
  wait(5)
  door:show()
end)
"#,
    },
    Example {
        name: "Welcome message",
        about: "Greets every player who joins",
        javascript: false,
        source: r#"world.on('join', function(player)
  player:message('Welcome, ' .. player.name .. '!', 5)
end)
"#,
    },
    Example {
        name: "Blinking object",
        about: "Shows and hides this object every second",
        javascript: false,
        source: r#"local light = script.object

every(1, function()
  light:toggle()
end)
"#,
    },
    Example {
        name: "Zone messages",
        about: "Give the object a Trigger zone: tells players when they enter and leave",
        javascript: false,
        source: r#"-- Give this object a Trigger zone behaviour (Gameplay in its Properties).
script.object:on('enter', function(player)
  player:message('You entered ' .. script.object.name)
end)

script.object:on('leave', function(player)
  player:message('You left ' .. script.object.name)
end)
"#,
    },
    Example {
        name: "Lift",
        about: "Moves this object up and down; players standing on it ride along",
        javascript: false,
        source: r#"local lift = script.object
local bottom = lift.position

while true do
  lift:moveTo(bottom + vector(0, 0, 4), 3)
  wait(5)
  lift:moveTo(bottom, 3)
  wait(5)
end
"#,
    },
    Example {
        name: "Sliding door",
        about: "Give the object an Interaction behaviour: E slides it aside and back",
        javascript: false,
        source: r#"-- Give this object an Interaction behaviour (Gameplay in its Properties).
local door = script.object
local closed = door.position
local busy = false

door:on('use', function(player)
  if busy then return end
  busy = true
  door:moveTo(closed + vector(2.5, 0, 0), 1)
  wait(4)
  door:moveTo(closed, 1)
  wait(1)
  busy = false
end)
"#,
    },
    Example {
        name: "Spinner",
        about: "Turns this object round and round",
        javascript: false,
        source: r#"local spinner = script.object
local heading = spinner.heading

while true do
  heading = heading + 90
  spinner:turnTo(heading, 1)
  wait(1)
end
"#,
    },
    Example {
        name: "Traffic light",
        about: "Turns this object green, yellow and red in turn",
        javascript: false,
        source: r#"local light = script.object

while true do
  light.color = rgb(0.2, 1, 0.3)
  wait(6)
  light.color = rgb(1, 0.85, 0.1)
  wait(2)
  light.color = rgb(1, 0.15, 0.1)
  wait(6)
end
"#,
    },
    Example {
        name: "Crate dropper",
        about: "Give the object an Interaction behaviour: E drops a copy of it that falls away after 10 seconds",
        javascript: false,
        source: r#"-- Give this object an Interaction behaviour (Gameplay in its Properties).
local box = script.object

box:on('use', function(player)
  local copy = box:clone(box.position + vector(0, 0, 3))
  copy.color = rgb(math.random(), math.random(), math.random())
  copy:moveTo(box.position + vector(math.random(-4, 4), math.random(-4, 4), 0), 1)
  wait(10)
  if copy.exists then
    copy:destroy()
  end
end)
"#,
    },
    Example {
        name: "Race results",
        about: "Tells everyone each finish time of the world's checkpoint races",
        javascript: false,
        source: r#"local best = {}

world.on('finish', function(player, race, seconds)
  local text = string.format('%s finished %s in %.1f s', player.name, race, seconds)
  if not best[race] or seconds < best[race] then
    best[race] = seconds
    text = text .. ' - a new best!'
  end
  world.message(text, 6)
end)
"#,
    },
    Example {
        name: "Day and night switch",
        about: "Give the object an Interaction behaviour: E switches day and night",
        javascript: false,
        source: r#"local night = false

script.object:on('use', function(player)
  night = not night
  world.setHour(night and 22 or 12)
  world.message(player.name .. (night and ' turned on the night' or ' brought back the day'))
end)
"#,
    },
    Example {
        name: "Score counter",
        about: "Counts uses per player and shares the count with other scripts",
        javascript: false,
        source: r#"-- Give this object an Interaction behaviour. Each E is a point.
local points = {}

script.object:on('use', function(player)
  points[player.id] = (points[player.id] or 0) + 1
  player:hud('points', 'Points: ' .. points[player.id])
  world.emit('scored', player.name, points[player.id])
end)

-- Another script can listen: world.on('scored', function(name, points) ... end)
"#,
    },
    Example {
        name: "Empty (JavaScript)",
        about: "A JavaScript script: runs when the world starts",
        javascript: true,
        source: "// Runs once when the world starts. Open Help for what scripts can do.\nprint('Hello from ' + script.name);\n",
    },
    Example {
        name: "Door that opens on E (JavaScript)",
        about: "The door example in JavaScript: await wait() pauses",
        javascript: true,
        source: r#"// Give this object an Interaction behaviour (Gameplay in its Properties).
const door = script.object;

door.on('use', async (player) => {
  door.hide();
  player.message('The door is open for 5 seconds');
  await wait(5);
  door.show();
});
"#,
    },
];

/// Short help, shown in the editor.
pub fn script(layout: &Layout, at: ScriptAt) -> Option<&Script> {
    match at {
        ScriptAt::World(i) => layout.settings.scripts.get(i),
        ScriptAt::Object(id, i) => layout.node(id)?.scripts.get(i),
    }
}

/// A command changing the script list of `owner` (an object, or the world
/// for None), as one undo step.
fn change(
    build: &BuildMode,
    owner: Option<NodeId>,
    label: &str,
    edit: impl FnOnce(&mut Vec<Script>),
) -> Option<Command> {
    match owner {
        None => {
            let before = build.doc.layout.settings.clone();
            let mut after = before.clone();
            edit(&mut after.scripts);
            (after != before).then_some(Command::Settings { before, after })
        }
        Some(id) => {
            let before = build.doc.layout.node(id)?.clone();
            let mut after = before.clone();
            edit(&mut after.scripts);
            (after != before).then(|| Command::Modify {
                label: label.into(),
                changes: vec![(before, after)],
            })
        }
    }
}

fn total(build: &BuildMode) -> usize {
    build.doc.layout.all_scripts().len()
}

/// Add an example script to `owner` and open it.
pub fn add(build: &mut BuildMode, owner: Option<NodeId>, example: &Example) {
    if total(build) >= Script::MAX_SCRIPTS {
        build.error(format!(
            "A world can hold at most {} scripts",
            Script::MAX_SCRIPTS
        ));
        return;
    }
    let existing: Vec<String> = match owner {
        None => build.doc.layout.settings.scripts.iter(),
        Some(id) => match build.doc.layout.node(id) {
            Some(node) => node.scripts.iter(),
            None => return,
        },
    }
    .map(|s| s.name.clone())
    .collect();
    let base = if example.name.starts_with("Empty") {
        "Script"
    } else {
        example.name
    };
    let mut name = base.to_string();
    let mut n = 2;
    while existing.contains(&name) {
        name = format!("{base} {n}");
        n += 1;
    }
    let index = existing.len();
    let mut script = Script::new(name, example.source);
    if example.javascript {
        script.language = Script::JAVASCRIPT.into();
    }
    if let Some(command) = change(build, owner, "Add script", |list| list.push(script)) {
        build.execute(command);
        open(build, ScriptAt::of(owner, index));
    }
}

/// Open a script in VS Code (scripting happens there, see
/// `script_files`). A script without its file yet gets one (Save).
pub fn open(build: &mut BuildMode, at: ScriptAt) {
    if script(&build.doc.layout, at).is_some_and(|s| s.file.is_none()) {
        build.save();
    }
    let Some(file) = script(&build.doc.layout, at).and_then(|s| s.file.clone()) else {
        return;
    };
    super::script_files::open_in_vscode(build, Some(&file));
}

/// Rows of an object's scripts under it in the Explorer.
pub fn explorer_rows(build: &mut BuildMode, ui: &mut Ui, node: &Node, depth: usize) {
    for (i, script) in node.scripts.iter().enumerate() {
        let at = ScriptAt::Object(node.id, i);
        ui.horizontal(|ui| {
            ui.add_space(22.0 + depth as f32 * 14.0);
            let label =
                RichText::new(&script.name).color(if script.enabled { TEXT } else { MUTED });
            if ui
                .add(super::panels::entry(
                    false,
                    egui_phosphor::regular::FILE_CODE,
                    label,
                ))
                .on_hover_text("A script on this object: click to open it in VS Code")
                .clicked()
            {
                build.selection = vec![node.id];
                self::open(build, at);
            }
        });
    }
}

/// The scripts of one owner as rows with open, on/off and delete.
fn list(build: &mut BuildMode, ui: &mut Ui, owner: Option<NodeId>, locked: bool) {
    let scripts: Vec<Script> = match owner {
        None => build.doc.layout.settings.scripts.clone(),
        Some(id) => build
            .doc
            .layout
            .node(id)
            .map(|n| n.scripts.clone())
            .unwrap_or_default(),
    };
    let mut remove = None;
    let mut toggle = None;
    for (i, script) in scripts.iter().enumerate() {
        let at = ScriptAt::of(owner, i);
        ui.horizontal(|ui| {
            let mut on = script.enabled;
            if ui
                .add_enabled(!locked, egui::Checkbox::without_text(&mut on))
                .on_hover_text("Run this script")
                .changed()
            {
                toggle = Some((i, on));
            }
            let problem = checked(&script.name, &script.source, script.is_javascript());
            let mut text = RichText::new(&script.name);
            if problem.is_some() {
                text = text.color(ERROR);
            }
            let row = ui.add(super::panels::entry(
                false,
                egui_phosphor::regular::FILE_CODE,
                text,
            ));
            let hint = script.file.as_deref().map_or_else(
                || "Open this script in VS Code".to_string(),
                |f| format!("{f}: open it in VS Code"),
            );
            let row = match &problem {
                Some(p) => row.on_hover_text(p),
                None => row.on_hover_text(hint),
            };
            if row.clicked() {
                self::open(build, at);
            }
            ui.label(
                RichText::new(format!("{} lines", script.source.lines().count()))
                    .small()
                    .color(MUTED),
            );
            if ui
                .add_enabled(!locked, egui::Button::new("🗑").small())
                .on_hover_text("Delete this script")
                .clicked()
            {
                remove = Some(i);
            }
        });
    }
    if let Some((i, on)) = toggle {
        let label = if on {
            "Enable script"
        } else {
            "Disable script"
        };
        if let Some(command) = change(build, owner, label, |list| list[i].enabled = on) {
            build.execute(command);
        }
    }
    if let Some(i) = remove {
        if let Some(command) = change(build, owner, "Delete script", |list| {
            list.remove(i);
        }) {
            build.execute(command);
        }
    }
    ui.add_enabled_ui(!locked, |ui| {
        ui.menu_button("+ Add script", |ui| {
            for example in EXAMPLES {
                if ui
                    .button(example.name)
                    .on_hover_text(example.about)
                    .clicked()
                {
                    add(build, owner, example);
                    ui.close();
                }
            }
        })
        .response
        .on_hover_text("A script (Lua or JavaScript) that runs while the world is played");
    });
}

/// The Scripts section of an object's Properties.
pub fn object_section(build: &mut BuildMode, ui: &mut Ui, id: NodeId, node: &Node) {
    section(ui, "Scripts");
    let locked = build.doc.layout.effective_locked(id);
    list(build, ui, Some(id), locked);
    let mut scriptable = node.scriptable;
    if ui
        .add_enabled(
            !locked,
            egui::Checkbox::new(&mut scriptable, "Scripts can change it"),
        )
        .on_hover_text("Scripts may show or hide this object while the world is played. Objects with scripts of their own, or named in quotes in a script, can be changed anyway.")
        .changed()
    {
        super::panels::run(
            build,
            sa_editor::ops::modify(&build.doc, "Scripts can change it", &[id], |n| {
                n.scriptable = scriptable
            }),
        );
    }
}

/// The Explorer's Scripts page: the world's own scripts and every object's.
pub fn world_page(build: &mut BuildMode, ui: &mut Ui) {
    section(ui, "World scripts");
    ui.label(
        RichText::new("Scripts for the whole world, not one object. They run when the world is played: in Play (F5), from the launcher and on servers, once per instance.")
            .small()
            .color(MUTED),
    );
    list(build, ui, None, false);
    let objects: Vec<(NodeId, String, usize)> = build
        .doc
        .layout
        .nodes
        .iter()
        .filter(|n| !n.scripts.is_empty())
        .map(|n| (n.id, n.name.clone(), n.scripts.len()))
        .collect();
    section(ui, "Scripts on objects");
    if objects.is_empty() {
        ui.label(
            RichText::new("None yet. Select an object and use + Add script in its Properties.")
                .color(MUTED),
        );
    }
    for (id, name, count) in objects {
        ui.horizontal(|ui| {
            if ui.link(name).on_hover_text("Select the object").clicked() {
                build.selection = vec![id];
            }
            ui.label(
                RichText::new(format!(
                    "{count} script{}",
                    if count == 1 { "" } else { "s" }
                ))
                .color(MUTED),
            );
        });
    }
    ui.add_space(6.0);
    ui.label(
        RichText::new(format!(
            "{} of at most {} scripts. Errors and print() show in Output while playing.",
            total(build),
            Script::MAX_SCRIPTS
        ))
        .small()
        .color(MUTED),
    );
}

/// [`sa_lua::world::check`], remembered per text: lists redraw every frame.
/// Syntax problems in a script, in its language.
fn check(name: &str, source: &str, javascript: bool) -> Option<String> {
    if javascript {
        sa_lua::js::check(source).map(|p| format!("{name}: {p}"))
    } else {
        sa_lua::world::check(name, source)
    }
}

fn checked(name: &str, source: &str, javascript: bool) -> Option<String> {
    use std::collections::HashMap;
    use std::hash::{Hash, Hasher};
    thread_local! {
        static CHECKS: std::cell::RefCell<HashMap<u64, Option<String>>> = Default::default();
    }
    let mut hasher = std::collections::hash_map::DefaultHasher::new();
    (name, source, javascript).hash(&mut hasher);
    let key = hasher.finish();
    CHECKS.with(|checks| {
        let mut checks = checks.borrow_mut();
        if checks.len() > 512 {
            checks.clear();
        }
        checks
            .entry(key)
            .or_insert_with(|| check(name, source, javascript))
            .clone()
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_example_is_valid_lua() {
        for example in EXAMPLES {
            assert_eq!(
                check(example.name, example.source, example.javascript),
                None,
                "{}",
                example.name
            );
        }
    }
}
