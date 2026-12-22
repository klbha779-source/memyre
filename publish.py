#!/usr/bin/env python3
"""نشر مخرجات إلى قاعدة الروابط الدائمة (GitHub repo branch).

    python3 tools/publish.py <مجلد> --slug <معرّف> --title "<عنوان>" [--desc "..."]

المخرجات:
  - ملفات المشروع في p/<slug>/ داخل الفرع.
  - manifest.json (سجل كل المنشورات) + catalog.html/catalog.pdf (فهرس قابل للنقر).
  - روابط دائمة على raw.githubusercontent.com (رسمية، لا تعتمد على الجلسة ولا على وسيط).

لماذا raw وليس GitHub Pages؟ تطبيق GitHub المستخدم هنا لا يملك صلاحية Pages،
والخدمات الوسيطة (jsDelivr/statically/githack) تعيد HTML كـtext/plain أو بحاجز ضغط.
لذلك: PDF/PNG تُعرض أصلاً في المتصفح من raw، والفهرس PDF يجمع الروابط القابلة للنقر.
"""
import argparse
import datetime
import html
import json
import os
import shutil
import subprocess
import sys
import urllib.request

REPO = os.environ.get("LINKS_REPO", "klbha779-source/memyre")
BRANCH = os.environ.get("LINKS_BRANCH", "links")
CACHE = os.path.expanduser(os.environ.get("LINKS_CACHE", "~/.cache/openhands-links"))
CDN = os.environ.get("LINKS_CDN", "https://cdn.jsdelivr.net/gh/%s@%s/" % (REPO, BRANCH))
RAW = os.environ.get("LINKS_RAW", "https://raw.githubusercontent.com/%s/%s/" % (REPO, BRANCH))
CHROMIUM = os.environ.get("CHROMIUM", "/usr/bin/chromium")


def run(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit("FAILED: %s\n%s\n%s" % (" ".join(cmd), r.stdout[-600:], r.stderr[-600:]))
    return r


def git_url():
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        sys.exit("GITHUB_TOKEN غير موجود في البيئة")
    return "https://x-access-token:%s@github.com/%s.git" % (tok, REPO)


def workcopy():
    if os.path.isdir(os.path.join(CACHE, ".git")):
        run(["git", "fetch", "-q", "origin", BRANCH], cwd=CACHE)
        run(["git", "reset", "-q", "--hard", "origin/" + BRANCH], cwd=CACHE)
        run(["git", "clean", "-qfd"], cwd=CACHE)
    else:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        run(["git", "clone", "-q", "-b", BRANCH, "--single-branch", git_url(), CACHE])
    return CACHE


CATALOG = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Almarai:wght@300;700;800&display=swap" rel="stylesheet">
<style>
@page{size:A4;margin:16mm 14mm}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Almarai',sans-serif;color:#0d2b2a;font-size:10.5pt;line-height:1.75}
.hd{display:flex;justify-content:space-between;align-items:baseline;border-bottom:2px solid #0d2b2a;padding-bottom:8px}
.hd b{font-size:17pt;font-weight:800}
.hd span{font-size:8.5pt;color:#5c6b69;font-weight:300}
.it{border-bottom:1px solid #cfc6b6;padding:12px 0;page-break-inside:avoid}
.it h2{font-size:12.5pt;font-weight:800}
.it .d{font-size:9pt;color:#3d5250;font-weight:300}
.it .m{font-size:7.8pt;color:#7d8a88;margin:2px 0 5px}
.it a{display:block;font-size:8.2pt;color:#b03a22;text-decoration:none;direction:ltr;text-align:left;
      font-family:ui-monospace,monospace;word-break:break-all;line-height:1.55}
.ft{margin-top:14px;font-size:7.8pt;color:#7d8a88;font-weight:300}
</style></head><body>
<div class="hd"><b>فهرس الروابط الدائمة</b><span>%REPO% · %BRANCH%</span></div>
%ITEMS%
<div class="ft">روابط رسمية على GitHub — لا تنتهي بانتهاء الجلسة. الملفات تفتح مباشرة في المتصفح (PDF/PNG).</div>
</body></html>"""


def catalog_html(items):
    blocks = []
    for it in sorted(items, key=lambda x: x.get("date", ""), reverse=True):
        links = "".join('<a href="%sp/%s/%s">%sp/%s/%s</a>' % (CDN, it["slug"], f, CDN, it["slug"], f)
                        for f in it.get("files", []))
        blocks.append('<div class="it"><h2>%s</h2><div class="d">%s</div>'
                      '<div class="m">%s — %s</div>%s</div>'
                      % (html.escape(it["title"]), html.escape(it.get("desc", "")),
                         it.get("date", ""), it["slug"], links))
    return CATALOG.replace("%REPO%", REPO).replace("%BRANCH%", BRANCH).replace("%ITEMS%", "".join(blocks))


def render_pdf(repo, name):
    src = os.path.join(repo, name + ".html")
    out = os.path.join(repo, name + ".pdf")
    run([CHROMIUM, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
         "--no-pdf-header-footer", "--virtual-time-budget=6000",
         "--print-to-pdf=" + out, "file://" + src])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--desc", default="")
    a = ap.parse_args()
    if not os.path.isdir(a.src):
        sys.exit("المجلد غير موجود: " + a.src)

    repo = workcopy()
    dest = os.path.join(repo, "p", a.slug)
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(a.src, dest)

    man = os.path.join(repo, "manifest.json")
    items = json.load(open(man, encoding="utf-8")) if os.path.exists(man) else []
    items = [i for i in items if i.get("slug") != a.slug]
    files = sorted(f for f in os.listdir(dest) if os.path.isfile(os.path.join(dest, f)))
    items.append({"slug": a.slug, "title": a.title, "desc": a.desc,
                  "date": datetime.date.today().isoformat(), "files": files})
    json.dump(items, open(man, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    open(os.path.join(repo, "catalog.html"), "w", encoding="utf-8").write(catalog_html(items))
    shutil.copy2(os.path.abspath(__file__), os.path.join(repo, "publish.py"))
    open(os.path.join(repo, ".nojekyll"), "w").close()
    render_pdf(repo, "catalog")

    run(["git", "add", "-A"], cwd=repo)
    run(["git", "-c", "user.name=openhands", "-c", "user.email=openhands@all-hands.dev",
         "commit", "-qm", "publish: " + a.slug], cwd=repo, check=False)
    run(["git", "push", "-q", "origin", BRANCH], cwd=repo)
    sha = run(["git", "rev-parse", "--short", "HEAD"], cwd=repo).stdout.strip()

    paths = ["catalog.pdf"] + ["p/%s/%s" % (a.slug, f) for f in files]
    for pth in paths:
        try:
            urllib.request.urlopen("https://purge.jsdelivr.net/gh/%s@%s/%s" % (REPO, BRANCH, pth), timeout=15).read()
        except Exception:
            pass

    print("(دائم/مثبّت) " + CDN.replace("@" + BRANCH, "@" + sha) + "catalog.pdf")
    print("(آخر إصدار) " + CDN + "catalog.pdf")
    for f in files:
        print("  %s\n  %s" % (CDN + "p/%s/%s" % (a.slug, f),
                               CDN.replace("@" + BRANCH, "@" + sha) + "p/%s/%s" % (a.slug, f)))


if __name__ == "__main__":
    main()
