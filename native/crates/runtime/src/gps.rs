//! The GPS line to the waypoint or a script's route blip (`SetBlipRoute`),
//! along the original car paths. A SARE world has none: there it follows the
//! streets a script gives (`SetStreetNames`) and the roads drawn in SARE
//! Studio. Without any road it is a straight line.
use sa_lua::client::Street;
use sa_scene::{content_pack::ANCHOR, roads::RoadGraph, world_layout::Layout};
use std::{
    rc::Rc,
    time::{Duration, Instant},
};

/// Further than this from the line counts as a wrong turn.
const OFF_ROUTE: f32 = 35.0;
/// Shortest wait between two searches.
const RECHECK: Duration = Duration::from_millis(750);

/// The roads of a SARE world.
#[derive(Default)]
pub struct WorldRoads {
    /// The middle lines of the roads drawn in Studio.
    drawn: Vec<Vec<[f32; 3]>>,
    streets: Option<Rc<Vec<Street>>>,
    graph: Option<RoadGraph>,
}
impl WorldRoads {
    /// The roads of a layout that is played (its groups resolved).
    pub fn of(layout: &Layout) -> Self {
        /// Points this many metres apart follow a bend well enough.
        const STEP: usize = 5;
        let line = |node: &sa_scene::world_layout::Node| {
            let curve = node.road.as_ref().filter(|_| node.visible)?.curve();
            let (turn, last) = (node.transform.rotation_quat(), curve.len().checked_sub(1)?);
            let corners = curve.iter().enumerate();
            let corners = corners.filter(|(i, _)| i % STEP == 0 || *i == last);
            let place = |p: glam::Vec3| {
                let [x, y, z] = (turn * (p * glam::Vec3::from(node.transform.scale))
                    + glam::Vec3::from(node.transform.position))
                .to_array();
                [ANCHOR[0] + x, ANCHOR[1] + y, z]
            };
            Some(corners.map(|(_, p)| place(*p)).collect())
        };
        let mut roads = Self {
            drawn: layout.nodes.iter().filter_map(line).collect(),
            ..Self::default()
        };
        roads.build();
        roads
    }
    /// Take the streets scripts give now. True when the roads changed.
    pub fn set_streets(&mut self, streets: Option<Rc<Vec<Street>>>) -> bool {
        let same = match (&self.streets, &streets) {
            (Some(old), Some(new)) => Rc::ptr_eq(old, new),
            (old, new) => old.is_none() && new.is_none(),
        };
        if !same {
            self.streets = streets;
            self.build();
        }
        !same
    }
    fn build(&mut self) {
        let streets = self.streets.iter().flat_map(|all| all.iter());
        // Streets have no heights, so they do not meet the drawn roads of a
        // hilly world. A script that names streets gives the whole town.
        let named: Vec<_> = streets
            .map(|(_, line)| line.iter().map(|&[x, y]| [x, y, 0.0]).collect())
            .collect();
        let graph = RoadGraph::from_lines(if named.is_empty() {
            &self.drawn
        } else {
            &named
        });
        self.graph = Some(graph).filter(|graph| !graph.is_empty());
    }
    pub fn graph(&self) -> Option<&RoadGraph> {
        self.graph.as_ref()
    }
}

#[derive(Default)]
pub struct Gps {
    target: Option<[f32; 2]>,
    path: Vec<[f32; 2]>,
    searched: Option<Instant>,
}

