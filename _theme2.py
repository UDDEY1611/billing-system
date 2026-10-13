from pathlib import Path

p = Path("static/js/app.js")
src = p.read_text(encoding="utf-8")

# Remove any previous theme toggle block
marker = "Light / Dark theme toggle"
i = src.find(marker)
while i >= 0:
    start = src.rfind("(function", 0, i)
    end = src.find("})();", i)
    if end < 0: break
    end += len("})();")
    src = src[:start] + src[end:]
    i = src.find(marker)

# Insert a fresh, always-visible toggle
block = r'''

/* ============================================================
   Light / Dark theme — floating toggle in the top-right corner
   ============================================================ */
(function () {
  var KEY = 'uh-theme';
  var SUN  = '\u2600\uFE0F';   // ☀️
  var MOON = '\uD83C\uDF19';   // 🌙

  function apply(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem(KEY, theme);
    var btn = document.getElementById('theme-toggle-fab');
    if (btn) {
      btn.textContent = theme === 'light' ? MOON : SUN;
      btn.title = theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode';
    }
  }

  function current() { return localStorage.getItem(KEY) || 'dark'; }

  function toggle() {
    apply(current() === 'light' ? 'dark' : 'light');
  }

  function makeButton() {
    if (document.getElementById('theme-toggle-fab')) return;
    var b = document.createElement('button');
    b.id = 'theme-toggle-fab';
    b.type = 'button';
    b.setAttribute('aria-label', 'Toggle theme');
    b.addEventListener('click', toggle);
    // fixed positioning right under the topbar's right edge
    b.style.cssText = [
      'position: fixed',
      'top: 12px',
      'right: 12px',
      'width: 42px',
      'height: 42px',
      'border-radius: 12px',
      'border: 1px solid var(--border, rgba(148,163,184,.25))',
      'background: var(--bg-elevated, #1a2234)',
      'color: var(--text, #e6ecf4)',
      'font-size: 18px',
      'cursor: pointer',
      'display: grid',
      'place-items: center',
      'z-index: 9999',
      'box-shadow: 0 4px 12px rgba(0,0,0,.25)',
      'transition: transform .15s'
    ].join(';');
    document.body.appendChild(b);
    apply(current());
  }

  // Apply immediately so there's no flash of wrong theme
  apply(current());

  document.addEventListener('DOMContentLoaded', makeButton);
  window.addEventListener('resize', makeButton);
})();
'''
src = src.rstrip() + block + "\n"
p.write_text(src, encoding="utf-8")
print("OK: always-visible theme toggle added")

# bump app.js version
import re
for tpl in Path("templates").rglob("*.html"):
    s = tpl.read_text(encoding="utf-8")
    new = re.sub(r"app\.js\?v=\d+", "app.js?v=12", s)
    if new != s:
        tpl.write_text(new, encoding="utf-8")
print("OK: app.js bumped to v=12")
