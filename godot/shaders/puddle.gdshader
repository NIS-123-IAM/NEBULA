// A puddle: bright enough to catch the lights around it, with rain ripples.
shader_type canvas_item;

uniform vec4 water : source_color = vec4(0.16, 0.2, 0.28, 1.0);
uniform float seed = 0.0;

float hash(float n) { return fract(sin(n) * 43758.5453); }

void fragment() {
	// UV runs from -1 to 1 across the puddle's ellipse.
	float d = length(UV);
	float edge = 1.0 - smoothstep(0.82, 1.0, d);
	vec3 c = water.rgb * (0.8 + 0.2 * (1.0 - d));
	float rings = 0.0;
	for (int i = 0; i < 4; i++) {
		float k = float(i) + seed * 7.0;
		float t = TIME * 0.9 + hash(k) * 4.0;
		float cycle = floor(t);
		vec2 center = vec2(hash(k + cycle * 1.3), hash(k * 2.1 + cycle)) * 1.2 - 0.6;
		float r = fract(t) * 0.55;
		float ring = 1.0 - smoothstep(0.0, 0.045, abs(length((UV - center) * vec2(1.0, 1.6)) - r));
		rings += ring * (1.0 - fract(t));
	}
	c += vec3(0.12, 0.14, 0.17) * rings;
	// The night sky caught along the far edge.
	c += vec3(0.1, 0.12, 0.16) * smoothstep(0.6, 0.9, d) * smoothstep(0.2, -0.6, UV.y);
	COLOR = vec4(c, edge * 0.9);
}

void light() {
	// Still water reflects the lights around it much more than the ground does.
	LIGHT = vec4(LIGHT_COLOR.rgb * LIGHT_ENERGY * (COLOR.rgb * 1.5 + vec3(0.22)), LIGHT_COLOR.a);
}
