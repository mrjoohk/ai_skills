#!/usr/bin/env python3
"""MS Office 문서(DRM 포함)를 허용 앱 COM(pywin32)으로 그림으로 내보낸다 — 글자로 나오지 않는 내용을 눈으로 보기 위해.

read_office_doc.py 는 글자만 모은다. 붙여 넣은 그림·화살표 도형으로 그린 순서도처럼 글자가 없거나 배치가 뜻인 내용은
그림으로 봐야 한다. 이 도구는 앱이 문서를 열어 앱의 내보내기 기능으로 그림을 쓰게 한다. 암호를 풀거나 키를 꺼내지
않는다 — 허용 앱이 아니거나 열람 권한이 없으면 실패하는 것이 정상이다. 결과는 평문 그림이다.

    python render_office_doc.py <파일> --out-dir <새 폴더> [--pages 1,3-5] [--width 1600] [--log 결과.md]

- PowerPoint: 슬라이드마다 slide_NNN.png (Slide.Export). --width 가로 픽셀, 세로는 슬라이드 비율.
- Word: 쪽마다 page_NNN.emf (인쇄 모양 쪽의 EnhMetaFileBits) + page_NNN.png (Pillow 가 있으면 --width 로 변환).
- Excel: 차트마다 chart_NNN.png (워크시트의 차트 개체 → 차트 시트 순, Chart.Export — 크기는 차트 그대로).
  셀·도형으로 그린 그림은 내보내지 않는다(클립보드를 쓰지 않는다).
- --pages 는 슬라이드·쪽·차트 번호(1부터). 없으면 전부.
- 목록 render.json: 종류·번호·파일·크기·sha256 만 담는다(문서 글자 없음).

종료코드: 0 완료 / 1 실패·지원하지 않는 형식·PowerPoint 창이 열려 있음·내보낸 그림 없음 / 2 사용법(출력 폴더가 이미 있음 등)
          / 3 pywin32 없음
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import read_office_doc as rod  # noqa: E402

PAGES_RE = re.compile(r"^\d{1,4}(-\d{1,4})?(,\d{1,4}(-\d{1,4})?){0,199}$")
WIDTH_MIN, WIDTH_MAX = 320, 4000
WD_PRINT_VIEW = 3


def parse_pages(text):
    """'1,3-5' → {1,3,4,5}. None → None(전부). 꼴이 틀리면 ValueError."""
    if text is None:
        return None
    if not PAGES_RE.match(text):
        raise ValueError("--pages: 1,3-5 꼴이어야 한다")
    sel = set()
    for part in text.split(","):
        a, _, b = part.partition("-")
        lo, hi = int(a), int(b or a)
        if lo < 1 or hi < lo:
            raise ValueError("--pages: %s 는 1 이상, 앞이 뒤보다 크지 않아야 한다" % part)
        sel.update(range(lo, hi + 1))
    return sel


def pick(sel, n, out, what):
    """고른 번호 중 1..n 안의 것만, 차례대로. 범위 밖은 알린다."""
    if sel is None:
        return list(range(1, n + 1))
    bad = sorted(i for i in sel if i > n)
    if bad:
        out("경고: %s 번호 %s 는 없다(전체 %d개) — 건너뛴다" % (what, ",".join(map(str, bad[:20])), n))
    return sorted(i for i in sel if i <= n)


def png_size(path):
    """PNG 머리(IHDR)에서 (가로, 세로). PNG 가 아니면 None."""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) == 24 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    return None


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- PowerPoint

def render_powerpoint(create, path, sel, width, out_dir, out):
    app = create("PowerPoint.Application")
    rod.safe(lambda: setattr(app, "AutomationSecurity", 3))
    rod.safe(lambda: setattr(app, "DisplayAlerts", 1))      # ppAlertsNone
    pres = None
    made = []
    try:
        pres = app.Presentations.Open(path, -1, 0, 0)       # ReadOnly, Untitled, WithWindow=False
        n = int(pres.Slides.Count)
        sw, sh = float(pres.PageSetup.SlideWidth), float(pres.PageSetup.SlideHeight)
        height = max(1, int(round(width * sh / sw))) if sw > 0 else width
        out("슬라이드 %d개 · %dx%d px" % (n, width, height))
        for i in pick(sel, n, out, "슬라이드"):
            p = os.path.join(out_dir, "slide_%03d.png" % i)
            pres.Slides(i).Export(p, "PNG", width, height)    # FileName, FilterName, ScaleWidth, ScaleHeight
            made.append({"kind": "slide", "index": i, "path": p})
    finally:
        if pres is not None:
            rod.safe(lambda: pres.Close())
        rod.safe(lambda: app.Quit())
    return made


# ---------------------------------------------------------------- Word

def emf_to_png(emf, png, width):
    """EMF → PNG (Pillow 의 Windows 메타파일 그리기). 실패하면 이유 문자열, 성공하면 None."""
    try:
        from PIL import Image
    except ImportError:
        return "Pillow 없음 — python -m pip install pillow"
    try:
        im = Image.open(emf)
        x0, y0, x1, y1 = im.info.get("wmf_bbox", (0, 0, 0, 0))
        inch = getattr(im, "_inch", None)              # Pillow 10+ 는 (가로, 세로) 짝, 이전 판은 수 하나
        if isinstance(inch, (tuple, list)):
            inch = inch[0]
        if inch and x1 > x0:
            im.load(dpi=max(36, int(round(width * float(inch) / float(x1 - x0)))))
        else:
            im.load()
        im.convert("RGB").save(png, "PNG")
        return None
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)


def render_word(create, path, sel, width, out_dir, out):
    app = create("Word.Application")
    app.Visible = False
    app.DisplayAlerts = 0
    rod.safe(lambda: setattr(app, "AutomationSecurity", 3))
    doc = None
    made = []
    try:
        doc = app.Documents.Open(path, False, True, False, rod.DUMMY_PW)
        win = doc.ActiveWindow
        rod.safe(lambda: setattr(win.View, "Type", WD_PRINT_VIEW))   # 쪽 그림은 인쇄 모양에서만 있다
        rod.safe(lambda: doc.Repaginate())
        pages = win.Panes(1).Pages
        n = int(pages.Count)
        out("쪽 %d개" % n)
        warned = False
        for i in pick(sel, n, out, "쪽"):
            data = bytes(pages(i).EnhMetaFileBits)
            emf = os.path.join(out_dir, "page_%03d.emf" % i)
            with open(emf, "wb") as f:
                f.write(data)
            made.append({"kind": "page", "index": i, "path": emf})
            png = os.path.join(out_dir, "page_%03d.png" % i)
            why = emf_to_png(emf, png, width)
            if why is None:
                made.append({"kind": "page", "index": i, "path": png})
            elif not warned:
                out("경고: PNG 변환 실패(%s) — EMF 만 남긴다" % why)
                warned = True
    finally:
        if doc is not None:
            rod.safe(lambda: doc.Close(0))
        rod.safe(lambda: app.Quit(0))
    return made


# ---------------------------------------------------------------- Excel

def render_excel(create, path, sel, width, out_dir, out):
    app = create("Excel.Application")
    app.Visible = False
    app.DisplayAlerts = False
    app.AskToUpdateLinks = False
    app.EnableEvents = False
    rod.safe(lambda: setattr(app, "AutomationSecurity", 3))
    wb = None
    made = []
    try:
        wb = app.Workbooks.Open(path, 0, True, rod.OMIT, rod.DUMMY_PW)
        charts = []                                           # (워크시트 순번 또는 0, 차트 개체)
        for s in range(1, int(wb.Worksheets.Count) + 1):
            ws = wb.Worksheets(s)
            cnt = int(rod.safe(lambda: ws.ChartObjects().Count, 0))
            for k in range(1, cnt + 1):
                charts.append((s, ws.ChartObjects(k).Chart))
        for c in range(1, int(rod.safe(lambda: wb.Charts.Count, 0)) + 1):
            charts.append((0, wb.Charts(c)))
        out("차트 %d개 (워크시트 차트 → 차트 시트 순)" % len(charts))
        for i in pick(sel, len(charts), out, "차트"):
            p = os.path.join(out_dir, "chart_%03d.png" % i)
            charts[i - 1][1].Export(p, "PNG")
            made.append({"kind": "chart", "index": i, "path": p, "sheet_index": charts[i - 1][0]})
    finally:
        if wb is not None:
            rod.safe(lambda: wb.Close(False))
        rod.safe(lambda: app.Quit())
    return made


# ---------------------------------------------------------------- main

def main(argv=None, create=None):
    ap = argparse.ArgumentParser(description="MS Office 문서를 COM 으로 그림으로 내보낸다 (pywin32)")
    ap.add_argument("path")
    ap.add_argument("--out-dir", required=True, help="그림을 쓸 새 폴더(이미 있으면 거절)")
    ap.add_argument("--pages", help="슬라이드·쪽·차트 번호 (1,3-5). 없으면 전부")
    ap.add_argument("--width", type=int, default=1600, help="가로 픽셀 %d~%d (PowerPoint·Word)" % (WIDTH_MIN, WIDTH_MAX))
    ap.add_argument("--log", help="화면 출력을 UTF-8 .md 로도 남긴다")
    opt = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    try:
        sel = parse_pages(opt.pages)
    except ValueError as e:
        print("중단: %s" % e)
        return 2
    if not (WIDTH_MIN <= opt.width <= WIDTH_MAX):
        print("중단: --width 는 %d~%d" % (WIDTH_MIN, WIDTH_MAX))
        return 2
    if not os.path.exists(opt.path):
        print("NOT FOUND: %s" % opt.path)
        return 1
    out_dir = os.path.abspath(opt.out_dir)
    if os.path.lexists(out_dir):
        print("중단: 출력 폴더가 이미 있다 (덮어쓰지 않는다): %s" % out_dir)
        return 2
    if not os.path.isdir(os.path.dirname(out_dir)):
        print("중단: 출력 폴더의 부모가 없다: %s" % out_dir)
        return 2
    full = os.path.abspath(opt.path)
    ext = os.path.splitext(full)[1].lower()
    if ext in rod.PPT_EXT:
        render = render_powerpoint
    elif ext in rod.WORD_EXT:
        render = render_word
    elif ext in rod.EXCEL_EXT:
        render = render_excel
    else:
        print("중단: 지원하지 않는 확장자: %s" % ext)
        return 1
    out = rod.Out(opt.log)
    try:
        out("source : %s" % full)
        out("output : %s" % out_dir)
        if render is render_powerpoint and rod.powerpoint_window_open():
            out("중단: PowerPoint 창이 열려 있다. 열린 프레젠테이션을 저장하고 PowerPoint 를 닫은 뒤 다시 실행한다.")
            return 1
        if create is None:
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except ImportError:
                out("FAILED: pywin32 가 없다 — python -m pip install pywin32")
                return 3
            create = rod.com_create
        os.makedirs(out_dir)
        try:
            made = render(create, full, sel, opt.width, out_dir, out)
        except Exception as e:
            out("FAILED: %s" % rod.com_error_text(e))
            out("허용 앱이 아니거나, 열람 권한이 없거나, 앱이 내보내기를 막았거나, 파일이 손상됐을 수 있다.")
            out("DRM 우회는 시도하지 않는다.")
            return 1
        items = []
        for m in made:
            if not os.path.isfile(m["path"]):
                continue
            rec = {"kind": m["kind"], "index": m["index"], "file": os.path.basename(m["path"]),
                   "bytes": os.path.getsize(m["path"]), "sha256": sha256_of(m["path"])}
            size = png_size(m["path"])
            if size:
                rec["width"], rec["height"] = size
            if "sheet_index" in m:
                rec["sheet_index"] = m["sheet_index"]
            items.append(rec)
        with open(os.path.join(out_dir, "render.json"), "w", encoding="utf-8") as f:
            json.dump({"tool": "render_office_doc", "source_sha256": sha256_of(full), "width": opt.width,
                       "items": items}, f, ensure_ascii=False, indent=1)
        pngs = [r for r in items if r["file"].endswith(".png")]
        if not items:
            out("FAILED: 내보낸 그림이 없다")
            return 1
        out("저장 완료: 그림 %d개 (PNG %d개) → %s" % (len(items), len(pngs), out_dir))
        out("DONE")
        return 0
    finally:
        out.close()


if __name__ == "__main__":
    sys.exit(main())
