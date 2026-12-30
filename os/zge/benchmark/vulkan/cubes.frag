#version 450
layout(location=0) in vec3 normal;
layout(location=1) in vec3 albedo;
layout(location=2) in vec3 world;
layout(location=0) out vec4 out_colour;
void main() {
    vec3 n = normalize(normal);
    vec3 sun = normalize(vec3(-0.4,-0.65,0.8));
    vec3 eye = normalize(vec3(0.0,0.0,28.0) - world);
    float diffuse = max(dot(n,sun),0.0);
    float glint = max(dot(eye,reflect(-sun,n)),0.0);
    glint *= glint;
    glint *= glint;
    glint *= glint;
    vec3 lit = albedo*(0.24 + 0.76*diffuse) + vec3(0.4*glint*glint);
    out_colour = vec4(lit,1.0);
}
