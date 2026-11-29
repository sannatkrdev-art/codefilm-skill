// Stage: renderer, camera and the full HDR post chain.
//
//   ScenePass   scene -> sceneRT (RGBA16F, 4x MSAA, float depth texture)
//   DofPass     CoC from depth -> half-res prefilter -> tile max -> far gather + near gather
//               (scatter-as-gather, golden-angle spiral, bright disc rims) -> full-res composite
//   FxPass      soft FX (smoke, rain, sparks, light-point bokeh sprites) drawn after the DoF into the HDR
//               buffer; each FX shader tests the scene depth itself and widens itself by its own CoC
//   Sanitize    replaces NaN / Inf / negative pixels with black. One bad pixel (a zero-length normalize,
//               a divide by zero) is spread by the bloom blur into a black rectangle; this pass stops that.
//   Bloom       three's UnrealBloomPass on HDR
//   FinalPass   CA, halation (from a bloom mip), exposure, ACES filmic, lift/gamma/gain, split toning,
//               saturation, vignette, film grain (pure function of t), dither, sRGB encode
//
// Everything is a pure function of the time passed to render(t).
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { HASH } from './glsl.js';

const SENSOR_H = 0.036; // vertical frame, full-frame sensor turned upright (36 mm tall)

const VERT = /* glsl */`varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

// --- CoC shared by the DoF and every FX shader ------------------------------------------------
export const COC_GLSL = /* glsl */`
uniform float uNear, uFar, uFocus, uCocK, uMaxCoc;
float viewDistFromDepth(float d){
  // perspective depth [0,1] -> positive view distance
  float ndc = d * 2.0 - 1.0;
  return (2.0 * uNear * uFar) / (uFar + uNear - ndc * (uFar - uNear));
}
// signed CoC radius in full-res pixels: negative = nearer than focus, positive = farther
float cocPx(float z){ return clamp(uCocK * (z - uFocus) / max(z, 1e-3), -uMaxCoc, uMaxCoc); }
`;

// FX chunk: depth occlusion and self-defocus helpers for shaders drawn in the FX pass.
export const FX_GLSL = COC_GLSL + /* glsl */`
uniform sampler2D uSceneDepth;
uniform sampler2D uFxBg;      // half-res copy of the DoF result (for refraction / brightness behind rain)
uniform vec2 uRes;            // full-res pixels
uniform float uProjY;         // projectionMatrix[1][1] * 0.5 * uRes.y  -> pixels per metre at distance 1
float sceneDist(vec2 suv){ return viewDistFromDepth(texture(uSceneDepth, suv).x); }
// 1 when the fragment at view distance z is in front of the scene, soft over 'soft' metres
float depthVis(vec2 suv, float z, float soft){ return clamp((sceneDist(suv) - z) / soft, 0.0, 1.0); }
`;

function makeQuadMat(frag, uniforms, defines = {}) {
  return new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: frag, uniforms, defines, depthTest: false, depthWrite: false });
}

// ------------------------------------------------------------------------------------------------
class ScenePass extends Pass {
  constructor(stage) { super(); this.stage = stage; this.needsSwap = false; this.clear = true; }
  render(renderer) {
    const s = this.stage;
    renderer.setRenderTarget(s.sceneRT);
    renderer.setClearColor(0x000000, 1);
    renderer.clear(true, true, true);
    renderer.render(s.scene, s.camera);
  }
}

// ------------------------------------------------------------------------------------------------
const PREP_FRAG = COC_GLSL + /* glsl */`
uniform sampler2D tColor, tDepth; uniform vec2 fullRes; varying vec2 vUv;
void main(){
  vec2 o = 0.5 / fullRes;
  float d0 = texture(tDepth, vUv + vec2(-o.x, -o.y)).x;
  float d1 = texture(tDepth, vUv + vec2( o.x, -o.y)).x;
  float d2 = texture(tDepth, vUv + vec2(-o.x,  o.y)).x;
  float d3 = texture(tDepth, vUv + vec2( o.x,  o.y)).x;
  float dmin = min(min(d0, d1), min(d2, d3));
  vec3 c0 = texture(tColor, vUv + vec2(-o.x, -o.y)).rgb;
  vec3 c1 = texture(tColor, vUv + vec2( o.x, -o.y)).rgb;
  vec3 c2 = texture(tColor, vUv + vec2(-o.x,  o.y)).rgb;
  vec3 c3 = texture(tColor, vUv + vec2( o.x,  o.y)).rgb;
  vec3 c = (c0 + c1 + c2 + c3) * 0.25;
  c = min(c, vec3(200.0));
  // half-res pixel radius
  gl_FragColor = vec4(c, cocPx(viewDistFromDepth(dmin)) * 0.5);
}`;

const TILE_FRAG = /* glsl */`
uniform sampler2D tPrep; uniform vec2 halfRes; varying vec2 vUv;
void main(){
  ivec2 base = ivec2(floor(gl_FragCoord.xy)) * 8;
  ivec2 lim = ivec2(halfRes) - 1;
  float m = 0.0;
  for (int y = 0; y < 8; y++) for (int x = 0; x < 8; x++){
    ivec2 p = min(base + ivec2(x, y), lim);
    m = max(m, abs(texelFetch(tPrep, p, 0).a));
  }
  gl_FragColor = vec4(m, 0.0, 0.0, 1.0);
}`;

const GATHER_FRAG = /* glsl */`
uniform sampler2D tPrep, tTile; uniform vec2 halfRes, tileRes; uniform float rimK; varying vec2 vUv;
#define NS 160
void main(){
  vec4 c = texture(tPrep, vUv);
  float R = 0.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) R = max(R, texture(tTile, vUv + vec2(float(i), float(j)) / tileRes).r);
  float cc = c.a;
