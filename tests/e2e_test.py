#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""권리도움센터 — 로컬 E2E 검증 (Playwright · Chromium headless)

실행 (프로젝트 루트 기준):
    python3 projects/rights-help-center/tests/e2e_test.py

검증 항목
· 정적 검사: 금지 이름·브랜드·계정·연락처 0건, 외부 스크립트/스타일·fetch 0건,
  메타·JSON-LD·면책 고지, robots/sitemap/README, 파일 구성
· 데스크톱(1280×900): 탭 5개 전환·해시 라우팅·키보드(←/→/Home/End), 홈(슬로건·4대 원칙·
  대상별 카드·이동 버튼), 쉬운 법률사전(53개·분야 필터·검색·키워드·형광표시·빈 결과·XSS 방어),
  무료 법률지원기관(14곳·전화 tel 링크·공식 링크·지역 옹호기관 20곳·상황별 빠른 연결),
  권리정보 자료실(5개 주제·단계·체크리스트·관련 용어 점프·관련 기관), 문서 작성 도우미
  (양식 3종 전환, 타임라인 추가·날짜순 정렬·수정·취소·삭제·전체 비우기, 초안 자동 생성,
  A4 인쇄 CSS·PDF 생성, localStorage 임시저장·새로고침 복원, JSON 백업·불러오기·오류 처리)
· 접근성: 큰 글씨·고대비 토글 및 새로고침 유지, 명도 대비(4.5:1 이상), 라벨·접근 가능한 이름·
  탭 ARIA·건너뛰기 링크·포커스 표시
