import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';

(() => {
  'use strict';
  const root = document.getElementById('bizflow-ai');
  const canvas = document.getElementById('bizflow-ai-robot-canvas');
  const launcher = document.getElementById('bizflow-ai-launcher');
  if (!root || !canvas || !launcher) return;

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({canvas, alpha: true, antialias: true, powerPreference: 'low-power'});
  } catch (error) {
    launcher.setAttribute('aria-label', 'Open Bizflow AI assistant. 3D graphics are not available in this browser.');
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.65));
  renderer.setSize(Math.max(canvas.clientWidth, 1), Math.max(canvas.clientHeight, 1), false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.16;
  renderer.setClearColor(0x000000, 0);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, canvas.clientWidth / Math.max(canvas.clientHeight, 1), .1, 30);
  camera.position.set(.12, .28, 8.55);
  camera.lookAt(0, -.015, 0);

  // Studio reflections give the polished shell readable highlights and depth.
  const pmrem = new THREE.PMREMGenerator(renderer);
  const studio = new RoomEnvironment();
  scene.environment = pmrem.fromScene(studio, .035).texture;
  scene.environmentIntensity = .72;
  pmrem.dispose();

  scene.add(new THREE.HemisphereLight(0xd8e9ff, 0x161640, 1.45));
  const keyLight = new THREE.DirectionalLight(0xfff7f0, 2.55);
  keyLight.position.set(-3.5, 5, 5);
  scene.add(keyLight);
  const rimLight = new THREE.DirectionalLight(0x4bdcff, 2.25);
  rimLight.position.set(3.6, 2.2, -2.5);
  scene.add(rimLight);
  const violetLight = new THREE.PointLight(0x815cff, 24, 7);
  violetLight.position.set(-2.5, .3, 2.1);
  scene.add(violetLight);
  const cyanLight = new THREE.PointLight(0x28dfff, 19, 6);
  cyanLight.position.set(2.1, 1.8, 2.2);
  scene.add(cyanLight);

  const silver = new THREE.MeshPhysicalMaterial({color: 0xe8f1ff, metalness: .68, roughness: .2, clearcoat: 1, clearcoatRoughness: .14});
  const whiteArmor = new THREE.MeshPhysicalMaterial({color: 0xf4f7ff, metalness: .48, roughness: .22, clearcoat: 1, clearcoatRoughness: .12});
  const shadowMetal = new THREE.MeshPhysicalMaterial({color: 0x141a32, metalness: .76, roughness: .3, clearcoat: .85});
  const jointMetal = new THREE.MeshStandardMaterial({color: 0x68718b, metalness: .86, roughness: .24});
  const visorMaterial = new THREE.MeshPhysicalMaterial({color: 0x050b22, metalness: .42, roughness: .12, clearcoat: 1, clearcoatRoughness: .04});
  const cyan = new THREE.MeshStandardMaterial({color: 0x9cf8ff, emissive: 0x13cfff, emissiveIntensity: 2.4, metalness: .15, roughness: .18});
  const blue = new THREE.MeshStandardMaterial({color: 0x8aa8ff, emissive: 0x284cff, emissiveIntensity: 1.45, metalness: .42, roughness: .23});
  const purple = new THREE.MeshStandardMaterial({color: 0xc0a8ff, emissive: 0x673bff, emissiveIntensity: 1.3, metalness: .45, roughness: .24});

  const robot = new THREE.Group();
  scene.add(robot);
  const body = new THREE.Group();
  robot.add(body);

  function mesh(geometry, material, parent, position, scale, rotation) {
    const item = new THREE.Mesh(geometry, material);
    if (position) item.position.set(position[0], position[1], position[2]);
    if (scale) item.scale.set(scale[0], scale[1], scale[2]);
    if (rotation) item.rotation.set(rotation[0], rotation[1], rotation[2]);
    item.castShadow = false;
    item.receiveShadow = false;
    parent.add(item);
    return item;
  }

  function ball(parent, material, position, scale, widthSegments = 24, heightSegments = 16) {
    return mesh(new THREE.SphereGeometry(1, widthSegments, heightSegments), material, parent, position, scale);
  }

  function segment(parent, from, to, radius, material, radial = 16) {
    const start = new THREE.Vector3(from[0], from[1], from[2]);
    const end = new THREE.Vector3(to[0], to[1], to[2]);
    const direction = new THREE.Vector3().subVectors(end, start);
    const item = new THREE.Mesh(new THREE.CylinderGeometry(radius * .9, radius, direction.length(), radial, 1), material);
    item.position.copy(start).add(end).multiplyScalar(.5);
    item.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction.normalize());
    parent.add(item);
    return item;
  }

  function roundedPanel(width, height, depth, radius, material, parent, position) {
    const x = width / 2;
    const y = height / 2;
    const r = Math.min(radius, width / 2, height / 2);
    const shape = new THREE.Shape();
    shape.moveTo(-x + r, -y);
    shape.lineTo(x - r, -y);
    shape.quadraticCurveTo(x, -y, x, -y + r);
    shape.lineTo(x, y - r);
    shape.quadraticCurveTo(x, y, x - r, y);
    shape.lineTo(-x + r, y);
    shape.quadraticCurveTo(-x, y, -x, y - r);
    shape.lineTo(-x, -y + r);
    shape.quadraticCurveTo(-x, -y, -x + r, -y);
    const geometry = new THREE.ExtrudeGeometry(shape, {depth, bevelEnabled: true, bevelSegments: 3, steps: 1, bevelSize: .022, bevelThickness: .018, curveSegments: 8});
    geometry.center();
    return mesh(geometry, material, parent, position);
  }

  // Boots and articulated legs.
  [-1, 1].forEach((side) => {
    const leg = new THREE.Group();
    leg.position.set(side * .24, -.56, 0);
    body.add(leg);
    ball(leg, shadowMetal, [0, .05, 0], [.28, .28, .27]);
    segment(leg, [0, -.02, 0], [side * .03, -.49, .01], .19, whiteArmor);
    ball(leg, jointMetal, [side * .03, -.5, .03], [.18, .17, .18]);
    ball(leg, blue, [side * .03, -.5, .19], [.075, .055, .035]);
    segment(leg, [side * .03, -.55, .01], [side * .02, -.98, .08], .17, silver);
    ball(leg, shadowMetal, [side * .02, -.99, .1], [.17, .15, .17]);
    const boot = new THREE.Group();
    boot.position.set(side * .02, -1.08, .2);
    leg.add(boot);
    ball(boot, whiteArmor, [0, -.08, .13], [.26, .2, .42]);
    ball(boot, shadowMetal, [0, -.2, .1], [.27, .075, .36]);
    roundedPanel(.17, .06, .025, .025, cyan, boot, [0, -.19, .41]);
    ball(boot, blue, [side * .21, -.06, .12], [.055, .1, .21]);
  });

  // Waist, torso armor, chest core, and shoulder seams.
  ball(body, shadowMetal, [0, -.56, 0], [.43, .31, .31]);
  roundedPanel(.48, .16, .1, .07, silver, body, [0, -.58, .285]);
  ball(body, whiteArmor, [0, .03, 0], [.57, .66, .36], 32, 24);
  ball(body, silver, [0, .34, .08], [.48, .32, .31], 28, 20);
  roundedPanel(.4, .42, .1, .1, shadowMetal, body, [0, .08, .35]);
  roundedPanel(.3, .31, .035, .07, blue, body, [0, .08, .415]);
  roundedPanel(.22, .22, .025, .05, visorMaterial, body, [0, .08, .44]);
  const chestLetters = new THREE.Group();
  chestLetters.position.set(0, .08, .46);
  body.add(chestLetters);
  ball(chestLetters, cyan, [-.055, .015, .02], [.035, .075, .025]);
  ball(chestLetters, cyan, [.055, .015, .02], [.035, .075, .025]);
  ball(body, blue, [-.43, .39, .04], [.11, .13, .25]);
  ball(body, purple, [.43, .39, .04], [.11, .13, .25]);
  segment(body, [0, .55, 0], [0, .79, 0], .16, shadowMetal);
  const neckRing = mesh(new THREE.TorusGeometry(.18, .035, 10, 28), blue, body, [0, .67, 0], [1, 1, .72], [Math.PI / 2, 0, 0]);
  neckRing.material = blue;

  // Screen-fitted robot head with ear pods, expressive eyes, and a speaking mouth.
  const head = new THREE.Group();
  head.position.set(0, .99, 0);
  body.add(head);
  ball(head, whiteArmor, [0, .34, 0], [.68, .58, .52], 36, 28);
  ball(head, silver, [0, .72, -.015], [.37, .095, .43], 28, 18);
  roundedPanel(.96, .53, .11, .2, shadowMetal, head, [0, .34, .435]);
  roundedPanel(.85, .42, .05, .17, visorMaterial, head, [0, .34, .5]);

  [-1, 1].forEach((side) => {
    const ear = new THREE.Group();
    ear.position.set(side * .64, .35, .02);
    ear.rotation.z = side * -.12;
    head.add(ear);
    ball(ear, shadowMetal, [side * .035, 0, 0], [.17, .27, .23]);
    ball(ear, whiteArmor, [side * .07, 0, .025], [.15, .23, .2]);
    const ring = mesh(new THREE.TorusGeometry(.14, .027, 10, 24), cyan, ear, [side * .115, 0, .17], [1, 1.25, .58], [0, Math.PI / 2, 0]);
    ring.material = cyan;
  });

  const eyeGroups = [];
  const eyePupils = [];
  [-1, 1].forEach((side) => {
    const eyeSocket = new THREE.Group();
    eyeSocket.position.set(side * .205, .36, .548);
    head.add(eyeSocket);
    ball(eyeSocket, jointMetal, [0, 0, 0], [.135, .145, .075]);
    const eye = new THREE.Group();
    eye.position.z = .055;
    eyeSocket.add(eye);
    ball(eye, cyan, [0, 0, 0], [.096, .104, .048], 20, 16);
    ball(eye, new THREE.MeshBasicMaterial({color: 0xffffff}), [-.029, .036, .042], [.026, .026, .012], 12, 8);
    const pupil = ball(eye, new THREE.MeshBasicMaterial({color: 0x26488a}), [0, -.008, .046], [.027, .037, .015], 16, 12);
    eyeGroups.push(eye);
    eyePupils.push(pupil);
  });

  const smileCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-.105, .205, .57),
    new THREE.Vector3(-.05, .17, .585),
    new THREE.Vector3(0, .16, .59),
    new THREE.Vector3(.05, .17, .585),
    new THREE.Vector3(.105, .205, .57)
  ]);
  const mouth = mesh(new THREE.TubeGeometry(smileCurve, 18, .018, 8, false), cyan, head);
  const browLeft = mesh(new THREE.TorusGeometry(.105, .012, 6, 22, Math.PI), purple, head, [-.205, .515, .56], [1, .58, 1], [0, 0, Math.PI]);
  const browRight = mesh(new THREE.TorusGeometry(.105, .012, 6, 22, Math.PI), blue, head, [.205, .515, .56], [1, .58, 1], [0, 0, Math.PI]);

  // Crown sensor and small lighted side vents.
  segment(head, [0, .87, -.02], [0, 1.0, -.02], .035, jointMetal);
  ball(head, cyan, [0, 1.025, -.02], [.09, .055, .09]);
  [-1, 1].forEach((side) => {
    for (let i = 0; i < 3; i += 1) {
      const vent = mesh(new THREE.BoxGeometry(.065, .016, .012), blue, head, [side * (.47 + i * .012), .3 - i * .06, .52], null, [0, 0, side * .08]);
      vent.material = blue;
    }
  });

  // Articulated arms and hands. The left hand presents toward the user; the right holds a tablet.
  const gestureArms = [];
  [-1, 1].forEach((side) => {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * .52, .43, .02);
    body.add(shoulder);
    ball(shoulder, shadowMetal, [side * .04, -.02, 0], [.23, .25, .24]);
    ball(shoulder, whiteArmor, [side * .1, -.03, .055], [.21, .22, .22]);
    const motion = new THREE.Group();
    shoulder.add(motion);
    segment(motion, [side * .08, -.04, 0], [side * .33, -.37, .09], .15, whiteArmor);
    ball(motion, jointMetal, [side * .33, -.37, .09], [.145, .15, .15]);
    ball(motion, blue, [side * .33, -.37, .215], [.055, .06, .035]);
    segment(motion, [side * .33, -.38, .09], [side * .45, -.69, .32], .125, silver);
    ball(motion, shadowMetal, [side * .45, -.69, .32], [.13, .14, .12]);
    const hand = new THREE.Group();
    hand.position.set(side * .45, -.69, .32);
    motion.add(hand);
    ball(hand, whiteArmor, [side * .035, -.14, .04], [.15, .19, .115]);
    for (let finger = 0; finger < 4; finger += 1) {
      const spread = (finger - 1.5) * .057;
      const length = .16 - Math.abs(finger - 1.5) * .018;
      segment(hand, [side * .035 + spread, -.25, .045], [side * .035 + spread * 1.18, -.25 - length, .07], .035, whiteArmor, 10);
      ball(hand, silver, [side * .035 + spread * 1.18, -.25 - length, .07], [.037, .04, .037], 12, 8);
    }
    segment(hand, [side * -.08, -.13, .05], [side * -.16, -.22, .12], .047, whiteArmor, 12);
    ball(hand, silver, [side * -.16, -.22, .12], [.05, .06, .05], 12, 8);
    gestureArms.push({side, shoulder, motion, hand});
  });

  // A slim holographic order panel held in the robot's right hand.
  const tablet = new THREE.Group();
  tablet.position.set(.53, -.18, .63);
  tablet.rotation.set(.04, -.12, -.11);
  body.add(tablet);
  roundedPanel(.53, .65, .075, .075, shadowMetal, tablet, [0, 0, 0]);
  roundedPanel(.46, .57, .028, .06, new THREE.MeshPhysicalMaterial({color: 0x07162e, metalness: .24, roughness: .2, clearcoat: 1, emissive: 0x071638, emissiveIntensity: .45}), tablet, [0, .005, .056]);
  roundedPanel(.14, .14, .018, .05, blue, tablet, [0, .12, .085]);
  [-.12, -.21, -.30].forEach((y, index) => {
    roundedPanel(index === 0 ? .29 : .24, .018, .012, .009, index === 0 ? cyan : blue, tablet, [index === 0 ? .01 : -.025, y, .087]);
  });
  ball(tablet, cyan, [0, .12, .105], [.03, .03, .016], 14, 10);
  ball(tablet, cyan, [-.07, .12, .105], [.018, .018, .01], 12, 8);
  ball(tablet, cyan, [.07, .12, .105], [.018, .018, .01], 12, 8);

  let pointerX = 0;
  let pointerY = 0;
  let targetX = 0;
  let targetY = 0;
  let reactUntil = 0;
  let previousTime = 0;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  launcher.addEventListener('pointermove', (event) => {
    const bounds = launcher.getBoundingClientRect();
    targetX = THREE.MathUtils.clamp(((event.clientX - bounds.left) / bounds.width - .5) * 2, -1, 1);
    targetY = THREE.MathUtils.clamp(((event.clientY - bounds.top) / bounds.height - .5) * 2, -1, 1);
  });
  launcher.addEventListener('pointerleave', () => { targetX = 0; targetY = 0; });
  launcher.addEventListener('click', () => { reactUntil = performance.now() + 950; });

  function resize() {
    const width = Math.max(canvas.clientWidth, 1);
    const height = Math.max(canvas.clientHeight, 1);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  }
  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(canvas);

  function animate(now) {
    requestAnimationFrame(animate);
    if (document.hidden) return;
    const time = now * .001;
    const delta = previousTime ? Math.min((now - previousTime) * .001, .05) : .016;
    previousTime = now;
    const speaking = root.classList.contains('is-speaking');
    const reacting = now < reactUntil;
    const movement = reducedMotion ? 0 : 1;
    pointerX += (targetX - pointerX) * Math.min(delta * 4.5, 1);
    pointerY += (targetY - pointerY) * Math.min(delta * 4.5, 1);

    body.position.y = movement * Math.sin(time * 1.35) * .026;
    body.rotation.z = movement * Math.sin(time * .72) * .018;
    body.rotation.y = speaking ? Math.sin(time * 2.6) * .035 : Math.sin(time * .5) * .012;
    head.rotation.y = pointerX * .22 + (reacting ? Math.sin(time * 11) * .035 : Math.sin(time * .62) * .025);
    head.rotation.x = -pointerY * .08 + Math.sin(time * .74) * .018;
    head.rotation.z = movement * Math.sin(time * .9) * .014;
    eyePupils.forEach((pupil, index) => {
      pupil.position.x = pointerX * .034;
      pupil.position.y = -.008 - pointerY * .018;
      eyeGroups[index].scale.y = 1;
    });

    const blink = time % 4.8;
    if (movement && blink > 4.64 && blink < 4.78) {
      const phase = (blink - 4.64) / .14;
      const amount = phase < .48 ? 1 - phase / .48 : (phase - .48) / .52;
      eyeGroups.forEach((eye) => { eye.scale.y = Math.max(.12, amount); });
    }

    mouth.scale.y = speaking ? .8 + Math.abs(Math.sin(time * 17)) * .85 : 1;
    gestureArms.forEach(({side, shoulder}) => {
      if (speaking) {
        shoulder.rotation.z = side * (.2 + Math.sin(time * 4.5 + side) * .13);
        shoulder.rotation.x = -.16 + Math.sin(time * 3.4 + side) * .075;
      } else if (reacting) {
        shoulder.rotation.z = side * (.22 + Math.sin(time * 8) * .045);
        shoulder.rotation.x = -.08;
      } else {
        shoulder.rotation.z = side * (.045 + Math.sin(time * .85 + side) * .025);
        shoulder.rotation.x = 0;
      }
    });
    tablet.rotation.z = -.11 + (speaking ? Math.sin(time * 3.2) * .025 : 0);
    renderer.render(scene, camera);
  }
  resize();
  requestAnimationFrame(animate);
})();