#ifdef NEAR
  if (R < 1.0) { gl_FragColor = vec4(0.0); return; }
#else
  if (R < 0.5 || cc < 0.5 && cc > -0.5 && R < 1.0) { gl_FragColor = vec4(c.rgb, 1.0); return; }
#endif
  R += 0.5;
  vec3 acc = vec3(0.0); float ws = 0.0;
#ifndef NEAR
  { float re = max(cc, 0.0); float w = 1.0 / (re * re + 1.0); acc += c.rgb * w; ws += w; }
#endif
  for (int i = 0; i < NS; i++){
    float fi = float(i);
    float r = sqrt((fi + 0.5) / float(NS)) * R;
    float a = fi * 2.39996323;
    vec2 off = vec2(cos(a), sin(a)) * r;
    vec4 s = textureLod(tPrep, vUv + off / halfRes, 0.0);
    float cs = s.a;
#ifdef NEAR
    float re = -cs;
    if (re < 1.0) continue;
    float w = clamp(re - r + 0.75, 0.0, 1.0);
    w *= 1.0 + rimK * smoothstep(re * 0.6, re, r) * smoothstep(3.0, 6.0, re);
    w *= (R * R) / (float(NS) * re * re);
#else
    if (cs < -0.5) continue;           // near-field samples are handled by the near layer
    float re = max(cs, 0.0);
    if (cc > 0.0 && cs > cc) re = mix(cc, cs, 0.15);  // farther samples can't spread over a nearer centre
    float w = clamp(re - r + 0.75, 0.0, 1.0);
    w *= 1.0 + rimK * smoothstep(re * 0.6, re, r) * smoothstep(3.0, 6.0, re);
    w /= (re * re + 1.0);
#endif
    acc += s.rgb * w; ws += w;
  }
#ifdef NEAR
  gl_FragColor = vec4(acc / max(ws, 1e-5), clamp(ws * 1.15, 0.0, 1.0));
#else
  gl_FragColor = vec4(acc / max(ws, 1e-6), 1.0);
