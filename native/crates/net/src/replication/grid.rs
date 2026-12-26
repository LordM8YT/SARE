//! Spatial hash over the ground plane, one per routing bucket.
use std::collections::HashMap;

const CELL: f32 = 128.0;
pub type Cell = (u32, i32, i32);

#[derive(Default)]
pub struct Grid {
    cells: HashMap<Cell, Vec<u32>>,
}
impl Grid {
    pub fn cell(bucket: u32, at: [f32; 3]) -> Cell {
        // Float to int casts saturate, so any finite position has a cell.
        (
            bucket,
            (at[0] / CELL).floor() as i32,
            (at[2] / CELL).floor() as i32,
        )
    }
    pub fn insert(&mut self, cell: Cell, id: u32) {
        self.cells.entry(cell).or_default().push(id);
    }
    pub fn remove(&mut self, cell: Cell, id: u32) {
        if let Some(ids) = self.cells.get_mut(&cell) {
            if let Some(index) = ids.iter().position(|i| *i == id) {
                ids.swap_remove(index);
            }
            if ids.is_empty() {
                self.cells.remove(&cell);
            }
        }
    }
    /// Every ID in the cells touching the circle (a superset of the circle).
    pub fn near(&self, bucket: u32, at: [f32; 3], radius: f32, mut found: impl FnMut(u32)) {
        let low = Self::cell(bucket, [at[0] - radius, 0.0, at[2] - radius]);
        let high = Self::cell(bucket, [at[0] + radius, 0.0, at[2] + radius]);
        let span = |a: i32, b: i32| (i64::from(b) - i64::from(a) + 1) as u64;
        // A wide search in a sparse world: look at the used cells instead.
        if span(low.1, high.1).saturating_mul(span(low.2, high.2)) > self.cells.len() as u64 {
            for (cell, ids) in &self.cells {
                if cell.0 == bucket
                    && (low.1..=high.1).contains(&cell.1)
                    && (low.2..=high.2).contains(&cell.2)
                {
                    ids.iter().copied().for_each(&mut found);
                }
            }
            return;
        }
        for x in low.1..=high.1 {
            for z in low.2..=high.2 {
                if let Some(ids) = self.cells.get(&(bucket, x, z)) {
                    ids.iter().copied().for_each(&mut found);
                }
            }
        }
    }
}
