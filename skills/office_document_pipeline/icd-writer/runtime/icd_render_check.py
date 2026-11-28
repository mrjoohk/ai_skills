#!/usr/bin/env python3
"""ICD 그림 그리기·검사 — ICD 작성 규격 §5(F 규칙)와 SDD-UML 의 G·L 규칙(준용). icd-writer 스킬 runtime.

사용(보통은 사용자 PC 브리지 워커의 icd 연산이 부른다 — 제출용 그림은 Windows 맑은 고딕·jar 내장 dot):
  python <skills>/icd-writer/runtime/icd_render_check.py <uml 폴더> [--out <img 폴더>] [--report <보고.json>] [--summary]
         [--templates] [--draft] [--profile <프로파일 id 또는 profile.json>] [--project-root <작업 프로젝트>]
  --out      그림(PNG·SVG)을 쓸 폴더(기본 <uml 폴더>/../img). 그리기 전에 그 그림의 지난 PNG·SVG 를 지운다(G-3).
  --report   보고 JSON 을 쓸 파일(브리지는 <uml 폴더>/../icd_render_report.json). 끝 코드와 상관없이 쓴다.
  --summary  표준출력에 그림마다 한 줄(종류·크기·명세 크기 표기·글자·위반)과 끝 요약만 낸다(없으면 보고 JSON 전체).
  --templates  견본 이름(IFC_*)과 자리 글자(<…>)를 허용한다(템플릿 폴더 검사용 — 보고 templates 에 남는다).
  --draft    환경(jar·dot·글꼴)이 고정값과 달라도 그리고 검사한다 — 보고에 '초안(제출용 아님)'으로 남는다.
  --profile  그림 크기 규칙(dpi·본문 폭·높이 상한·글자 하한)을 가져올 sdd-uml 프로파일. 기본은 작업 프로젝트 document_templates 의
             sdd-v1-common 또는 sdd-v1-drmhwp(공통 기술문서 템플릿: 높이 215 mm·6pt — 먼저 있는 것), 없으면 sdd-v1(235 mm·8pt).
             ICD 와 SDD 가 같은 문서 템플릿을 쓰므로 그림 규칙도 같은 프로파일에서 받는다.
  --project-root  프로파일을 찾을 작업 프로젝트(기본 AI_PROJECT_ROOT, 없으면 uml 폴더에서 위로 찾은 저장소).
그리기 엔진은 같은 skills 폴더 sdd-uml 스킬의 PlantUML backend(같은 jar·지문), 금지 지시·글자 꾸밈·색·참여자 판독은 sdd-uml lint(sdd_uml.py)를
그대로 쓴다. 스타일 파일(icd_style.puml)은 배포본(스킬 templates/icd-v1/uml) 지문과 대조하고, 폴더에 없으면 배포본을 복사한다.
그리기 전 차단(G-1·G-2): 첫 줄 '@startuml <파일 이름>'·둘째 줄 '!include icd_style.puml'·끝 줄 '@enduml' 꼴이 틀렸거나, 둘째 줄 말고
  전처리 지시(!…)·전처리 함수(%getenv·%load_json 등)·그림 넣기(<img …>)·줄 끝 '\\' 이음·보이지 않는 글자가 있으면 그리지 않는다 —
  PlantUML 은 이것들로 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있다(줄 끝 '\\' 는 다음 줄과 이어 붙인 뒤 전처리한다).
  꼴이 틀린 파일은 규칙 검사도 하지 않는다(남의 글을 위반 글로 되풀이하지 않게).
링크: 원본 폴더·그림 폴더·보고·그림 원본·스타일 사본이 심볼릭 링크·연결 지점(junction)·하드 링크면 읽거나 쓰지 않는다(브리지가 검사한 뒤
  바꿔치기해도). 지난 그림을 지우지 못하면 새 그림으로 덮어쓰지 않는다. 배포본 스타일 지문이 다르면 그리지 않는다(끝 코드 3).
검사: G-1 원본 꼴·스타일 지문·UTF-8, G-2 금지 지시·꾸밈·색·환경, G-3 문법 오류·지난 그림, G-4 글자 하한(프로파일 min_pt), G-5 제목·범례, G-7 파일 이름,
  F-2·F-3·CR-12 구성도 화살표·라벨(메시지마다 한 줄 '<전체 ID>' — 메시지명 없음, 전체 ID 시작지·종료지 = 선 양 끝 상자의 구분자), ID-3 번호 10 단위, F-9 주소·포트, F-10~F-14 절차(참여자·메시지·조각 제목·autonumber), F-17 상태도 오류 상태,
  L-1·L-2 연결선, L-T 글자와 글자·연결선 겹침.
메시지 구조 그림(_PKT, F-18~F-21)은 v0.4 에서 없앴다(사용자 결정 2026-11-02 — 바이트 배치는 데이터 요소 표 T-3 의 오프셋·크기로 쓴다).
  _PKT 파일은 그리지 않고 G-7 위반으로 알린다. 모든 그림에서 PNG 픽셀 크기가 SVG 크기와 크게 다르면 위반(G-3 — 'GraphViz has crashed' 같은 오류 그림).
끝 코드: 0 통과 · 1 규칙 위반(그리지 않은 그림 포함) · 2 사용법(인자·폴더 없음) · 3 환경·프로파일(제출용 그림을 그릴 수 없다 —
  --draft 면 규칙만 따진다).
"""
import argparse, hashlib, json, os, re, shutil, stat, sys, tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = Path(__file__).resolve()
SKILL_HOME = HERE.parent.parent                            # icd-writer 스킬 폴더(runtime 의 위)
CANON = SKILL_HOME / "templates" / "icd-v1" / "uml"       # 배포본 스타일·그림 견본(IFC_*)
STYLE_SHA = {                                              # 배포본 지문(줄 끝 LF 로 맞춘 SHA-256) — 스타일을 고치면 함께 고친다
    "icd_style.puml": "9f9e3fff5e50cf321073e1e305492834f55a1bd2fc88d18c6ab55132bbf10e5f",
}
RETIRED = {"icd_pkt_style.puml"}                          # 없앤 PKT 그림의 스타일 — 폴더에 남아 있어도 그림으로 보지 않는다
_LINK_TAGS = (0xA000000C, 0xA0000003)                      # Windows reparse 태그: 심볼릭 링크·연결 지점(junction)