#endif
}`;

const COMPOSITE_FRAG = COC_GLSL + /* glsl */`
uniform sampler2D tColor, tDepth, tFar, tNear; uniform vec2 fullRes, halfRes; uniform int debugView; varying vec2 vUv;
vec4 tent(sampler2D t, vec2 uv){
  vec2 o = 0.75 / halfRes;
  return (texture(t, uv + vec2(-o.x, -o.y)) + texture(t, uv + vec2(o.x, -o.y)) + texture(t, uv + vec2(-o.x, o.y)) + texture(t, uv + vec2(o.x, o.y))) * 0.25;
}
vec3 turbo(float x){ x = clamp(x, 0.0, 1.0); return vec3(0.135 + x * (4.6 - x * (8.0 - x * 4.2)), 0.09 + x * (2.2 - x * 2.0), 0.1 + x * (3.8 - x * (9.0 - x * 5.6))) ; }
void main(){
  float d = texture(tDepth, vUv).x;
  float z = viewDistFromDepth(d);
  float cf = cocPx(z);
  vec3 sharp = texture(tColor, vUv).rgb;
  vec3 far = tent(tFar, vUv).rgb;
  vec4 near = tent(tNear, vUv);
  float t = smoothstep(0.7, 2.2, abs(cf));
  vec3 col = mix(sharp, far, t);
  col = mix(col, near.rgb, near.a);
  if (debugView == 1){ float v = 1.0 - log(z) / log(uFar); col = vec3(v * v); }
  else if (debugView == 2){
    float n = clamp(-cf / uMaxCoc, 0.0, 1.0), f = clamp(cf / uMaxCoc, 0.0, 1.0);
    col = vec3(0.0) + vec3(1.0, 0.35, 0.1) * sqrt(n) + vec3(0.15, 0.5, 1.0) * sqrt(f);
    col += vec3(1.0) * (1.0 - smoothstep(0.0, 1.0, abs(cf)));
    col = pow(col, vec3(2.2));
  }
  else if (debugView == 3){ col = vec3(near.a); }
  gl_FragColor = vec4(col, 1.0);
}`;

class DofPass extends Pass {
  constructor(stage, w, h) {
    super();
    this.stage = stage;
    const hw = Math.ceil(w / 2), hh = Math.ceil(h / 2);
    const tw = Math.ceil(hw / 8), th = Math.ceil(hh / 8);
    const opt = { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false };
    this.prepRT = new THREE.WebGLRenderTarget(hw, hh, opt);
    this.tileRT = new THREE.WebGLRenderTarget(tw, th, { ...opt, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    this.farRT = new THREE.WebGLRenderTarget(hw, hh, opt);
    this.nearRT = new THREE.WebGLRenderTarget(hw, hh, opt);
    const cu = stage.cocUniforms;
    const halfRes = new THREE.Vector2(hw, hh);
    this.prep = new FullScreenQuad(makeQuadMat(PREP_FRAG, { ...cu, tColor: { value: null }, tDepth: { value: null }, fullRes: { value: new THREE.Vector2(w, h) } }));
    this.tile = new FullScreenQuad(makeQuadMat(TILE_FRAG, { tPrep: { value: this.prepRT.texture }, halfRes: { value: halfRes } }));
    const gu = () => ({ tPrep: { value: this.prepRT.texture }, tTile: { value: this.tileRT.texture }, halfRes: { value: halfRes }, tileRes: { value: new THREE.Vector2(tw, th) }, rimK: stage.dofRim });
    this.far = new FullScreenQuad(makeQuadMat(GATHER_FRAG, gu()));
    this.near = new FullScreenQuad(makeQuadMat(GATHER_FRAG, gu(), { NEAR: 1 }));
    this.comp = new FullScreenQuad(makeQuadMat(COMPOSITE_FRAG, {
      ...cu, tColor: { value: null }, tDepth: { value: null }, tFar: { value: this.farRT.texture }, tNear: { value: this.nearRT.texture },
      fullRes: { value: new THREE.Vector2(w, h) }, halfRes: { value: halfRes }, debugView: stage.debugView,
    }));
  }
  render(renderer, writeBuffer) {
    const s = this.stage;
    const color = s.sceneRT.texture, depth = s.sceneRT.depthTexture;
    this.prep.material.uniforms.tColor.value = color;
    this.prep.material.uniforms.tDepth.value = depth;
    renderer.setRenderTarget(this.prepRT); this.prep.render(renderer);
    renderer.setRenderTarget(this.tileRT); this.tile.render(renderer);
    renderer.setRenderTarget(this.farRT); this.far.render(renderer);
    renderer.setRenderTarget(this.nearRT); this.near.render(renderer);
    this.comp.material.uniforms.tColor.value = color;
    this.comp.material.uniforms.tDepth.value = depth;
    renderer.setRenderTarget(writeBuffer); this.comp.render(renderer);
  }
}

// ------------------------------------------------------------------------------------------------
const COPY_FRAG = /* glsl */`uniform sampler2D tDiffuse; varying vec2 vUv; void main(){ gl_FragColor = texture(tDiffuse, vUv); }`;

class FxPass extends Pass {
  constructor(stage, w, h) {
    super();
    this.stage = stage; this.needsSwap = false;
    this.bgRT = new THREE.WebGLRenderTarget(Math.ceil(w / 2), Math.ceil(h / 2), { type: THREE.HalfFloatType, depthBuffer: false });
    this.copy = new FullScreenQuad(makeQuadMat(COPY_FRAG, { tDiffuse: { value: null } }));
  }
  render(renderer, writeBuffer, readBuffer) {
    const s = this.stage;
    if (!s.fxScene.children.length) return;
    this.copy.material.uniforms.tDiffuse.value = readBuffer.texture;
    renderer.setRenderTarget(this.bgRT); this.copy.render(renderer);
    s.fxUniforms.uFxBg.value = this.bgRT.texture;
    const ac = renderer.autoClear;
    renderer.autoClear = false;
    renderer.setRenderTarget(readBuffer);
    renderer.render(s.fxScene, s.camera);
    renderer.autoClear = ac;
  }
}

// ------------------------------------------------------------------------------------------------
const SANITIZE_FRAG = /* glsl */`
uniform sampler2D tDiffuse; varying vec2 vUv;
void main(){
  vec3 c = texture(tDiffuse, vUv).rgb;
  bool bad = any(isnan(c)) || any(isinf(c));
  gl_FragColor = vec4(bad ? vec3(0.0) : clamp(c, 0.0, 6.0e4), 1.0);
}`;

class SanitizePass extends Pass {
  constructor() {
    super();
    this.quad = new FullScreenQuad(makeQuadMat(SANITIZE_FRAG, { tDiffuse: { value: null } }));
  }
  render(renderer, writeBuffer, readBuffer) {
    this.quad.material.uniforms.tDiffuse.value = readBuffer.texture;
    renderer.setRenderTarget(writeBuffer);
    this.quad.render(renderer);
  }
}

// ------------------------------------------------------------------------------------------------
const FINAL_FRAG = HASH + /* glsl */`
uniform sampler2D tDiffuse, tHal; uniform vec2 res; uniform float uTime, exposure, caAmt, vigAmt, grainAmt, halAmt, sat, contrast, splitAmt, splitBalance;
uniform vec3 lift, gammaV, gain, shadowTint, highTint; uniform int bypass, debugView; varying vec2 vUv;
uniform float uFade, uTitleA; uniform sampler2D tTitle;
vec3 RRTAndODTFit(vec3 v){ vec3 a = v * (v + 0.0245786) - 0.000090537; vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081; return a / b; }
vec3 acesFilmic(vec3 c){
  const mat3 ACESIn = mat3(0.59719, 0.07600, 0.02840, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777);
  const mat3 ACESOut = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602);
  c = ACESIn * c; c = RRTAndODTFit(c); c = ACESOut * c; return clamp(c, 0.0, 1.0);
}
vec3 srgbEncode(vec3 c){ c = clamp(c, 0.0, 1.0); return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
float luma(vec3 c){ return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
float gauss(vec2 p, float f){ // approx gaussian from two uniforms
  float a = hash21(p + f * 17.13), b = hash21(p * 1.37 + f * 31.7 + 5.1), c = hash21(p * 0.73 + f * 11.9 + 9.7);
  return (a + b + c) - 1.5;
}
void main(){
  vec2 uv = vUv;
  vec3 col;
  if (debugView > 0){ gl_FragColor = vec4(srgbEncode(texture(tDiffuse, uv).rgb), 1.0); return; }
  vec2 dc = uv - 0.5; float aspect = res.x / res.y; vec2 dca = vec2(dc.x * aspect, dc.y);
  float r2 = dot(dca, dca);
  if (bypass == 1){
    col = texture(tDiffuse, uv).rgb * exposure;
    gl_FragColor = vec4(srgbEncode(col), 1.0); return;
  }
  // lateral chromatic aberration growing toward the edges (5 taps, spectral weights)
  vec2 caOff = dc * caAmt * r2;
  vec3 s0 = texture(tDiffuse, uv - caOff).rgb, s1 = texture(tDiffuse, uv - caOff * 0.5).rgb, s2 = texture(tDiffuse, uv).rgb;
  vec3 s3 = texture(tDiffuse, uv + caOff * 0.5).rgb, s4 = texture(tDiffuse, uv + caOff).rgb;
  col = vec3(s0.r * 0.5 + s1.r * 0.35 + s2.r * 0.15, s1.g * 0.25 + s2.g * 0.5 + s3.g * 0.25, s2.b * 0.15 + s3.b * 0.35 + s4.b * 0.5);
  // halation: red-orange glow bleeding from the brightest points (blurred bloom mip)
  vec3 h = texture(tHal, uv).rgb;
  float hl = max(luma(h) - 0.05, 0.0);
  col += halAmt * hl * vec3(1.0, 0.28, 0.10);
  col *= exposure;
  col = acesFilmic(col);
  // grade in a perceptual (gamma 2.2) space
  vec3 g = pow(max(col, 0.0), vec3(1.0 / 2.2));
  g = gain * (g + lift * (1.0 - g));
  g = pow(max(g, 0.0), 1.0 / gammaV);
  float L = luma(g);
  float wsh = 1.0 - smoothstep(0.0, 0.55 + splitBalance, L);
  float whi = smoothstep(0.35 + splitBalance, 1.0, L);
  g += splitAmt * (shadowTint * wsh + highTint * whi);
  L = luma(g);
  g = mix(vec3(L), g, sat);
  g = mix(g, smoothstep(0.0, 1.0, g), contrast);
  // vignette (optical, slightly oval)
  float v = smoothstep(1.05, 0.2, length(dca * vec2(1.0, 0.92)) * 1.15);
  g *= mix(1.0, v, vigAmt);
  g = max(g, 0.0);
  col = pow(g, vec3(2.2));
  vec3 o = srgbEncode(col) * uFade;
  o += texture(tTitle, uv).rgb * uTitleA;
  // film grain: pure function of the frame index, stronger in the mid-tones, slightly coloured
  float frame = floor(uTime * 24.0 + 0.5);
  vec2 p = floor(gl_FragCoord.xy);
  float n = gauss(p, frame) * 0.55 + gauss(floor(p * 0.5) + 311.0, frame) * 0.45;
  vec3 nc = vec3(n) + 0.25 * vec3(gauss(p + 71.0, frame), gauss(p + 143.0, frame), gauss(p + 197.0, frame));
  float lo = luma(o);
  float amp = grainAmt * (0.35 + 2.4 * lo * (1.0 - lo));
  o += nc * amp;
  o += (hash21(p + frame * 7.31) - 0.5) / 255.0;
  gl_FragColor = vec4(o, 1.0);
}`;

class FinalPass extends Pass {
  constructor(stage, w, h, uniforms) {
    super();
    this.stage = stage;
    this.quad = new FullScreenQuad(makeQuadMat(FINAL_FRAG, uniforms));
    this.uniforms = uniforms;
  }
  render(renderer, writeBuffer, readBuffer) {
    this.uniforms.tDiffuse.value = readBuffer.texture;
    renderer.setRenderTarget(this.renderToScreen ? null : writeBuffer);
    this.quad.render(renderer);
  }
}

// ------------------------------------------------------------------------------------------------
export function createStage({ canvas, width = 1080, height = 1920 } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance', alpha: false, stencil: false });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x000000);
  const fxScene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, width / height, 0.03, 4000);

  const sceneRT = new THREE.WebGLRenderTarget(width, height, { type: THREE.HalfFloatType, samples: 4, depthBuffer: true });
  sceneRT.depthTexture = new THREE.DepthTexture(width, height, THREE.FloatType);
  sceneRT.depthTexture.minFilter = THREE.NearestFilter;
  sceneRT.depthTexture.magFilter = THREE.NearestFilter;

  const cocUniforms = {
    uNear: { value: camera.near }, uFar: { value: camera.far }, uFocus: { value: 1.2 }, uCocK: { value: 0 }, uMaxCoc: { value: 44 },
  };
  const fxUniforms = {
    ...cocUniforms,
    uSceneDepth: { value: sceneRT.depthTexture }, uFxBg: { value: null }, uRes: { value: new THREE.Vector2(width, height) },
    uProjY: { value: 1 }, uTime: { value: 0 },
  };

  const stage = {
    renderer, scene, fxScene, camera, sceneRT, cocUniforms, fxUniforms,
    dofRim: { value: 0.7 }, debugView: { value: 0 },
    width, height,
    lens: { focus: 1.2, fstop: 2.0, focal: 85, cocScale: 1 },
  };

  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(width, height, { type: THREE.HalfFloatType }));
  composer.setPixelRatio(1);
  composer.setSize(width, height);
  const scenePass = new ScenePass(stage);
  const dofPass = new DofPass(stage, width, height);
  const fxPass = new FxPass(stage, width, height);
  const bloomPass = new UnrealBloomPass(new THREE.Vector2(width, height), 0.55, 0.55, 1.4);
  const finalUniforms = {
    tDiffuse: { value: null }, tHal: { value: bloomPass.renderTargetsVertical[1].texture }, res: { value: new THREE.Vector2(width, height) },
    uTime: { value: 0 }, exposure: { value: 1.0 }, caAmt: { value: 0.012 }, vigAmt: { value: 0.55 }, grainAmt: { value: 0.022 },
    halAmt: { value: 0.35 }, sat: { value: 1.08 }, contrast: { value: 0.12 }, splitAmt: { value: 1.0 }, splitBalance: { value: 0.0 },
    lift: { value: new THREE.Vector3(0.012, 0.018, 0.03) }, gammaV: { value: new THREE.Vector3(1.0, 1.0, 1.0) }, gain: { value: new THREE.Vector3(1.0, 0.99, 0.97) },
    shadowTint: { value: new THREE.Vector3(-0.02, 0.012, 0.03) }, highTint: { value: new THREE.Vector3(0.03, 0.01, -0.025) },
    bypass: { value: 0 }, debugView: stage.debugView,
    uFade: { value: 1 }, uTitleA: { value: 0 }, tTitle: { value: new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1) },
  };
  finalUniforms.tTitle.value.needsUpdate = true;
  const finalPass = new FinalPass(stage, width, height, finalUniforms);
  composer.addPass(scenePass);
  composer.addPass(dofPass);
  composer.addPass(fxPass);
  composer.addPass(new SanitizePass());
  composer.addPass(bloomPass);
  composer.addPass(finalPass);

  function updateLens() {
    const { focus, fstop, focal, cocScale } = stage.lens;
    const f = focal / 1000;
    camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(SENSOR_H / 2 / f));
    camera.updateProjectionMatrix();
    // thin lens: blur-circle diameter on sensor for an object at z: A f |z-F| / (z (F-f)),  A = f/N
    const A = fstop > 0 ? f / fstop : 0;
    const k = A * f / Math.max(focus - f, 1e-3); // * (z-F)/z  -> metres on sensor (diameter)
    cocUniforms.uCocK.value = 0.5 * k / SENSOR_H * height * cocScale; // radius in pixels
    cocUniforms.uFocus.value = focus;
  }
  updateLens();

  stage.composer = composer;
  stage.passes = { scenePass, dofPass, fxPass, bloomPass, finalPass };
  stage.final = finalUniforms;

  stage.setFocus = (distance, aperture = stage.lens.fstop, focalLength = stage.lens.focal) => {
    stage.lens.focus = distance; stage.lens.fstop = aperture; stage.lens.focal = focalLength;
    updateLens();
  };
  stage.setCocScale = (k) => { stage.lens.cocScale = k; updateLens(); };
  stage.setMaxCoc = (px) => { cocUniforms.uMaxCoc.value = px; };
  stage.setExposure = (k) => { finalUniforms.exposure.value = k; };
  // fade: 1 = picture, 0 = black; title: a texture (display-referred) added on top with alpha a
  stage.setFade = (k) => { finalUniforms.uFade.value = k; };
  stage.setTitle = (tex, a) => { if (tex) finalUniforms.tTitle.value = tex; finalUniforms.uTitleA.value = a; };
  stage.setBloom = (strength, radius, threshold) => {
    if (strength !== undefined) bloomPass.strength = strength;
    if (radius !== undefined) bloomPass.radius = radius;
    if (threshold !== undefined) bloomPass.threshold = threshold;
  };
  // opts: { bypass, lift:[r,g,b], gamma:[], gain:[], shadowTint:[], highTint:[], split, splitBalance, saturation, contrast,
  //         vignette, grain, ca, halation }
  stage.setGrade = (o = {}) => {
    const u = finalUniforms;
    const v3 = (k, a) => { if (a) u[k].value.set(a[0], a[1], a[2]); };
    if (o.bypass !== undefined) u.bypass.value = o.bypass ? 1 : 0;
    v3('lift', o.lift); v3('gammaV', o.gamma); v3('gain', o.gain); v3('shadowTint', o.shadowTint); v3('highTint', o.highTint);
    if (o.split !== undefined) u.splitAmt.value = o.split;
    if (o.splitBalance !== undefined) u.splitBalance.value = o.splitBalance;
    if (o.saturation !== undefined) u.sat.value = o.saturation;
    if (o.contrast !== undefined) u.contrast.value = o.contrast;
    if (o.vignette !== undefined) u.vigAmt.value = o.vignette;
    if (o.grain !== undefined) u.grainAmt.value = o.grain;
    if (o.ca !== undefined) u.caAmt.value = o.ca;
    if (o.halation !== undefined) u.halAmt.value = o.halation;
  };
  // 'none' | 'depth' | 'coc' | 'near'
  stage.setDebug = (mode) => { stage.debugView.value = { none: 0, depth: 1, coc: 2, near: 3 }[mode] || 0; };
  stage.add = (o) => scene.add(o);
  stage.addFX = (o) => fxScene.add(o);

  stage.render = (t = 0) => {
    camera.updateMatrixWorld();
    cocUniforms.uNear.value = camera.near; cocUniforms.uFar.value = camera.far;
    fxUniforms.uProjY.value = camera.projectionMatrix.elements[5] * 0.5 * height;
    fxUniforms.uTime.value = t;
    finalUniforms.uTime.value = t;
    composer.render(1 / 30);
  };
  stage.resize = (w, h) => {
    renderer.setSize(w, h, false);
    camera.aspect = w / h; camera.updateProjectionMatrix();
    console.warn('stage.resize: post targets are built for the start size; rebuild the stage for a new size');
  };
  return stage;
}
