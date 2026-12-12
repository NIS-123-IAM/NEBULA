// Drifting fog over the world, densest along the ridge path.
shader_type canvas_item;

uniform vec4 tint : source_color = vec4(0.55, 0.62, 0.72, 1.0);
uniform float density = 0.16;
uniform vec4 ridge_rect = vec4(0.0); // x, y, width, height in world pixels
uniform float ridge_density = 0.5;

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
	vec2 drift = vec2(TIME * 6.0, TIME * 1.5);
	float n = noise(turn(world + drift) * 0.012) * 0.5 + noise(turn(turn(world - drift * 0.6)) * 0.029 + 5.3) * 0.3
		+ noise((world + drift * 0.3) * 0.071 + 1.7) * 0.2;
	vec2 near = clamp(world, ridge_rect.xy, ridge_rect.xy + ridge_rect.zw);
	float ridge = 1.0 - smoothstep(0.0, 90.0, distance(world, near));
	float amount = density * smoothstep(0.3, 0.75, n) + ridge_density * ridge * (0.55 + 0.45 * n);
	COLOR = vec4(tint.rgb, clamp(amount, 0.0, 0.75));
}