def is_link(p):
    """심볼릭 링크·연결 지점(junction)이거나 하드 링크(이름이 둘 이상인 파일)면 참 — 그 자리는 읽거나 쓰지 않는다.
    OneDrive 같은 클라우드 자리 표시(다른 reparse 태그)는 링크로 보지 않는다. 없는 자리는 거짓."""
    try:
        st = os.lstat(p)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) in _LINK_TAGS:
        return True
    return stat.S_ISREG(st.st_mode) and st.st_nlink > 1


def find_skill():
    """sdd-uml 스킬 — 같은 skills 폴더(설치본·공용 정본), 없으면 위 폴더들의 .claude·.agents·.codex/skills/sdd-uml."""
    cands = [SKILL_HOME.parent / "sdd-uml"]
    for base in HERE.parents:
        cands += [base / h / "skills" / "sdd-uml" for h in (".claude", ".agents", ".codex")]
    for p in cands:
        if (p / "backends" / "plantuml" / "scripts" / "plantuml_backend.py").is_file() and (p / "runtime" / "sdd_uml.py").is_file():
            return p
    print("sdd-uml 스킬을 찾지 못했다 — icd-writer 와 같은 skills 폴더에 sdd-uml 스킬(그리기 엔진·jar)을 설치한다", file=sys.stderr)
    sys.exit(3)


SKILL = find_skill()
sys.path.insert(0, str(SKILL / "backends" / "plantuml" / "scripts"))
sys.path.insert(0, str(SKILL / "runtime"))
import plantuml_backend as B   # noqa: E402
import sdd_uml as SU           # noqa: E402

DPI, BODY_W, BODY_H, MIN_PT = 200, 150.0, 235.0, 8.0     # sdd-v1 기본값 — use_profile() 이 프로파일 값으로 바꾼다
DEFAULT_PROFILES = ("sdd-v1-common", "sdd-v1-drmhwp")     # 공통 기술문서 템플릿 프로파일(팀 배포·drmHWP) — 그림 값이 같다


def use_profile(spec=None, root=None):
    """그림 크기 규칙을 sdd-uml 프로파일에서 받는다(SDD 와 같은 값). root = 작업 프로젝트. → (프로파일 id, figure dict)"""
    global DPI, BODY_W, BODY_H, MIN_PT
    if spec is None:
        spec = next((p for p in DEFAULT_PROFILES if root and (Path(root) / "document_templates" / p / "profile.json").is_file()), "sdd-v1")
    prof = SU.load_profile(spec, root=root)
    fig = prof["figure"]
    DPI, BODY_W, BODY_H, MIN_PT = (float(fig[k]) for k in ("dpi", "body_w_mm", "body_h_mm", "min_pt"))
    return prof.get("id", spec), {k: float(fig[k]) for k in ("dpi", "body_w_mm", "body_h_mm", "min_pt")}
