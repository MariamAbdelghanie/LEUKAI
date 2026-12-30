// @ts-nocheck — tasarım prototipindeki sahnenin (scene.js) birebir modül hâli; three.js tipleri gerekmez.
/* Kan akışı: kırmızı hücreler bir lökositin ve bir blastın yanından akar. Tek tuval, sayfalar arasında taşınır.
   WebGL yoksa ya da "hareketi azalt" açıksa arka plandaki hero3d.webp görüntüsü kalır. */
import * as THREE from "three";

let R, cam, scene, red, white, blast, host, raf = 0, last = 0, time = 0, mx = 0, my = 0, dead = false, wait = 0, ready = false;
const cells = [];
const still = typeof matchMedia !== "undefined" ? matchMedia("(prefers-reduced-motion:reduce)") : { matches: true };
let seed = 7; const rnd = (a = 0, b = 1) => { seed = (seed * 16807) % 2147483647; return a + (b - a) * seed / 2147483647; };
const BOX = { x: 15, y: 7.5 };

function build() {
  const T = THREE; T.ColorManagement.enabled = true;
  R = new T.WebGLRenderer({ antialias: true, powerPreference: "low-power" });
  R.outputEncoding = T.sRGBEncoding; R.toneMapping = T.ACESFilmicToneMapping; R.toneMappingExposure = .86;
  R.domElement.setAttribute("aria-hidden", "true");
  scene = new T.Scene(); scene.background = new T.Color("#4a0a20"); scene.fog = new T.Fog("#4a0a20", 11, 31);
  cam = new T.PerspectiveCamera(35, 1, .1, 60);
  scene.add(new T.HemisphereLight("#ffd9de", "#5a0820", .38));
  const key = new T.DirectionalLight("#fff0ea", 1.05); key.position.set(-4, 8, 9); scene.add(key);
  const rim = new T.DirectionalLight("#ff7f9d", 1.3); rim.position.set(7, 3, -8); scene.add(rim);
  const low = new T.DirectionalLight("#a06bff", .35); low.position.set(3, -8, 3); scene.add(low);

  const glow = (m, hex, pow, amt) => { m.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
    totalEmissiveRadiance += vec3(${new T.Color(hex).toArray().map((v) => v.toFixed(4)).join(",")}) * pow(1. - abs(dot(normalize(normal), normalize(vViewPosition))), ${pow.toFixed(1)}) * ${amt.toFixed(2)};`); }; return m; };

  /* bikonkav disk, Evans-Fung profili */
  const pts = [], N = 34, h = (r) => Math.sqrt(Math.max(0, 1 - r * r)) * (.207 + 2.003 * r * r - 1.123 * r ** 4) * .56;
  for (let i = 0; i <= N; i++) { const r = Math.sin(i / N * Math.PI / 2); pts.push(new T.Vector2(r, -h(r))); }
  for (let i = N - 1; i >= 0; i--) { const r = Math.sin(i / N * Math.PI / 2); pts.push(new T.Vector2(r, h(r))); }
  const disc = new T.LatheGeometry(pts, 56); disc.computeVertexNormals();
  const count = 190;
  red = new T.InstancedMesh(disc, glow(new T.MeshPhysicalMaterial({ color: "#c4102c", roughness: .46, clearcoat: .22, clearcoatRoughness: .35 }), "#ff3350", 2.6, .42), count);
  red.frustumCulled = false;
  for (let i = 0; i < count; i++) {
    const z = i < 12 ? rnd(1.2, 4.5) : rnd(-17, 1.2);
    cells.push({ x: rnd(-BOX.x, BOX.x), y: rnd(-BOX.y, BOX.y), z, s: rnd(.72, .95), v: rnd(.16, .4), a: rnd(0, 6.28), b: rnd(0, 6.28), w: rnd(-.16, .16), u: rnd(-.12, .12) });
    red.setColorAt(i, new T.Color("#ffffff").lerp(new T.Color(rnd() > .5 ? "#ff9a9a" : "#c98092"), rnd(0, .7)));
  }
  scene.add(red);

  const lump = (r, amp, f, d = 48) => { const g = new T.SphereGeometry(r, d * 2, d), p = g.attributes.position, v = new T.Vector3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).normalize();
      const k = Math.sin(v.x * f + 1.3) * Math.sin(v.y * f * 1.1 + .7) * Math.sin(v.z * f * .9 + 2.1) + .5 * Math.sin(v.x * f * 2.3 + v.y * 4) * Math.sin(v.y * f * 2.1 + v.z * 3) * Math.sin(v.z * f * 2.2 + v.x * 5);
      v.multiplyScalar(r * (1 + amp * k)); p.setXYZ(i, v.x, v.y, v.z); }
    g.computeVertexNormals(); return g; };
  const nuc = () => glow(new T.MeshPhysicalMaterial({ color: "#4a1596", roughness: .55, clearcoat: .2 }), "#9a6bf0", 2.4, .4);
  const leuko = (r, lobes, grains) => { const g = new T.Group();
    lobes.forEach(([x, y, z, q]) => { const m = new T.Mesh(lump(q * r, .07, 5, 32), nuc()); m.position.set(x * r, y * r, z * r); g.add(m); });
    const gm = new T.MeshStandardMaterial({ color: "#a64fc0", roughness: .6 }), gg = new T.SphereGeometry(.021 * r, 10, 8);
    for (let i = 0; i < grains; i++) { const m = new T.Mesh(gg, gm), t = rnd(0, 6.28), c = rnd(-1, 1), q = r * rnd(.72, .88), s = Math.sqrt(1 - c * c); m.position.set(q * s * Math.cos(t), q * c, q * s * Math.sin(t)); g.add(m); }
    const shell = new T.MeshPhysicalMaterial({ color: "#cdb2ee", roughness: .38, clearcoat: .6, clearcoatRoughness: .3, transparent: true, depthWrite: false });
    shell.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace("#include <output_fragment>", `float fr = pow(1. - abs(dot(normalize(normal), normalize(vViewPosition))), 1.5);
      outgoingLight += vec3(.75,.6,1.) * fr * .35; diffuseColor.a = mix(.34, .97, fr);
      #include <output_fragment>`); };
    g.add(new T.Mesh(lump(r, .022, 15, 110), shell)); scene.add(g); return g; };
  white = leuko(2.05, [[-.34, .22, .05, .42], [-.08, -.2, .16, .4], [.32, -.1, .06, .36], [.38, .3, -.05, .3]], 150);
  blast = leuko(1.3, [[.04, .02, .05, .72]], 24);
  addEventListener("pointermove", (e) => { mx = e.clientX / innerWidth - .5; my = e.clientY / innerHeight - .5; }, { passive: true });
  new ResizeObserver(() => { if (host?.isConnected) { size(); frame(0); } }).observe(document.documentElement);
}

