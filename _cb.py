from pathlib import Path
import re
n = 0
for tpl in Path("templates").rglob("*.html"):
    src = tpl.read_text(encoding="utf-8")
    new = re.sub(r"mobile\.css\?v=\d+", "mobile.css?v=11", src)
    if new != src:
        tpl.write_text(new, encoding="utf-8"); n += 1
print(f"OK: mobile.css?v=11 in {n} templates")