# 식별자(ICD 규격 v0.4 ID-1·ID-3·ID-8 — 참고본 ICD_ref 의 꼴): 전체 ID = 구분-장비명-시작지-종료지-번호, 짧은 ID = 구분-번호(IE-0200).
# 번호 = 4자리, 0000 부터 10 단위, 전체 ID 끝 번호 = 짧은 ID 번호. 분담 작성 중 임시 번호(ID-8): 짧은 ID 'IE-<장비명>-N01', 전체 ID 끝 'N01'.
# 짧은 ID 는 앞이 영문·숫자·- 가 아닐 때만 — 전체 ID 끝('…-CII-0000')을 잘못 잡지 않게
NUM = r"(?:\d{4}|N\d{2})"
ID_FULL = r"I[EI]-[A-Z0-9]+-[A-Z0-9]+-[A-Z0-9]+-%s" % NUM
ID_SHORT = r"(?<![A-Z0-9-])I[EI]-(?:\d{4}|[A-Z0-9]+-N\d{2})(?![\dA-Z])"
ID = r"(?:%s|%s)" % (ID_FULL, ID_SHORT)
NAME_RX = {
    "CTX": re.compile(r"^ICD-[A-Z0-9]+_CTX_(EXT|INT)(_\d+)?$"), "NET": re.compile(r"^ICD-[A-Z0-9]+_NET$"),
    "SEQ": re.compile(r"^%s_SEQ(_\d+)?$" % ID), "STATE": re.compile(r"^%s_STATE$" % ID)
}
KIND_RX = re.compile(r"_(CTX|NET|SEQ|STATE|PKT)(?:_(?:EXT|INT))?(?:_\d+)?$")
ADDR_RX = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b|포트\s*\d+|\bport\s*\d+", re.I)
NET_BAN = re.compile(r"\b(color|textcolor|shape|width|height|node_width|node_height|span_width|span_height|"
                     r"default_shape|default_fontsize|fontsize|fontname)\s*=", re.I)
CTX_LINE = re.compile(r"^(I[EI])-([A-Z0-9]+)-([A-Z0-9]+)-([A-Z0-9]+)-(%s)$" % NUM)
CTX_LABEL = re.compile(r"^%s(?:\\n%s)*$" % (ID_FULL, ID_FULL))   # F-3 — 메시지마다 한 줄 전체 식별자만(메시지명 없음)


def box_code(text, code):
    """상자 글자가 구분자 code 를 가리키나 — '<이름>(<구분자>)' 꼴 또는 첫 줄이 구분자 그대로(F-1 식별자만 꼴)."""
    return "(%s)" % code in text or text.split("\\n")[0].strip() == code
ALLOWED_CTX_ARROW = re.compile(r"^(-->|\.\.>|-(up|down|left|right)->|\.(up|down|left|right)\.>)$")
FRAG_RX = re.compile(r"^(loop|alt|else|opt|par|break|critical|group)\b\s*(.*)$")
CREOLE_MARK = re.compile(r'\*\*[^*]+\*\*|//[^/\n]+//|__[^_]+__|""[^"]+""|~~[^~]+~~')   # 크레올 굵게·기울임·밑줄·고정폭·물결


