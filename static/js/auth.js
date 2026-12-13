(function () {
'use strict';

// Emoji fallback if a food photo is missing
document.querySelectorAll('img[data-emoji]').forEach(function (img) {
  img.addEventListener('error', function () {
    var s = document.createElement('span');
    s.className = 'emoji';
    s.textContent = img.dataset.emoji;
    img.replaceWith(s);
  });
});

// Floating spice particles
var left = document.querySelector('.auth-left');
if (left) {
  for (var i = 0; i < 22; i++) {
    var p = document.createElement('span');
    var size = 3 + Math.random() * 6;
    p.className = 'particle';
    p.style.width = p.style.height = size + 'px';
    p.style.left = Math.random() * 100 + '%';
    p.style.animationDuration = (8 + Math.random() * 12) + 's';
    p.style.animationDelay = (-Math.random() * 15) + 's';
    left.appendChild(p);
  }

  // 3D tilt of the whole food scene following the mouse
  var scene = left.querySelector('.scene');
  left.addEventListener('mousemove', function (e) {
    var r = left.getBoundingClientRect();
    var x = (e.clientX - r.left) / r.width - 0.5;
    var y = (e.clientY - r.top) / r.height - 0.5;
    scene.style.transform = 'rotateX(' + (-12 - y * 18) + 'deg) rotateY(' + (x * 25) + 'deg)';
  });
  left.addEventListener('mouseleave', function () {
    scene.style.transform = 'rotateX(-12deg) rotateY(0deg)';
  });
}

document.querySelectorAll('.auth-form').forEach(function (form) {

  // Subtle 3D tilt on form card
  var wrap = form.parentElement;
  wrap.addEventListener('mousemove', function (e) {
    var r = wrap.getBoundingClientRect();
    var x = (e.clientX - r.left) / r.width - 0.5;
    var y = (e.clientY - r.top) / r.height - 0.5;
    form.style.transform = 'rotateY(' + (x * 5) + 'deg) rotateX(' + (-y * 5) + 'deg)';
  });
  wrap.addEventListener('mouseleave', function () { form.style.transform = 'none'; });

  // Show / hide password
  form.querySelectorAll('.af-eye').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var inp = document.getElementById(btn.dataset.target);
      if (!inp) return;
      var show = inp.type === 'password';
      inp.type = show ? 'text' : 'password';
      btn.innerHTML = show ? '<i class="fa-solid fa-eye-slash"></i>' : '<i class="fa-solid fa-eye"></i>';
    });
  });

  // Password strength
  var pass = form.querySelector('input[name="password"]');
  var bars = form.querySelectorAll('.af-bar');
  var st = form.querySelector('.af-strength-text');
  if (pass && bars.length) {
    pass.addEventListener('input', function () {
      var v = pass.value, s = 0;
      if (v.length >= 8) s++;
      if (/[A-Z]/.test(v) && /[a-z]/.test(v)) s++;
      if (/[0-9]/.test(v)) s++;
      if (/[^A-Za-z0-9]/.test(v)) s++;
      bars.forEach(function (b, i) { b.className = 'af-bar' + (i < s ? ' s' + s : ''); });
      if (st) st.textContent = ['Password strength', 'Weak', 'Fair', 'Good', 'Strong'][v ? s : 0];
    });
  }

  // Validation
  var msg = form.querySelector('.af-msg');
  var submitting = false;
  function fail(e, text) { e.preventDefault(); msg.textContent = text; msg.className = 'af-msg error'; }

  form.addEventListener('submit', function (e) {
    if (submitting) { e.preventDefault(); return; }
    var em = form.querySelector('input[type="email"]');
    var pw = form.querySelector('input[name="password"]');
    var cp = form.querySelector('input[name="confirm_password"]');
    if (em && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em.value.trim())) return fail(e, 'Invalid email address');
    if (pw && pw.value.length < 6) return fail(e, 'Password too short (min 6 characters)');
    if (cp && cp.value !== pw.value) return fail(e, 'Passwords do not match');
    submitting = true;
    var btn = form.querySelector('.af-btn');
    if (btn) { btn.disabled = true; btn.textContent = 'Processing...'; }
  });
});
})();