fn distance(a: [f32; 2], b: [f32; 2]) -> f32 {
    (a[0] - b[0]).hypot(a[1] - b[1])
}
/// Distance from `p` to the segment `a`-`b`.
fn to_segment(p: [f32; 2], a: [f32; 2], b: [f32; 2]) -> f32 {
    let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
    let length = dx * dx + dy * dy;
    let t = if length > 0.0 {
        (((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length).clamp(0.0, 1.0)
    } else {
        0.0
    };
    distance(p, [a[0] + dx * t, a[1] + dy * t])
}

impl Gps {
    /// Follow the player at `at` towards `target` (SA world x, y).
    pub fn update(&mut self, roads: Option<&RoadGraph>, at: [f32; 2], target: Option<[f32; 2]>) {
        let Some(target) = target else {
            *self = Self::default();
            return;
        };
        let moved = self.target.is_none_or(|old| distance(old, target) > 1.0);
        if !moved {
            self.trim(at);
        }
        let lost = self.path.is_empty() || self.off_route(at);
        let waited = self.searched.is_none_or(|t| t.elapsed() >= RECHECK);
        if moved || (lost && waited) {
            self.target = Some(target);
            self.searched = Some(Instant::now());
            self.path = roads
                .and_then(|roads| roads.route(at, target))
                .unwrap_or_default();
            self.trim(at);
        }
    }
    /// Drop the part of the route already driven past.
    fn trim(&mut self, at: [f32; 2]) {
        let ahead = self.path.len().min(40);
        if ahead < 2 {
            return;
        }
        let nearest = (0..ahead - 1)
            .min_by(|&a, &b| {
                to_segment(at, self.path[a], self.path[a + 1]).total_cmp(&to_segment(
                    at,
                    self.path[b],
                    self.path[b + 1],
                ))
            })
            .unwrap_or(0);
        self.path.drain(..nearest);
        // Past the first point of the nearest segment: start at the next.
        if self.path.len() >= 2
            && distance(at, self.path[1]) < distance(self.path[0], self.path[1])
            && distance(at, self.path[0]) > 1.0
        {
            self.path.remove(0);
        }
    }
    fn off_route(&self, at: [f32; 2]) -> bool {
        let first = self
            .path
            .first()
            .map_or(f32::INFINITY, |&p| distance(at, p));
        let along = self
            .path
            .windows(2)
            .take(40)
            .map(|w| to_segment(at, w[0], w[1]))
            .fold(first, f32::min);
        along > OFF_ROUTE
    }
    /// The line to draw, from the player to the target.
    pub fn line(&self, at: [f32; 2]) -> Vec<[f32; 2]> {
        let Some(target) = self.target else {
            return Vec::new();
        };
        let mut line = Vec::with_capacity(self.path.len() + 2);
        line.push(at);
        line.extend(&self.path);
        line.push(target);
        line
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn without_roads_the_line_is_straight_and_clears_with_the_target() {
        let mut gps = Gps::default();
        gps.update(None, [0.0, 0.0], Some([100.0, 50.0]));
        assert_eq!(gps.line([1.0, 1.0]), vec![[1.0, 1.0], [100.0, 50.0]]);
        gps.update(None, [0.0, 0.0], None);
        assert!(gps.line([0.0, 0.0]).is_empty());
    }

    #[test]
    fn it_follows_the_streets_of_a_script_and_the_roads_of_studio() {
        let layout: Layout = serde_json::from_value(serde_json::json!({
            "format": "sare-world-layout", "version": 1, "next_id": 3, "nodes": [
                { "id": 1, "name": "Road", "transform": { "position": [10.0, 0.0, 5.0],
                    "rotation": [0.0, 0.0, 90.0], "scale": [2.0, 2.0, 1.0] },
                  "road": { "points": [[0.0, 0.0, 0.0], [50.0, 0.0, 0.0]], "width": 8.0 } },
                { "id": 2, "name": "Across", "transform": { "position": [10.0, 100.0, 5.0] },
                  "road": { "points": [[0.0, 0.0, 0.0], [80.0, 0.0, 0.0]], "width": 8.0 } }
            ]
        }))
        .unwrap();
        let mut roads = WorldRoads::of(&layout);
        let at = |x: f32, y: f32| [ANCHOR[0] + x, ANCHOR[1] + y];
        let passes = |gps: &Gps, to: [f32; 2]| gps.path.iter().any(|p| distance(*p, to) < 0.5);
        let mut gps = Gps::default();
        gps.update(roads.graph(), at(10.0, 0.0), Some(at(90.0, 100.0)));
        // North along the turned and scaled road, then east.
        assert!(gps.path.len() > 10 && passes(&gps, at(10.0, 100.0)));
        // The streets of a script come instead, and go with it.
        let streets = Rc::new(vec![(
            "Bay Street".to_string(),
            vec![at(10.0, 0.0), at(90.0, 0.0), at(90.0, 100.0)],
        )]);
        assert!(roads.set_streets(Some(streets.clone())));
        assert!(!roads.set_streets(Some(streets)));
        gps = Gps::default();
        gps.update(roads.graph(), at(10.0, 0.0), Some(at(90.0, 100.0)));
        assert!(passes(&gps, at(90.0, 0.0)));
        assert!(roads.set_streets(None) && roads.graph().is_some());
        assert!(WorldRoads::of(&Layout::default()).graph().is_none());
    }

    #[test]
    fn trimming_drops_the_driven_part_and_wrong_turns_are_noticed() {
        let mut gps = Gps {
            target: Some([300.0, 0.0]),
            path: vec![[0.0, 0.0], [100.0, 0.0], [200.0, 0.0], [300.0, 0.0]],
            searched: Some(Instant::now()),
        };
        gps.trim([150.0, 2.0]);
        assert_eq!(gps.path, vec![[200.0, 0.0], [300.0, 0.0]]);
        assert!(!gps.off_route([180.0, 10.0]));
        assert!(gps.off_route([180.0, 80.0]));
        // A wrong turn searches again (here without roads: a straight line).
        gps.searched = None;
        gps.update(None, [180.0, 80.0], Some([300.0, 0.0]));
        assert!(gps.path.is_empty());
        assert_eq!(gps.line([180.0, 80.0]).len(), 2);
    }
}
