#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""권리도움센터 — 실제 렌더링 스크린샷 캡처 (Playwright · Chromium headless)

실행 (프로젝트 루트 기준):
    python3 projects/rights-help-center/tests/capture_preview.py

출력 (프로젝트 루트):
    preview_main.png / preview_dictionary.png / preview_doc_helper.png
    preview_orgs.png / preview_resources.png / preview_print_doc.png
    preview_highcontrast.png / preview_large_text.png
    preview_mobile.png / preview_mobile_doc.png
"""
import os
import sys
import threading
import http.server
import socketserver
import functools

_SYSROOT = "/workspace/.cache/pwtmp/sysroot/usr/lib/x86_64-linux-gnu"
if os.path.isdir(_SYSROOT) and _SYSROOT not in os.environ.get("LD_LIBRARY_PATH", ""):
    os.environ["LD_LIBRARY_PATH"] = _SYSROOT + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def out(name):
    return os.path.join(ROOT, name)


def hide_toast(page):
    try:
        page.evaluate("() => { const t = document.getElementById('toast'); if (t) t.className = 'toast'; }")
    except Exception:
        pass


def fill_sample_doc(page):
    page.fill("#doc-author", "홍길동")
    page.fill("#doc-phone", "010-1234-5678")
    page.fill("#doc-address", "부산광역시 사상구 ○○로 1")
    page.fill("#doc-recipient", "부산사상경찰서")
    page.fill("#doc-party", "박사기")
    page.fill("#doc-claim", "계약금 300만 원을 편취당한 경위를 진술합니다.")
    events = [
        ("2026-11-05T10:00", "온라인 중고거래 앱", "박사기", "물건을 보내 준다고 하며 계약금을 요구했다.", "거래 글·대화 캡처"),
        ("2026-11-20T15:30", "부산 사상구 ○○카페", "박사기, 목격자 김○○", "계약금 300만 원을 계좌로 송금했다. 이후 연락이 끊겼다.", "계좌이체 확인증, 카카오톡 대화"),
    ]
    for dt, place, persons, content, ev in events:
        page.fill("#tl-datetime", dt)
        page.fill("#tl-place", place)
        page.fill("#tl-persons", persons)
        page.fill("#tl-content", content)
        page.fill("#tl-evidence", ev)
        page.click("#tl-submit")
        page.wait_for_timeout(120)


def main():
    Handler = functools.partial(QuietHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    base = "http://127.0.0.1:%d/" % port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    saved = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ── 데스크톱 (1280×900) ──
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page = ctx.new_page()
            page.goto(base, wait_until="load")
            page.wait_for_timeout(400)

            # 홈 (전체 페이지)
            page.screenshot(path=out("preview_main.png"), full_page=True)
            saved.append("preview_main.png")

            # 홈 (뷰포트)
            page.screenshot(path=out("preview_home_viewport.png"), full_page=False)
            saved.append("preview_home_viewport.png")

            # 쉬운 법률사전
            page.click("#tab-dictionary")
            page.wait_for_timeout(250)
            page.screenshot(path=out("preview_dictionary.png"), full_page=False)
            saved.append("preview_dictionary.png")

            # 문서 작성 도우미 (샘플 입력 후)
            page.click("#tab-doc")
            page.wait_for_timeout(200)
            fill_sample_doc(page)
            page.wait_for_timeout(200)
            hide_toast(page)
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(200)
            page.screenshot(path=out("preview_doc_helper.png"), full_page=False)
            saved.append("preview_doc_helper.png")
            page.evaluate("() => { const h = document.querySelector('.site-header'); h.style.position = 'static'; window.scrollTo(0, 0); }")
            page.wait_for_timeout(150)
            page.locator("#panel-doc .container").screenshot(path=out("preview_doc_helper_full.png"))
            page.evaluate("() => { const h = document.querySelector('.site-header'); h.style.position = ''; }")
            saved.append("preview_doc_helper_full.png")

            # 인쇄 레이아웃 (문서 출력물)
            page.emulate_media(media="print")
            page.wait_for_timeout(150)
            page.locator("#doc-paper").screenshot(path=out("preview_print_doc.png"))
            saved.append("preview_print_doc.png")
            page.emulate_media(media="screen")
            page.wait_for_timeout(100)
            # 문서 종이만 (화면 모드)
            page.locator("#doc-paper").screenshot(path=out("preview_doc_paper.png"))
            saved.append("preview_doc_paper.png")

            # 무료 법률지원기관
            page.click("#tab-orgs")
            page.wait_for_timeout(250)
            page.screenshot(path=out("preview_orgs.png"), full_page=False)
            saved.append("preview_orgs.png")

            # 권리정보 자료실
            page.click("#tab-resources")
            page.wait_for_timeout(250)
            page.click("#res-tab-labor")
            page.wait_for_timeout(200)
            page.screenshot(path=out("preview_resources.png"), full_page=False)
            saved.append("preview_resources.png")

            # 고대비 모드 (홈)
            page.click("#tab-home")
            page.click("#btn-contrast")
            page.wait_for_timeout(400)
            hide_toast(page)
            page.screenshot(path=out("preview_highcontrast.png"), full_page=False)
            saved.append("preview_highcontrast.png")
            page.click("#btn-contrast")
            page.wait_for_timeout(300)

            # 큰 글씨 모드 (사전)
            page.click("#tab-dictionary")
            page.click("#btn-large-text")
            page.wait_for_timeout(400)
            hide_toast(page)
            page.screenshot(path=out("preview_large_text.png"), full_page=False)
            saved.append("preview_large_text.png")
            page.click("#btn-large-text")
            ctx.close()

            # ── 모바일 (390×844 @2x) ──
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            mpage = mctx.new_page()
            mpage.goto(base, wait_until="load")
            mpage.wait_for_timeout(400)
            mpage.screenshot(path=out("preview_mobile.png"), full_page=False)
            saved.append("preview_mobile.png")
            mpage.tap("#tab-doc")
            mpage.wait_for_timeout(250)
            fill_sample_doc(mpage)
            mpage.wait_for_timeout(200)
            hide_toast(mpage)
            mpage.evaluate("""() => { document.documentElement.style.scrollBehavior = 'auto'; const el = document.querySelector('#doc-paper'); const h = document.querySelector('.site-header').getBoundingClientRect().height; window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - h - 14); }""")
            mpage.wait_for_timeout(300)
            mpage.screenshot(path=out("preview_mobile_doc.png"), full_page=False)
            saved.append("preview_mobile_doc.png")
            mpage.evaluate("() => window.scrollTo(0, 0)")
            mpage.wait_for_timeout(200)
            mpage.screenshot(path=out("preview_mobile_form.png"), full_page=False)
            saved.append("preview_mobile_form.png")
            mctx.close()

            browser.close()
    finally:
        srv.shutdown()

    for f in saved:
        fp = out(f)
        print("saved: %s (%d KB)" % (f, os.path.getsize(fp) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