def sha_text(p):
    return hashlib.sha256(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def bad_step(text):
    """ID-3: 4자리 번호는 10 단위(끝자리 0). 임시 번호(N01)는 건너뛴다."""
    return sorted({m.group(0) for m in re.finditer(r"(?<![A-Z0-9])I[EI]-(?:[A-Z0-9]+-){0,3}(\d{4})(?!\d)", text) if int(m.group(1)) % 10})


def kind_of(stem):
    m = KIND_RX.search(stem)
    return m.group(1) if m else None


# ------------------------------------------------------------------ 원본 검사(그리기 전)
def lint_puml(stem, kind, text, templates):
    v, lines = [], text.splitlines()
    if not lines or lines[0].strip() != "@startuml %s" % stem:
        v.append(("G-1", "첫 줄은 '@startuml %s'(파일 이름과 같게)" % stem))
    if len(lines) < 2 or lines[1].strip() != "!include icd_style.puml":
        v.append(("G-1", "둘째 줄은 '!include icd_style.puml'"))
    if sum(1 for x in lines if x.strip().startswith("!include")) != 1:
        v.append(("G-1", "!include 는 icd_style.puml 하나만"))
    if not lines or lines[-1].strip() != "@enduml" or sum(1 for x in lines if x.strip().startswith("@start")) != 1:
        v.append(("G-1", "그림은 @startuml … @enduml 하나만(마지막 줄 @enduml)"))
    body = SU.strip_body(text)
    for n, x in enumerate(body, 1):
        if not x or n <= 2:
            continue
        if x.startswith("skinparam"):
            if not SU.ALLOWED_SKIN.match(x):
                v.append(("G-2", "%d행: skinparam 금지(허용: 'skinparam linetype ortho|polyline'): %s" % (n, x)))
            continue
        is_msg = bool(SU.ARROW_RX.match(x)) or bool(re.match(r"^(%s)\b" % SU.PART_KW, x))
        if SU.BANNED_LINE.match(x) and not is_msg:
            rule = "G-5" if re.match(r"^(title|header|footer|legend|caption|mainframe)\b", x, re.I) else "G-2"
            v.append((rule, "%d행: 금지 지시(제목·범례·scale·newpage·!theme·hide 등): %s" % (n, x)))
        if SU.CREOLE_STYLE.search(x) or CREOLE_MARK.search(x.split(":", 1)[-1] if is_msg else x):
            v.append(("G-2", "%d행: 글자 꾸밈(태그·크레올 굵게·기울임·밑줄 등) 금지: %s" % (n, x)))
        if re.search(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[A-Za-z]{3,})\b", SU.code_part(x)):
            v.append(("G-2", "%d행: 색 지정 금지: %s" % (n, x)))
        if kind == "NET":
            if NET_BAN.search(x):
                v.append(("G-2", "%d행: 망 구성도 모양 지정 금지(색·크기·모양): %s" % (n, x)))
            mm = re.search(r'address\s*=\s*"([^"]*)"', x)
            if mm and re.search(r":\d+", mm.group(1)):
                v.append(("F-9", "%d행: 망 구성도에 포트를 쓰지 않는다(5.1 표): %s" % (n, x)))
        elif ADDR_RX.search(x):
            v.append(("F-9", "%d행: 주소·포트는 그림에 쓰지 않는다(5.1 논리적 접점 표): %s" % (n, x)))
    b = [x for x in body if x]
    if kind == "CTX":
        decl = re.findall(r'^(?:rectangle|component|node|package|cloud|database)\s+"([^"]*)"(?:\s*<<[^>]*>>)?\s+as\s+(\w+)', "\n".join(b), re.M)
        declared = {a for _, a in decl}
        shown = {a: d for d, a in decl}
        for x in b:
            mm = re.match(r"^(\w+)\s*([-.<>a-z\[\]#]+?)\s*(\w+)\s*(?::\s*(.*))?$", x)
            if not mm or not re.search(r"[-.]", mm.group(2)) or not re.search(r"[<>]|--|\.\.", mm.group(2)):
                continue
            arr, label = mm.group(2), (mm.group(4) or "")
            for e in (mm.group(1), mm.group(3)):
                if e not in declared:
                    v.append(("F-1", "선언하지 않은 요소 '%s'(rectangle \"<이름>\\n(<약어>)\" as %s 로 선언): %s" % (e, e, x)))
            if arr.startswith("<") or arr.endswith("<"):
                v.append(("F-2", "제공처를 왼쪽에 쓰고 화살표는 수신처 쪽으로(-->·..>·-up->·-down->): %s" % x))
            elif not ALLOWED_CTX_ARROW.match(arr):
                v.append(("F-2", "화살표 꼴은 -->·..>·-up->·-down->(점선 .up.>·.down.>)만: %s" % x))
            if not (templates and "<" in label) and not CTX_LABEL.match(label):
                v.append(("F-3", "라벨은 메시지마다 한 줄 '<전체 ID>'(메시지명 없이, 여러 메시지는 \\n 으로 잇는다): %s" % x))
            elif not (templates and "<" in label):
                for ln in label.split("\\n"):
                    lm = CTX_LINE.match(ln)
                    if not lm:
                        continue
                    s_code, e_code = lm.group(3), lm.group(4)
                    src, dst = shown.get(mm.group(1), ""), shown.get(mm.group(3), "")
                    if not box_code(src, s_code) or not box_code(dst, e_code):
                        v.append(("CR-12", "전체 ID 의 시작지·종료지(%s → %s)가 선 양 끝 상자의 구분자와 다르다(시작지 = 제공처): %s" % (s_code, e_code, x)))
            for bid in bad_step(label):
                v.append(("ID-3", "번호는 4자리 10 단위(0000·0010·0020 …): %s" % bid))
    if kind == "SEQ":
        if not any(re.match(r"^autonumber\b", x) for x in b):
            v.append(("F-14", "autonumber 없음"))
        parts = SU.seq_participants(b)
        if not parts:
            v.append(("F-10", "참여자 선언 없음"))
        for mm in SU.seq_messages(b):
            for side in ("src", "dst"):
                if mm[side] not in parts and mm[side] not in "[]":
                    v.append(("F-10", "선언하지 않은 참여자 '%s': %s" % (mm[side], mm["line"])))
            for bid in bad_step(mm["msg"]):
                v.append(("ID-3", "번호는 4자리 10 단위(0000·0010·0020 …): %s" % bid))
            has_id = re.search(r"\((%s|<ICD ID>|<반대 ICD ID>)\)\s*$" % ID, mm["msg"]) is not None
            any_id = re.search(ID, mm["msg"]) is not None
            if mm["dotted"]:
                v.append(("F-11", "점선(반환) 화살표는 쓰지 않는다 — 응답도 ICD 메시지면 '->>' + ID: %s" % mm["line"]))
            elif mm["async"] and not has_id and not (templates and "<" in mm["msg"]):
                v.append(("F-11", "'->>' 메시지 끝에 '(<ICD ID>)' 가 없다: %s" % mm["line"]))
            elif not mm["async"] and any_id:
                v.append(("F-11", "'->'(ICD 밖 동작)에는 ICD ID 를 붙이지 않는다: %s" % mm["line"]))
        for x in b:
            fm = FRAG_RX.match(x)
            if fm and re.search(r"[\[\]]", fm.group(2)):
                v.append(("F-12", "조각 제목에 대괄호를 쓰지 않는다(그림에서 [ ] 가 겹친다): %s" % x))
    if kind == "STATE":
        if sum(1 for x in b if re.match(r"^\[\*\]\s*-+>", x)) != 1:
            v.append(("F-17", "시작 [*] 전이는 하나"))
        if not any("오류" in x for x in b if re.match(r"^state\b", x)) and "오류 상태 없음" not in text:
            v.append(("F-17", "오류 상태가 없다 — 현행 오류 상태와 그 탈출 전이를 그린다. 현행에 오류 상태가 없으면 주석에 '오류 상태 없음(현행)'을 적는다"))
    return v


PRE_RX = re.compile(r"^!")                                  # 전처리 지시 — !include·!define·!procedure·!theme·!pragma·!import·!$변수 …
FUNC_RX = re.compile(r"%[A-Za-z_]\w*\s*\(")                 # 전처리 함수 — %getenv·%load_json·%file_exists·%dirpath·%date …
IMG_RX = re.compile(r"<\s*img\b", re.I)                      # 그림 넣기 — <img:경로>·<img 경로>(파일·주소를 읽는다)
CONT_RX = re.compile(r"\\\s*$")                                # 줄 끝 '\' — PlantUML 은 다음 줄을 이어 붙인 뒤 전처리한다(토큰 쪼개기)
HIDDEN_RX = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")   # 폭 없는 공백·방향 제어·BOM


def structure_ok(stem, text):
    """G-1 꼴: 첫 줄 '@startuml <파일 이름>', 둘째 줄 '!include icd_style.puml', 끝 줄 '@enduml', @start·@end 하나씩."""
    ls = [x.strip() for x in text.splitlines()]
    return (len(ls) >= 3 and ls[0] == "@startuml %s" % stem and ls[1] == "!include icd_style.puml" and ls[-1] == "@enduml"
            and sum(1 for x in ls if x.startswith("@start")) == 1 and sum(1 for x in ls if x.startswith("@end")) == 1)


def render_block(stem, text):
    """그리기 전 차단 — 꼴이 틀렸거나 전처리 지시(!…)·전처리 함수(%…())·그림 넣기(<img …>)가 있으면 그리지 않는다.
    PlantUML 은 이것들로 파일·환경 변수·네트워크를 읽어 그림에 실을 수 있다(워커는 사용자 PC 에서 돈다). → [(규칙, 사유)]"""
    v = [] if structure_ok(stem, text) else [("G-1", "첫 줄 '@startuml %s'·둘째 줄 '!include icd_style.puml'·끝 줄 '@enduml' 꼴이 아니어서 "
                                                    "그리지 않는다 — 위 G-1 을 고친다" % stem)]
    for n, x in enumerate(text.splitlines(), 1):                # str.splitlines 는 PlantUML 보다 많이 나눈다(더 엄격)
        s = x.strip()
        if not s:
            continue
        if HIDDEN_RX.search(x):
            v.append(("G-2", "%d행: 보이지 않는 글자(폭 없는 공백·방향 제어·BOM)는 쓰지 않는다 — 그리지 않는다" % n))
        if CONT_RX.search(x):
            v.append(("G-1", "%d행: 줄 끝 '\\' 로 다음 줄을 잇지 않는다(PlantUML 이 이어 붙여 전처리한다) — 그리지 않는다" % n))
        if n == 2 and s == "!include icd_style.puml":
            continue
        if PRE_RX.match(s):
            v.append(("G-1", "%d행: 전처리 지시(!…)는 둘째 줄 '!include icd_style.puml' 말고 쓰지 않는다 — 그리지 않는다: %s" % (n, s[:80])))
        if FUNC_RX.search(s):
            v.append(("G-2", "%d행: 전처리 함수(%%getenv·%%load_json 등)는 쓰지 않는다 — 그리지 않는다(줄바꿈은 \\n): %s" % (n, s[:80])))
        if IMG_RX.search(s):
            v.append(("G-2", "%d행: 그림 넣기(<img …>)는 쓰지 않는다 — 그리지 않는다: %s" % (n, s[:80])))
    return v


def mm_text(x):
    """명세 그림 줄의 크기 글자 — 소수 한 자리, 끝 0 은 뺀다(150.0 → '150')."""
    return ("%.1f" % x).rstrip("0").rstrip(".")


def summary_lines(rep):
    """--summary: 그림마다 한 줄 + 위반(그림마다 5건까지) + 문제·참고 + 끝 요약 한 줄(마지막 줄)."""
    out = []
    for name, r in sorted(rep.get("figures", {}).items()):
        lint, size = r.get("lint") or [], r.get("size_mm")
        head = "  %s  %s" % (name, r.get("kind") or "?")
        if size:
            head += '  %s×%s mm (명세 "%sx%s")  글자 %spt' % (mm_text(size[0]), mm_text(size[1]), mm_text(size[0]), mm_text(size[1]),
                                                         r.get("min_pt"))
        else:
            head += "  그리지 않음"
        out.append(head + ("  위반 %d" % len(lint) if lint else "  통과"))
        out += ["    %s %s" % (rule, str(msg)[:220]) for rule, msg in lint[:5]]
        if len(lint) > 5:
            out.append("    … 외 %d건(보고 JSON)" % (len(lint) - 5))
    out += ["  문제 %s %s" % (rule, str(msg)[:220]) for rule, msg in rep.get("problems", [])]
    out += ["  참고 %s" % str(n)[:220] for n in rep.get("notes", [])]
    s = rep.get("summary") or {}
    out.append("icd_render_check — %s · 그림 %d · 위반 그림 %d%s%s" % (
        "OK" if rep.get("ok") else "FAIL", s.get("figures", len(rep.get("figures", {}))), s.get("with_violations", 0),
        " · 초안(제출용 아님)" if rep.get("draft") else "", " · 견본 검사(--templates)" if rep.get("templates") else ""))
    return out


def emit(rep, a):
    """보고 JSON 을 쓰고(--report) 표준출력에 요약(--summary) 또는 JSON 전체를 낸다."""
    txt = json.dumps(rep, ensure_ascii=False, indent=1)
    if a.report:
        if is_link(a.report):
            print("보고 자리가 링크다 — 쓰지 않는다: %s" % a.report, file=sys.stderr)
        else:
            Path(a.report).write_text(txt, encoding="utf-8")
    print("\n".join(summary_lines(rep)) if a.summary else txt)


def png_svg_check(png, svgtxt):
    """G-3: PNG 픽셀 크기가 SVG 의 width·height 와 크게 다르면(반 아래·두 배 위) PNG 가 오류 그림일 수 있다."""
    head = re.search(r"<svg\b[^>]*>", svgtxt, re.S)
    size = B.png_size(png)
    if not head or not size:
        return []
    def num(attr):
        m = re.search(r'(?<![\w-])%s="([\d.]+)' % attr, head.group(0))
        return float(m.group(1)) if m else None
    sw, sh = num("width"), num("height")
    if not sw or not sh:
        return []
    pw, ph = size
    if 0.5 <= pw / sw <= 2 and 0.5 <= ph / sh <= 2:
        return []
    return [("G-3", "PNG(%dx%d px)이 SVG(%gx%g)와 크기가 크게 다르다 — PNG 가 오류 그림일 수 있다('GraphViz has crashed' 등)"
                    % (pw, ph, sw, sh))]


# ------------------------------------------------------------------ 그린 뒤 검사(SVG)
def _strip_ns(s):
    return re.sub(r'\sxmlns(:\w+)?="[^"]+"', "", s)


def text_boxes(root):
    out = []
    for t in root.iter("text"):
        try:
            x, y = float(t.get("x")), float(t.get("y"))
            L, fs = float(t.get("textLength") or 0), float(t.get("font-size") or 13)
        except (TypeError, ValueError):
            continue
        if L > 0:
            out.append((t, (x, y - fs * 0.8, x + L, y + fs * 0.2)))
    return out


def svg_text_checks(svg_path, kind):
    """L-T: 글자끼리 겹침, (CTX·STATE) 연결선이 자기 라벨이 아닌 글자 위를 지남."""
    v = []
    root = ET.fromstring(_strip_ns(Path(svg_path).read_text(encoding="utf-8")))
    boxes = text_boxes(root)
    n = 0
    for i in range(len(boxes)):
        a = boxes[i][1]
        for j in range(i + 1, len(boxes)):
            b = boxes[j][1]
            if min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2:
                n += 1
    if n:
        v.append(("L-T", "글자끼리 겹친다 %d곳" % n))
    if kind in ("CTX", "STATE"):
        hits = []
        for g in root.iter("g"):
            gid = g.get("id") or ""
            if not gid.startswith("link_"):
                continue
            own = set(id(t) for t in g.iter("text"))
            pts = []
            for p in g.iter("path"):
                pts += B._samples(B.path_points(p.get("d", "")))
            for t, (x0, y0, x1, y1) in boxes:
                if id(t) in own:
                    continue
                if any(x0 + 0.5 < x < x1 - 0.5 and y0 + 0.5 < y < y1 - 0.5 for x, y in pts):
                    hits.append("%s × '%s'" % (gid, (t.text or "").strip()[:20]))
        if hits:
            v.append(("L-T", "연결선이 글자 위를 지난다 %d곳: %s" % (len(hits), "; ".join(hits[:5]))))
    return v


def fig_size(png, svg, svgtxt):
    wmm, hmm, minpt = B.figure_size(png, svg, DPI, BODY_W, BODY_H)
    if "Generated by graphviz" in svgtxt:                   # @startdot: 글자가 pt 단위(72dpi 사용자 좌표)
        fonts = [float(x) for x in re.findall(r'font-size="([\d.]+)"', svgtxt)]
        w, h = B.png_size(png)
        scale = min(1.0, BODY_W / (w / DPI * 25.4), BODY_H / (h / DPI * 25.4))
        minpt = round(min(fonts) * scale, 2) if fonts else None
    return wmm, hmm, minpt


# ------------------------------------------------------------------ 실행
def main(argv=None):
    ap = argparse.ArgumentParser(description="ICD 그림 그리기·검사")
    ap.add_argument("folder")
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--templates", action="store_true")
    ap.add_argument("--profile")
    ap.add_argument("--project-root")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args(argv)
    src = Path(a.folder)
    out = Path(a.out) if a.out else src.parent / "img"
    rep = {"tool": "icd_render_check", "spec": "ICD v0.4", "folder": str(src), "out": str(out), "templates": bool(a.templates),
           "problems": [], "figures": {}}
    if not src.is_dir():
        rep["problems"].append(("G-7", "그림 원본 폴더가 없다: %s" % src))
        rep["ok"] = False
        emit(rep, a)
        return 2
    if is_link(src) or is_link(out) or (a.report and is_link(a.report)):
        rep["problems"].append(("G-7", "그림 원본 폴더·그림 폴더·보고 자리가 링크(연결 지점·하드 링크 포함)다 — 읽거나 쓰지 않는다"))
        rep["ok"] = False
        emit(rep, a)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    try:
        root = SU.find_repo_root(src.resolve(), explicit=a.project_root)
        rep["project_root"] = str(root)
        pid, fig = use_profile(a.profile, root)
    except Exception as e:                                   # noqa: BLE001
        rep["problems"].append(("G-4", "프로파일을 읽지 못했다(%s): %s" % (a.profile or "기본", e)))
        rep["ok"] = False
        emit(rep, a)
        return 3
    rep["figure_rule"] = dict(fig, profile=pid)
    bad = 0
    # 스타일 파일(G-1)
    for name, want in STYLE_SHA.items():
        canon = CANON / name
        if not canon.is_file() or is_link(canon) or sha_text(canon) != want:
            rep["problems"].append(("G-1", "배포본 스타일 %s 가 없거나 지문이 다르다(스킬 templates/icd-v1/uml) — 그리지 않는다. 스타일을 고쳤다면 "
                                           "도구의 STYLE_SHA·시험도 고친다" % name))
            rep["ok"] = False
            emit(rep, a)
            return 3
        p = src / name
        if is_link(p):
            rep["problems"].append(("G-1", "%s 가 링크다 — 읽지 않는다(지우면 배포본을 복사한다)" % name))
        elif not os.path.lexists(p) and src.resolve() != CANON.resolve():
            shutil.copyfile(canon, p)
            rep.setdefault("notes", []).append("%s 를 배포본에서 복사했다" % name)
        elif p.exists() and sha_text(p) != want:
            rep["problems"].append(("G-1", "%s 가 배포본과 다르다 — 고치지 않는다(배포본으로 바꾼다)" % name))
    # 환경(G-2)
    env = {}
    try:
        probs = B.doctor(env)
    except Exception as e:                                   # noqa: BLE001
        probs = ["환경 점검 실패: %s" % e]
    env["submission_ready"] = not probs
    rep["env"] = env
    if probs and not a.draft:
        rep["problems"] += [("G-2", p) for p in probs]
        rep["ok"] = False
        emit(rep, a)
        return 3
    if probs:
        rep["draft"] = "환경이 고정값과 달라 초안으로만 그렸다(제출용 아님): " + " / ".join(probs)
    try:
        jar, _ = B.check_jar()
    except B.EnvError as e:
        rep["problems"].append(("G-2", str(e)))
        rep["ok"] = False
        emit(rep, a)
        return 3
    styles = {n: (CANON / n).read_text(encoding="utf-8") for n in STYLE_SHA if (CANON / n).exists()}
    for f in sorted(src.glob("*.puml")):
        if f.name in STYLE_SHA:
            continue
        if f.name in RETIRED:
            rep.setdefault("notes", []).append("%s 는 v0.4 에서 쓰지 않는다(메시지 구조 그림 폐지) — 지워도 된다" % f.name)
            continue
        r = {"lint": []}
        rep["figures"][f.name] = r
        if is_link(f) or not f.is_file():
            r["lint"].append(("G-1", "링크(심볼릭·연결 지점·하드 링크)이거나 파일이 아니다 — 읽지 않고 그리지 않는다"))
            r["drawn"] = False
            bad += 1
            continue
        try:
            stem = f.stem
            kind = kind_of(stem)
            r["kind"] = kind
            if kind == "PKT":
                r["lint"].append(("G-7", "메시지 구조 그림(_PKT)은 v0.4 에서 없앴다 — 바이트 배치는 데이터 요소 표(T-3)의 오프셋·크기로 쓴다"
                                         "(사용자 결정 2026-11-02). 그리지 않는다"))
                bad += 1
                continue
            if not kind:
                r["lint"].append(("G-7", "이름 끝이 _CTX·_NET·_SEQ·_STATE 가 아니다"))
            elif stem.startswith("IFC_"):
                if not (a.templates and re.match(r"^IFC_(CTX|NET|SEQ|STATE)$", stem)):
                    r["lint"].append(("G-7", "IFC_* 는 견본 이름 — 'ICD-<장비명>_CTX_EXT|INT·_NET' 또는 '<짧은 ID>_SEQ|STATE' 로 바꾼다"))
            elif bad_step(stem):
                r["lint"].append(("ID-3", "파일 이름의 번호는 4자리 10 단위(0000·0010·0020 …): %s" % ", ".join(bad_step(stem))))
            elif not NAME_RX[kind].match(stem):
                r["lint"].append(("G-7", "파일 이름 꼴: CTX 'ICD-<장비명>_CTX_EXT|INT[_n]', NET 'ICD-<장비명>_NET', SEQ '<짧은 ID>_SEQ[_n]', "
                                         "STATE '<짧은 ID>_STATE'(전체 ID 도 받는다)"))
            try:
                text = f.read_bytes().decode("utf-8-sig")
            except UnicodeDecodeError:
                r["lint"].append(("G-1", "UTF-8 이 아니다(CP949 등) — UTF-8 로 저장한다"))
                bad += 1
                continue
            stale = []                                          # G-3 지난 그림을 남기지 않는다(못 지우면 새 그림을 쓰지 않는다)
            for ext in ("png", "svg"):
                old = out / ("%s.%s" % (stem, ext))
                if os.path.lexists(old):
                    try:
                        old.unlink()                            # 링크면 링크 이름만 지운다(가리키는 파일은 그대로)
                    except OSError:
                        stale.append(old.name)
            if not structure_ok(stem, text):                    # 그림 원본 꼴이 아니다 — 남의 글일 수 있어 규칙 검사(글 되풀이)도 하지 않는다
                r["lint"].append(("G-1", "첫 줄 '@startuml %s'·둘째 줄 '!include icd_style.puml'·끝 줄 '@enduml'(@start·@end 하나씩) 꼴이 "
                                         "아니다 — 검사하거나 그리지 않는다" % stem))
                r["drawn"] = False
                if stale:
                    r["lint"].append(("G-3", "지난 그림 %s 이 남아 있다(지우기 권한 없음) — 문서에 넣지 않는다" % ", ".join(stale)))
                bad += 1
                continue
            if kind:
                r["lint"] += lint_puml(stem, kind, text, a.templates)
            block = render_block(stem, text)
            if block:                                           # 그리지 않는다 — 위반으로 세고 다음 그림
                r["lint"] += block
                r["drawn"] = False
                if stale:
                    r["lint"].append(("G-3", "지난 그림 %s 이 남아 있다(지우기 권한 없음) — 문서에 넣지 않는다" % ", ".join(stale)))
                bad += 1
                continue
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for n, s in styles.items():
                    (td / n).write_text(s, encoding="utf-8")
                png, svg, err = B.render_one(stem, text, td, jar)
                if err:
                    r["render"] = err
                    r["lint"].append(("G-3", "그리지 못했다(문법 오류 등): %s" % err[:200]))
                    if stale:
                        r["lint"].append(("G-3", "지난 그림 %s 이 남아 있다(지우기 권한 없음) — 문서에 넣지 않는다" % ", ".join(stale)))
                else:
                    svgtxt = svg.read_text(encoding="utf-8", errors="replace")
                    wmm, hmm, minpt = fig_size(png, svg, svgtxt)
                    r.update(size_mm=[wmm, hmm], min_pt=minpt)
                    if minpt is not None and minpt < MIN_PT:
                        r["lint"].append(("G-4", "본문에 넣으면 가장 작은 글자 %.1fpt < %.0fpt(프로파일 %s)" % (minpt, MIN_PT, pid)))
                    if kind in ("CTX", "STATE"):
                        fixed = td / (stem + "_geom.svg")
                        fixed.write_text(re.sub(r'<g id="(?!link_|elem_|cluster_)([^"]+)">', r'<g id="elem_\1">', svgtxt), encoding="utf-8")
                        for h in B.overlaps(fixed, "CLS"):
                            r["lint"].append((h["rule"], "%s — %s (%s)" % (
                                "연결선이 도형 안을 지난다" if h["rule"] == "L-1" else "연결선이 같은 길을 겹쳐 지난다",
                                h["connector"], h["shape"])))
                    r["lint"] += png_svg_check(png, svgtxt)
                    if "Generated by graphviz" not in svgtxt:
                        r["lint"] += svg_text_checks(svg, kind)
                    if is_link(out):
                        r["lint"].append(("G-7", "그림 폴더가 링크(연결 지점)로 바뀌었다 — 그림을 쓰지 않는다"))
                    for p in (png, svg) if not is_link(out) else ():
                        dst = out / ("%s%s" % (stem, p.suffix))
                        if os.path.lexists(dst):                # 지우지 못한 지난 그림(링크일 수 있다) — 따라가 덮어쓰지 않는다
                            r["lint"].append(("G-3", "지난 그림 %s 을 지우지 못해 새 그림을 쓰지 않았다" % dst.name))
                        else:
                            shutil.copyfile(p, dst)
        except Exception as e:                               # noqa: BLE001 — 한 파일 때문에 전체가 멈추지 않게
            r["lint"].append(("ERR", "검사 중 예외: %r" % (e,)))
        if r["lint"]:
            bad += 1
    rep["ok"] = bad == 0 and not rep["problems"]
    rep["summary"] = {"figures": len(rep["figures"]), "with_violations": bad, "draft": bool(probs)}
    emit(rep, a)
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
