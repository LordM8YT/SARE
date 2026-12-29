//! Natural light: a sky with a sun, clouds, moon and stars, warm sunlight
//! against cool light from the sky, and shadows in two steps of distance.
//! Worked out from the hour alone, so every world without San Andreas' own
//! baked lighting gets it.
use crate::daycycle::{Lighting, SUNRISE, SUNSET};
use glam::{Mat4, Vec3};
use sa_scene::collision::CollisionWorld;

/// Floats this adds to the scene uniform: seven vec4s and a matrix.
pub const FLOATS: usize = 7 * 4 + 16;

/// What the scene shader needs, in its order (`Camera` in shader.wgsl).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Natural {
    /// Towards the sun, below the horizon at night.
    pub sky_sun: Vec3,
    pub moon: Vec3,
    pub zenith: Vec3,
    pub horizon: Vec3,
    /// The warm band in the sky on the sun's side.
    pub glow: Vec3,
    /// How much of the sky is cloud.
    pub clouds: f32,
    pub stars: f32,
    /// Light on surfaces that face up and down, from the sky and the ground.
    pub sky_light: Vec3,
    pub ground_light: Vec3,
    /// 0 in the open, 1 in a room.
    pub indoors: f32,
}

fn smoothstep(low: f32, high: f32, x: f32) -> f32 {
    let t = ((x - low) / (high - low)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Replaces the sun and the brightness in `lighting` with natural ones and
/// returns the sky. `shadows` says whether the sun casts any: without them it
/// must not blaze through roofs. `indoors` is 0 in the open and 1 in a room.
pub fn light(lighting: &mut Lighting, hour: f32, shadows: bool, indoors: f32) -> Natural {
    let brightness = lighting.brightness;
    let hour = hour.rem_euclid(24.0);
    let day = SUNSET - SUNRISE;
    // One turn a day: half of it over the horizon, however long the day is.
    let turn = if (SUNRISE..SUNSET).contains(&hour) {
        (hour - SUNRISE) / day
    } else {
        1.0 + (hour - SUNSET).rem_euclid(24.0) / (24.0 - day)
    } * std::f32::consts::PI;
    let sky_sun = Vec3::new(turn.cos(), turn.sin() * 0.9, 0.45).normalize();
    let moon = Vec3::new(-turn.cos(), -turn.sin() * 0.8 + 0.05, 0.6).normalize();
    let height = sky_sun.y;
    let overcast = 1.0 - lighting.shadow.clamp(0.0, 1.0);

    // The lower the sun, the more air takes the blue out of its light.
    let air = 1.0 / (height.max(0.0) + 0.07);
    let through = (Vec3::new(-0.05, -0.15, -0.34) * air).exp();
    let sun = through * 1.65 * smoothstep(0.0, 0.09, height);
    let moonlight = Vec3::new(0.17, 0.23, 0.34) * smoothstep(0.03, 0.2, -height);
    let clear = lighting.shadow.clamp(0.0, 1.0).powf(1.5);

    // Colours of the sky by night, dusk and day.
    let by_height = |night: [f32; 3], dusk: [f32; 3], day: [f32; 3]| {
        Vec3::from(night)
            .lerp(Vec3::from(dusk), smoothstep(-0.28, -0.02, height))
            .lerp(Vec3::from(day), smoothstep(0.0, 0.42, height))
    };
    let bright = smoothstep(-0.2, 0.35, height);
    let grey = Vec3::new(0.50, 0.53, 0.57) * (0.03 + 0.97 * bright);
    let cloudy = overcast * 0.9;
    let mut zenith = by_height(
        [0.004, 0.008, 0.022],
        [0.07, 0.11, 0.25],
        [0.09, 0.22, 0.52],
    )
    .lerp(grey * 0.8, cloudy);
    let mut horizon = by_height(
        [0.014, 0.022, 0.048],
        [0.36, 0.22, 0.20],
        [0.46, 0.62, 0.82],
    )
    .lerp(grey, cloudy);
    if let Some(own) = lighting.own_sky {
        // A colour the world's creator picked, by day; it darkens at night.
        horizon = own * (0.03 + 0.97 * bright);
        zenith = horizon * Vec3::new(0.45, 0.55, 0.75);
    }
    let low = smoothstep(-0.25, 0.0, height) * (1.0 - smoothstep(0.1, 0.55, height));
    let glow = (Vec3::new(1.25, 0.36, 0.06) * low + Vec3::new(0.22, 0.20, 0.16) * bright)
        * (1.0 - overcast);
    let sky_light = by_height([0.10, 0.13, 0.19], [0.23, 0.23, 0.31], [0.32, 0.40, 0.52])
        .lerp(Vec3::new(0.62, 0.65, 0.69) * (0.07 + 0.93 * bright), cloudy);
    let ground_light = by_height([0.07, 0.085, 0.12], [0.20, 0.16, 0.15], [0.33, 0.30, 0.26])
        .lerp(Vec3::new(0.34, 0.34, 0.34) * (0.07 + 0.93 * bright), cloudy);

    // Eyes get used to a room, and daylight in it bounces off warm walls.
    let room = Vec3::new(0.80, 0.74, 0.65) * (0.2 + 0.8 * bright);
    let sky_light = sky_light.lerp(room, indoors * 0.8);
    let ground_light = ground_light.lerp(room * 0.8, indoors * 0.8);

    let (sun_share, sky_share) = if shadows {
        (1.0, 1.0)
    } else {
        (0.55, 1.5 - 0.5 * indoors)
    };
    let up = height > 0.0;
    lighting.sun = if up { sky_sun } else { moon };
    // A sun on the horizon would throw shadows without end.
    lighting.sun.y = lighting.sun.y.max(0.07);
    lighting.sun = lighting.sun.normalize();
    lighting.sun_color = if up { sun } else { moonlight } * clear * brightness * sun_share;
    // What glossy surfaces mirror gets as bright as the day.
    lighting.ambient = Vec3::splat((0.08 + 0.92 * bright) * brightness);
    lighting.sky = horizon.lerp(zenith, 0.3);
    Natural {
        sky_sun,
        moon,
        zenith,
        horizon,
        glow,
        clouds: 0.36 + 0.64 * overcast,
        stars: smoothstep(0.05, 0.25, -height) * (1.0 - overcast),
        sky_light: sky_light * brightness * sky_share,
        ground_light: ground_light * brightness * sky_share,
        indoors,
    }
}

/// How much roof there is over `eye`, 0 to 1.
pub fn roof_over(world: &CollisionWorld, eye: Vec3) -> f32 {
    const REACH: f32 = 14.0;
    let ways = [(0.0, 0.0), (0.7, 0.0), (-0.7, 0.0), (0.0, 0.7), (0.0, -0.7)];
    let covered = ways
        .iter()
        .filter(|(x, z)| world.ray(eye, Vec3::new(*x, 1.0, *z) * REACH).is_some())
        .count();
    covered as f32 / ways.len() as f32
}

impl Natural {
    /// The colour of the rays the sun sends through gaps; black without sun.
    pub fn rays(&self, lighting: &Lighting) -> Vec3 {
        if self.sky_sun.y <= 0.0 {
            return Vec3::ZERO;
        }
        // The lower it stands, the more air its light goes through.
        lighting.sun_color * (0.35 + 0.65 * (1.0 - smoothstep(0.1, 0.7, self.sky_sun.y)))
    }
    /// The part of the scene uniform behind the music. `time` moves the clouds.
    pub fn uniform(&self, far_shadow: Option<Mat4>, time: f32) -> [f32; FLOATS] {
        let mut out = [0.0; FLOATS];
        let vectors = [
            self.sky_sun.extend(1.0),
            self.zenith.extend(self.clouds),
            self.horizon.extend(time),
            self.glow.extend(self.stars),
            self.sky_light.extend(self.indoors),
            self.ground_light
                .extend(f32::from(u8::from(far_shadow.is_some()))),
            self.moon.extend(0.0),
        ];
        out[..28].copy_from_slice(bytemuck::cast_slice(&vectors.map(|v| v.to_array())));
        out[28..].copy_from_slice(&far_shadow.unwrap_or_default().to_cols_array());
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::daycycle::DayCycle;

    fn at(hour: f32) -> (Lighting, Natural) {
        let mut lighting = DayCycle::default().lighting(hour);
        let natural = light(&mut lighting, hour, true, 0.0);
        (lighting, natural)
    }
    #[test]
    fn the_sun_is_white_at_noon_and_orange_in_the_evening() {
        let (noon, _) = at(13.0);
        let (evening, _) = at(19.3);
        assert!(noon.sun_color.x / noon.sun_color.z < 1.5);
        assert!(evening.sun_color.x / evening.sun_color.z > 3.0);
        assert!(evening.sun.x < -0.5, "it sets in the west");
    }
    #[test]
    fn light_never_jumps_through_the_day() {
        let step = 1.0 / 60.0;
        let mut before = at(0.0);
        for minute in 1..=24 * 60 {
            let now = at(minute as f32 * step);
            // The direction may only change while its light is out.
            if before.0.sun.dot(now.0.sun) < 0.99 {
                assert!(before.0.sun_color.max_element() < 0.02, "minute {minute}");
                assert!(now.0.sun_color.max_element() < 0.02, "minute {minute}");
            }
            for (a, b) in [
                (before.0.sun_color, now.0.sun_color),
                (before.1.zenith, now.1.zenith),
                (before.1.horizon, now.1.horizon),
                (before.1.glow, now.1.glow),
                (before.1.sky_light, now.1.sky_light),
                (before.1.sky_sun, now.1.sky_sun),
            ] {
                assert!((a - b).abs().max_element() < 0.08, "minute {minute}");
            }
            before = now;
        }
    }
    #[test]
    fn nights_are_dark_and_clouds_hide_the_sun() {
        let (night, sky) = at(1.0);
        assert!(night.sun_color.max_element() < 0.4 && sky.stars > 0.9);
        assert!(sky.sky_light.max_element() < 0.2);
        let mut rain = DayCycle::default().lighting(12.0);
        rain.shadow = 0.15;
        let grey = light(&mut rain, 12.0, true, 0.0);
        assert!(rain.sun_color.max_element() < 0.15 && grey.clouds > 0.8);
    }
}
