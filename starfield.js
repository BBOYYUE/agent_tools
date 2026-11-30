const container = document.querySelector(".star-field");
const appearance = window.matchMedia("(prefers-color-scheme: dark)");
const motion = window.matchMedia("(prefers-reduced-motion: reduce)");

const layers = [
  { count: 4000, spread: 600, size: .8, speed: .0024, opacity: .20 },
  { count: 3500, spread: 500, size: 1.2, speed: .0036, opacity: .35 },
  { count: 3000, spread: 400, size: 1.6, speed: .0060, opacity: .50 }
];

async function startStarfield() {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("webgl2", { alpha: true, antialias: true });
  if (!context) return;
  const THREE = await import("./vendor/three-r162.module.js");
  const renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(60, 1, .1, 2000);
  camera.position.z = 200;
  container.append(canvas);

  const stars = layers.map(({ count, spread, size, opacity }) => {
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < positions.length; i += 3) {
      const azimuth = Math.random() * Math.PI * 2;
      const z = Math.random() * 2 - 1;
      const radius = spread * (.5 + Math.random() * .5);
      const plane = Math.sqrt(1 - z * z) * radius;
      positions[i] = Math.cos(azimuth) * plane;
      positions[i + 1] = Math.sin(azimuth) * plane;
      positions[i + 2] = z * radius;
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    const material = new THREE.PointsMaterial({ size, opacity, transparent: true, depthWrite: false });
    const points = new THREE.Points(geometry, material);
    scene.add(points);
    return points;
  });

  let frame = 0;
  let lastTime = 0;
  let contextLost = false;

  function render() {
    if (!contextLost) renderer.render(scene, camera);
  }

  function animate(time) {
    const seconds = lastTime ? Math.min((time - lastTime) / 1000, .05) : 0;
    lastTime = time;
    stars.forEach((points, index) => {
      points.rotation.y += seconds * layers[index].speed;
      points.rotation.x += seconds * layers[index].speed * .7;
    });
    render();
    frame = requestAnimationFrame(animate);
  }

  function updateMotion() {
    cancelAnimationFrame(frame);
    lastTime = 0;
    if (contextLost || document.hidden) return;
    if (motion.matches) render();
    else frame = requestAnimationFrame(animate);
  }

  function resize() {
    camera.aspect = container.clientWidth / Math.max(1, container.clientHeight);
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    renderer.setSize(container.clientWidth, container.clientHeight, false);
    render();
  }

  function updatePalette() {
    const color = appearance.matches ? 0x58a6ff : 0x1e40af;
    stars.forEach(points => points.material.color.setHex(color));
    render();
  }

  canvas.addEventListener("webglcontextlost", event => {
    event.preventDefault();
    contextLost = true;
    container.classList.remove("is-rendered");
    updateMotion();
  });
  canvas.addEventListener("webglcontextrestored", () => {
    contextLost = false;
    resize();
    container.classList.add("is-rendered");
    updateMotion();
  });
  window.addEventListener("resize", resize, { passive: true });
  appearance.addEventListener("change", updatePalette);
  motion.addEventListener("change", updateMotion);
  document.addEventListener("visibilitychange", updateMotion);
  resize();
  updatePalette();
  container.classList.add("is-rendered");
  updateMotion();
}

startStarfield().catch(() => {
  container.replaceChildren();
  container.classList.remove("is-rendered");
});
