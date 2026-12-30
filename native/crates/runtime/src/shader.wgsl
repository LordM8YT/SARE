// Does the picture have holes? Where it has none the card need not wait for
// the picture to know what hides what.
override HOLES: bool = true;
struct Camera {
    view_projection: mat4x4<f32>,
    eye: vec4<f32>,
    environment: vec4<f32>,
    light: mat4x4<f32>,
    // xyz: direction towards the sun or moon, w: daylight 0..1.
    sun: vec4<f32>,
    sun_color: vec4<f32>,
    // Multiplier for the day-baked prelit colours (night darkening).
    ambient: vec4<f32>,
    sky: vec4<f32>,
    // x: how many lamps light surfaces per pixel (the Lamp lighting setting,
    // at night), y: how far from the camera they do; then two vec4s each:
    // position and reach, colour and strength. A reach below zero is a car's
    // headlights, with the way they point for a colour.
    point: vec4<f32>,
    lights: array<vec4<f32>, 76>,
    // How strong the bass, low mids, high mids and treble of the song that
    // plays are, 0 to 1.
    music: vec4<f32>,
    // Natural light (natural.rs). xyz: towards the sun, also below the
    // horizon, w: 1 when natural light is on.
    sky_sun: vec4<f32>,
    // w: how much of the sky is cloud.
    zenith: vec4<f32>,
    // w: seconds the clouds have drifted.
    horizon: vec4<f32>,
    // The warm sky on the sun's side, w: how clear the stars are.
    glow: vec4<f32>,
    // Light on what faces up, and down (w: 1 when it has far shadows).
    sky_light: vec4<f32>,
    ground_light: vec4<f32>,
    moon: vec4<f32>,
    light_far: mat4x4<f32>,
};
@group(0) @binding(0) var<uniform> camera: Camera;
@group(1) @binding(0) var image: texture_2d<f32>;
@group(1) @binding(1) var image_sampler: sampler;
// How the picture's surface takes light (sa_scene::surface); zero for none.
@group(1) @binding(2) var surface_image: texture_2d<f32>;
@group(2) @binding(0) var shadow_map: texture_depth_2d;
@group(2) @binding(1) var shadow_sampler: sampler_comparison;