· 모바일(390×844·360×740·768×900): 가로 넘침 0, 터치 영역 44px 이상, 모바일 타임라인 작성
· 무결성: 콘솔 에러 0 · 페이지 에러 0 · 외부 네트워크 요청 0
"""
import os
import sys
import json
import time
import re
import tempfile
import threading
import http.server
import socketserver
import functools
import shutil
import datetime as dt_mod

# 이 환경의 headless Chromium은 별도 sysroot의 공유 라이브러리가 필요할 수 있다.
_SYSROOT = "/workspace/.cache/pwtmp/sysroot/usr/lib/x86_64-linux-gnu"
if os.path.isdir(_SYSROOT) and _SYSROOT not in os.environ.get("LD_LIBRARY_PATH", ""):
    os.environ["LD_LIBRARY_PATH"] = _SYSROOT + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(HERE, "e2e_result.json")

DISCLAIMER = "본 서비스는 일반적인 법률정보 제공과 사실관계 정리를 돕는 도구이며, 법률전문가의 확정적인 판단이나 법률상담·대리가 아닙니다."

# 검사용 금지 토큰(개인 이름·브랜드·계정·연락처). 공개 저장소에 글자 그대로 남지 않도록 hex로만 적어 둔다.
FORBIDDEN_HEX = [
    "ec9ca0ec84b1",                # 이름 (2글자)
    "ec9ca0ec84b1eb9ea9",          # 브랜드명
    "ed99a9ec9ca0ec84b1",          # 이름 (3글자)
    "797573656f6e676877616e67",    # 계정 아이디
    "797573656f6e67",              # 계정 아이디 앞부분
    "6c635f5f636c",                # 메일 아이디
    "3031302d353833342d38303231",  # 휴대폰 번호
    "353833342d38303231",          # 휴대폰 번호 뒷자리
    "3538333438303231",            # 휴대폰 번호 숫자만
]
FORBIDDEN = [bytes.fromhex(h).decode("utf-8") for h in FORBIDDEN_HEX]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://[^\s\"'<>)\\]+")
# 공개 배포 주소(GitHub Pages). 여기 들어가는 GitHub 사용자명은 공개 저장소 주소라서
# 금지 토큰 검사에서 이 접두사 부분만 제외한다(다른 곳에 사용자명이 새면 그대로 잡힌다).
DEPLOY_BASE = "https://yuseonghwang.github.io/rights-help-center/"
ALLOWED_URL_PREFIXES = (
    DEPLOY_BASE,
    "https://schema.org",
    "http://www.w3.org/2000/svg",
    "http://www.sitemaps.org/schemas/sitemap/0.9",
    "https://www.klac.or.kr",
    "https://www.naapd.or.kr",
    "https://www.humanrights.go.kr",
    "https://www.moel.go.kr",
    "https://www.kca.go.kr",
    "https://www.police.go.kr",
    "https://www.fss.or.kr",
    "https://counterscam112.go.kr",
    "https://www.moj.go.kr",
    "https://www.kcva.or.kr",
    "https://www.comwel.or.kr",
    "https://www.epeople.go.kr",
    "https://lawhomedoctor.moj.go.kr",
    "https://www.khug.or.kr",
)

RESULTS = []


def check(name, cond, detail=""):
    ok = bool(cond)
    RESULTS.append({"name": name, "ok": ok, "detail": "" if ok else str(detail)[:800]})
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  :: %s" % str(detail)[:800]))
    return ok


def section(title):
    print("\n── %s ──" % title)


WD = "월화수목금토일"


def kdate(dt_str):
    """'2026-11-05T10:00' -> '2026년 11월 5일 (목) 10:00'"""
    d = dt_mod.datetime.strptime(dt_str, "%Y-%m-%dT%H:%M")
    return "%d년 %d월 %d일 (%s) %02d:%02d" % (d.year, d.month, d.day, WD[d.weekday()], d.hour, d.minute)


def parse_rgb(s):
    s = (s or "").strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) >= 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    m = re.match(r"rgba?\(([^)]+)\)", s or "")
    if not m:
        return None
    parts = [p.strip() for p in m.group(1).split(",")]
    r, g, b = [float(parts[i]) for i in range(3)]
    a = float(parts[3]) if len(parts) > 3 else 1.0
    return (r, g, b, a)


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rel_lum(rgb):
    r, g, b, _ = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(fg, bg):
    f = parse_rgb(fg)
    b = parse_rgb(bg)
    if not f or not b:
        return 0.0
    l1, l2 = rel_lum(f), rel_lum(b)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Tracker(object):
    def __init__(self, browser, base):
        self.browser = browser
        self.base = base
        self.console_errors = []
        self.page_errors = []
        self.requests = []
        self.external = []
        self.dialogs = []
        self.contexts = []

    def new_page(self, **ctx):
        context = self.browser.new_context(**ctx)
        page = context.new_page()
        page.add_init_script(
            "window.__printCalls = 0; window.print = function(){ window.__printCalls++; };"
        )
        page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.page_errors.append(str(e)))
        page.on("request", self._on_request)
        page.on("dialog", self._on_dialog)
        self.contexts.append(context)
        return context, page

    def _on_request(self, req):
        u = req.url
        self.requests.append(u)
        if not (u.startswith(self.base) or u.startswith("data:") or u.startswith("blob:")):
            self.external.append(u)

    def _on_dialog(self, d):
        self.dialogs.append({"type": d.type, "message": d.message})
        d.accept()


# ───────────────────────────── 정적 검사 ─────────────────────────────

TEXT_EXT = (".html", ".css", ".js", ".md", ".txt", ".json", ".xml", ".svg")


def scan_static():
    section("정적 검사")

    required = ["index.html", "css/style.css", "js/data.js", "js/app.js", "README.md",
                "robots.txt", "sitemap.xml", "og-image.png", ".nojekyll"]
    for rel in required:
        check("파일 존재: %s" % rel, os.path.isfile(os.path.join(ROOT, rel)))

    texts = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in ("tests", "promo", "node_modules")]
        for fn in filenames:
            if not fn.lower().endswith(TEXT_EXT):
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, ROOT)
            if os.path.getsize(p) > 1500000:
                continue
            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                texts[rel] = f.read()

    # 금지 토큰 (공개 배포 주소 DEPLOY_BASE 안의 GitHub 사용자명은 예외)
    hits = []
    for rel, txt in texts.items():
        low = txt.lower().replace(DEPLOY_BASE.lower(), "")
        for token in FORBIDDEN:
            if token.lower() in low:
                hits.append((rel, bytes(token, "utf-8").hex()[:8]))
    check("금지 이름·브랜드·계정·연락처 0건 (코드·문서 전체)", not hits, hits[:6])

    # 이메일 주소 노출 없음
    emails = []
    for rel in ("index.html", "js/app.js", "js/data.js", "css/style.css"):
        for m in EMAIL_RE.findall(texts.get(rel, "")):
            emails.append((rel, m))
    check("이메일 주소 노출 0건", not emails, emails[:5])

    # URL 허용 목록 (공식 기관 링크·스키마·배포 주소만)
    bad_urls = []
    for rel in ("index.html", "js/app.js", "js/data.js", "css/style.css"):
        for u in URL_RE.findall(texts.get(rel, "")):
            u_clean = u.rstrip(".,;")
            if not any(u_clean.startswith(p) or u_clean.startswith(p.rstrip("/")) for p in ALLOWED_URL_PREFIXES):
                bad_urls.append((rel, u_clean))
    check("허용된 URL만 사용 (외부 CDN·광고·추적 없음)", not bad_urls, bad_urls[:6])

    idx = texts.get("index.html", "")
    appjs = texts.get("js/app.js", "")
    datajs = texts.get("js/data.js", "")
    css = texts.get("css/style.css", "")

    check("외부 <script src> 없음", not re.search(r"<script[^>]+src=[\"']https?:", idx))
    check("외부 <link href> 없음 (stylesheet·icon·preload 등)",
          not re.search(r"<link[^>]*rel=[\"'](stylesheet|preload|icon|shortcut icon|manifest)[\"'][^>]*href=['\"]https?:", idx) and
          not re.search(r"<link[^>]*href=['\"]https?:[^>]*rel=[\"'](stylesheet|preload|icon)[\"']", idx))
    check("CSS @import 없음", "@import" not in css)
    check("fetch·XHR·WebSocket·sendBeacon 미사용",
          not any(t in appjs or t in datajs for t in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon")))
    check("인라인 이벤트 핸들러(onclick 등) 없음", not re.search(r"\son(click|load|error|submit|change|input)\s*=", idx))
    check("viewport에서 확대 금지(user-scalable=no·maximum-scale=1) 없음",
          "user-scalable=no" not in idx and "maximum-scale=1" not in idx)

    check("html lang=\"ko\"", '<html lang="ko">' in idx)
    check("meta charset utf-8", '<meta charset="utf-8">' in idx)
    check("meta viewport", 'name="viewport"' in idx and "width=device-width" in idx)
    check("title에 권리도움센터 포함", "<title>권리도움센터" in idx)
    check("meta description 80자 이상", len(re.search(r'name="description" content="([^"]+)"', idx).group(1)) >= 80)
    check("canonical 링크", ('rel="canonical" href="%s"' % DEPLOY_BASE) in idx)
    check("Open Graph 메타", 'property="og:title"' in idx and 'property="og:image"' in idx and 'property="og:description"' in idx)
    check("Twitter 카드 메타", 'name="twitter:card"' in idx)
    check("JSON-LD WebApplication", '"@type": "WebApplication"' in idx and '"name": "권리도움센터"' in idx)
    check("면책 고지: index.html에 2회 이상 (화면 하단 + 문서 출력물)",
          idx.count(DISCLAIMER) >= 2, idx.count(DISCLAIMER))
    check("면책 고지: app.js에 포함", DISCLAIMER in appjs)
    check("면책 고지: README.md에 포함", DISCLAIMER in texts.get("README.md", ""))
    check("슬로건 문구 (홈 히어로)", "법을 몰라서<br>권리를 포기하는 사람이 없도록." in idx and
          "누구나 자신의 권리를 알고, 필요한 도움을 받을 수 있도록." in idx)
    check("robots.txt → sitemap 안내", ("Sitemap: %ssitemap.xml" % DEPLOY_BASE) in texts.get("robots.txt", ""))
    check("sitemap.xml → 배포 URL", ("<loc>%s</loc>" % DEPLOY_BASE) in texts.get("sitemap.xml", ""))
    check(".nojekyll 존재 (GitHub Pages)", os.path.isfile(os.path.join(ROOT, ".nojekyll")))
    readme = texts.get("README.md", "")
    check("README에 서비스명·주요 기능·실행 방법", all(k in readme for k in ("권리도움센터", "쉬운 법률사전", "문서 작성 도우미", "무료 법률지원기관", "e2e_test.py")))
    check("og-image.png 크기 확인 가능(>10KB)", os.path.getsize(os.path.join(ROOT, "og-image.png")) > 10000)
    check("코드·문서에 서비스명 '권리도움센터' 사용", "권리도움센터" in idx and "권리도움센터" in datajs and "권리도움센터" in readme)


# ───────────────────────────── 공통 런타임 도구 ─────────────────────────────

def goto(page, base):
    page.goto(base, wait_until="load")
    page.wait_for_timeout(150)


def go_tab(page, name):
    page.click("#tab-" + name)
    page.wait_for_timeout(70)


def eff_bg_js():
    return """(sel) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      let n = el;
      while (n && n.nodeType === 1) {
        const bg = getComputedStyle(n).backgroundColor;
        if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return bg;
        n = n.parentElement;
      }
      return getComputedStyle(document.body).backgroundColor;
    }"""


def contrast_check(page, label, fg_sel, bg_sel=None, bg_hex=None, threshold=4.5):
    fg = page.evaluate("(s) => { const el = document.querySelector(s); return el ? getComputedStyle(el).color : null; }", fg_sel)
    bg = bg_hex or page.evaluate(eff_bg_js(), bg_sel or fg_sel)
    ratio = contrast_ratio(fg, bg) if (fg and bg) else 0.0
    check("명도 대비 %s (%.2f:1 ≥ %.1f)" % (label, ratio, threshold), ratio >= threshold, "fg=%s bg=%s" % (fg, bg))
    return ratio


def page_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")


# ───────────────────────────── 데스크톱 테스트 ─────────────────────────────

def test_structure_and_settings(tr, page, base):
    section("로드 · 접근성 설정(큰 글씨 · 고대비)")
    goto(page, base)

    check("헤더 서비스명 '권리도움센터'", "권리도움센터" in page.inner_text(".brand"))
    check("면책 고지 푸터에 표시", DISCLAIMER in page.inner_text("#footer-disclaimer"))
    check("초기 탭 5개", page.locator("#main-tabs [role=tab]").count() == 5)

    # 데이터 규모
    stats = page.evaluate("""() => {
      const D = window.RHC;
      return {
        terms: D.DICTIONARY.length,
        fields: D.FIELDS,
        fieldCounts: D.FIELDS.map(f => D.DICTIONARY.filter(d => d.field === f).length),
        uniqueTerms: new Set(D.DICTIONARY.map(d => d.term)).size,
        uniqueIds: new Set(D.DICTIONARY.map(d => d.id)).size,
        incomplete: D.DICTIONARY.filter(d => !d.term || !d.summary || !d.easy || !d.tip || !d.source).length,
        orgs: D.ORGS.length,
        orgComplete: D.ORGS.filter(o => !o.name || !o.phone || !/^https:\\/\\//.test(o.url || '') || !o.what || !o.hours).length,
        templates: Object.keys(D.TEMPLATES),
        resources: D.RESOURCES.length,
        resIncomplete: D.RESOURCES.filter(r => !r.title || !r.summary || r.steps.length < 3 || r.checklist.length < 3 || r.terms.length < 2 || r.orgs.length < 1 || r.orgs.some(id => !D.ORGS.some(o => o.id === id)) || r.terms.some(t => !D.DICTIONARY.some(d => d.term === t))).length
      };
    }""")
    check("법률사전 용어 30개 이상 (실제 %d개)" % stats["terms"], stats["terms"] >= 30)
    check("5개 분야 모두 수록", sorted(stats["fields"]) == sorted(["형사", "민사", "노동", "행정", "장애·생활"]))
    check("분야별 최소 5개 이상", all(c >= 5 for c in stats["fieldCounts"]), stats["fieldCounts"])
    check("용어·id 중복 없음", stats["uniqueTerms"] == stats["terms"] and stats["uniqueIds"] == stats["terms"])
    check("모든 용어에 쉬운 풀이·실무 팁·근거 포함", stats["incomplete"] == 0)
    check("기관 14곳 이상 (실제 %d곳) · 이름/전화/URL/설명 완비" % stats["orgs"],
          stats["orgs"] >= 14 and stats["orgComplete"] == 0, stats["orgComplete"])
    check("문서 양식 3종 (진술서·진정서·탄원서·의견서)", sorted(stats["templates"]) == ["appeal", "petition", "statement"])
    check("권리정보 자료실 5개 주제 · 단계/체크리스트/관련 용어·기관 연결 완비",
          stats["resources"] == 5 and stats["resIncomplete"] == 0)

    # 접근성 토글 초기 상태
    check("큰 글씨 초기 aria-pressed=false", page.get_attribute("#btn-large-text", "aria-pressed") == "false")
    check("고대비 초기 aria-pressed=false", page.get_attribute("#btn-contrast", "aria-pressed") == "false")
    fs0 = page.evaluate("() => parseFloat(getComputedStyle(document.body).fontSize)")
    check("기본 본문 글자 크기 17px", abs(fs0 - 17) < 0.5, fs0)

    page.click("#btn-large-text")
    page.wait_for_timeout(80)
    fs1 = page.evaluate("() => parseFloat(getComputedStyle(document.body).fontSize)")
    check("큰 글씨 토글 → aria-pressed=true", page.get_attribute("#btn-large-text", "aria-pressed") == "true")
    check("큰 글씨 토글 → html[data-fontsize=large]", page.get_attribute("html", "data-fontsize") == "large")
    check("큰 글씨 토글 → 본문 글자 21px로 확대", fs1 >= 20.5 and fs1 > fs0 + 3, fs1)
    check("큰 글씨 켬 토스트", "큰 글씨를 켰습니다" in page.inner_text("#toast"))

    page.click("#btn-contrast")
    page.wait_for_timeout(260)
    check("고대비 토글 → aria-pressed=true", page.get_attribute("#btn-contrast", "aria-pressed") == "true")
    check("고대비 토글 → html[data-contrast=high]", page.get_attribute("html", "data-contrast") == "high")
    body_styles = page.evaluate("() => { const cs = getComputedStyle(document.body); return [cs.backgroundColor, cs.color]; }")
    check("고대비 모드 배경 흰색·글자 검정", body_styles == ["rgb(255, 255, 255)", "rgb(0, 0, 0)"], body_styles)
    hero_hc = page.evaluate("() => { const cs = getComputedStyle(document.querySelector('.hero')); return [cs.backgroundColor, cs.backgroundImage]; }")
    check("고대비 모드 히어로 단색 진한 남색", hero_hc[0] == "rgb(0, 48, 107)" and hero_hc[1] == "none", hero_hc)
    tbl = page.evaluate("() => { const el = document.querySelector('.toggle-btn[aria-pressed=\"true\"]'); const cs = getComputedStyle(el); return [cs.backgroundColor, cs.color]; }")
    check("고대비 모드 활성 토글 버튼 검정 바탕·흰 글자", tbl == ["rgb(0, 0, 0)", "rgb(255, 255, 255)"], tbl)
    check("고대비 켬 토스트", "고대비 화면을 켰습니다" in page.inner_text("#toast"))

    # 새로고침 후 유지
    page.reload(wait_until="load")
    page.wait_for_timeout(200)
    check("새로고침 후 큰 글씨 유지", page.get_attribute("#btn-large-text", "aria-pressed") == "true" and
          page.get_attribute("html", "data-fontsize") == "large")
    check("새로고침 후 고대비 유지", page.get_attribute("#btn-contrast", "aria-pressed") == "true" and
          page.get_attribute("html", "data-contrast") == "high")
    fs2 = page.evaluate("() => parseFloat(getComputedStyle(document.body).fontSize)")
    check("새로고침 후 글자 크기 유지(21px)", fs2 >= 20.5, fs2)

    # 키보드로 토글 조작 (Space)
    page.focus("#btn-large-text")
    page.keyboard.press("Space")
    page.wait_for_timeout(80)
    check("키보드 Space로 큰 글씨 끄기", page.get_attribute("#btn-large-text", "aria-pressed") == "false")
    page.focus("#btn-contrast")
    page.keyboard.press("Space")
    page.wait_for_timeout(80)
    check("키보드 Space로 고대비 끄기", page.get_attribute("#btn-contrast", "aria-pressed") == "false")
    check("토글 끄면 html 속성 제거", page.get_attribute("html", "data-fontsize") is None and page.get_attribute("html", "data-contrast") is None)
    bg_back = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
    check("기본 모드 배경 복귀", bg_back == "rgb(245, 241, 232)", bg_back)


def test_tabs(tr, page, base):
    section("탭 전환 · 키보드 · 해시")
    goto(page, base)
    panels = {"home": "#panel-home", "dictionary": "#panel-dictionary", "doc": "#panel-doc",
              "orgs": "#panel-orgs", "resources": "#panel-resources"}
    ok_default = page.get_attribute("#tab-home", "aria-selected") == "true" and page.is_visible("#panel-home")
    ok_default = ok_default and all(not page.is_visible(panels[t]) for t in panels if t != "home")
    check("초기: 홈 탭 선택·나머지 패널 숨김", ok_default)

    for name in ("dictionary", "doc", "orgs", "resources", "home"):
        go_tab(page, name)
        sel = page.get_attribute("#tab-" + name, "aria-selected") == "true"
        shown = page.is_visible(panels[name])
        others = all(not page.is_visible(panels[t]) for t in panels if t != name)
        hash_ok = page.evaluate("() => location.hash") == "#" + name
        check("탭 클릭: %s → 패널 표시·다른 패널 숨김·해시 #%s" % (name, name), sel and shown and others and hash_ok,
              [sel, shown, others, page.evaluate("() => location.hash")])
        check("탭 %s: 하단 면책 고지 표시" % name, page.is_visible("#footer-disclaimer") and DISCLAIMER in page.inner_text("#footer-disclaimer"))

    # 키보드 화살표 이동
    go_tab(page, "home")
    page.focus("#tab-home")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(70)
    check("키보드 → : 사전 탭으로 이동·선택", page.evaluate("() => document.activeElement.id") == "tab-dictionary" and
          page.get_attribute("#tab-dictionary", "aria-selected") == "true" and page.is_visible("#panel-dictionary"))
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(70)
    check("키보드 → : 문서 도우미 탭", page.get_attribute("#tab-doc", "aria-selected") == "true" and page.is_visible("#panel-doc"))
    page.keyboard.press("End")
    page.wait_for_timeout(70)
    check("키보드 End : 자료실 탭", page.get_attribute("#tab-resources", "aria-selected") == "true" and
          page.evaluate("() => document.activeElement.id") == "tab-resources")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(70)
    check("키보드 → 끝에서 순환: 홈 탭", page.get_attribute("#tab-home", "aria-selected") == "true")
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(70)
    check("키보드 ← 처음에서 순환: 자료실 탭", page.get_attribute("#tab-resources", "aria-selected") == "true")
    page.keyboard.press("Home")
    page.wait_for_timeout(70)
    check("키보드 Home : 홈 탭", page.get_attribute("#tab-home", "aria-selected") == "true")
    page.focus("#tab-orgs")
    page.keyboard.press("Enter")
    page.wait_for_timeout(70)
    check("키보드 Enter : 포커스한 탭 활성화", page.get_attribute("#tab-orgs", "aria-selected") == "true" and page.is_visible("#panel-orgs"))

    # 해시 변경(뒤로가기 등)
    page.evaluate("() => { location.hash = '#dictionary'; }")
    page.wait_for_timeout(150)
    check("해시 변경(#dictionary) → 사전 탭 활성화", page.get_attribute("#tab-dictionary", "aria-selected") == "true" and page.is_visible("#panel-dictionary"))

    # 브랜드 클릭 → 홈
    page.click(".brand")
    page.wait_for_timeout(80)
    check("브랜드 클릭 → 홈 탭", page.get_attribute("#tab-home", "aria-selected") == "true")


def test_home(tr, page, base):
    section("홈 / 소개")
    goto(page, base)
    hero = page.inner_text(".hero")
    check("슬로건 1 표시", "법을 몰라서" in hero and "권리를 포기하는 사람이 없도록." in hero)
    check("슬로건 2 표시", "누구나 자신의 권리를 알고, 필요한 도움을 받을 수 있도록." in hero)
    check("홈 h1 정확히 1개", page.locator("#panel-home h1").count() == 1)
    principles = page.locator(".principle-card h3").all_inner_texts()
    check("4대 원칙 카드 4개: 무료·접근성·정확성·공익성", principles == ["무료", "접근성", "정확성", "공익성"], principles)
    targets = page.locator(".target-card h3").all_inner_texts()
    check("주요 대상 카드 6개", targets == ["장애인", "저소득층", "취업 취약계층", "범죄 피해자", "형사사건 관련자", "일반 시민"], targets)
    check("이용 방법 3단계", page.locator(".step-card").count() == 3)
    check("이용 전 안내(법률전문가 판단 아님) 표시", "법률전문가" in page.inner_text(".notice-box"))
    check("홈 신뢰 스트립 3항목", page.locator(".trust-strip li").count() == 3)

    # CTA → 사전
    page.click("#panel-home .hero-actions [data-goto-tab='dictionary']")
    page.wait_for_timeout(80)
    check("CTA '쉬운 법률사전에서 찾아보기' → 사전 탭", page.get_attribute("#tab-dictionary", "aria-selected") == "true")
    go_tab(page, "home")

    # 대상 카드 → 자료실
    page.click("#panel-home [data-goto-res='disability']")
    page.wait_for_timeout(100)
    check("'장애인' 카드 → 자료실 · 장애인 권리 글", page.get_attribute("#tab-resources", "aria-selected") == "true" and
          page.get_attribute("#res-tab-disability", "aria-selected") == "true" and
          "장애인 권리와 차별 대응" in page.inner_text("#res-panel h2"))
    go_tab(page, "home")

    # 대상 카드 → 사전 검색
    page.click("#panel-home [data-goto-dict='장애인차별금지법']")
    page.wait_for_timeout(100)
    cards = page.locator("#term-grid .term-card").count()
    check("'장애인' 카드 → 사전 · '장애인차별금지법' 검색(해당 카드 포함)", page.get_attribute("#tab-dictionary", "aria-selected") == "true" and
          page.input_value("#dict-search") == "장애인차별금지법" and cards >= 1 and
          page.locator("#term-grid .term-card[data-id='jangchaebyeol']").count() == 1 and
          page.inner_text("#term-jangchaebyeol .term-title") == "장애인차별금지법", cards)

    # 대상 카드 → 기관 필터
    page.evaluate("() => { document.querySelector('#dict-clear').click(); }")
    go_tab(page, "home")
    page.click("#panel-home [data-goto-org='법률상담·소송']")
    page.wait_for_timeout(100)
    cats = page.evaluate("() => Array.from(document.querySelectorAll('#org-grid .org-card')).map(c => c.getAttribute('data-cat'))")
    check("'저소득층' 카드 → 기관 · 법률상담·소송 2곳 필터", page.get_attribute("#tab-orgs", "aria-selected") == "true" and
          len(cats) == 2 and all(c == "법률상담·소송" for c in cats), cats)

    go_tab(page, "home")
    page.click("#panel-home [data-goto-dict='법률구조']")
    page.wait_for_timeout(80)
    check("'저소득층' 카드 → 사전 · '법률구조' 검색", page.input_value("#dict-search") == "법률구조" and
          page.locator("#term-grid .term-card[data-id='beomyul-gujo']").count() == 1)
    page.click("#dict-clear")
    page.wait_for_timeout(60)
    go_tab(page, "orgs")
    page.click("#org-filters .chip[data-cat='전체']")
    page.wait_for_timeout(60)
    go_tab(page, "home")


def test_dictionary(tr, page, base, n_terms):
    section("쉬운 법률사전")
    go_tab(page, "dictionary")
    check("전체 카드 수 = 데이터 %d개" % n_terms, page.locator("#term-grid .term-card").count() == n_terms)
    check("분야 칩 6개(전체+5분야)", page.locator("#dict-fields .chip").count() == 6)
    st = page.inner_text("#dict-status")
    check("결과 문구: 전체 %d개 → %d개" % (n_terms, n_terms), ("전체 %d개 용어" % n_terms) in st and ("→ %d개" % n_terms) in st, st)
    check("검색 전 지우기 버튼 숨김", not page.is_visible("#dict-clear"))

    page.fill("#dict-search", "임금")
    page.wait_for_timeout(100)
    cnt = page.locator("#term-grid .term-card").count()
    check("검색 '임금' → 1개 이상 결과", 0 < cnt < n_terms, cnt)
    check("검색어 표시(상태 문구)", '검색어: "임금"' in page.inner_text("#dict-status"))
    check("검색어 형광 표시(<mark>)", page.locator("#term-grid mark").count() > 0)
    check("검색 중 지우기 버튼 표시", page.is_visible("#dict-clear"))
    check("결과 카드에 '임금' 포함", page.evaluate("""() => Array.from(document.querySelectorAll('#term-grid .term-card')).every(c => c.textContent.includes('임금'))"""))

    page.fill("#dict-search", "월급")
    page.wait_for_timeout(100)
    check("키워드 검색 '월급' → 임금체불 카드 포함", page.locator("#term-grid .term-card[data-id='imgeum']").count() == 1)

    page.click("#dict-clear")
    page.wait_for_timeout(80)
    check("지우기 → 전체 목록 복귀", page.locator("#term-grid .term-card").count() == n_terms and page.input_value("#dict-search") == "")

    # 분야 필터
    page.click("#dict-fields .chip[data-field='노동']")
    page.wait_for_timeout(80)
    labor_cnt = page.locator("#term-grid .term-card").count()
    fields = page.evaluate("() => Array.from(document.querySelectorAll('#term-grid .term-card')).map(c => c.getAttribute('data-field'))")
    check("분야 필터 '노동' → 노동 용어 12개", labor_cnt == 12 and all(f == "노동" for f in fields), labor_cnt)
    check("분야 칩 aria-pressed=true", page.get_attribute("#dict-fields .chip[data-field='노동']", "aria-pressed") == "true")
    check("분야 상태 문구", "분야: 노동" in page.inner_text("#dict-status"))

    page.fill("#dict-search", "산재")
    page.wait_for_timeout(100)
    cnt2 = page.locator("#term-grid .term-card").count()
    fields2 = page.evaluate("() => Array.from(document.querySelectorAll('#term-grid .term-card')).map(c => c.getAttribute('data-field'))")
    check("분야+검색 조합: 노동 ∩ '산재' → 1개 이상, 모두 노동", cnt2 >= 1 and all(f == "노동" for f in fields2), (cnt2, fields2))
    check("'산업재해(산재)' 카드 포함", page.locator("#term-grid .term-card[data-id='sanjae']").count() == 1)

    page.click("#dict-fields .chip[data-field='전체']")
    page.fill("#dict-search", "없는용어zzzz")
    page.wait_for_timeout(100)
    check("결과 없음 → 빈 상태 표시·그리드 숨김", page.is_visible("#dict-empty") and not page.is_visible("#term-grid"))
    check("결과 없음 → 0개 문구", "0개를 보여 드립니다" in page.inner_text("#dict-status"))
    page.click("#dict-reset")
    page.wait_for_timeout(80)
    check("검색 초기화 버튼 → 전체 복귀", page.locator("#term-grid .term-card").count() == n_terms and
          page.input_value("#dict-search") == "" and not page.is_visible("#dict-empty"))

    # 검색창 Enter: 페이지 이동 없이 유지
    page.fill("#dict-search", "고소")
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    check("검색창 Enter → 결과 유지(폼 전송 없음)", page.locator("#term-grid .term-card").count() >= 1 and
          page.evaluate("() => location.hash") == "#dictionary")

    # XSS 방어
    payload = "<img src=x onerror=\"window.__xss=1\">"
    page.fill("#dict-search", payload)
    page.wait_for_timeout(120)
    xss_ok = page.evaluate("() => window.__xss === undefined") and page.locator("#term-grid img").count() == 0
    check("검색어 HTML 주입 방어(XSS 없음)", xss_ok)
    page.click("#dict-reset")
    page.wait_for_timeout(80)

    # 용어 카드 구성 요소
    card = page.locator("#term-grid .term-card").first
    check("용어 카드: 분야 배지·용어명·요약·쉬운 풀이·실무 팁·근거",
          card.locator(".field-badge").count() == 1 and card.locator(".term-title").count() == 1 and
          card.locator(".term-summary").count() == 1 and card.locator(".term-easy").count() == 1 and
          card.locator(".tip-box").count() == 1 and card.locator(".term-source").count() == 1)
    check("실무 팁 제목 표시", "실무 팁" in card.locator(".tip-box").inner_text())
    check("분야 배지 5종 모두 존재", page.evaluate("""() => new Set(Array.from(document.querySelectorAll('#term-grid .field-badge')).map(b => b.textContent)).size""") == 5)


def test_orgs(tr, page, base):
    section("무료 법률지원기관")
    go_tab(page, "orgs")
    check("기관 카드 14곳", page.locator("#org-grid .org-card").count() == 14)
    check("기관 상태 문구", "전체 14개 기관" in page.inner_text("#org-status"))
    expected = [
        ("klac", "대한법률구조공단", "132", "https://www.klac.or.kr"),
        ("naapd", "중앙장애인권익옹호기관", "1644-8295", "https://www.naapd.or.kr"),
        ("humanrights", "국가인권위원회", "1331", "https://www.humanrights.go.kr"),
        ("moel", "고용노동부 고객상담센터", "1350", "https://www.moel.go.kr"),
        ("kca", "한국소비자원", "1372", "https://www.kca.go.kr"),
        ("police", "경찰청", "112", "https://www.police.go.kr"),
        ("fss", "금융감독원", "1332", "https://www.fss.or.kr"),
        ("counterscam", "보이스피싱 통합신고대응센터", "1566-1188", "https://counterscam112.go.kr"),
        ("prosecutors", "검찰청 피해자지원실", "1577-2584", "https://www.moj.go.kr"),
        ("kcva", "범죄피해자지원센터", "1577-1295", "https://www.kcva.or.kr"),
        ("comwel", "근로복지공단", "1588-0075", "https://www.comwel.or.kr"),
        ("acrc", "국민권익위원회", "110", "https://www.epeople.go.kr"),
        ("lawhomedoctor", "법률홈닥터", "02-2110-3824", "https://lawhomedoctor.moj.go.kr"),
        ("hug", "주택도시보증공사(HUG)", "1533-8119", "https://www.khug.or.kr/jeonse"),
    ]
    for oid, name, phone, url in expected:
        card = page.locator("#org-" + oid)
        exists = card.count() == 1
        if not exists:
            check("기관 카드: %s" % name, False, "missing")
            continue
        txt = card.inner_text()
        ph = card.locator(".org-phone").first
        href = ph.get_attribute("href")
        digits = re.sub(r"[^0-9+]", "", phone)
        link = card.locator(".org-link").first
        ok = (name in txt and phone in txt and href == "tel:" + digits and
              link.get_attribute("href") == url and link.get_attribute("target") == "_blank" and
              "noopener" in (link.get_attribute("rel") or ""))
        check("기관 카드: %s · %s · tel:%s · 공식 링크" % (name, phone, digits), ok,
              [name in txt, phone in txt, href, link.get_attribute("href")])
    # 검찰 대안 전화
    check("검찰 원스톱솔루션센터 1577-1701 링크", page.locator("#org-prosecutors .org-alt").get_attribute("href") == "tel:15771701")
    # 지역 옹호기관 표
    det = page.locator("#org-naapd details.org-regions")
    check("지역 옹호기관 접기/펼치기 존재", det.count() == 1 and not page.locator("#org-naapd .region-table").is_visible())
    page.click("#org-naapd details.org-regions summary")
    page.wait_for_timeout(80)
    rows = page.locator("#org-naapd .region-table tbody tr").count()
    rtxt = page.locator("#org-naapd .region-table").inner_text()
    check("지역 장애인권익옹호기관 20곳 표", rows == 20, rows)
    check("부산장애인권익옹호기관 051-715-8295 수록", "부산장애인권익옹호기관" in rtxt and "051-715-8295" in rtxt)
    check("지역 표 전화 링크(tel:)", page.locator("#org-naapd .region-table a[href='tel:0517158295']").count() == 1)

    # 상황별 빠른 연결
    check("상황별 빠른 연결 8개", page.locator("#quick-help button").count() == 8)
    page.click("#quick-help button:has-text('월급을 못 받았어요')")
    page.wait_for_timeout(120)
    cats = page.evaluate("() => Array.from(document.querySelectorAll('#org-grid .org-card')).map(c => c.getAttribute('data-cat'))")
    check("빠른 연결 '월급을 못 받았어요' → 노동 2곳", len(cats) == 2 and all(c == "노동" for c in cats), cats)
    check("빠른 연결 → 필터 칩 노동 aria-pressed", page.get_attribute("#org-filters .chip[data-cat='노동']", "aria-pressed") == "true")
    check("빠른 연결 → 상태 문구에 분야: 노동", "분야: 노동" in page.inner_text("#org-status"))
    page.click("#quick-help button:has-text('전세 보증금을 못 받았어요')")
    page.wait_for_timeout(120)
    cats = page.evaluate("() => Array.from(document.querySelectorAll('#org-grid .org-card')).map(c => c.getAttribute('data-id'))")
    check("빠른 연결 '전세 보증금' → HUG 1곳", page.locator("#org-grid .org-card").count() == 1 and page.locator("#org-hug").count() == 1)
    check("HUG 카드에 부산 전세피해지원센터 안내", "051-888-5101" in page.inner_text("#org-hug"))

    # 분야 칩
    page.click("#org-filters .chip[data-cat='장애·인권']")
    page.wait_for_timeout(80)
    check("분야 칩 '장애·인권' → 2곳", page.locator("#org-grid .org-card").count() == 2)
    page.click("#org-filters .chip[data-cat='범죄피해']")
    page.wait_for_timeout(80)
    check("분야 칩 '범죄피해' → 3곳", page.locator("#org-grid .org-card").count() == 3)
    page.click("#org-filters .chip[data-cat='행정']")
    page.wait_for_timeout(80)
    check("분야 칩 '행정' → 1곳", page.locator("#org-grid .org-card").count() == 1 and page.locator("#org-acrc").count() == 1)
    page.click("#org-filters .chip[data-cat='전체']")
    page.wait_for_timeout(80)
    check("분야 칩 '전체' → 14곳 복귀", page.locator("#org-grid .org-card").count() == 14)
    check("긴급 번호 안내 상자", "112" in page.inner_text("#panel-orgs .notice-box") and "1644-8295" in page.inner_text("#panel-orgs .notice-box"))


def test_resources(tr, page, base):
    section("권리정보 자료실")
    go_tab(page, "resources")
    check("자료실 주제 탭 5개", page.locator("#res-tabs [role=tab]").count() == 5)
    expected = [
        ("disability", "장애인 권리와 차별 대응", "1644-8295"),
        ("labor", "노동권 · 근로계약 · 임금체불", "1350"),
        ("scam", "취업사기 · 보이스피싱 예방 체크리스트", "1332"),
        ("criminal", "형사사건 피해자 · 신고 절차", "1577-1701"),
        ("housing", "임대차 · 전세사기 예방", "1533-8119"),
    ]
    for rid, title, org_phone in expected:
        page.click("#res-tab-" + rid)
        page.wait_for_timeout(80)
        art = page.locator("#res-panel")
        txt = art.inner_text()
        ok = (page.get_attribute("#res-tab-" + rid, "aria-selected") == "true" and
              page.locator("#res-panel h2").inner_text() == title and
              "이런 때 필요해요" in txt and "단계별로 이렇게 하세요" in txt and "꼭 챙길 체크리스트" in txt and
              "관련 용어" in txt and "관련 기관" in txt and "근거 ·" in txt)
        check("자료 %s: 제목·구성 요소 표시" % rid, ok, title)
        check("자료 %s: 단계 4개 이상·각 단계 제목/설명" % rid,
              art.locator(".res-step").count() >= 4 and
              art.locator(".res-step h4").count() == art.locator(".res-step").count() and
              art.locator(".res-step p").count() == art.locator(".res-step").count())
        check("자료 %s: 체크리스트 4개 이상" % rid, art.locator(".res-checklist li").count() >= 4)
        check("자료 %s: 관련 용어 4개 이상" % rid, art.locator(".res-term").count() >= 4)
        check("자료 %s: 관련 기관 전화·링크 포함(%s)" % (rid, org_phone),
              org_phone in txt and art.locator(".res-org-list a[href^='tel:']").count() >= 1 and
              art.locator(".res-org-list a.org-link[target='_blank']").count() >= 1)
        check("자료 %s: 첫 단계 번호 1" % rid, art.locator(".res-step-num").first.inner_text() == "1")

    # 키보드(세로 탭리스트)
    page.click("#res-tab-disability")
    page.wait_for_timeout(60)
    page.focus("#res-tab-disability")
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(80)
    check("자료실 키보드 ↓: 노동권 글 선택·포커스",
          page.get_attribute("#res-tab-labor", "aria-selected") == "true" and
          page.evaluate("() => document.activeElement.id") == "res-tab-labor" and
          "노동권" in page.inner_text("#res-panel h2"))
    page.keyboard.press("End")
    page.wait_for_timeout(80)
    check("자료실 키보드 End: 임대차 글", page.get_attribute("#res-tab-housing", "aria-selected") == "true" and
          "임대차" in page.inner_text("#res-panel h2"))
    page.keyboard.press("Home")
    page.wait_for_timeout(80)
    check("자료실 키보드 Home: 장애인 권리 글", page.get_attribute("#res-tab-disability", "aria-selected") == "true")

    # 관련 용어 → 사전 점프
    page.click("#res-panel .res-term[data-term='장애인차별금지법']")
    page.wait_for_timeout(120)
    check("관련 용어 클릭 → 사전 탭·해당 용어 검색",
          page.get_attribute("#tab-dictionary", "aria-selected") == "true" and
          page.input_value("#dict-search") == "장애인차별금지법" and
          page.locator("#term-grid .term-card[data-id='jangchaebyeol']").count() == 1 and
          page.inner_text("#term-jangchaebyeol .term-title") == "장애인차별금지법")
    page.click("#dict-clear")
    page.wait_for_timeout(60)

    go_tab(page, "resources")
    page.click("#res-tab-scam")
    page.wait_for_timeout(80)
    txt = page.inner_text("#res-panel")
    check("보이스피싱 자료: 112·1332·지급정지 안내 포함", all(k in txt for k in ("112", "1332", "지급정지", "대포통장")))
    page.click("#res-panel .res-term[data-term='지급정지']")
    page.wait_for_timeout(120)
    check("'지급정지' 용어 점프 → 사전 해당 카드", page.input_value("#dict-search") == "지급정지" and
          page.locator("#term-grid .term-card[data-id='jigeupjeongji']").count() == 1)
    page.click("#dict-clear")
    go_tab(page, "resources")

    # 자료 → 문서 도우미
    page.click("#res-tab-labor")
    page.wait_for_timeout(80)
    page.click("#res-panel [data-goto-tab='doc']")
    page.wait_for_timeout(80)
    check("'이 내용으로 문서 초안 만들기' → 문서 도우미 탭", page.get_attribute("#tab-doc", "aria-selected") == "true")

    # 자료 → 기관 전체
    go_tab(page, "resources")
    page.click("#res-panel [data-goto-org='전체']")
    page.wait_for_timeout(100)
    check("'무료 법률지원기관 전체 보기' → 기관 탭·전체 14곳", page.get_attribute("#tab-orgs", "aria-selected") == "true" and
          page.locator("#org-grid .org-card").count() == 14)


def pick_template(page, value):
    page.click("label.tpl-option:has(input[value='%s'])" % value)
    page.wait_for_timeout(100)


def tl_items(page):
    return page.evaluate("""() => Array.from(document.querySelectorAll('#tl-list .tl-item')).map(li => ({
        id: li.getAttribute('data-id'),
        date: li.querySelector('.tl-date').textContent,
        content: li.querySelector('.tl-content').textContent,
        place: (li.querySelector('.tl-sub') || {}).textContent || '',
        index: li.querySelector('.tl-index').textContent
    }))""")


def add_event(page, dt, place, persons, content, evidence):
    page.fill("#tl-datetime", dt)
    page.fill("#tl-place", place)
    page.fill("#tl-persons", persons)
    page.fill("#tl-content", content)
    page.fill("#tl-evidence", evidence)
    page.click("#tl-submit")
    page.wait_for_timeout(100)


def test_doc(tr, page, base, tmpdir):
    section("문서 작성 도우미")
    go_tab(page, "doc")
    # 초기화(새로 작성) — 이전 테스트 잔여 localStorage 제거
    page.click("#btn-new")
    page.wait_for_timeout(150)
    check("새로 작성: 확인 대화상자", any("새로 시작" in d["message"] for d in tr.dialogs), tr.dialogs[-2:])
    check("새로 작성: 작성자·타임라인 비움", page.input_value("#doc-author") == "" and page.locator("#tl-list .tl-item").count() == 0)
    check("빈 초안 안내 문구", "진술서 초안이 이곳에 만들어집니다." in page.inner_text("#doc-content"))

    # 기본 양식: 진술서
    check("기본 양식 진술서 선택", page.is_checked("input[name='doc-template'][value='statement']"))
    check("문서 제목 기본값 '진술서'", page.input_value("#doc-title") == "진술서")
    check("요청 사항 기본값(진술서)", page.input_value("#doc-request") == "위 사실관계가 정확히 조사·기록되기를 바랍니다.")
    check("작성 팁 3개", page.locator("#tpl-tips li").count() == 3)
    check("문서 출력물에 면책 고지 상시 포함", DISCLAIMER in page.inner_text("#doc-paper .doc-disclaimer"))

    # 양식 전환: 진정서
    pick_template(page, "petition")
    check("진정서 전환: 제목·요청 기본값·라벨 변경",
          page.input_value("#doc-title") == "진정서" and
          page.input_value("#doc-request") == "위 사실을 조사하여 필요한 시정과 조치를 취해 주시기 바랍니다." and
          page.inner_text("#doc-party-label") == "피진정인 (선택)" and
          page.inner_text("#doc-claim-label") == "진정 취지 (한 줄 요약)" and
          page.inner_text("#doc-request-label") == "요청 사항")
    check("진정서 전환: 빈 초안 안내도 '진정서'로 변경", "진정서 초안이 이곳에 만들어집니다." in page.inner_text("#doc-content"))
    check("진정서 설명 문구 표시", "조사와 시정을 요청하는 문서" in page.inner_text("#tpl-desc"))

    # 양식 전환: 탄원서·의견서
    pick_template(page, "appeal")
    check("탄원서·의견서 전환: 제목·요청 기본값·라벨",
          page.input_value("#doc-title") == "탄원서·의견서" and
          page.input_value("#doc-request") == "위 사정을 널리 참작하여 선처해 주시기 바랍니다." and
          page.inner_text("#doc-party-label") == "사건번호 또는 대상 사건 (선택)" and
          page.inner_text("#doc-claim-label") == "의견 요지 (한 줄 요약)")
    pick_template(page, "statement")
    check("진술서 복귀: 제목·요청 기본값 복원",
          page.input_value("#doc-title") == "진술서" and
          page.input_value("#doc-request") == "위 사실관계가 정확히 조사·기록되기를 바랍니다.")

    # 기본 정보 입력
    page.fill("#doc-author", "홍길동")
    page.fill("#doc-phone", "010-1234-5678")
    page.fill("#doc-address", "부산광역시 사상구 테스트로 1")
    page.fill("#doc-recipient", "부산사상경찰서")
    page.fill("#doc-party", "박사기")
    page.fill("#doc-claim", "계약금 300만 원을 편취당한 경위를 진술합니다.")
    page.wait_for_timeout(120)
    doc_txt = page.inner_text("#doc-content")
    check("입력 즉시 미리보기 반영(성명·연락처·주소·수신처·상대방·취지)",
          all(k in doc_txt for k in ("홍길동", "010-1234-5678", "부산광역시 사상구 테스트로 1",
                                      "수신: 부산사상경찰서", "상대방: 박사기", "계약금 300만 원을 편취당한 경위를 진술합니다.")))
    check("미리보기 4개 절 제목",
          all(k in doc_txt for k in ("1. 인적사항", "2. 사실관계 (시간순)", "3. 증거 목록", "4. 진술 취지 및 요청")))

    # 타임라인 유효성 검사
    page.click("#tl-submit")
    page.wait_for_timeout(80)
    check("타임라인 검증: 빈 입력 → 오류 표시",
          page.is_visible("#tl-error") and "발생 일시와 내용" in page.inner_text("#tl-error") and
          page.locator("#tl-list .tl-item").count() == 0)
    page.fill("#tl-datetime", "2026-11-01T09:00")
    page.click("#tl-submit")
    page.wait_for_timeout(80)
    check("타임라인 검증: 내용 누락 → 오류", "내용을 입력해 주세요" in page.inner_text("#tl-error") and
          page.locator("#tl-list .tl-item").count() == 0)
    page.fill("#tl-datetime", "")
    page.fill("#tl-content", "내용만 입력")
    page.click("#tl-submit")
    page.wait_for_timeout(80)
    check("타임라인 검증: 일시 누락 → 오류", "발생 일시를 입력해 주세요" in page.inner_text("#tl-error") and
          page.locator("#tl-list .tl-item").count() == 0)
    page.fill("#tl-content", "")

    # 시간순 정렬 (뒤죽박죽 추가)
    e1_content = "계약금 300만 원을 계좌로 송금했다."
    e2_content = "물건을 보내 준다고 하며 계약금을 요구했다."
    e3_content = "온라인에서 판매 글을 보고 연락했다."
    add_event(page, "2026-11-20T15:30", "부산 사상구 ○○카페", "박사기", e1_content, "계좌이체 확인증, 카카오톡 대화")
    items = tl_items(page)
    check("타임라인 1건 추가", len(items) == 1 and items[0]["content"] == e1_content)
    check("추가 후 입력 폼 비워짐", page.input_value("#tl-content") == "" and page.input_value("#tl-datetime") == "")
    check("추가 토스트 표시", "타임라인에 추가했습니다" in page.inner_text("#toast"))
    add_event(page, "2026-11-05T10:00", "온라인 중고거래 앱", "박사기", e2_content, "거래 글 캡처")
    items = tl_items(page)
    check("2건 추가 후 날짜 오름차순 자동 정렬", len(items) == 2 and items[0]["content"] == e2_content and items[1]["content"] == e1_content,
          [i["content"] for i in items])
    check("정렬된 날짜 표기(한글 요일 포함)", items[0]["date"] == kdate("2026-11-05T10:00"), items[0]["date"])
    check("순번 배지 1·2", [i["index"] for i in items] == ["1", "2"])
    add_event(page, "2026-10-30T09:15", "", "", e3_content, "")
    items = tl_items(page)
    check("가장 이른 날짜 추가 → 맨 앞 배치", len(items) == 3 and items[0]["content"] == e3_content and items[1]["content"] == e2_content and items[2]["content"] == e1_content)
    check("타임라인 건수 배지 3건", page.inner_text("#tl-count") == "3건")
    check("빈 타임라인 안내 숨김·전체 비우기 버튼 표시", not page.is_visible("#tl-empty") and page.is_visible("#tl-clear-all"))

    # 미리보기 반영
    doc_txt = page.inner_text("#doc-content")
    check("초안에 사실관계 3건·증거·요청 반영",
          all(k in doc_txt for k in (e1_content, e2_content, e3_content, "계좌이체 확인증, 카카오톡 대화",
                                      "물건을 보내 준다고 하며" , "위 사실관계가 정확히 조사·기록되기를 바랍니다.",
                                      "부산 사상구 ○○카페", "박사기", "위 내용이 사실과 다름이 없음을 확인합니다.",
                                      "작성자: 홍길동")))
    ev_items = page.locator("#doc-content .doc-event").count()
    check("초안 사실관계 항목 3개", ev_items == 3, ev_items)
    ev_dates = page.locator("#doc-content .doc-event-date").all_inner_texts()
    check("초안 사실관계도 날짜순", ev_dates == [kdate("2026-10-30T09:15"), kdate("2026-11-05T10:00"), kdate("2026-11-20T15:30")], ev_dates)
    ev_list = page.locator("#doc-content .doc-evidence-list li").all_inner_texts()
    check("증거 목록 2건(날짜와 함께)", len(ev_list) == 2 and any("계좌이체 확인증" in x for x in ev_list) and any("거래 글 캡처" in x for x in ev_list), ev_list)
    today_kr = page.evaluate("() => { const d = new Date(); return d.getFullYear() + '년 ' + (d.getMonth() + 1) + '월 ' + d.getDate() + '일'; }")
    check("초안 작성일 오늘 날짜", today_kr in doc_txt, today_kr)
    check("초안 하단에 면책 고지(문서 출력물)", page.is_visible("#doc-paper .doc-disclaimer") and
          DISCLAIMER in page.inner_text("#doc-paper .doc-disclaimer"))

    # 수정
    page.click("#tl-list .tl-item:nth-child(1) button[data-act='edit']")
    page.wait_for_timeout(80)
    check("수정 모드 진입: 폼 채움·버튼 변경·칩 표시",
          page.input_value("#tl-content") == e3_content and page.input_value("#tl-datetime") == "2026-10-30T09:15" and
          page.inner_text("#tl-submit") == "수정 저장" and page.is_visible("#tl-cancel") and page.is_visible("#tl-editing"))
    new_e3 = "온라인 판매 글을 보고 먼저 연락했다. (수정)"
    page.fill("#tl-content", new_e3)
    page.fill("#tl-datetime", "2026-12-02T08:00")   # 가장 늦은 날짜로 변경 → 재정렬 확인
    page.fill("#tl-place", "온라인")
    page.click("#tl-submit")
    page.wait_for_timeout(120)
    items = tl_items(page)
    check("수정 저장 → 건수 유지·내용 반영·날짜 변경으로 맨 뒤 재정렬",
          len(items) == 3 and items[2]["content"] == new_e3 and items[0]["content"] == e2_content and
          items[2]["date"] == kdate("2026-12-02T08:00"), [i["content"] for i in items])
    check("수정 종료: 버튼·칩 원복", page.inner_text("#tl-submit") == "타임라인에 추가" and
          not page.is_visible("#tl-cancel") and not page.is_visible("#tl-editing"))
    check("수정 내용 초안에 반영", new_e3 in page.inner_text("#doc-content"))
    check("수정 토스트", "사실관계를 수정했습니다" in page.inner_text("#toast"))

    # 수정 취소
    page.click("#tl-list .tl-item:nth-child(1) button[data-act='edit']")
    page.wait_for_timeout(80)
    page.fill("#tl-content", "취소하면 안 바뀜")
    page.click("#tl-cancel")
    page.wait_for_timeout(80)
    items = tl_items(page)
    check("수정 취소 → 내용 유지·폼 비움·모드 종료", items[0]["content"] == e2_content and
          page.input_value("#tl-content") == "" and page.inner_text("#tl-submit") == "타임라인에 추가")

    # 잘못된 수정: 오류 시 수정 모드 유지
    page.click("#tl-list .tl-item:nth-child(1) button[data-act='edit']")
    page.wait_for_timeout(80)
    page.fill("#tl-content", "")
    page.click("#tl-submit")
    page.wait_for_timeout(80)
    check("빈 내용으로 수정 저장 → 오류·수정 모드 유지·원본 유지",
          page.is_visible("#tl-error") and page.is_visible("#tl-editing") and tl_items(page)[0]["content"] == e2_content)
    page.click("#tl-cancel")
    page.wait_for_timeout(60)

    # 삭제
    page.click("#tl-list .tl-item:nth-child(1) button[data-act='delete']")
    page.wait_for_timeout(100)
    items = tl_items(page)
    check("삭제 → 2건·해당 항목 제거·순번 재부여", len(items) == 2 and all(i["content"] != e2_content for i in items) and
          [i["index"] for i in items] == ["1", "2"], items)
    check("삭제 후 초안 항목 2개·건수 2건", page.locator("#doc-content .doc-event").count() == 2 and page.inner_text("#tl-count") == "2건")
    check("삭제 토스트", "사실관계를 삭제했습니다" in page.inner_text("#toast"))

    # 양식 전환 시 타임라인·기본정보 유지 + 절 제목 변경
    pick_template(page, "petition")
    dtxt = page.inner_text("#doc-content")
    check("진정서 전환: 타임라인 유지·절 제목/라벨 변경",
          page.locator("#tl-list .tl-item").count() == 2 and
          all(k in dtxt for k in ("1. 진정인 정보", "2. 진정 이유 (사실관계)", "4. 진정 취지 및 요청 사항", "피진정인: 박사기")) and
          new_e3 in dtxt)
    pick_template(page, "appeal")
    dtxt = page.inner_text("#doc-content")
    check("탄원서·의견서 전환: 절 제목 변경",
          all(k in dtxt for k in ("2. 사건 경위 및 의견", "4. 의견 요지 및 요청")) and new_e3 in dtxt)
    pick_template(page, "statement")
    check("진술서 복귀 시 타임라인 유지", page.locator("#tl-list .tl-item").count() == 2 and new_e3 in page.inner_text("#doc-content"))

    # 커스텀 제목
    page.fill("#doc-title", "나의 진술서")
    page.wait_for_timeout(80)
    check("문서 제목 수정 → 초안 제목 반영", page.inner_text("#doc-content .doc-title") == "나의 진술서")
    pick_template(page, "petition")
    check("직접 쓴 제목은 양식 전환해도 유지", page.input_value("#doc-title") == "나의 진술서")
    page.fill("#doc-title", "진술서")
    page.wait_for_timeout(60)
    pick_template(page, "statement")
    check("제목을 양식명으로 되돌리면 다시 자동 변경", page.input_value("#doc-title") == "진술서")
    pick_template(page, "appeal")
    check("양식명 제목 자동 전환 확인", page.input_value("#doc-title") == "탄원서·의견서")
    pick_template(page, "statement")

    # 인쇄 / PDF
    check("인쇄 전 window.print 호출 0회", page.evaluate("() => window.__printCalls") == 0)
    page.click("#btn-print")
    page.wait_for_timeout(80)
    check("'인쇄 / PDF로 저장' 클릭 → window.print() 호출", page.evaluate("() => window.__printCalls") == 1)
    page.emulate_media(media="print")
    page.wait_for_timeout(80)
    vis = page.evaluate("""() => {
      const g = (sel) => { const el = document.querySelector(sel); return el ? getComputedStyle(el).visibility : null; };
      const d = (sel) => { const el = document.querySelector(sel); return el ? getComputedStyle(el).display : null; };
      const r = document.querySelector('#doc-paper').getBoundingClientRect();
      return {
        header: g('.site-header'), footer: g('.site-footer'), toolbarD: d('.doc-toolbar'), builderD: d('.builder'),
        paper: g('#doc-paper'), content: g('#doc-content'), disclaimer: g('#doc-paper .doc-disclaimer'),
        rect: [r.left, r.top, r.width, r.height]
      };
    }""")
    check("인쇄 미디어: 헤더·푸터·입력폼·툴바 숨김",
          vis["header"] == "hidden" and vis["footer"] == "hidden" and
          vis["builderD"] == "none" and vis["toolbarD"] == "none", vis)
    check("인쇄 미디어: 문서 초안·면책 고지는 보임", vis["paper"] == "visible" and vis["content"] == "visible" and vis["disclaimer"] == "visible")
    check("인쇄 미디어: 문서가 페이지 왼쪽 상단부터 A4 폭으로 배치", vis["rect"][0] <= 1 and vis["rect"][1] <= 1 and vis["rect"][2] >= 700, vis["rect"])
    pdf_path = os.path.join(tmpdir, "doc_print.pdf")
    page.pdf(path=pdf_path, format="A4", print_background=True)
    page.emulate_media(media="screen")
    pdf_bytes = open(pdf_path, "rb").read() if os.path.isfile(pdf_path) else b""
    check("PDF 생성 성공 (%d bytes)" % len(pdf_bytes), pdf_bytes[:5] == b"%PDF-" and len(pdf_bytes) > 20000, len(pdf_bytes))
    check("PDF에 1쪽 이상 페이지 존재", pdf_bytes.count(b"/Type /Page") >= 1 or b"/Type/Page" in pdf_bytes)
    # 인쇄 레이아웃에서 문서가 2쪽 이상으로 튀지 않는지(2건 기준 1쪽)
    page_count = len(re.findall(rb"/Type\s*/Page[^s]", pdf_bytes))
    check("PDF 페이지 수 1~2쪽", 1 <= page_count <= 2, page_count)

    # 임시저장(localStorage)
    page.click("#btn-save")
    page.wait_for_timeout(100)
    check("임시저장 토스트", "임시저장되었습니다" in page.inner_text("#toast"))
    stored = page.evaluate("() => { const r = localStorage.getItem('rhc.doc.v1'); return r ? JSON.parse(r) : null; }")
    check("localStorage에 저장됨 (app·작성자·타임라인 2건)",
          bool(stored) and stored.get("app") == "rights-help-center" and stored.get("doc", {}).get("author") == "홍길동" and
          len(stored.get("doc", {}).get("timeline", [])) == 2 and stored.get("doc", {}).get("recipient") == "부산사상경찰서", bool(stored))
    check("저장 안내 문구 표시", page.is_visible("#restore-note") and "임시저장" in page.inner_text("#restore-note"))

    # 새로고침 후 복원
    page.reload(wait_until="load")
    page.wait_for_timeout(250)
    go_tab(page, "doc")
    check("새로고침 후 임시저장 초안 자동 복원",
          page.input_value("#doc-author") == "홍길동" and page.input_value("#doc-phone") == "010-1234-5678" and
          page.input_value("#doc-recipient") == "부산사상경찰서" and page.input_value("#doc-party") == "박사기" and
          page.input_value("#doc-claim") == "계약금 300만 원을 편취당한 경위를 진술합니다.")
    items = tl_items(page)
    check("새로고침 후 타임라인 2건·내용 복원", len(items) == 2 and items[1]["content"] == new_e3)
    check("새로고침 후 초안 미리보기 복원", "홍길동" in page.inner_text("#doc-content") and new_e3 in page.inner_text("#doc-content"))
    check("복원 안내 문구", page.is_visible("#restore-note") and "임시저장한 초안을 불러왔습니다" in page.inner_text("#restore-note"))

    # JSON 백업
    with page.expect_download() as dl_info:
        page.click("#btn-export")
    download = dl_info.value
    fname = download.suggested_filename
    backup_path = os.path.join(tmpdir, "backup.json")
    download.save_as(backup_path)
    check("JSON 백업 파일명 형식", bool(re.match(r"^권리도움센터_진술서_백업_\d{4}-\d{2}-\d{2}\.json$", fname)), fname)
    backup = json.load(open(backup_path, "r", encoding="utf-8"))
    check("JSON 백업 내용: app·version·doc·timeline·savedAt",
          backup.get("app") == "rights-help-center" and backup.get("version") == 1 and
          backup.get("doc", {}).get("author") == "홍길동" and len(backup.get("doc", {}).get("timeline", [])) == 2 and
          bool(backup.get("savedAt")))
    check("JSON 백업 토스트", "JSON 백업 파일을 내려받았습니다" in page.inner_text("#toast"))

    # 새로 작성 (초기화)
    page.click("#btn-new")
    page.wait_for_timeout(180)
    after_new = {
        "author": page.input_value("#doc-author"), "recipient": page.input_value("#doc-recipient"),
        "claim": page.input_value("#doc-claim"), "title": page.input_value("#doc-title"),
        "items": page.locator("#tl-list .tl-item").count(),
        "ls": page.evaluate("() => localStorage.getItem('rhc.doc.v1')"),
        "placeholder": "초안이 이곳에 만들어집니다." in page.inner_text("#doc-content"),
        "noteHidden": not page.is_visible("#restore-note")
    }
    check("새로 작성 → 모든 입력·타임라인·저장본 초기화",
          after_new["author"] == "" and after_new["recipient"] == "" and after_new["claim"] == "" and
          after_new["title"] == "진술서" and after_new["items"] == 0 and after_new["ls"] is None and
          after_new["placeholder"] and after_new["noteHidden"], after_new)

    # JSON 불러오기
    page.set_input_files("#json-import", backup_path)
    page.wait_for_timeout(350)
    check("JSON 불러오기 → 입력·타임라인 복원",
          page.input_value("#doc-author") == "홍길동" and page.input_value("#doc-claim") == "계약금 300만 원을 편취당한 경위를 진술합니다." and
          page.locator("#tl-list .tl-item").count() == 2 and new_e3 in page.inner_text("#doc-content"))
    check("JSON 불러오기 토스트·안내", "JSON 백업을 불러왔습니다" in page.inner_text("#toast") and
          "JSON 백업 파일을 불러왔습니다" in page.inner_text("#restore-note"))
    check("불러온 뒤 localStorage에도 저장", page.evaluate("() => !!localStorage.getItem('rhc.doc.v1')"))

    # 잘못된 JSON 파일 → 오류 안내, 기존 내용 보존
    bad1 = os.path.join(tmpdir, "bad1.json")
    open(bad1, "w", encoding="utf-8").write('{"hello": "world"}')
    page.set_input_files("#json-import", bad1)
    page.wait_for_timeout(300)
    toast_cls = page.get_attribute("#toast", "class")
    check("잘못된 JSON(형식 불일치) → 오류 안내·기존 내용 유지",
          "불러오지 못했습니다" in page.inner_text("#toast") and "error" in (toast_cls or "") and
          page.input_value("#doc-author") == "홍길동" and page.locator("#tl-list .tl-item").count() == 2)
    bad2 = os.path.join(tmpdir, "bad2.json")
    open(bad2, "w", encoding="utf-8").write("{not valid json")
    page.set_input_files("#json-import", bad2)
    page.wait_for_timeout(300)
    check("깨진 JSON → 오류 안내·기존 내용 유지",
          "불러오지 못했습니다" in page.inner_text("#toast") and page.input_value("#doc-author") == "홍길동")

    # 타임라인 전체 비우기
    page.click("#tl-clear-all")
    page.wait_for_timeout(180)
    check("전체 비우기(확인) → 타임라인 0건·빈 안내 표시",
          page.locator("#tl-list .tl-item").count() == 0 and page.is_visible("#tl-empty") and
          page.inner_text("#tl-count") == "0건" and not page.is_visible("#tl-clear-all"))
    check("전체 비우기 후 초안에서 사실관계 없음 안내", "아직 입력된 사실관계가 없습니다" in page.inner_text("#doc-content"))
    page.set_input_files("#json-import", backup_path)
    page.wait_for_timeout(300)
    check("빈 상태에서 백업 다시 불러오기 → 2건 복원", page.locator("#tl-list .tl-item").count() == 2)

    # 최종 상태: 진술서 · 타임라인 2건
    check("최종 상태: 진술서 양식·타임라인 2건·면책 고지",
          page.is_checked("input[name='doc-template'][value='statement']") and
          page.locator("#tl-list .tl-item").count() == 2 and DISCLAIMER in page.inner_text("#doc-paper .doc-disclaimer"))


def test_contrast(tr, page, base):
    section("명도 대비 (WCAG AA 기준)")
    goto(page, base)
    # 일반 모드 — 홈
    contrast_check(page, "본문 글자/배경", "body", bg_sel="body")
    contrast_check(page, "히어로 제목(흰색/진한 남색)", ".hero h1", bg_hex="#123f5c")
    contrast_check(page, "히어로 부제", ".hero-sub", bg_hex="#123f5c")
    contrast_check(page, "히어로 안내문", ".hero-desc", bg_hex="#123f5c")
    contrast_check(page, "히어로 눈썹 문구", ".hero-eyebrow", bg_hex="#123f5c")
    contrast_check(page, "히어로 신뢰 문구", ".hero-trust li", bg_hex="#123f5c")
    contrast_check(page, "히어로 CTA(강조 버튼)", ".hero .btn-accent", bg_hex="#f2b45a")
    contrast_check(page, "히어로 보조 버튼", ".hero .btn-ghost-light", bg_hex="#1c5f80")
    contrast_check(page, "원칙 카드 본문", ".principle-card p", bg_sel=".principle-card")
    contrast_check(page, "원칙 카드 제목", ".principle-card h3", bg_sel=".principle-card")
    contrast_check(page, "섹션 kicker", ".home-section .kicker", bg_sel="body")
    contrast_check(page, "안내 상자 본문", ".notice-box p", bg_sel=".notice-box")
    contrast_check(page, "단계 번호", ".step-num", bg_sel=".step-num")
    contrast_check(page, "대상 카드 링크", ".link-btn", bg_sel=".target-card")
    contrast_check(page, "푸터 면책 고지", "#footer-disclaimer", bg_hex="#223a4c")
    contrast_check(page, "푸터 하단 문구", ".footer-bottom p", bg_hex="#102a3e")
    contrast_check(page, "푸터 전화번호 링크", ".footer-contact a", bg_hex="#102a3e")
    contrast_check(page, "토글 버튼(기본)", "#btn-large-text", bg_sel="#btn-large-text")

    # 사전
    go_tab(page, "dictionary")
    contrast_check(page, "용어 요약", ".term-summary", bg_sel=".term-card")
    contrast_check(page, "용어 쉬운 풀이", ".term-easy", bg_sel=".term-card")
    contrast_check(page, "실무 팁", ".tip-box", bg_sel=".tip-box")
    contrast_check(page, "실무 팁 라벨", ".tip-box strong", bg_sel=".tip-box")
    contrast_check(page, "용어 근거", ".term-source", bg_sel=".term-card")
    contrast_check(page, "검색 상태 문구", "#dict-status", bg_sel=".dict-toolbar")
    contrast_check(page, "분야 칩(선택)", "#dict-fields .chip[aria-pressed='true']", bg_sel="#dict-fields .chip[aria-pressed='true']", threshold=4.5)
    contrast_check(page, "분야 칩(미선택)", "#dict-fields .chip[aria-pressed='false']", bg_sel="#dict-fields .chip[aria-pressed='false']")
    # 분야별 첫 배지 5종을 직접 찾아 검사
    for cls in ("badge-criminal", "badge-civil", "badge-labor", "badge-admin", "badge-life"):
        contrast_check(page, "분야 배지 .%s" % cls, "#term-grid .field-badge." + cls, bg_sel="#term-grid .field-badge." + cls)
    page.fill("#dict-search", "임금")
    page.wait_for_timeout(80)
    contrast_check(page, "검색어 강조(mark)", "#term-grid mark", bg_sel="#term-grid mark")
    page.click("#dict-clear")

    # 기관
    go_tab(page, "orgs")
    contrast_check(page, "기관 전화 버튼", "#org-klac .org-phone", bg_sel="#org-klac .org-phone")
    contrast_check(page, "기관 설명", "#org-klac .org-what", bg_sel="#org-klac")
    contrast_check(page, "기관 안내 상자", "#org-klac .org-note", bg_sel="#org-klac .org-note")
    contrast_check(page, "기관 운영시간", "#org-klac .org-meta", bg_sel="#org-klac")

    # 자료실
    go_tab(page, "resources")
    contrast_check(page, "자료실 단계 번호", ".res-step-num", bg_sel=".res-step-num")
    contrast_check(page, "자료실 단계 본문", ".res-step p", bg_sel=".res-article")
    contrast_check(page, "자료실 체크리스트", ".res-checklist li", bg_sel=".res-checklist")
    contrast_check(page, "자료실 주제 탭(선택)", "#res-tabs [aria-selected='true']", bg_sel="#res-tabs [aria-selected='true']")
    contrast_check(page, "자료실 관련 용어 칩", ".res-term", bg_sel=".res-term")

    # 문서 도우미
    go_tab(page, "doc")
    contrast_check(page, "문서 초안 본문", "#doc-paper .doc-event-body", bg_sel="#doc-paper")
    contrast_check(page, "문서 면책 고지", "#doc-paper .doc-disclaimer p", bg_sel="#doc-paper .doc-disclaimer")
    contrast_check(page, "인쇄 버튼", "#btn-print", bg_sel="#btn-print")

    # 고대비 모드
    page.click("#btn-contrast")
    page.wait_for_timeout(100)
    go_tab(page, "home")
    contrast_check(page, "[고대비] 본문", "body", bg_sel="body", threshold=7.0)
    contrast_check(page, "[고대비] 히어로 제목", ".hero h1", bg_hex="#00306b", threshold=7.0)
    contrast_check(page, "[고대비] kicker", ".home-section .kicker", bg_sel="body", threshold=7.0)
    contrast_check(page, "[고대비] 대상 카드 링크", ".link-btn", bg_sel=".target-card", threshold=7.0)
    contrast_check(page, "[고대비] 안내 상자", ".notice-box p", bg_sel=".notice-box", threshold=7.0)
    go_tab(page, "dictionary")
    contrast_check(page, "[고대비] 분야 배지", "#term-grid .field-badge", bg_sel="#term-grid .field-badge", threshold=7.0)
    contrast_check(page, "[고대비] 실무 팁", ".tip-box", bg_sel=".tip-box", threshold=7.0)
    contrast_check(page, "[고대비] 활성 칩", "#dict-fields .chip[aria-pressed='true']", bg_sel="#dict-fields .chip[aria-pressed='true']", threshold=7.0)
    go_tab(page, "orgs")
    contrast_check(page, "[고대비] 기관 전화 버튼", "#org-klac .org-phone", bg_sel="#org-klac .org-phone", threshold=7.0)
    go_tab(page, "doc")
    contrast_check(page, "[고대비] 인쇄 버튼", "#btn-print", bg_sel="#btn-print", threshold=7.0)
    page.click("#btn-contrast")
    page.wait_for_timeout(100)
    go_tab(page, "home")


def test_a11y_basics(tr, page, base):
    section("접근성 기본 점검")
    goto(page, base)
    check("건너뛰기 링크 존재", page.locator("a.skip-link[href='#main']").count() == 1)
    # 첫 Tab → 건너뛰기 링크 포커스
    page.evaluate("() => { document.body.focus(); window.scrollTo(0, 0); }")
    page.keyboard.press("Tab")
    page.wait_for_timeout(320)
    first = page.evaluate("() => ({ cls: document.activeElement.className, text: document.activeElement.textContent.trim() })")
    check("첫 Tab → 건너뛰기 링크 포커스", "skip-link" in first["cls"] and "건너뛰기" in first["text"], first)
    check("건너뛰기 링크 포커스 시 화면 안으로 표시", page.evaluate("() => document.querySelector('.skip-link').getBoundingClientRect().top >= 0"))
    page.keyboard.press("Enter")
    page.wait_for_timeout(120)
    check("건너뛰기 링크 실행 → #main 이동·포커스", page.evaluate("() => location.hash") == "#main" and
          page.evaluate("() => document.activeElement.id") == "main")

    # 포커스 표시(outline) 확인 — 토글 버튼으로 Tab 이동
    page.focus("#btn-large-text")
    page.keyboard.press("Tab")   # 다음 요소로 이동하며 키보드 포커스 표시
    page.keyboard.press("Shift+Tab")
    page.wait_for_timeout(60)
    fv = page.evaluate("""() => { const el = document.activeElement; const cs = getComputedStyle(el);
        return { id: el.id, fv: el.matches(':focus-visible'), ow: cs.outlineWidth, os: cs.outlineStyle }; }""")
    check("키보드 포커스 시 :focus-visible 표시(outline 3px 이상)", fv["id"] == "btn-large-text" and fv["fv"] and
          fv["os"] != "none" and float(fv["ow"].replace("px", "")) >= 2, fv)

    # 라벨 연결
    unlabeled = page.evaluate("""() => {
      const list = [];
      document.querySelectorAll('input, textarea, select').forEach(el => {
        if (el.type === 'hidden') return;
        const hasLabel = (el.id && document.querySelector('label[for="' + el.id + '"]')) || el.closest('label') || el.getAttribute('aria-label');
        if (!hasLabel) list.push(el.id || el.name || el.outerHTML.slice(0, 60));
      });
      return list;
    }""")
    check("모든 입력 요소에 라벨 연결", len(unlabeled) == 0, unlabeled)

    # 버튼 접근 가능한 이름
    unnamed = page.evaluate("""() => {
      const list = [];
      document.querySelectorAll('button').forEach(el => {
        const name = (el.getAttribute('aria-label') || el.innerText || '').trim();
        if (!name) list.push(el.id || el.outerHTML.slice(0, 60));
      });
      return list;
    }""")
    check("모든 버튼에 접근 가능한 이름", len(unnamed) == 0, unnamed)

    # 장식용 SVG는 aria-hidden
    svg_bad = page.evaluate("""() => Array.from(document.querySelectorAll('svg')).filter(s => !s.closest('[aria-hidden="true"]') && !s.hasAttribute('aria-hidden') && s.getAttribute('role') !== 'img' && !s.closest('button[aria-label]')).length""")
    check("장식용 SVG aria-hidden 처리", svg_bad == 0, svg_bad)

    # ARIA 탭 연결
    aria = page.evaluate("""() => {
      const tabs = Array.from(document.querySelectorAll('#main-tabs [role="tab"]'));
      const bad = tabs.filter(t => { const p = document.getElementById(t.getAttribute('aria-controls')); return !p || p.getAttribute('role') !== 'tabpanel' || p.getAttribute('aria-labelledby') !== t.id; });
      return { count: tabs.length, bad: bad.map(t => t.id) };
    }""")
    check("메인 탭 ARIA(tab↔tabpanel↔labelledby) 연결", aria["count"] == 5 and len(aria["bad"]) == 0, aria)
    aria_res = page.evaluate("""() => {
      const tabs = Array.from(document.querySelectorAll('#res-tabs [role="tab"]'));
      const panel = document.getElementById('res-panel');
      const bad = tabs.filter(t => t.getAttribute('aria-controls') !== 'res-panel');
      return { count: tabs.length, bad: bad.length, orientation: document.getElementById('res-tabs').getAttribute('aria-orientation'), labelled: panel.getAttribute('aria-labelledby') };
    }""")
    check("자료실 탭 ARIA(세로 tabs·aria-controls·labelledby)",
          aria_res["count"] == 5 and aria_res["bad"] == 0 and aria_res["orientation"] == "vertical" and
          aria_res["labelled"] == "res-tab-disability", aria_res)

    # 랜드마크
    check("랜드마크(header·nav·main·footer)",
          page.locator("header.site-header").count() == 1 and page.locator("nav.main-nav").count() == 1 and
          page.locator("main#main").count() == 1 and page.locator("footer.site-footer").count() == 1)
    check("상태 알림 영역(role=status·aria-live)", page.locator("#toast[role='status'][aria-live='polite']").count() == 1 and
          page.locator("#dict-status[aria-live='polite']").count() == 1)
    check("접근성 설정 버튼 그룹 aria-label", page.locator(".a11y-controls[role='group'][aria-label]").count() == 1)


# ───────────────────────────── 모바일 · 반응형 ─────────────────────────────

def check_overflow_all_tabs(page, label):
    ok = True
    detail = []
    for t in ("home", "dictionary", "doc", "orgs", "resources"):
        go_tab(page, t)
        page.wait_for_timeout(80)
        ov = page_overflow(page)
        detail.append((t, ov))
        if ov > 1:
            ok = False
    check("%s: 모든 탭 가로 넘침 없음" % label, ok, detail)


def touch_audit(page):
    return page.evaluate("""() => {
      const out = [];
      const els = document.querySelectorAll('button, a[href], input:not([type=hidden]), textarea, summary, label.btn, [role="tab"]');
      for (const el of els) {
        if (el.closest('.sr-only, .tpl-option, .skip-link, .toast, .hero-art')) continue;
        const cs = getComputedStyle(el);
        if (cs.visibility === 'hidden' || cs.display === 'none') continue;
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) continue;
        if (r.height < 43.5) out.push({ tag: el.tagName, text: (el.innerText || el.id || el.getAttribute('aria-label') || '').trim().slice(0, 20), h: Math.round(r.height * 10) / 10 });
      }
      return out;
    }""")


def test_mobile(browser, tr, base):
    section("모바일(390×844 @2x)")
    ctx, page = tr.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    goto(page, base)
    check("모바일: 홈 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    check_overflow_all_tabs(page, "390px")

    # 터치 영역 44px 이상 (각 탭)
    bad_all = []
    for t in ("home", "dictionary", "doc", "orgs", "resources"):
        go_tab(page, t)
        page.wait_for_timeout(100)
        if t == "dictionary":
            page.fill("#dict-search", "임금")
            page.wait_for_timeout(80)
        if t == "doc":
            page.fill("#doc-author", "김모바일")
            add_event(page, "2026-12-01T10:00", "부산", "상대", "모바일에서 추가한 사건 내용", "문자 캡처")
        if t == "orgs":
            page.click("#org-naapd details.org-regions summary")
            page.wait_for_timeout(60)
        bad = touch_audit(page)
        if bad:
            bad_all.append((t, bad[:5]))
    check("모바일: 모든 터치 대상 높이 44px 이상", len(bad_all) == 0, bad_all)

    # 모바일 상호작용
    go_tab(page, "home")
    page.tap("#btn-large-text")
    page.wait_for_timeout(100)
    check("모바일: 큰 글씨 터치 토글", page.get_attribute("#btn-large-text", "aria-pressed") == "true" and
          page.get_attribute("html", "data-fontsize") == "large")
    check("모바일(큰 글씨): 홈 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    go_tab(page, "dictionary")
    check("모바일(큰 글씨): 사전 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    go_tab(page, "doc")
    check("모바일: 타임라인 입력으로 사건 추가", page.locator("#tl-list .tl-item").count() == 1 and
          "모바일에서 추가한 사건 내용" in page.inner_text("#doc-content"))
    check("모바일(큰 글씨): 문서 도우미 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    go_tab(page, "orgs")
    check("모바일(큰 글씨): 기관 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    go_tab(page, "resources")
    check("모바일(큰 글씨): 자료실 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    page.tap("#btn-contrast")
    page.wait_for_timeout(100)
    check("모바일: 고대비 터치 토글", page.get_attribute("html", "data-contrast") == "high")
    go_tab(page, "home")
    check("모바일(고대비): 홈 가로 넘침 없음", page_overflow(page) <= 1, page_overflow(page))
    page.tap("#btn-large-text")
    page.tap("#btn-contrast")
    page.wait_for_timeout(80)

    # 모바일 탭/필터 터치 동작
    go_tab(page, "dictionary")
    page.fill("#dict-search", "")
    page.wait_for_timeout(80)
    page.tap("#dict-fields .chip[data-field='행정']")
    page.wait_for_timeout(80)
    check("모바일: 분야 칩 터치 → 행정 7개", page.locator("#term-grid .term-card").count() == 7)
    go_tab(page, "resources")
    page.tap("#res-tab-housing")
    page.wait_for_timeout(80)
    check("모바일: 자료실 주제 탭 터치", "임대차" in page.inner_text("#res-panel h2"))
    go_tab(page, "orgs")
    page.tap("#org-filters .chip[data-cat='주거']")
    page.wait_for_timeout(80)
    check("모바일: 기관 분야 칩 터치 → HUG", page.locator("#org-grid .org-card").count() == 1 and page.locator("#org-hug").count() == 1)
    ctx.close()

    section("중간 너비(768×900) · 좁은 화면(360×740)")
    ctx2, page2 = tr.new_page(viewport={"width": 768, "height": 900})
    goto(page2, base)
    check_overflow_all_tabs(page2, "768px")
    ctx2.close()

    ctx3, page3 = tr.new_page(viewport={"width": 360, "height": 740}, device_scale_factor=2, is_mobile=True, has_touch=True)
    goto(page3, base)
    check_overflow_all_tabs(page3, "360px")
    page3.click("#btn-large-text")
    page3.wait_for_timeout(100)
    check_overflow_all_tabs(page3, "360px(큰 글씨)")
    page3.click("#btn-contrast")
    page3.wait_for_timeout(100)
    check_overflow_all_tabs(page3, "360px(큰 글씨+고대비)")
    ctx3.close()


# ───────────────────────────── 메인 ─────────────────────────────

def main():
    scan_static()

    Handler = functools.partial(QuietHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    base = "http://127.0.0.1:%d/" % port
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    tmpdir = tempfile.mkdtemp(prefix="rhc_e2e_")
    t0 = time.time()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            tr = Tracker(browser, base)
            ctx, page = tr.new_page(viewport={"width": 1280, "height": 900})

            goto(page, base)
            n_terms = page.evaluate("() => window.RHC.DICTIONARY.length")

            test_structure_and_settings(tr, page, base)
            test_tabs(tr, page, base)
            test_home(tr, page, base)
            test_dictionary(tr, page, base, n_terms)
            test_orgs(tr, page, base)
            test_resources(tr, page, base)
            test_doc(tr, page, base, tmpdir)
            test_contrast(tr, page, base)
            test_a11y_basics(tr, page, base)
            ctx.close()

            test_mobile(browser, tr, base)
            browser.close()
    finally:
        srv.shutdown()
        shutil.rmtree(tmpdir, ignore_errors=True)

    section("네트워크 · 콘솔 무결성")
    check("콘솔 에러 0건", len(tr.console_errors) == 0, tr.console_errors[:5])
    check("페이지 에러 0건", len(tr.page_errors) == 0, tr.page_errors[:5])
    check("외부 네트워크 요청 0건 (같은 출처·data·blob만)", len(tr.external) == 0, tr.external[:5])
    check("모든 요청이 로컬 같은 출처",
          all(u.startswith(base) or u.startswith("data:") or u.startswith("blob:") for u in tr.requests),
          [u for u in tr.requests if not u.startswith(base)][:5])

    passed = sum(1 for r in RESULTS if r["ok"])
    failed = len(RESULTS) - passed
    summary = {
        "total": len(RESULTS),
        "passed": passed,
        "failed": failed,
        "elapsed_sec": round(time.time() - t0, 1),
        "console_errors": tr.console_errors,
        "page_errors": tr.page_errors,
        "external_requests": tr.external,
        "requests_total": len(tr.requests),
        "requests": sorted(set(tr.requests)),
        "failures": [r for r in RESULTS if not r["ok"]],
        "checks": RESULTS,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n==================================================")
    print("RESULT: %d / %d passed, %d failed  (%.1fs)" % (passed, len(RESULTS), failed, time.time() - t0))
    print("콘솔 에러 %d · 페이지 에러 %d · 외부 요청 %d · 총 요청 %d" %
          (len(tr.console_errors), len(tr.page_errors), len(tr.external), len(tr.requests)))
    print("결과 저장:", OUT)
    if failed:
        print("\n실패 목록:")
        for r in RESULTS:
            if not r["ok"]:
                print(" -", r["name"], "::", r["detail"][:400])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
