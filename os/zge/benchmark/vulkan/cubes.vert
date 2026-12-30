#version 450
// A sparse UBO-only set makes a descriptor switch exercise the V3DV fast path.
layout(set=0, binding=15, std140) uniform Material {
    vec4 colour;
    vec4 motion;
} material;
layout(push_constant) uniform Clock { float phase; } frame;
layout(location=0) out vec3 normal;
layout(location=1) out vec3 albedo;
layout(location=2) out vec3 world;
// Outward-facing triangles on all six faces.
const int corners[36] = int[36](
    0,2,3, 0,3,1, 4,5,7, 4,7,6,
    0,4,6, 0,6,2, 1,3,7, 1,7,5,
    0,1,5, 0,5,4, 2,6,7, 2,7,3
);
const vec3 axes[6] = vec3[6](
    vec3(0,0,-1),vec3(0,0,1),vec3(-1,0,0),
    vec3(1,0,0),vec3(0,-1,0),vec3(0,1,0)
);
mat2 rotate(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }
void main() {
    int k = corners[gl_VertexIndex];
    vec3 p = vec3(k & 1, (k >> 1) & 1, (k >> 2) & 1) - 0.5;
    vec3 n = axes[gl_VertexIndex / 6];
    float layer = float(gl_InstanceIndex / 576);
    vec2 grid = vec2(gl_InstanceIndex % 32, (gl_InstanceIndex / 32) % 18)
                - vec2(15.5,8.5) + layer*vec2(0.52,0.46);
    float wave = frame.phase + 0.36*grid.x + 0.28*grid.y;
    float t = wave + material.motion.x;
    mat2 a = rotate(0.66 + 0.42*sin(t));
    mat2 b = rotate(t * 0.7);
    p.yz = a*p.yz;
    p.xz = b*p.xz;
    n.yz = a*n.yz;
    n.xz = b*n.xz;
    world = vec3(grid,1.1*sin(wave) - layer*3.4) + p*material.motion.y;
    float distance_z = 28.0 - world.z;
    gl_Position = vec4(world.xy * vec2(28.0/17.0,28.0/9.5625),
                       (distance_z - 1.0)*64.0/63.0, distance_z);
    normal = n;
    albedo = material.colour.rgb;
}
