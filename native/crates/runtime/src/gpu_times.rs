//! How long the graphics card spends on each part of a frame, for the F3
//! panel and `--measure`. Nothing is asked of the card while neither is on.
use std::sync::mpsc::{channel, Receiver};

/// The parts of a frame, in the order they are drawn.
pub const PARTS: [&str; 5] = ["shadows", "world", "glows", "effects", "menus"];
const MARKS: u32 = PARTS.len() as u32 + 1;
/// Counted for the shadows and for the world: corners, triangles, pixels.
const COUNTS: usize = 3;
const BYTES: u64 = 768;
/// Where the counts start; the card wants them at a multiple of 256.
const COUNTS_AT: u64 = 256;

#[derive(Clone, Copy, Debug, Default)]
pub struct Sample {
    /// Milliseconds for each of `PARTS`.
    pub ms: [f32; PARTS.len()],
    /// Corners moved, triangles set up and pixels shaded, for the shadows and
    /// for the world; zeros where the card cannot count.
    pub counts: [[u64; COUNTS]; 2],
}

pub struct GpuTimes {
    times: wgpu::QuerySet,
    counts: Option<wgpu::QuerySet>,
    resolved: wgpu::Buffer,
    copy: wgpu::Buffer,
    /// Nanoseconds a tick of the card's clock takes.
    tick: f32,
    /// There while the last sample is on its way.
    waiting: Option<Receiver<bool>>,
    sampling: bool,
    /// Did the last sample have a shadow pass?
    shadows: bool,
    pub last: Option<Sample>,
}
/// What to ask of a card for this, as far as it has it.
pub fn features(adapter: &wgpu::Adapter, count: bool) -> wgpu::Features {
    let times = wgpu::Features::TIMESTAMP_QUERY | wgpu::Features::TIMESTAMP_QUERY_INSIDE_ENCODERS;
    let has = adapter.features();
    if !has.contains(times) {
        return wgpu::Features::empty();
    }
    let counts = wgpu::Features::PIPELINE_STATISTICS_QUERY;
    times
        | (if count {
            has & counts
        } else {
            wgpu::Features::empty()
        })
}
impl GpuTimes {
    /// None on cards that cannot tell.
    pub fn new(device: &wgpu::Device, queue: &wgpu::Queue) -> Option<Self> {
        let has = device.features();
        if !has.contains(wgpu::Features::TIMESTAMP_QUERY_INSIDE_ENCODERS) {
            return None;
        }
        let set = |ty, count| {
            device.create_query_set(&wgpu::QuerySetDescriptor {
                label: Some("GPU times"),
                ty,
                count,
            })
        };
        let buffer = |usage| {
            device.create_buffer(&wgpu::BufferDescriptor {
                label: Some("GPU times"),
                size: BYTES,
                usage,
                mapped_at_creation: false,
            })
        };
        use wgpu::{BufferUsages as Use, PipelineStatisticsTypes as Count};
        let counted = Count::VERTEX_SHADER_INVOCATIONS
            | Count::CLIPPER_INVOCATIONS
            | Count::FRAGMENT_SHADER_INVOCATIONS;
        Some(Self {
            times: set(wgpu::QueryType::Timestamp, MARKS),
            counts: has
                .contains(wgpu::Features::PIPELINE_STATISTICS_QUERY)
                .then(|| set(wgpu::QueryType::PipelineStatistics(counted), 2)),
            resolved: buffer(Use::QUERY_RESOLVE | Use::COPY_SRC),
            copy: buffer(Use::COPY_DST | Use::MAP_READ),
            tick: queue.get_timestamp_period(),
            waiting: None,
            sampling: false,
            shadows: false,
            last: None,
        })
    }
    /// Before a frame's first part. A frame is left out while the one before
    /// is still being read.
    pub fn start(&mut self, encoder: &mut wgpu::CommandEncoder) {
        self.read();
        self.sampling = self.waiting.is_none();
        self.mark(encoder, 0);
    }
    /// After part `mark - 1` of the frame.
    pub fn mark(&self, encoder: &mut wgpu::CommandEncoder, mark: u32) {
        if self.sampling {
            encoder.write_timestamp(&self.times, mark);
        }
    }
    /// The counter for the shadows (0) or the world (1).
    pub fn counter(&self) -> Option<&wgpu::QuerySet> {
        self.counts.as_ref().filter(|_| self.sampling)
    }
    /// After the last part. `shadows`: was there a shadow pass to count?
    pub fn finish(&mut self, encoder: &mut wgpu::CommandEncoder, shadows: bool) {
        if !self.sampling {
            return;
        }
        self.shadows = shadows;
        encoder.resolve_query_set(&self.times, 0..MARKS, &self.resolved, 0);
        if let Some(counts) = &self.counts {
            // What was never counted this time may not be asked for.
            let first = u32::from(!shadows);
            let at = COUNTS_AT * u64::from(1 + first);
            encoder.resolve_query_set(counts, first..2, &self.resolved, at);
        }
        encoder.copy_buffer_to_buffer(&self.resolved, 0, &self.copy, 0, BYTES);
    }
    /// After the frame was handed to the card.
    pub fn submitted(&mut self) {
        if std::mem::take(&mut self.sampling) {
            let (sender, receiver) = channel();
            self.copy.map_async(wgpu::MapMode::Read, .., move |done| {
                let _ = sender.send(done.is_ok());
            });
            self.waiting = Some(receiver);
        }
    }
    /// Take in the sample that was on its way, if it is here.
    pub fn read(&mut self) {
        let Some(Ok(mapped)) = self.waiting.as_ref().map(|w| w.try_recv()) else {
            return;
        };
        self.waiting = None;
        if !mapped {
            return;
        }
        if let Ok(bytes) = self.copy.slice(..).get_mapped_range() {
            let number = |i: usize| u64::from_le_bytes(bytes[i * 8..][..8].try_into().unwrap());
            let mut sample = Sample::default();
            for (part, ms) in sample.ms.iter_mut().enumerate() {
                *ms = number(part + 1).saturating_sub(number(part)) as f32 * self.tick / 1e6;
            }
            let first = COUNTS_AT as usize / 8;
            if self.shadows {
                for (i, count) in sample.counts.iter_mut().flatten().enumerate() {
                    *count = number(first + i);
                }
            } else {
                for (i, count) in sample.counts[1].iter_mut().enumerate() {
                    *count = number(first * 2 + i);
                }
            }
            self.last = Some(sample);
        }
        self.copy.unmap();
    }
}
