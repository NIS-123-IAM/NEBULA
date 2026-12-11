// Wet ground drawn from world position: dark grass, muddy dirt paths and
// rain-slick cobbles. One material covers a whole area; no textures needed.
shader_type canvas_item;

uniform int kind = 0; // 0 forest floor, 1 grass, 2 dirt path, 3 cobbles
uniform vec4 base : source_color = vec4(0.15, 0.2, 0.18, 1.0);
uniform vec4 alt : source_color = vec4(0.2, 0.26, 0.22, 1.0);

varying vec2 world;

// A hash without sin(): sin() of large numbers is imprecise on GPUs, so one
// lattice corner could hash differently from each side, leaving seams.
float hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

// Gradient noise from 0 to 1: smooth, with no visible cell edges.
float noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float a = hash(i) * 6.2832;
	float b = hash(i + vec2(1.0, 0.0)) * 6.2832;
	float c = hash(i + vec2(0.0, 1.0)) * 6.2832;
	float d = hash(i + vec2(1.0, 1.0)) * 6.2832;
	float value = mix(
		mix(dot(vec2(cos(a), sin(a)), f), dot(vec2(cos(b), sin(b)), f - vec2(1.0, 0.0)), u.x),
		mix(dot(vec2(cos(c), sin(c)), f - vec2(0.0, 1.0)), dot(vec2(cos(d), sin(d)), f - vec2(1.0, 1.0)), u.x),
		u.y);
	return clamp(0.5 + value * 0.9, 0.0, 1.0);
}

// Each octave is turned, so features never line up into a grid.
vec2 turn(vec2 p) { return mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p; }

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 0.0, 1.0)).xy;
}

void fragment() {
	float n = noise(world * 0.045) * 0.5 + noise(turn(world) * 0.17 + 3.1) * 0.32
		+ noise(turn(turn(world)) * 0.7 + 7.7) * 0.18;
	vec3 c = mix(base.rgb, alt.rgb, n);
	if (kind == 3) {
		// Offset rows of rounded stones with dark wet gaps.
		vec2 g = world / vec2(6.0, 4.4);
		g.x += floor(g.y) * 0.5 + (hash(vec2(floor(g.y), 3.0)) - 0.5) * 0.4;
		vec2 f = fract(g);
		float edge = min(min(f.x, 1.0 - f.x) * 6.0, min(f.y, 1.0 - f.y) * 4.4);
		float stone = smoothstep(0.3, 1.3, edge);
		c = mix(c * 0.5, c * (0.78 + 0.3 * hash(floor(g))), stone);
		// A slow wet sheen across the stones.
		c += vec3(0.07, 0.08, 0.1) * pow(noise(world * 0.04 + vec2(TIME * 0.03, 0.0)), 3.0) * stone;
	} else if (kind == 2) {
		// Ruts and a slick of water along the path.
		c += vec3(0.05, 0.05, 0.06) * smoothstep(0.65, 0.9, noise(world * vec2(0.08, 0.3)));
	} else if (kind == 1) {
		c *= 0.92 + 0.16 * noise(world * 1.7);
	}
	COLOR = vec4(c, 1.0);
}