function size() { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; R.setPixelRatio(Math.min(devicePixelRatio, 1.75)); R.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); }

function frame(dt) { const T = THREE, a = cam.aspect, H = 8.8, W = H * a; time += dt;
  cam.position.x += (mx * 1.1 - cam.position.x) * .04; cam.position.y += (-my * .7 - cam.position.y) * .04; cam.position.z = 14; cam.lookAt(cam.position.x * .4, cam.position.y * .4, 0);
  const up = host.parentElement?.classList.contains("poster") ? 2.5 : 0;
  if (a < 1) white.position.set(W * .14, -1.75 + up, 0); else white.position.set(Math.min(W * .25, 5.6), -.15, 0);
  if (a < 1) blast.position.set(-W * .33, -3.3 + up * 1.9, -2.5); else blast.position.set(Math.min(W * .44, 10), 2.5, -4);
  white.position.y += Math.sin(time * .35) * .12; blast.position.y += Math.sin(time * .3 + 2) * .12;
  white.rotation.set(Math.sin(time * .12) * .2, -.15 + Math.sin(time * .1) * .35, time * .025); blast.rotation.set(0, time * .05, time * .03);
  const m = new T.Matrix4(), q = new T.Quaternion(), e = new T.Euler(), p = new T.Vector3(), s = new T.Vector3();
  cells.forEach((c, i) => { c.x -= c.v * dt; if (c.x < -BOX.x) c.x += 2 * BOX.x; c.a += c.w * dt; c.b += c.u * dt;
    p.set(c.x, c.y + Math.sin(time * .2 + i) * .15, c.z);
    for (const [o, r] of [[white, 2.05], [blast, 1.3]]) { if (c.z < o.position.z - 3.2) continue; const dx = p.x - o.position.x, dy = p.y - o.position.y, d = Math.hypot(dx, dy) || .01, min = r + c.s * (c.z > o.position.z ? 1.15 : .75); if (d < min) { const k = min / d; p.x = o.position.x + dx * k; p.y = o.position.y + dy * k; } }
    e.set(c.a, c.b, 0); q.setFromEuler(e); s.setScalar(c.s); red.setMatrixAt(i, m.compose(p, q, s)); });
  red.instanceMatrix.needsUpdate = true; R.render(scene, cam); }

function loop(t) { raf = 0; if (!host?.isConnected) return; const b = host.getBoundingClientRect(), on = b.bottom > 0 && b.top < innerHeight;
  if (on) frame(Math.min(.05, (t - last) / 1000)); last = t; if (!still.matches) raf = requestAnimationFrame(loop); }

/** Başlık önce belirir; sahneyi derlemek onu takılttığı için ilk kurulum kısa bir gecikmeyle yapılır. */
export function sahneyiBagla(el: HTMLElement | null) {
  host = el; if (!el || dead) return;
  try {
    if (!R) { if (!wait) wait = setTimeout(() => { ready = true; sahneyiBagla(host); }, 900); if (!ready) return; build(); }
    el.append(R.domElement); size(); frame(0); if (!raf) raf = requestAnimationFrame(loop);
  } catch { dead = true; R?.domElement.remove(); }
}
