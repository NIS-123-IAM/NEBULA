// Trees and grass bending in the wind. UV.y is how much a vertex may move:
// 0 at the roots, 1 at the tips.
shader_type canvas_item;

uniform float strength = 1.8;

void vertex() {
	vec2 w = (MODEL_MATRIX * vec4(VERTEX, 0.0, 1.0)).xy;
	float gust = 0.55 + 0.45 * sin(TIME * 0.31 + w.x * 0.003) * sin(TIME * 0.17 + 1.3);
	VERTEX.x += sin(TIME * 1.9 + w.x * 0.05 + w.y * 0.031) * strength * gust * UV.y;
}
