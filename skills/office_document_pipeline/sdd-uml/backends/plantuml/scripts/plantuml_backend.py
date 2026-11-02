#!/usr/bin/env python3
"""PlantUML 그리기 엔진(sdd-uml backend) — 고정 jar·Graphviz dot·글꼴 확인, 그리기(오류 그림 거절), SVG 로 연결선 겹침·글자 크기 판정.

    python plantuml_backend.py doctor [--font "Malgun Gothic"] [--font-file malgun.ttf]
    python plantuml_backend.py render <a.puml …> --out-dir <폴더>       PNG·SVG (문법 오류·Graphviz 실패는 끝 코드 1)
    python plantuml_backend.py check <a.svg> --kind CLS|ACT             연결선이 도형 안을 지남(L-1)·같은 길 겹침(L-2)

jar 는 이 backend 의 vendor/ 에 있다(지문 대조). 다른 jar 는 SDD_UML_JAR(경로) + SDD_UML_UNPINNED=1.
검증용 대체 글꼴은 SDD_UML_FONT(그린 그림은 제출하지 않는다).
그리기 전 차단(render_one): 같은 작업 폴더의 '<이름>_style.puml' 하나를 '!include' 하는 줄 말고 전처리 지시(!…)·전처리 함수(%이름(…))·
그림 넣기(<img …>)·줄 끝 '\\' 이음·보이지 않는 글자가 있으면 그리지 않는다 — PlantUML 이 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있다.
끝 코드: 0 통과 · 1 그림·겹침 문제 · 3 환경(java·jar·dot·글꼴).
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
JAR_NAME = "plantuml-1.2022.12.jar"
JAR_VERSION = "1.2022.12"
JAR_SHA256 = "9014a0fb014fae37584edf1f4271b5f947b60376ba9a95546eb97e82f3b97f2f"
DOT_VERSION_PIN = "dot - graphviz version 2.44.1 (20200629.0846)"   # Windows jar 내장 dot — 실측 2026-10-27(drmHWP P-054)
ERROR_PAGE_RX = re.compile(r"Syntax Error|GraphViz has crashed|An error has occured|Cannot find Graphviz|Dot executable|"
                           r"Cannot create group|Cannot run program", re.I)



# 그리기 전 차단(P-099): PlantUML 은 전처리 지시·함수·<img> 로 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있고, 줄 끝 '\' 면 다음 줄을
# 이어 붙인 뒤 전처리한다. 그림 원본(손으로 쓴 것·모델에서 생성한 것)은 이것들을 쓰지 않는다 — render_one 이 먼저 보고 그리지 않는다.
STYLE_INCLUDE_RX = re.compile(r"^!include\s+([A-Za-z0-9_.-]+_style\.puml)\s*$")
PRE_RX = re.compile(r"^!")                                          # 전처리 지시 — !include·!define·!$변수·!if·!theme·!pragma …
FUNC_RX = re.compile(r"%[A-Za-z_]\w*\s*\(")                         # 전처리 함수 — %getenv·%load_json·%file_exists·%date …
IMG_RX = re.compile(r"<\s*img\b", re.I)                             # 그림 넣기 — <img:경로>·<img 경로>
CONT_RX = re.compile(r"\\\s*$")                                     # 줄 끝 '\' — 다음 줄과 이어 붙인다(토큰 쪼개기)
HIDDEN_RX = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")   # 폭 없는 공백·방향 제어·BOM


def unsafe_text(src_text, workdir=None):
    """그리기 전 차단 → 사유 목록(비면 그려도 된다). 허용: '<이름>_style.puml' 하나를 '!include' 하는 줄(workdir 를 주면 그 폴더에 있는
    파일만). 막음: 그 밖의 전처리 지시(!…), 전처리 함수(%이름(…) — 주석 안도), 그림 넣기(<img …>), 줄 끝 '\\' 이음, 보이지 않는 글자
    (폭 없는 공백·방향 제어·BOM). str.splitlines 는 PlantUML 보다 많이 나누므로 줄 단위 검사가 더 엄격하다."""
    why, styles = [], 0
    for n, x in enumerate(src_text.splitlines(), 1):
        s = x.strip()
        if not s:
            continue
        if HIDDEN_RX.search(x):
            why.append("%d행 보이지 않는 글자" % n)
        if CONT_RX.search(x):
            why.append("%d행 줄 끝 '\\' 이음" % n)
        m = STYLE_INCLUDE_RX.match(s)
        if m and not styles and (workdir is None or (Path(workdir) / m.group(1)).is_file()):
            styles += 1
            continue
        if PRE_RX.match(s):
            why.append("%d행 전처리 지시(%s)" % (n, s.split()[0][:24]))
        f = FUNC_RX.search(s)
        if f:
            why.append("%d행 전처리 함수(%s)" % (n, f.group(0)[:24]))
        if IMG_RX.search(s):
            why.append("%d행 그림 넣기(<img>)" % n)
    return why


class EnvError(Exception):
    pass


def jar_path():
    env = os.environ.get("SDD_UML_JAR")
    return Path(env) if env else BACKEND / "vendor" / JAR_NAME


def check_jar():
    jar = jar_path()
    if not jar.exists():
        raise EnvError("PlantUML jar 가 없다: %s (backend vendor/ 에 %s — 프로젝트 설치는 tools/plantuml/vendor)" % (jar, JAR_NAME))
    h = hashlib.sha256(jar.read_bytes()).hexdigest()
    if h != JAR_SHA256 and os.environ.get("SDD_UML_UNPINNED") != "1":
        raise EnvError("jar 지문이 배포본(%s)과 다르다 — 팀 전체가 같은 jar 를 써야 같은 그림이 나온다" % JAR_VERSION)
    return jar, h


def java_exe():
    """java 위치 — PATH, 없으면 JAVA_HOME\\bin. 못 찾으면 'java'(실행 때 EnvError)."""
    w = shutil.which("java")
    if w:
        return w
    jh = os.environ.get("JAVA_HOME")
    if jh:
        for n in ("java.exe", "java"):
            c = Path(jh) / "bin" / n
            if c.exists():
                return str(c)
    return "java"


def run_jar(args, cwd, jar=None):
    jar = jar or jar_path()
    cmd = [java_exe(), "-Djava.awt.headless=true", "-jar", str(jar)] + args
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=600)
    except FileNotFoundError:
        raise EnvError("java 가 없다 — JRE 8 이상을 설치한다(예: winget install EclipseAdoptium.Temurin.17.JRE)")
    except subprocess.TimeoutExpired:
        return 99, "시간 초과"
    return p.returncode, p.stdout + p.stderr


def dot_info(jar):
    rc, log = run_jar(["-testdot"], Path.cwd(), jar)
    ver = re.search(r"dot version:\s*(.+)", log, re.I) or re.search(r"graphviz version\s*([\d.]+)", log, re.I)
    ok = "Installation seems OK" in log
    return ok, (ver.group(1).strip() if ver else None), " / ".join(l.strip() for l in log.splitlines()
                                                                   if l.strip() and "JAVA_TOOL" not in l)[:300]


def env_signature(font_name="Malgun Gothic"):
    """그린 환경 지문 — 팀원끼리 같아야 같은 그림이 나온다."""
    jar, h = check_jar()
    ok, ver, _ = dot_info(jar)
    return {"jar_sha256": h, "plantuml": JAR_VERSION if h == JAR_SHA256 else "unpinned", "dot": ver, "dot_ok": ok,
            "dot_pinned": ver == DOT_VERSION_PIN,
            "font": os.environ.get("SDD_UML_FONT") or font_name, "platform": platform.system(),
            "graphviz_dot_env": os.environ.get("GRAPHVIZ_DOT") or None}


def render_one(stem, src_text, workdir, jar):
    """한 그림을 PNG·SVG 로. (png, svg, 오류 글|None). 그리기 전 차단(unsafe_text)에 걸리면 원본도 쓰지 않고 그리지 않는다."""
    why = unsafe_text(src_text, workdir)
    if why:
        return None, None, "그리지 않는다 — PlantUML 이 파일·환경 변수를 그림에 실을 수 있는 꼴(G-2): " + ", ".join(why[:6])
    (workdir / (stem + ".puml")).write_text(src_text, encoding="utf-8")
    for ext in ("png", "svg"):
        f = workdir / ("%s.%s" % (stem, ext))
        if f.exists():
            f.unlink()
    logs = []
    for t in ("svg", "png"):
        rc, log = run_jar(["-charset", "UTF-8", "-failfast2", "-t" + t, stem + ".puml"], workdir, jar)
        logs.append(log)
        if rc != 0:
            return None, None, "PlantUML 끝 코드 %d: %s" % (rc, " ".join(l for l in log.splitlines()
                                                                       if "JAVA_TOOL" not in l)[:300])
    svg, png = workdir / (stem + ".svg"), workdir / (stem + ".png")
    if not svg.exists() or not png.exists():
        return None, None, "그림 파일이 생기지 않았다: " + " ".join(logs)[:300]
    txt = svg.read_text(encoding="utf-8", errors="replace")
    if ERROR_PAGE_RX.search(re.sub(r"<[^>]+>", " ", txt)):
        return None, None, "PlantUML 오류 그림(문법 오류·Graphviz 실패)이 나왔다"
    return png, svg, None


def png_size(p):
    b = Path(p).read_bytes()[:32]
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", b[16:24])


# --- 연결선 겹침(규칙 L) — PlantUML SVG 의 도형·연결선 좌표로 판정
def _num(s, d=0.0):
    try:
        return float(str(s).replace("px", ""))
    except (TypeError, ValueError):
        return d


def _bezier(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts


def path_points(d):
    toks = re.findall(r"[MLCmlc]|-?\d+(?:\.\d+)?(?:e-?\d+)?", d)
    pts, cur, i, cmd = [], None, 0, None
    while i < len(toks):
        t = toks[i]
        if t in "MLCmlc":
            cmd = t
            i += 1
            continue
        try:
            if cmd in ("M", "L"):
                cur = (float(toks[i]), float(toks[i + 1]))
                pts.append(cur)
                i += 2
            elif cmd == "C" and cur is not None:
                c1 = (float(toks[i]), float(toks[i + 1]))
                c2 = (float(toks[i + 2]), float(toks[i + 3]))
                e = (float(toks[i + 4]), float(toks[i + 5]))
                pts += _bezier(cur, c1, c2, e)[1:]
                cur = e
                i += 6
            else:
                i += 1
        except (IndexError, ValueError):
            break
    return pts


def _strip_ns(s):
    s = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", s)
    return re.sub(r"(<\/?|\s)(\w+):(\w+)", lambda mm: mm.group(1) + mm.group(3), s)   # xlink:href → href


def svg_geometry(svg_path, kind):
    """(shapes, connectors, (W, H), fonts) — shapes: [{'type','box'|'pts'|'c','name'}], connectors: [{'name','pts'}]."""
    s = _strip_ns(Path(svg_path).read_text(encoding="utf-8"))
    root = ET.fromstring(s)
    W, H = _num(root.get("width", "0")), _num(root.get("height", "0"))
    fonts = [_num(t.get("font-size")) for t in root.iter("text") if t.get("font-size")]
    shapes, conns = [], []
    if kind in ("CLS", "CLS_DETAIL", "STRUCT", "EXEC"):            # 클래스·SW 구성·실행 개념도(elem_·link_ 묶음)
        for g in root.iter("g"):
            gid = g.get("id") or ""
            if gid.startswith("elem_"):
                r = g.find("rect")
                if r is not None:
                    x, y = _num(r.get("x")), _num(r.get("y"))
                    shapes.append({"type": "rect", "name": gid[5:],
                                   "box": (x, y, x + _num(r.get("width")), y + _num(r.get("height")))})
            elif gid.startswith("link_"):
                for e in g.iter("path"):
                    conns.append({"name": e.get("id") or gid[5:], "pts": path_points(e.get("d", ""))})
    else:                                                   # ACT
        for e in root.iter():
            tag = e.tag
            st = (e.get("style") or "")
            if tag == "rect":
                if "stroke:none" in st or e.get("fill") in (None, "none"):
                    continue
                x, y = _num(e.get("x")), _num(e.get("y"))
                shapes.append({"type": "rect", "name": "rect@%.0f,%.0f" % (x, y),
                               "box": (x, y, x + _num(e.get("width")), y + _num(e.get("height")))})
            elif tag == "ellipse":
                rx, ry = _num(e.get("rx")), _num(e.get("ry"))
                if rx >= 8:
                    shapes.append({"type": "ellipse", "name": "node@%s,%s" % (e.get("cx"), e.get("cy")),
                                   "c": (_num(e.get("cx")), _num(e.get("cy")), rx, ry)})
            elif tag == "polygon":
                pts = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", e.get("points", ""))]
                pp = list(zip(pts[0::2], pts[1::2]))
                if len(pp) < 4:
                    continue
                xs, ys = [p[0] for p in pp], [p[1] for p in pp]
                if (max(xs) - min(xs)) < 30 and (max(ys) - min(ys)) < 30 and e.get("fill") in ("#000000", "#181818", "black"):
                    continue                                 # 화살촉
                if (max(xs) - min(xs)) < 20 and (max(ys) - min(ys)) < 20:
                    continue
                shapes.append({"type": "poly", "name": "decision@%.0f,%.0f" % (min(xs), min(ys)), "pts": pp})
            elif tag == "line":
                x1, y1, x2, y2 = (_num(e.get(k)) for k in ("x1", "y1", "x2", "y2"))
                sw = re.search(r"stroke-width:\s*([\d.]+)", st)
                conns.append({"name": "line@%.0f,%.0f-%.0f,%.0f" % (x1, y1, x2, y2), "pts": [(x1, y1), (x2, y2)],
                              "w": float(sw.group(1)) if sw else 1.0,
                              "vert_span": abs(x1 - x2) < 0.5 and abs(y1 - y2) > 0.9 * H - 60})
        if conns:                                           # 스윔레인 가름선 = 세로로 거의 끝까지 + 화살선보다 굵다
            wmin = min(c["w"] for c in conns)
            conns = [c for c in conns if not (c["vert_span"] and c["w"] > 1.25 * wmin)]
    return shapes, conns, (W, H), fonts


def _inside(shape, x, y, m):
    t = shape["type"]
    if t == "rect":
        x0, y0, x1, y1 = shape["box"]
        return x0 + m < x < x1 - m and y0 + m < y < y1 - m
    if t == "ellipse":
        cx, cy, rx, ry = shape["c"]
        rx, ry = rx - m, ry - m
        return rx > 0 and ry > 0 and ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1
    pts = shape["pts"]
    inside = False
    n = len(pts)
    for i in range(n):
        (xa, ya), (xb, yb) = pts[i], pts[(i + 1) % n]
        if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / ((yb - ya) or 1e-9) + xa:
            inside = not inside
    if not inside:
        return False
    return all(_seg_dist(x, y, *pts[i], *pts[(i + 1) % n]) > m for i in range(n))


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def _samples(pts, step=1.0):
    out = []
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        L = ((xb - xa) ** 2 + (yb - ya) ** 2) ** 0.5
        n = max(1, int(L / step))
        out += [(xa + (xb - xa) * i / n, ya + (yb - ya) * i / n) for i in range(n + 1)]
    return out


def _runs(pts, tol=0.6):
    """점 열 → 곧은 마디 목록(같은 직선 위 점을 합친다 — 곡선 조각을 곧은 길로)."""
    if len(pts) < 2:
        return []
    runs, a, b = [], pts[0], pts[1]
    for p in pts[2:]:
        if _seg_dist(p[0], p[1], a[0], a[1], b[0], b[1]) < tol or _line_dist(p, a, b) < tol and _ahead(a, b, p):
            b = p
        else:
            runs.append((a, b))
            a, b = b, p
    runs.append((a, b))
    return [r for r in runs if (r[0][0] - r[1][0]) ** 2 + (r[0][1] - r[1][1]) ** 2 > 1]


def _line_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1e-9
    return abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / L


def _ahead(a, b, p):
    return (b[0] - a[0]) * (p[0] - b[0]) + (b[1] - a[1]) * (p[1] - b[1]) >= 0


def _collinear_overlap(s1, s2, tol=1.2):
    (a, b), (c, d) = s1, s2
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = (dx * dx + dy * dy) ** 0.5
    if L < 1e-6:
        return 0.0
    ux, uy = dx / L, dy / L
    if _line_dist(c, a, b) > tol or _line_dist(d, a, b) > tol:
        return 0.0
    t = sorted([(c[0] - a[0]) * ux + (c[1] - a[1]) * uy, (d[0] - a[0]) * ux + (d[1] - a[1]) * uy])
    return max(0.0, min(L, t[1]) - max(0.0, t[0]))


def overlaps(svg_path, kind, margin=3.0):
    """연결선이 도형 안을 지나는 곳(L-1)과 서로 다른 연결선이 같은 길을 겹쳐 지나는 곳(L-2, 클래스)."""
    shapes, conns, _, _ = svg_geometry(svg_path, kind)
    hits = []
    for c in conns:
        pts = _samples(c["pts"])
        if not pts:
            continue
        for sh in shapes:
            inside = [p for p in pts if _inside(sh, p[0], p[1], margin)]
            if inside and len(inside) < len(pts):          # 도형 안에 통째로 든 선(구획 선)은 연결선이 아니다
                hits.append({"rule": "L-1", "connector": c["name"], "shape": sh["name"], "points": len(inside)})
    if kind in ("CLS", "CLS_DETAIL", "STRUCT", "EXEC"):
        runs = [(c["name"], r) for c in conns for r in _runs(c["pts"])]
        for i in range(len(runs)):
            for j in range(i + 1, len(runs)):
                if runs[i][0] == runs[j][0]:
                    continue
                L = _collinear_overlap(runs[i][1], runs[j][1])
                if L > 8:
                    hits.append({"rule": "L-2", "connector": runs[i][0], "shape": runs[j][0], "points": round(L)})
    seen, out = set(), []
    for h in hits:
        k = (h["rule"],) + tuple(sorted((h["connector"], h["shape"])))
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out




def figure_size(png, svg, dpi, body_w_mm, body_h_mm):
    """본문에 넣을 크기(mm)와 가장 작은 글자(pt) — PNG 를 본문 상자(가로·세로 mm) 안으로 줄인 비율로 SVG 의 가장 작은 글자를 잰다."""
    w, h = png_size(png)
    wmm, hmm = w / dpi * 25.4, h / dpi * 25.4
    scale = min(1.0, body_w_mm / wmm, body_h_mm / hmm)
    _, _, (W, H), fonts = svg_geometry(svg, "CLS")
    k = (w / W) if W else 1.0                                 # svg px → png px (같은 dpi 면 1)
    min_pt = (min(fonts) * k / dpi * 72 * scale) if fonts else None
    return round(wmm * scale, 1), round(hmm * scale, 1), (round(min_pt, 2) if min_pt else None)


def check_font(font_name="Malgun Gothic", font_file="malgun.ttf"):
    if os.environ.get("SDD_UML_FONT"):
        return
    if not sys.platform.startswith("win"):
        raise EnvError("%s 이 없는 환경(Windows 아님) — 검증만 하려면 SDD_UML_FONT 로 대체 글꼴을 준다(그 그림은 제출하지 않는다)"
                       % font_name)
    dirs = [Path(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    if os.environ.get("LOCALAPPDATA"):                                   # 사용자 글꼴(관리자 권한 없이 설치)
        dirs.append(Path(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts"))
    if not any((d / font_file).exists() for d in dirs):
        raise EnvError("%s(%s) 없음 — 찾은 곳 %s" % (font_name, font_file, [str(d) for d in dirs]))


def doctor(rep, font_name="Malgun Gothic", font_file="malgun.ttf"):
    """환경 점검 — rep 에 java·jar·plantuml·dot·글꼴을 적고 문제 목록을 돌려준다(비면 통과)."""
    probs = []
    try:
        p = subprocess.run([java_exe(), "-version"], capture_output=True, text=True)
        rep["java"] = ((p.stderr or p.stdout).splitlines() or ["?"])[0]
    except FileNotFoundError:
        probs.append("java 없음 — JRE 8 이상 설치(예: winget install EclipseAdoptium.Temurin.17.JRE), 설치 뒤 새 명령 프롬프트에서 다시")
    try:
        jar, h = check_jar()
        rep["jar_sha256"] = h
    except EnvError as e:
        probs.append(str(e))
        jar = None
    if jar and not probs:
        rc, log = run_jar(["-version"], Path.cwd(), jar)
        rep["plantuml"] = next((l for l in log.splitlines() if "PlantUML version" in l), "?")
        if JAR_VERSION not in rep["plantuml"]:
            probs.append("PlantUML 버전이 %s 가 아니다: %s" % (JAR_VERSION, rep["plantuml"]))
        ok, ver, log = dot_info(jar)
        rep["dot"], rep["dot_log"] = ver, log
        if not ok:
            probs.append("Graphviz dot 시험 실패(클래스 다이어그램에 필요): %s" % log)
        elif DOT_VERSION_PIN and ver != DOT_VERSION_PIN:
            probs.append("dot 버전 %s ≠ 고정 %s — GRAPHVIZ_DOT·설치된 Graphviz 대신 jar 내장 dot 를 쓴다" % (ver, DOT_VERSION_PIN))
        if os.environ.get("GRAPHVIZ_DOT"):
            rep["dot_note"] = "GRAPHVIZ_DOT=%s 가 설정돼 있다 — 팀 고정 dot 와 다를 수 있다" % os.environ["GRAPHVIZ_DOT"]
    font = os.environ.get("SDD_UML_FONT")
    if font:
        rep["font"] = "대체 %s (검증용 — 제출물은 %s)" % (font, font_name)
    else:
        try:
            check_font(font_name, font_file)
        except EnvError as e:
            probs.append(str(e))
    rep["doctor"] = probs
    return probs


def render_files(files, out_dir, style_text=None, font_name="Malgun Gothic"):
    """.puml 파일들을 out_dir 에 PNG·SVG 로. style_text 를 주면 그 글을 sdd_style.puml 로 둔다(대체 글꼴은 여기서 바꾼다).
    → {이름: 오류 글|None}."""
    import tempfile
    jar, _ = check_jar()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = {}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for f in files:
            f = Path(f)
            st = style_text if style_text is not None else ((f.parent / "sdd_style.puml").read_text(encoding="utf-8")
                                                             if (f.parent / "sdd_style.puml").exists() else "")
            if os.environ.get("SDD_UML_FONT"):
                st = st.replace('"%s"' % font_name, '"%s"' % os.environ["SDD_UML_FONT"])
            (td / "sdd_style.puml").write_text(st, encoding="utf-8")
            png, svg, err = render_one(f.stem, f.read_text(encoding="utf-8-sig"), td, jar)
            res[f.stem] = err
            if not err:
                shutil.copyfile(png, out_dir / png.name)
                shutil.copyfile(svg, out_dir / svg.name)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="PlantUML 그리기 엔진(sdd-uml backend)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("doctor")
    d.add_argument("--font", default="Malgun Gothic")
    d.add_argument("--font-file", default="malgun.ttf")
    r = sub.add_parser("render")
    r.add_argument("files", nargs="+")
    r.add_argument("--out-dir", required=True)
    c = sub.add_parser("check")
    c.add_argument("svg")
    c.add_argument("--kind", choices=("CLS", "ACT"), required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "doctor":
            rep = {}
            probs = doctor(rep, a.font, a.font_file)
            print(json.dumps(rep, ensure_ascii=False, indent=1))
            return 3 if probs else 0
        if a.cmd == "render":
            res = render_files(a.files, a.out_dir)
            print(json.dumps(res, ensure_ascii=False, indent=1))
            return 1 if any(res.values()) else 0
        hits = overlaps(a.svg, a.kind)
        print(json.dumps(hits, ensure_ascii=False, indent=1))
        return 1 if hits else 0
    except EnvError as e:
        print("환경: %s" % e)
        return 3


if __name__ == "__main__":
    sys.exit(main())
