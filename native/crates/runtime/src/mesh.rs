//! Making a mesh cheap to draw: corners that triangles share are kept and
//! moved once, and what has no holes is drawn without looking for them.
use sa_assets::Texture;
use sa_scene::{Batch, Vertex};

/// Leave out corners that are there already. Returns the triangles as numbers
/// of corners, or none (and the corners as they were) if few are shared.
pub fn weld(vertices: &mut Vec<Vertex>) -> Vec<u32> {
    const FREE: u32 = u32::MAX;
    let slots = (vertices.len() * 2).next_power_of_two();
    let mut table = vec![FREE; slots];
    let mut kept: Vec<Vertex> = Vec::with_capacity(vertices.len() / 2);
    let mut indices = Vec::with_capacity(vertices.len());
    for vertex in vertices.iter() {
        let bits: &[u32; 9] = bytemuck::cast_ref(vertex);
        let mixed = bits.iter().fold(0u64, |h, b| {
            (h.rotate_left(5) ^ u64::from(*b)).wrapping_mul(0x517c_c1b7_2722_0a95)
        });
        let mut slot = (mixed >> 32) as usize & (slots - 1);
        let index = loop {
            match table[slot] {
                FREE => {
                    table[slot] = kept.len() as u32;
                    kept.push(*vertex);
                    break table[slot];
                }
                i if bytemuck::cast_ref::<_, [u32; 9]>(&kept[i as usize]) == bits => break i,
                _ => slot = (slot + 1) & (slots - 1),
            }
        };
        indices.push(index);
    }
    // Nine numbers a corner against one more per corner of a triangle.
    if kept.len() * 10 > vertices.len() * 9 {
        return Vec::new();
    }
    kept.shrink_to_fit();
    *vertices = kept;
    indices
}

/// Does a batch keep its vertices to change them later?
pub fn changes(batch: &Batch) -> bool {
    batch.animated || batch.uv_animation.is_some() || crate::screens::is_screen(&batch.key)
}

/// Has a picture no holes, nor anything see-through?
pub fn is_whole(picture: &Texture) -> bool {
    picture.rgba.as_chunks::<4>().0.iter().all(|p| p[3] >= 250)
}
/// Do the corners' colours leave a whole picture whole? Cars have their paint
/// where others keep their opacity, below 0; what follows music has 2 or more.
pub fn stays_whole(vertices: &[Vertex]) -> bool {
    let whole = |v: &Vertex| v.color[3] < 0.0 || (0.6..2.0).contains(&v.color[3]);
    vertices.iter().all(whole)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn corner(x: f32, alpha: f32) -> Vertex {
        Vertex {
            position: [x, 0.0, 0.0],
            uv: [0.0; 2],
            color: [1.0, 1.0, 1.0, alpha],
        }
    }
    #[test]
    fn shared_corners_are_kept_once_and_triangles_stay_the_same() {
        let before: Vec<_> = [0, 1, 2, 2, 1, 3, 3, 1, 4]
            .map(|x| corner(x as f32, 1.0))
            .into();
        let mut kept = before.clone();
        let indices = weld(&mut kept);
        assert_eq!(kept.len(), 5);
        let after = indices.iter().map(|&i| kept[i as usize].position);
        assert!(after.eq(before.iter().map(|v| v.position)));
    }
    #[test]
    fn corners_that_nothing_shares_stay_as_they_are() {
        let mut vertices: Vec<_> = (0..30).map(|x| corner(x as f32, 1.0)).collect();
        assert!(weld(&mut vertices).is_empty());
        assert_eq!(vertices.len(), 30);
        assert!(weld(&mut Vec::new()).is_empty());
    }
    #[test]
    fn see_through_corners_and_music_are_not_whole() {
        assert!(stays_whole(&[corner(0.0, 1.0), corner(0.0, -255.0)]));
        assert!(!stays_whole(&[corner(0.0, 1.0), corner(0.0, 0.5)]));
        assert!(!stays_whole(&[corner(0.0, 2.25)]));
    }
}
