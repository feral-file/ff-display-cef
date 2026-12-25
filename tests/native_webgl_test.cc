#include <cassert>
#include <iostream>
#include "ff1_bounds.h"

using namespace blink::ff1;
template <typename T>
std::vector<uint8_t> Bytes(std::initializer_list<T> v) {
  std::vector<uint8_t> data(v.size() * sizeof(T));
  std::memcpy(data.data(), v.begin(), data.size());
  return data;
}
int main() {
  std::string source = R"(precision highp float;
 uniform float divisor; uniform float edge;uniform float opacity;
 void main(){
 float value = 0.125;
 float noise = sin(value)*value/divisor;
 gl_FragColor = vec4(vec3(1.), value + noise >= edge ? opacity : 0.0);
 })";
  Pattern p;
  assert(p.Match(source));
  assert(p.fragment.find("discard;") != string::npos);
  auto change = [&](string old, string next) {
    auto s = source;
    s.replace(s.find(old), old.size(), next);
    return s;
  };
  assert(!Pattern().Match(change("highp", "mediump")));
  assert(!Pattern().Match(change("sin(value)", "sin(value)*4.0")));
  assert(!Pattern().Match(change("sin(value)", "fake(value)")));
  assert(!Pattern().Match("#define edge fake\n" + source));
  assert(!Pattern().Match(change("0.0);", "0.1);")));
  assert(!Pattern().Match(change("vec3(1.)", "vec3(dFdx(value))")));
  assert(!Pattern().Match(change("vec3(1.)", "vec3(f(value))")));
  assert(!Pattern().Match(change("0.125", "0.125; discard")));
  assert(!Pattern().Match(change("opacity :", "edge :")));
  string noise = change("sin(value)", "snoise(gl_FragCoord.xyz/(value*value))");
  noise.insert(noise.find("void main"), kSimplex);
  assert(Pattern().Match(noise));
  noise.replace(noise.find("42.0"), 4, "84.0");
  assert(!Pattern().Match(noise));
  Mesh mesh;
  auto positions =
      Bytes<float>({0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0});
  auto uv = Bytes<float>({0, .12f, 0, .13f, 0, .12f, 0, 0, 0, .01f, 0, 0});
  auto indices = Bytes<uint16_t>({0, 1, 2, 3, 4, 5});
  assert(mesh.Init(positions, uv, indices));
  assert(!Mesh().Init(positions, uv, Bytes<uint16_t>({0, 1, 6})));
  assert(!Mesh().Init(positions, uv, Bytes<uint16_t>({0, 1, 3})));
  assert(!Mesh().Init(positions, uv, Bytes<uint16_t>({0, 1})));
  Matrix m = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1};
  assert(mesh.Filter(m, m, 1, 2, .75, 1024, 1024));
  assert(mesh.kept == std::vector<uint16_t>({3, 4, 5}));
  Matrix skew = m;
  skew[5] = .00001f;
  assert(!mesh.Filter(skew, m, 1, 2, .75, 1024, 1024));
  assert(mesh.plans.size() == 1);
  skew = m;
  skew[3] = 1;
  assert(!mesh.Filter(m, skew, 1, 2, .75, 1024, 1024));
  assert(!mesh.Filter(m, m, 1, .01, .75, 1024, 1024));
  assert(!mesh.Filter(m, m, 1, 2, .001, 1024, 1024));
  std::cout << "PASS: shader admission, source changes, mesh bounds, index "
               "order, cache reuse, projection fallback\n";
}