struct VertexIn {
    @location(0) position: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) color: vec4<f32>,
    // Where the whole batch is moved to (car_damage::Place): each row is an
    // axis of the world. Then how bright it is, and its paint if below 0.
    @location(3) east: vec4<f32>,
    @location(4) up: vec4<f32>,
    @location(5) south: vec4<f32>,
    @location(6) look: vec4<f32>,
};
fn placed(input: VertexIn, p: vec4<f32>) -> vec3<f32> {
    return vec3<f32>(dot(input.east, p), dot(input.up, p), dot(input.south, p));
}
struct VertexOut {
    @builtin(position) @invariant position: vec4<f32>,
    @location(0) uv: vec2<f32>,
    @location(1) color: vec4<f32>,
    @location(2) world_position: vec3<f32>,
    // What a car's picture is dyed with. w: what the colour is, a colour or a
    // lean (0), or the way a corner faces, of people (0.5) and cars (1).
    @location(3) @interpolate(flat) coat: vec4<f32>,
};
// A car (sa_scene::pack_vehicle) keeps the way a corner faces in its colour,
// how bright it is in u, and its paint where others keep their opacity: 1 more
// than 0xRRGGBB, below 0.
fn coat_of(alpha: f32) -> vec4<f32> {
    if (alpha >= 0.0) { return vec4<f32>(1.0, 1.0, 1.0, 0.0); }
    // A little lighter than it is, as the picture's contrast deepens it again.
    return vec4<f32>(pow(unpack4x8unorm(u32(-alpha - 1.0)).zyx, vec3<f32>(1.8)), 1.0);
}
// See sa_scene::character: people, whose vertices are as bright as their normal
// is long.
const OWN_NORMAL: f32 = 1.5;
@vertex fn vs_main(input: VertexIn) -> VertexOut {
    var out: VertexOut;
    out.world_position = placed(input, vec4<f32>(input.position, 1.0));
    out.position = camera.view_projection * vec4<f32>(out.world_position, 1.0);
    out.uv = input.uv;
    out.coat = coat_of(select(input.color.a, input.look.y, input.look.y < 0.0));
    if (input.color.a < 0.0) {
        out.color = vec4<f32>(placed(input, vec4<f32>(input.color.rgb, 0.0)), 1.0);
        out.uv.x *= input.look.x;
    } else if (input.color.a == OWN_NORMAL) {
        out.color = vec4<f32>(placed(input, vec4<f32>(input.color.rgb, 0.0)), 1.0);
        out.coat.w = 0.5;
    } else {
        out.color = vec4<f32>(input.color.rgb * input.look.x, input.color.a);
    }
    return out;
}
// environment.x: outdoor haze, environment.y: sun lighting strength (0 keeps the
// original prelit look), environment.z: sun shadow strength, environment.w: weather
// haze density relative to clear weather. The face normal comes from screen-space derivatives,
// so moving cars and animated peds need no extra vertex data.
var<private> DISC: array<vec2<f32>, 12> = array<vec2<f32>, 12>(
    vec2<f32>(-0.326, -0.406), vec2<f32>(-0.840, -0.074), vec2<f32>(-0.696, 0.457),
    vec2<f32>(-0.203, 0.621), vec2<f32>(0.962, -0.195), vec2<f32>(0.473, -0.480),
    vec2<f32>(0.519, 0.767), vec2<f32>(0.185, -0.893), vec2<f32>(0.507, 0.064),
    vec2<f32>(0.896, 0.412), vec2<f32>(-0.322, -0.933), vec2<f32>(-0.792, -0.598),
);
// Must match the puddle noise in postprocess.wgsl.
fn hash(p: vec2<f32>) -> f32 {
    return fract(sin(dot(p, vec2<f32>(127.1, 311.7))) * 43758.5453);
}
fn noise(p: vec2<f32>) -> f32 {
    let i = floor(p);
    let f = fract(p);
    let u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2<f32>(1.0, 0.0)), u.x), mix(hash(i + vec2<f32>(0.0, 1.0)), hash(i + vec2<f32>(1.0, 1.0)), u.x), u.y);
}
fn puddles(p: vec2<f32>, wetness: f32) -> f32 {
    let n = noise(p * 0.18) * 0.65 + noise(p * 0.7) * 0.35;
    let pools = smoothstep(0.55 - wetness * 0.2, 0.7 - wetness * 0.2, n);
    return wetness * mix(0.35, 1.0, pools);
}
fn face_normal(world_position: vec3<f32>) -> vec3<f32> {
    var normal = normalize(cross(dpdx(world_position), dpdy(world_position)));
    if (dot(normal, camera.eye.xyz - world_position) < 0.0) { normal = -normal; }
    return normal;
}
fn natural() -> bool { return camera.sky_sun.w > 0.5; }
// The sun's or moon's strength; natural light has it in the colour.
fn key_strength() -> f32 { return select(camera.sun.w, 1.0, natural()); }
// The sky without its clouds, sun and stars.
fn sky_gradient(ray: vec3<f32>) -> vec3<f32> {
    let up = max(ray.y, 0.0);
    let side = dot(ray, camera.sky_sun.xyz) * 0.5 + 0.5;
    let color = mix(camera.zenith.rgb, camera.horizon.rgb, exp(-up * 4.2));
    let warm = side * side * side;
    let glow = warm * (0.25 + 0.75 * warm) * exp(-up * 4.0);
    // An orange evening takes the place of the blue instead of whitening it.
    let evening = clamp(camera.glow.r - camera.glow.b, 0.0, 1.0) * min(glow * 1.6, 1.0);
    return color * (1.0 - evening * vec3<f32>(0.35, 0.65, 0.8)) + camera.glow.rgb * glow;
}
// What far things fade into: the sky right behind them.
fn haze_color(world_position: vec3<f32>) -> vec3<f32> {
    if (!natural()) { return camera.sky.rgb; }
    let ray = normalize(world_position - camera.eye.xyz);
    return sky_gradient(vec3<f32>(ray.x, clamp(ray.y, 0.0, 0.3), ray.z));
}
// Enhanced lighting: wet ground is darker and catches a sharp sun glint;
// the reflection itself is added by the finishing pass. sun_color.w carries
// the wetness and is zero when enhanced lighting is off.
fn wet_ground(color: vec3<f32>, world_position: vec3<f32>, normal: vec3<f32>) -> vec3<f32> {
    let wetness = camera.sun_color.w;
    if (wetness <= 0.0) { return color; }
    let wet = puddles(world_position.xz, wetness) * smoothstep(0.85, 0.97, normal.y);
    let view = normalize(camera.eye.xyz - world_position);
    let half_way = normalize(view + camera.sun.xyz);
    let glint = pow(max(dot(vec3<f32>(0.0, 1.0, 0.0), half_way), 0.0), 220.0) * key_strength() * sun_shadow(world_position, normal);
    return color * (1.0 - 0.4 * wet) + camera.sun_color.rgb * glint * wet * 2.0;
}
// One of the two squares in the shadow map: 0 near, 1 far.
fn shadow_square(clip: vec3<f32>, square: f32, world_position: vec3<f32>) -> f32 {
    let uv = vec2<f32>((clip.x * 0.5 + 0.5 + square) * 0.5, 0.5 - clip.y * 0.5);
    let texel = vec2<f32>(0.5, 1.0) / 2048.0;
    var lit = 0.0;
    if (camera.eye.w > 0.5) {
        // Enhanced lighting: a wider, per-pixel rotated disc gives soft
        // penumbras instead of the stepped 3x3 edge.
        let angle = hash(world_position.xz * 7.0 + world_position.y) * 6.2831853;
        let spin = mat2x2<f32>(cos(angle), sin(angle), -sin(angle), cos(angle));
        for (var i = 0; i < 12; i += 1) {
            let offset = spin * DISC[i] * 2.5 * texel;
            lit += textureSampleCompareLevel(shadow_map, shadow_sampler, uv + offset, clip.z);
        }
        return lit / 12.0;
    }
    for (var y = -1; y <= 1; y += 1) {
        for (var x = -1; x <= 1; x += 1) {
            lit += textureSampleCompareLevel(shadow_map, shadow_sampler, uv + vec2<f32>(f32(x), f32(y)) * texel, clip.z);
        }
    }
    return lit / 9.0;
}
// How far inside a square a point is: fades out towards the edge instead of
// cutting off.
fn inside_square(clip: vec3<f32>, end: f32) -> f32 {
    let inside = 1.0 - smoothstep(0.85, end, max(abs(clip.x), abs(clip.y)));
    return select(0.0, inside, clip.z > 0.0 && clip.z < 1.0);
}
fn sun_shadow(world_position: vec3<f32>, normal: vec3<f32>) -> f32 {
    if (!natural()) {
        let clip = (camera.light * vec4<f32>(world_position, 1.0)).xyz;
        return mix(1.0, shadow_square(clip, 0.0, world_position), inside_square(clip, 1.0));
    }
    // No shadow map: everything is in the sun.
    if (camera.ground_light.w < 0.5) { return 1.0; }
    // Looked up a little off the surface, so it does not shade itself.
    let near = (camera.light * vec4<f32>(world_position + normal * 0.05, 1.0)).xyz;
    let close = inside_square(near, 0.98);
    var lit = 1.0;
    if (close < 1.0) {
        let far = (camera.light_far * vec4<f32>(world_position + normal * 0.3, 1.0)).xyz;
        let covered = inside_square(far, 0.98);
        if (covered > 0.0) { lit = mix(1.0, shadow_square(far, 1.0, world_position), covered); }
    }
    if (close > 0.0) { lit = mix(lit, shadow_square(near, 0.0, world_position), close); }
    return lit;
}
fn sun_light(normal: vec3<f32>, shadow: f32) -> vec3<f32> {
    let facing = max(dot(normal, camera.sun.xyz), 0.0);
    if (natural()) {
        let around = mix(camera.ground_light.rgb, camera.sky_light.rgb, normal.y * 0.5 + 0.5);
        return around + camera.sun_color.rgb * facing * shadow;
    }
    let sky = mix(vec3<f32>(0.62, 0.60, 0.58), vec3<f32>(0.72, 0.76, 0.84), normal.y * 0.5 + 0.5);
    let lit = sky + camera.sun_color.rgb * 0.45 * facing * shadow * camera.sun.w;
    // Shadows also darken the original prelit colours, which already contain
    // the sun, so they read clearly even with low sun lighting.
    let shade = mix(1.0, 0.55, (1.0 - shadow) * camera.environment.z * camera.sun.w * smoothstep(0.0, 0.2, facing));
    return mix(vec3<f32>(1.0), lit, camera.environment.y) * shade * camera.ambient.rgb;
}
// Object lights (lamps placed in Build Mode) lighting what is near them.
fn lamp_count() -> u32 { return min(u32(camera.point.x), 38u); }
// The light of lamp i at a spot `to_light` from it, `d` metres.
fn lamp_light(i: u32, to_light: vec3<f32>, d: f32) -> vec3<f32> {
    let reach = camera.lights[i * 2u].w;
    let colour = camera.lights[i * 2u + 1u];
    // Bright under the lamp, fading softly to nothing at its reach.
    let near = smoothstep(0.0, 1.0, 1.0 - d / abs(reach));
    if (reach > 0.0) { return colour.rgb * (near * near * colour.w); }
    // Headlights: a wide, flat beam that hardly rises.
    let ray = to_light / -max(d, 0.001);
    let ahead = dot(ray, colour.xyz);
    let rise = ray.y - colour.y * ahead;
    let beam = smoothstep(0.80, 0.97, ahead) * (1.0 - 0.85 * smoothstep(0.0, 0.06, rise));
    return vec3<f32>(1.0, 0.92, 0.75) * (beam * near * near * colour.w * 5.0);
}
fn point_lights(world_position: vec3<f32>, normal: vec3<f32>) -> vec3<f32> {
    var sum = vec3<f32>(0.0);
    let count = lamp_count();
    for (var i = 0u; i < count; i += 1u) {
        let place = camera.lights[i * 2u];
        let to_light = place.xyz - world_position;
        let d = length(to_light);
        if (d >= abs(place.w)) { continue; }
        // Mostly the side facing the lamp, a little all round; headlights
        // skim the road, so there its slant and bumps count for less.
        let slant = dot(normal, to_light / max(d, 0.001));
        let facing = select(max(slant * 0.5 + 0.45, 0.0), max(slant, 0.0) * 0.8 + 0.2, place.w > 0.0);
        sum += lamp_light(i, to_light, d) * facing;
    }
    // Eyes get used to the light where there are many lamps.
    return sum / (1.0 + 0.4 * max(sum.r, max(sum.g, sum.b)));
}
// Surfaces that follow the music say so in their colour's alpha: 2.25 and up
// for bass, 4.25 for low mids and so on (MusicBand::alpha); 10.25 is steady.
fn follows_music(alpha: f32) -> bool { return alpha >= 2.0; }
fn music_level(alpha: f32) -> f32 {
    // Steady: glows the same day and night.
    if (alpha >= 10.0) { return 0.6; }
    return camera.music[clamp(u32(alpha * 0.5), 1u, 4u) - 1u];
}
fn music_alpha(alpha: f32) -> f32 { return clamp(fract(alpha * 0.5) * 2.0 - 0.25, 0.0, 1.0); }
// They give their own light; see-through ones (light beams) fade with it.
fn music_glow(texel: vec4<f32>, input: VertexOut, see_through: bool) -> vec4<f32> {
    let level = music_level(input.color.a);
    let density = 0.00045 * max(camera.environment.w, 0.2);
    let haze = (1.0 - exp(-distance(input.world_position, camera.eye.xyz) * density)) * camera.environment.x;
    let strength = select(0.04 + 1.7 * level, 0.6 + 1.1 * level, see_through);
    let color = mix(texel.rgb * input.color.rgb * strength, haze_color(input.world_position), haze);
    let alpha = texel.a * music_alpha(input.color.a);
    return vec4<f32>(color, select(alpha, alpha * level, see_through));
}
fn shade(color: vec4<f32>, input: VertexOut, light: vec3<f32>, normal: vec3<f32>) -> vec4<f32> {
    let density = 0.00045 * max(camera.environment.w, 0.2);
    let haze = (1.0 - exp(-distance(input.world_position, camera.eye.xyz) * density)) * camera.environment.x;
    let lit = wet_ground(color.rgb * light, input.world_position, normal);
    return vec4<f32>(mix(lit, haze_color(input.world_position), haze), color.a);
}
// Surfaces with a picture of how they take light: smooth shapes, small bumps,
// gloss and metal. Their vertex colour is not a colour but the lean of the
// smooth normal along the picture's directions, and a brightness.
// A surface's vertices say how it leans, or keep their colour when they are
// painted: see surface.rs in sa-scene.
fn is_painted(surface: vec4<f32>) -> bool { return surface.a < 0.45; }
// How much a spot shines at night: windows, shops and signs.
fn night_glow_of(surface: vec4<f32>) -> f32 { return clamp((0.2 - surface.a) * 7.08, 0.0, 1.0); }
fn metal_of(surface: vec4<f32>) -> f32 {
    // By day a lit window's glass mirrors as the dark ones do.
    if (surface.a < 0.2) { return 0.45 * night_glow_of(surface) * (1.0 - smoothstep(0.1, 0.3, surface.b)); }
    return clamp(select(surface.a * 2.0 - 1.0, surface.a * 5.0 - 1.0, is_painted(surface)), 0.0, 1.0);
}
fn bumpy_normal(input: VertexOut, face: vec3<f32>, surface: vec4<f32>) -> vec3<f32> {
    if (input.coat.w > 0.75) {
        let normal = normalize(input.color.rgb);
        return select(normal, -normal, dot(normal, face) < 0.0);
    }
    let bump = surface.rg * 2.0 - 1.0;
    // Which way the picture's u and v grow on this triangle: the same
    // directions as Tilt in surface.rs.
    let r1 = cross(dpdy(input.world_position), face);
    let r2 = cross(face, dpdx(input.world_position));
    let du = vec2<f32>(dpdx(input.uv.x), dpdy(input.uv.x));
    let dv = vec2<f32>(dpdx(input.uv.y), dpdy(input.uv.y));
    let side = sign(dot(dpdx(input.world_position), r1));
    let grows = (r1 * du.x + r2 * du.y) * side;
    let size = dot(grows, grows);
    if (size <= 0.0) { return face; }
    let along = grows / sqrt(size);
    let across = cross(face, along);
    let up = across * select(1.0, -1.0, dot(across, r1 * dv.x + r2 * dv.y) * side > 0.0);
    let lean = select(input.color.rg, vec2<f32>(0.0), is_painted(surface));
    var smooth_normal = normalize(face * sqrt(max(1.0 - dot(lean, lean), 0.02)) + along * lean.x + up * lean.y);
    if (input.coat.w > 0.25) {
        // Seen from behind, cloth leans the same way on its other side.
        let own = normalize(input.color.rgb);
        let ahead = dot(own, face);
        smooth_normal = normalize(own + face * (abs(ahead) - ahead + 0.001));
    }
    let t = normalize(along - smooth_normal * dot(along, smooth_normal));
    let b = cross(smooth_normal, t);
    let flat = sqrt(max(1.0 - dot(bump, bump), 0.02));
    return normalize(t * bump.x + b * (bump.y * select(-1.0, 1.0, dot(b, up) > 0.0)) + smooth_normal * flat);
}
// A light's reflection on a surface (GGX), already times how much it faces it.
fn gleam(normal: vec3<f32>, view: vec3<f32>, to_light: vec3<f32>, base: vec3<f32>, rough: f32) -> vec3<f32> {
    let half_way = normalize(view + to_light);
    let n_l = max(dot(normal, to_light), 0.0);
    let n_v = max(dot(normal, view), 0.05);
    let n_h = max(dot(normal, half_way), 0.0);
    let a = rough * rough;
    let a2 = a * a;
    let d = n_h * n_h * (a2 - 1.0) + 1.0;
    let k = (rough + 1.0) * (rough + 1.0) * 0.125;
    let visible = 0.25 / ((n_l * (1.0 - k) + k) * (n_v * (1.0 - k) + k));
    let fresnel = base + (1.0 - base) * pow(1.0 - max(dot(view, half_way), 0.0), 5.0);
    return fresnel * (a2 / (3.14159 * d * d) * visible * n_l);
}
// What a glossy surface mirrors when nothing is known about the room: a dark
// floor, pale walls and a bright band overhead.
fn surroundings(ray: vec3<f32>, rough: f32) -> vec3<f32> {
    let blur = 0.04 + rough * 0.9;
    let above = mix(vec3<f32>(0.52, 0.50, 0.47), camera.sky.rgb, 0.35) * (0.75 + 0.25 * ray.y);
    let scene = mix(vec3<f32>(0.13, 0.12, 0.11), above, smoothstep(-blur, blur, ray.y));
    let band = smoothstep(0.55 - blur, 0.55 + blur, ray.y) * (1.0 - smoothstep(0.85 - blur, 0.85 + blur, ray.y));
    return scene + vec3<f32>(0.9, 0.88, 0.84) * band * (1.0 - rough);
}
// The light behind windows and in signs from dusk to dawn.
fn night_glow(texel: vec3<f32>, input: VertexOut, surface: vec4<f32>) -> vec3<f32> {
    let level = night_glow_of(surface) * smoothstep(0.0, 0.6, 1.0 - camera.sun.w);
    if (level <= 0.0) { return vec3<f32>(0.0); }
    // Not glass: a sign, a curtain or a shop shows its own colours, in lamplight.
    if (surface.b > 0.3) { return texel * vec3<f32>(1.1, 1.0, 0.82) * level; }
    var lamp = vec3<f32>(1.0, 0.72, 0.40);
    var on = 1.0;
    if (any(floor(input.uv) != vec2<f32>(0.0))) {
        // A picture that repeats, as on glass towers: a room is a quarter of
        // it wide and an eighth high, and not every room is in use. Far away,
        // where a room is smaller than a pixel, all shine a little.
        let room = floor(input.uv * vec2<f32>(4.0, 8.0));
        let pick = hash(room);
        let far = smoothstep(300.0, 900.0, distance(input.world_position, camera.eye.xyz));
        on = mix(step(pick, 0.33) * (0.35 + pick * 1.9), 0.2, far);
        lamp = mix(lamp, vec3<f32>(0.85, 0.88, 0.88), step(0.7, hash(room + 31.0)) * 0.8);
    }
    let bright = dot(texel, vec3<f32>(0.3, 0.6, 0.1));
    return lamp * (0.3 + 0.7 * bright) * level * on;
}
// Colour and how much of what is behind it a surface hides.
fn material(picture: vec4<f32>, input: VertexOut, normal: vec3<f32>, surface: vec4<f32>, shadow: f32) -> vec4<f32> {
    let rough = clamp(surface.b, 0.06, 1.0);
    let metal = metal_of(surface);
    let painted = is_painted(surface);
    let texel = vec4<f32>(picture.rgb * select(input.coat.rgb, input.color.rgb, painted), picture.a);
    var bright = select(input.color.b, 1.0, painted);
    if (input.coat.w > 0.75) { bright = input.uv.x; } else if (input.coat.w > 0.25) { bright = length(input.color.rgb); }
    let view = normalize(camera.eye.xyz - input.world_position);
    let base = mix(vec3<f32>(0.04), texel.rgb, metal);
    // The soft light every model has baked into its corners.
    let baked = 0.6 + 0.4 * max(dot(normal, normalize(vec3<f32>(0.35, 1.0, 0.25))), 0.0);
    let dull = texel.rgb * (1.0 - metal) * baked * (sun_light(normal, shadow) + point_lights(input.world_position, normal));
    // How much of its surroundings a surface shows (Karis' fit).
    let n_v = max(dot(normal, view), 0.0);
    let r = rough * vec4<f32>(-1.0, -0.0275, -0.572, 0.022) + vec4<f32>(1.0, 0.0425, 1.04, -0.04);
    let edge = min(r.x * r.x, exp2(-9.28 * n_v)) * r.x + r.y;
    let shown = base * (-1.04 * edge + r.z) + 1.04 * edge + r.w;
    let mirrored = reflect(-view, normal);
    var around = surroundings(mirrored, rough) * camera.ambient.rgb;
    if (natural()) {
        // In the sun it is outdoors and mirrors the sky; in deep shade it may
        // well be a room. Window glass mirrors the sky in the shade too, while
        // whoever looks is outdoors (sky_light.w says how much they are not).
        let ground = camera.ground_light.rgb * 0.6;
        let blur = 0.04 + rough * 0.6;
        var sky = sky_gradient(mirrored);
        if (rough < 0.3 && mirrored.y > 0.0) { sky = mirrored_clouds(sky, mirrored); }
        let open = mix(ground, sky, smoothstep(-blur, blur, mirrored.y));
        let glass = (1.0 - smoothstep(0.1, 0.3, rough)) * (1.0 - camera.sky_light.w);
        around = mix(around * 0.7, open, max(0.25 + 0.75 * shadow, glass));
    }
    var gloss = around * shown;
    gloss += gleam(normal, view, camera.sun.xyz, base, rough) * camera.sun_color.rgb * shadow * key_strength() * 1.2;
    let count = lamp_count();
    for (var i = 0u; i < count; i += 1u) {
        let to_light = camera.lights[i * 2u].xyz - input.world_position;
        let d = length(to_light);
        if (d >= abs(camera.lights[i * 2u].w)) { continue; }
        gloss += gleam(normal, view, to_light / max(d, 0.001), base, rough) * lamp_light(i, to_light, d);
    }
    if (painted) { gloss += night_glow(texel.rgb, input, surface); }
    // Gloss is as bright on glass as on anything else.
    let alpha = texel.a * input.color.a;
    let hides = clamp(max(alpha, max(gloss.r, max(gloss.g, gloss.b))), 0.0, 1.0);
    return vec4<f32>((dull * alpha + gloss) * bright / max(hides, 0.001), hides);
}
fn hazy(color: vec4<f32>, world_position: vec3<f32>) -> vec4<f32> {
    let density = 0.00045 * max(camera.environment.w, 0.2);
    let haze = (1.0 - exp(-distance(world_position, camera.eye.xyz) * density)) * camera.environment.x;
    return vec4<f32>(mix(color.rgb, haze_color(world_position), haze), color.a);
}
@fragment fn fs_main(input: VertexOut) -> @location(0) vec4<f32> { return solid(input); }
fn solid(input: VertexOut) -> vec4<f32> {
    // Derivatives are taken before any discard.
    let face = face_normal(input.world_position);
    let shadow = sun_shadow(input.world_position, face);
    let texel = textureSample(image, image_sampler, input.uv);
    let surface = textureSample(surface_image, image_sampler, input.uv);
    let bumpy = bumpy_normal(input, face, surface);
    if (surface.a > 0.04) {
        if (HOLES && texel.a * input.color.a < 0.5) { discard; }
        let color = material(vec4<f32>(texel.rgb, 1.0), input, bumpy, surface, shadow);
        return hazy(vec4<f32>(color.rgb * color.a, 1.0), input.world_position);
    }
    if (follows_music(input.color.a)) { return music_glow(texel, input, false); }
    let normal = face;
    let light = sun_light(normal, shadow) + point_lights(input.world_position, normal);
    let color = texel * input.color;
    if (HOLES && color.a < 0.5) { discard; }
    return shade(color, input, light, normal);
}
// Small waves drifting two ways: how much the surface leans east and south.
fn waves(p: vec2<f32>, time: f32) -> vec2<f32> {
    let a = p * 0.35 + time * vec2<f32>(0.22, 0.13);
    let b = p * 1.1 - time * vec2<f32>(0.25, 0.4);
    let c = p * 3.1 + time * vec2<f32>(-0.5, 0.6);
    let step = 0.35;
    let here = vec3<f32>(noise(a), noise(b), noise(c));
    let east = vec3<f32>(noise(a + vec2<f32>(step, 0.0)), noise(b + vec2<f32>(step, 0.0)), noise(c + vec2<f32>(step, 0.0)));
    let south = vec3<f32>(noise(a + vec2<f32>(0.0, step)), noise(b + vec2<f32>(0.0, step)), noise(c + vec2<f32>(0.0, step)));
    let size = vec3<f32>(0.10, 0.10, 0.07) / step;
    return vec2<f32>(dot(here - east, size), dot(here - south, size));
}
// Water over what `solid` or `see_through` made of it: the sky mirrored in
// waves, and the sun as a glittering road.
fn watery(under: vec4<f32>, input: VertexOut, face: vec3<f32>) -> vec4<f32> {
    // Pools often share a mesh with their walls.
    if (face.y < 0.9) { return under; }
    let away = distance(input.world_position, camera.eye.xyz);
    let view = (camera.eye.xyz - input.world_position) / max(away, 0.001);
    let calm = 1.0 / (1.0 + away * 0.012);
    let lean = waves(input.world_position.xz, camera.horizon.w) * (0.25 + 0.75 * calm);
    let normal = normalize(vec3<f32>(lean.x, 1.0, lean.y));
    var mirrored = reflect(-view, normal);
    mirrored.y = abs(mirrored.y);
    // Seen from far away the waves lift the mirrored view off the horizon.
    let rough = 1.0 - calm;
    mirrored = normalize(mirrored + vec3<f32>(0.0, 0.12 * rough, 0.0));
    let fresnel = 0.02 + 0.98 * pow(1.0 - max(dot(normal, view), 0.0), 5.0) * (1.0 - 0.45 * rough);
    let shadow = sun_shadow(input.world_position, face);
    let glitter = gleam(normal, view, camera.sun.xyz, vec3<f32>(0.02), 0.16 + 0.22 * rough);
    let mirror = sky_gradient(mirrored) * fresnel;
    // Deep water swallows light: its own colour is darker than its picture.
    let deep = under.rgb * mix(0.55, 1.0, fresnel);
    let density = 0.00045 * max(camera.environment.w, 0.2);
    let haze = (1.0 - exp(-away * density)) * camera.environment.x;
    let shine = (mirror + glitter * camera.sun_color.rgb * shadow * 1.5) * (1.0 - haze);
    let hides = clamp(under.a + fresnel * (1.0 - under.a), 0.02, 1.0);
    return vec4<f32>((deep * under.a * (1.0 - fresnel * (1.0 - haze)) + shine) / hides, hides);
}
@fragment fn fs_water(input: VertexOut) -> @location(0) vec4<f32> {
    let face = face_normal(input.world_position);
    let color = watery(solid(input), input, face);
    return vec4<f32>(color.rgb * color.a, 1.0);
}
@fragment fn fs_water_blended(input: VertexOut) -> @location(0) vec4<f32> {
    let face = face_normal(input.world_position);
    return watery(see_through(input), input, face);
}
@fragment fn fs_blended(input: VertexOut) -> @location(0) vec4<f32> { return see_through(input); }
fn see_through(input: VertexOut) -> vec4<f32> {
    // Derivatives are taken before any discard.
    let face = face_normal(input.world_position);
    let shadow = sun_shadow(input.world_position, face);
    let texel = textureSample(image, image_sampler, input.uv);
    let surface = textureSample(surface_image, image_sampler, input.uv);
    let bumpy = bumpy_normal(input, face, surface);
    if (surface.a > 0.04) {
        let color = material(texel, input, bumpy, surface, shadow);
        return hazy(color, input.world_position);
    }
    if (follows_music(input.color.a)) { return music_glow(texel, input, true); }
    let normal = face;
    let light = sun_light(normal, shadow) + point_lights(input.world_position, normal);
    let color = texel * input.color;
    if (color.a < 0.04) { discard; }
    return shade(color, input, light, normal);
}
// A script's marker has its own colour, day and night.
@fragment fn fs_marker(input: VertexOut) -> @location(0) vec4<f32> { return input.color; }
// A video screen gives its own light. The pictures come blue first.
@fragment fn fs_screen(input: VertexOut) -> @location(0) vec4<f32> {
    let color = textureSample(image, image_sampler, input.uv).bgr;
    let density = 0.00045 * max(camera.environment.w, 0.2);
    let haze = (1.0 - exp(-distance(input.world_position, camera.eye.xyz) * density)) * camera.environment.x;
    return vec4<f32>(mix(color, haze_color(input.world_position), haze), 1.0);
}
struct SkyOut {
    @builtin(position) position: vec4<f32>,
    @location(0) screen: vec2<f32>,
};
// One triangle over the whole view, as far away as there is.
@vertex fn vs_sky(@builtin(vertex_index) index: u32) -> SkyOut {
    let p = vec2<f32>(f32((index << 1u) & 2u), f32(index & 2u)) * 2.0 - 1.0;
    var out: SkyOut;
    out.position = vec4<f32>(p, 0.0, 1.0);
    out.screen = p;
    return out;
}
// The way a point on the screen looks, from the rows of the camera matrix.
fn view_ray(screen: vec2<f32>) -> vec3<f32> {
    let m = transpose(camera.view_projection);
    // Both planes hold every point seen at this spot; they cross in the ray.
    let a = m[0].xyz - m[3].xyz * screen.x;
    let b = m[1].xyz - m[3].xyz * screen.y;
    let ray = normalize(cross(a, b));
    return ray * select(-1.0, 1.0, dot(ray, m[3].xyz) > 0.0);
}
// Where on the cloud layer a ray meets it.
fn cloud_place(ray: vec3<f32>) -> vec2<f32> {
    return ray.xz / (ray.y + 0.14) * 1.3 + camera.horizon.w * vec2<f32>(0.004, 0.0015);
}
// How much of the sky a cloud this thick hides.
fn cloud_cover(thick: f32, edge: f32, up: f32) -> f32 {
    return smoothstep(edge, edge + 0.26, thick) * smoothstep(0.0, 0.16, up) * 0.93;
}
fn cloud_edge() -> f32 { return 0.74 - camera.zenith.w * 0.62; }
// The clouds of `fs_sky` as glass shows them: without their shading.
fn mirrored_clouds(sky: vec3<f32>, ray: vec3<f32>) -> vec3<f32> {
    let light = camera.horizon.rgb * 0.75 + camera.glow.rgb * 0.35 + camera.sun_color.rgb * 0.35;
    return mix(sky, light, cloud_cover(cloud_noise(cloud_place(ray)), cloud_edge(), ray.y));
}
fn cloud_noise(at: vec2<f32>) -> f32 {
    var p = at;
    var sum = 0.0;
    var size = 0.5;
    for (var i = 0; i < 5; i += 1) {
        sum += noise(p) * size;
        p = mat2x2<f32>(1.6, 1.2, -1.2, 1.6) * p + 7.3;
        size *= 0.5;
    }
    return sum;
}
@fragment fn fs_sky(input: SkyOut) -> @location(0) vec4<f32> {
    let ray = view_ray(input.screen);
    var color = sky_gradient(ray);
    let to_sun = dot(ray, camera.sky_sun.xyz);
    let clear = smoothstep(-0.02, 0.03, ray.y);
    // Bright air round the sun, then the sun itself: far brighter than the
    // screen can show, so it burns out as in a photograph.
    let sunlight = camera.sun_color.rgb * f32(camera.sky_sun.y > 0.0);
    let halo = pow(max(to_sun, 0.0), 24.0) * 0.16 + pow(max(to_sun, 0.0), 400.0) * 0.7;
    var lamp = sunlight * smoothstep(0.99985, 0.99993, to_sun) * 24.0;
    let to_moon = dot(ray, camera.moon.xyz);
    let night = camera.glow.w;
    let face = 0.75 + 0.35 * noise(ray.xy * 90.0);
    lamp += vec3<f32>(0.85, 0.9, 1.0) * smoothstep(0.99975, 0.99985, to_moon) * face * night;
    lamp += vec3<f32>(0.03, 0.04, 0.07) * pow(max(to_moon, 0.0), 60.0) * night;
    if (night > 0.0 && ray.y > 0.0) {
        // One star in a few of the cells of a cube round the camera.
        let grid = ray * 160.0;
        let cell = floor(grid);
        let pick = hash(cell.xy + cell.z * 17.3);
        let dot_size = length(fract(grid) - 0.5);
        let star = f32(pick > 0.985) * smoothstep(0.32, 0.05, dot_size) * fract(pick * 731.0);
        lamp += vec3<f32>(0.75, 0.82, 1.0) * star * night * smoothstep(0.0, 0.25, ray.y);
    }
    color += lamp * clear;
    if (ray.y > 0.0) {
        let at = cloud_place(ray);
        let thick = cloud_noise(at);
        let edge = cloud_edge();
        let cover = cloud_cover(thick, edge, ray.y);
        if (cover > 0.0) {
            // Thinner towards the sun means the light comes through here.
            let ahead = cloud_noise(at + camera.sky_sun.xz * 0.16);
            let lit = clamp(0.55 + (thick - ahead) * 2.6 - (thick - edge) * 0.5, 0.0, 1.0);
            let dark = mix(camera.zenith.rgb, camera.horizon.rgb, 0.65) * 0.85;
            let light = camera.horizon.rgb * 0.75 + camera.glow.rgb * 0.35 + camera.sun_color.rgb * 0.5;
            let rim = sunlight * pow(max(to_sun, 0.0), 12.0) * (1.0 - cover) * 0.8;
            color = mix(color, mix(dark, light, lit) + rim, cover);
        }
    }
    return vec4<f32>(color + sunlight * halo * clear, 1.0);
}
// Only how far away something is: see `Undercoat` in main.rs.
@fragment fn fs_undercoat() {}
// Covers the part of the shadow map in the viewport with nothing.
@vertex fn vs_wipe(@builtin(vertex_index) index: u32) -> @builtin(position) vec4<f32> {
    return vec4<f32>(vec2<f32>(f32((index << 1u) & 2u), f32(index & 2u)) * 2.0 - 1.0, 1.0, 1.0);
}
struct ShadowOut {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
    @location(1) alpha: f32,
};
@vertex fn vs_shadow(input: VertexIn) -> ShadowOut { return shadow_vertex(input, camera.light); }
@vertex fn vs_shadow_far(input: VertexIn) -> ShadowOut { return shadow_vertex(input, camera.light_far); }
fn shadow_vertex(input: VertexIn, light: mat4x4<f32>) -> ShadowOut {
    var out: ShadowOut;
    out.position = light * vec4<f32>(placed(input, vec4<f32>(input.position, 1.0)), 1.0);
    out.uv = input.uv;
    out.alpha = select(input.color.a, 1.0, input.color.a < 0.0);
    return out;
}
@fragment fn fs_shadow(input: ShadowOut) {
    let alpha = select(input.alpha, music_alpha(input.alpha), follows_music(input.alpha));
    if (textureSample(image, image_sampler, input.uv).a * alpha < 0.5) { discard; }
}
// Night glows from original 2DFX lights, drawn additively after the scene.
// Colour alpha 1 marks night-only lights, 0.5 always-lit ones.
fn glow_visibility(alpha: f32) -> f32 {
    if (follows_music(alpha)) { return music_level(alpha); }
    let night = 1.0 - camera.sun.w;
    return select(night, max(night, 0.35), alpha < 0.75);
}
@vertex fn vs_corona(input: VertexIn) -> VertexOut {
    let to_eye = camera.eye.xyz - input.position;
    let distance = max(length(to_eye), 0.001);
    let forward = to_eye / distance;
    let right = normalize(cross(vec3<f32>(0.0, 1.0, 0.0), forward) + vec3<f32>(1e-5, 0.0, 0.0));
    let up = cross(forward, right);
    // Pull the sprite towards the camera so the lamp does not hide its glow,
    // and grow it gently with distance so far lamps stay visible.
    let centre = input.position + forward * min(0.6, distance * 0.5);
    let world = centre + (right * input.uv.x + up * input.uv.y) * (1.0 + distance * 0.004);
    var out: VertexOut;
    out.position = camera.view_projection * vec4<f32>(world, 1.0);
    out.uv = sign(input.uv);
    out.color = input.color;
    out.world_position = world;
    return out;
}
@fragment fn fs_corona(input: VertexOut) -> @location(0) vec4<f32> {
    let r2 = dot(input.uv, input.uv);
    // A small bright lamp in a faint halo.
    let falloff = max(exp(-r2 * 30.0) + 0.3 * exp(-r2 * 4.0) - 0.3 * exp(-4.0), 0.0);
    return vec4<f32>(input.color.rgb * falloff * glow_visibility(input.color.a) * 1.6, 1.0);
}
@fragment fn fs_pool(input: VertexOut) -> @location(0) vec4<f32> {
    let edge = max(1.0 - dot(input.uv, input.uv), 0.0);
    // Where the lamp itself lights the ground per pixel, no pool is painted.
    let far = distance(input.world_position, camera.eye.xyz) / max(camera.point.y, 0.001);
    // Pools of the original map's lights, which never do, have less alpha.
    let painted = select(clamp(far * 4.0 - 3.0, 0.0, 1.0), 1.0, input.color.a < 0.95);
    return vec4<f32>(input.color.rgb * edge * edge * glow_visibility(input.color.a) * 0.45 * painted, 1.0);
}
