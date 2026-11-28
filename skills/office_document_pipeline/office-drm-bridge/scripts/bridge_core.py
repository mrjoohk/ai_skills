# -*- coding: utf-8 -*-
"""office-drm-bridge 핵심 로직 (순수 파이썬 — Linux/Windows 모두에서 시험된다).

요청 JSON 을 검증하고, 고정된 연산을 기존 스크립트의 명령줄로 바꾸고, 결과를 기록한다.
백엔드는 파일 확장자로 고른다: doc-writer의 office-reader/writer · hwp.
임의 명령은 만들 수 없다.
"""
import csv
import hashlib
import io
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

VERSION = "1.7"
ID_RE = re.compile(r"^\d{6}_\d{6}_[0-9a-f]{4}$")
CELL_RE = re.compile(r"^[A-Z]{1,3}[0-9]{1,7}$")
OFFICE_EXT = {".xlsx", ".xlsm", ".xlsb", ".xls", ".docx", ".docm", ".doc",
              ".pptx", ".pptm", ".ppt"}
OUT_DIRS = ("output_docs", "review_docs")          # protect/replace/fill 출력 허용 위치
BLOCKED_SRC_DIRS = (".git", "bridge")             # 입력으로 쓸 수 없는 위치
MAX_REQ_BYTES = 1000000
MAX_BODY_CHARS = 1000000
MAX_QUEUE = 20
TIMEOUT_SEC = 300
TOP_KEYS = {"id", "op", "path", "args", "reason", "plan_ref", "created"}
OFFICE_OPS = ("read", "search", "dump", "protect", "replace", "fill", "render")
HWPX_OPS = ("inspect", "outline", "tables", "fields", "search", "verify", "fill", "replace", "insert", "figpack", "images",
            "write", "sdd", "icd", "pdf", "merge", "front", "publish")
OPS = ("read", "search", "dump", "protect", "replace", "fill", "render", "purge",
       "inspect", "outline", "tables", "fields", "verify", "insert", "figpack", "images", "write", "sdd",
       "icd", "pdf", "merge", "front", "publish")   # 모든 백엔드 연산의 합집합
NO_HWP_OPS = ("sdd", "icd", "publish")   # 한/글을 직접 띄우지 않는 hwpx 연산(publish 는 단계 요청이 각자 기다린다)
HWP_WAIT_SEC = 3600                      # 한/글(Hwp.exe)이 켜져 있으면 실행하지 않고 닫히기를 기다리는 최대 시간(P1-2)
HWP_WAIT_POLL = 5.0
HWP_RETRY_WINDOW = 120                   # 이 안에 실패했고 그때 한/글이 켜져 있으면(확인과 실행 사이에 켬) 기다렸다가 한 번 다시 한다
VERSION_RE = re.compile(r"^(.*)_r(\d{1,3})$")
VERSION_TRIES = 99                       # publish new_version: _rN 을 몇 번까지 올려 볼지
HWPX_EXT = {".hwpx", ".hwp"}
HWPX_OUT_EXT = {".hwpx"}                 # 한/글 쓰기 결과는 HWPX 로만 저장된다
PDF_EXT = {".pdf"}                       # pdf: 한/글 문서의 열람용 PDF 사본(사용자가 한/글을 켜지 않고 본다 — drmHWP P-166)
PDF_COM_TIMEOUT = 1800                   # pdf: SaveAs 'PDF' 하나(수백 쪽 문서는 수 분)
PDF_TIMEOUT_SEC = 3600
HWPX_TIMEOUT_SEC = 900                   # 요청 전체. 한/글 COM 호출 하나는 HWPX_COM_TIMEOUT 에서 먼저 끊긴다
HWPX_COM_TIMEOUT = 120
SEARCH_MAX_AGE_SEC = 24 * 3600           # replace 가 근거로 삼는 search 의 최대 나이
IDENT_RE = re.compile(r"^[A-Za-z0-9_.]{1,64}$")
# 작성 도구는 같은 skills 폴더에 설치된 doc-writer 스킬의 runtime/ 이다(v1.3 — 프로젝트 tools/ 를 쓰지 않는다).
SKILLS_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(globals().get("__file__", "."))), "..", ".."))
INSERT_SCRIPT = ("doc-writer", "runtime", "insert_doc.py")
MERGE_SCRIPT = ("doc-writer", "runtime", "merge_doc.py")       # merge(drmHWP D-120): 통합본의 절을 따로 쓴 부분 문서로 바꿔 새 파일로
MERGE_COM_TIMEOUT = 1800                 # merge: 한/글 호출 하나(수백 쪽 통합본의 HWPML 내보내기·끼워 넣기)
MERGE_TIMEOUT_SEC = 3600                 # merge: 요청 전체(부분 여러 개 — 755쪽 통합본에 부분 하나 실측 78초, P-168 PoC)
PARTS_EXT = {".json"}                    # merge: 부분 목록
FRONT_SCRIPT = ("doc-writer", "runtime", "front_doc.py")       # front(drmHWP P-132): 이미 쓴 문서의 표지 그림·목차·표목차·그림목차 → 새 파일
FRONT_COM_TIMEOUT = 600                  # front: 한/글 호출 하나(차례 만들기 — 수백 쪽 문서)
FRONT_TIMEOUT_SEC = 1800                 # front: 요청 전체(대상·표지 출처 열기, 차례 만들기 셋, 저장·다시 열기)
FIGPACK_SCRIPT = ("doc-writer", "runtime", "figure_pack.py")   # figpack(P-052): 출처 그림을 그림 하나짜리 보호 문서로 나눔
WRITE_SCRIPT = ("doc-writer", "runtime", "write_doc.py")       # write: 템플릿 + 내용 명세(.md) → 새 문서(.hwpx)
FAKE_SCRIPT = ("doc-writer", "runtime", "fake_write.py")       # write 앞 가짜 한/글 쓰기(판정 게이트 — 한/글을 띄우지 않는다)
SDD_SCRIPT = ("sdd-uml", "runtime", "sdd_uml.py")              # sdd: SDD 4·5장 그림(PlantUML — Windows 맑은 고딕·jar 내장 dot)·검사·명세
ICD_SCRIPT = ("icd-writer", "runtime", "icd_render_check.py")  # icd: ICD 그림(sdd-uml PlantUML 엔진 — 같은 jar·맑은 고딕)·검사
TOOL_OPS = ("insert", "figpack", "write", "sdd", "icd", "merge", "front")        # 작성 도구를 부르는 연산 — 지문(insert_pin.json) 대조
SDD_STEPS = ("all", "doctor", "merge")
SDD_MERGE_MAX = 30                                             # merge: 함께 취합할 모델 수 상한
SDD_TIMEOUT_SEC = 1800                   # sdd all: 그림이 많으면(수십 장) 수 분
SDD_SPEC_MARK = "sdd_uml.py build 가 만든다"   # sdd 가 다시 써도 되는 명세(그 도구가 만든 것)의 첫 줄 표지
SDD_ENV_BLOCK = ("SDD_UML_FONT", "GRAPHVIZ_DOT")   # 워커에 있으면 팀 고정 그림(맑은 고딕·jar 내장 dot)이 아니다
SDD_EXIT = {0: "통과(작성 필요는 남을 수 있다 — 보고 needs)", 1: "규칙 위반·자동 고침 위험(보고 lint·render·check·build)",
            2: "모델·프로파일·사용법 오류", 3: "환경(java·jar·dot·글꼴)"}
ICD_TIMEOUT_SEC = 1800                   # icd: 그림이 많으면(수십 장) 수 분
ICD_MAX_FIGS = 400                       # icd: uml 폴더 한 곳의 그림 원본 상한
ICD_REPORT = "icd_render_report.json"    # icd: uml 폴더 옆 보고 — 그 도구가 만든 것만 다시 쓴다
ICD_REPORT_MARK = '"tool": "icd_render_check"'
ICD_EXIT = {0: "통과", 1: "규칙 위반·그리지 않은 그림(보고 icd_render_report.json 의 figures.*.lint·problems)",
            2: "사용법(인자·폴더 없음)", 3: "환경·프로파일(java·jar·dot·글꼴 — 제출용 그림을 그릴 수 없다)"}
WRITE_TIMEOUT_SEC = 10800                # write 요청의 실제 쓰기(긴 문서 — 표 수백·그림 수백 장 통합본은 1시간을 넘는다, drmHWP P-165)
WRITE_COM_TIMEOUT = 1800                 # write_doc --timeout (한/글 호출 하나)
FAKE_TIMEOUT_SEC = 5400                  # write 앞 가짜 쓰기 게이트(세 갈래 흉내 — 긴 명세는 수 분~수십 분, 1만 줄 명세 실측 40분 drmHWP P-165)
FAKE_MARK = "doc-writer/fake_write"      # 가짜 쓰기 결과 JSON 의 표지
FIG_LINE = re.compile(r'^!\[([^\]]*)\]\(([^)"]*?)(?:\s+"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)")?\)\s*$')   # write_doc.FIG_RX 와 같은 꼴
CELL_FIG = re.compile(r'!\[[^\]|]*\]\(([^)"|]*?)(?:\s+"\d+(?:\.\d+)?x\d+(?:\.\d+)?")?\)')   # 표 칸 그림(write_doc._cell_pics)
PROFILE_RE = re.compile(r"^[a-z0-9-]{1,64}$")
ONLY_RE = re.compile(r"^\d{1,3}(,\d{1,3}){0,199}$")
# render(v1.5): 슬라이드·쪽·차트 번호 1,3-5 — render_office_doc.PAGES_RE 와 같은 꼴
PAGES_RE = re.compile(r"^\d{1,4}(-\d{1,4})?(,\d{1,4}(-\d{1,4})?){0,199}$")
# 블록 명세의 그림 줄 — 도구(insert_doc.parse_blocks)가 받는 꼴보다 좁게: 이 꼴이 아닌 '](hwpx:' 줄·'![' 줄은 거절(검토 D1-06)
INSERT_FIG_LINE = re.compile(r'^!\[[^\]]*\]\(hwpx:([^)"#\s][^)"#]*)#\d{1,3}(?:[ \t]+"\d+(?:\.\d+)?x\d+(?:\.\d+)?")?\)$')
# 그림 파일 줄(P-053): 실제 삽입 지원 여부는 배포된 insert 도구의 명세 계약을 따른다.
INSERT_IMG_LINE = re.compile(r'^!\[[^\]]*\]\(([^)"#\s][^)"#]*)(?:[ \t]+"\d+(?:\.\d+)?x\d+(?:\.\d+)?")?\)$')
IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".wmf", ".emf"}   # wmf·emf: 한/글 그림 넣기가 읽는 벡터 그림(P-078 SUM 그림 1)
SPEC_EXT = {".md"}
# 작성 도구 코드가 설치 때와 달라지면(원격 수정 등) 실행하지 않는다 — 스킬과 함께 배포한 지문과 같을 때만(검토 D1-01)
INSERT_PIN = os.path.join(os.path.dirname(os.path.abspath(globals().get("__file__", "."))), "..", "insert_pin.json")
INSERT_PIN_DIRS = (("doc-writer", "runtime"), ("doc-writer", "backends", "hwp", "scripts"))
SDD_PIN_DIRS = (("sdd-uml", "runtime"), ("sdd-uml", "backends", "plantuml", "scripts"))
ICD_PIN_DIRS = (("icd-writer", "runtime"),)      # icd 도구는 sdd-uml 엔진·lint 도 불러 쓴다 — 두 스킬 지문을 함께 본다
PIN_DIRS_BY_SKILL = {"doc-writer": INSERT_PIN_DIRS, "sdd-uml": SDD_PIN_DIRS, "icd-writer": ICD_PIN_DIRS + SDD_PIN_DIRS}
# insert 표준출력은 결과 줄·보고 경로만 — 실패 사유(문서 글자가 들어갈 수 있다)는 quarantine 의 보고에서 읽는다
STATUS_PREFIX_INSERT = ("OK —", "보고:", "경고:")

_CTRL_LINE = re.compile(r"[\x00-\x1f\x7f]")
_CTRL_BODY = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
STATUS_PREFIX = ("FAILED", "중단", "NOT FOUND", "DONE", "평문 덤프", "보호 확인",
                 "저장 완료", "output :", "mode   :")
# hwpx_drm.py 가 표준출력에 내는 상태 줄의 시작 (건수·위치 ID·사용자가 준 키만 담긴다. 본문은 .md 로만 나간다)
STATUS_PREFIX_HWPX = ("구역", "개요 문단", "표 ", "입력 필드", "'", "채움", "저장 ", "바뀐 것이",
                      "선두 ", "중단", "경고:", "만든 파일:", "그림 ")
HWPX_EXIT = {0: "성공",
             1: "검증 실패(없는 필드·남은 자리표시·표 없음·저장 실패)",
             2: "사전조건 위반(파일 없음·한/글 실행 중·출력 존재·값 파일 오류)",
             3: "저장 결과가 평문(DRM 미적용)",
             4: "열기 실패(권한 문제 — 우회하지 않고 보고한다)",
             5: "한/글 호출 시간 초과(이 실행의 Hwp.exe 만 종료됨)",
             6: "pywin32·COM 생성 실패"}

# op -> {인자: (종류, 한도…)}   종류: str(최대길이) int(최소,최대) bool cell out map csv
ARGS = {
    "read":    {"sheet": ("str", 64), "preview": ("int", 0, 200), "max_rows": ("int", 1, 50000),
                "max_cols": ("int", 1, 1000), "fill_merged": ("bool",)},
    "search":  {"pattern": ("str", 200, True), "sheet": ("str", 64), "max_rows": ("int", 1, 50000),
                "max_cols": ("int", 1, 1000), "fill_merged": ("bool",)},
    "dump":    {"sheet": ("str", 64), "max_rows": ("int", 1, 50000), "max_cols": ("int", 1, 1000),
                "fill_merged": ("bool",)},
    "protect": {"out": ("out",)},
    "replace": {"map": ("map", True), "out": ("out",)},
    "fill":    {"data": ("csv", True), "sheet": ("str", 64), "cell": ("cell",),
                "no_header": ("bool",), "out": ("out",)},
    "purge":   {"target_id": ("id", True)},
    # render(v1.5): 슬라이드(PowerPoint)·쪽(Word)·차트(Excel)를 평문 그림으로 — 기본 출력은 quarantine/<id>_render/,
    # out_dir 을 주면 output_docs·review_docs 아래 새 폴더
    "render":  {"out_dir": ("out",), "pages": ("str", 200), "width": ("int", 320, 4000)},
}


# 한/글 연산 -> {인자: (종류, 한도…)}. 같은 이름(search/fill/replace)이라도 오피스와 인자가 다르다.
HWPX_ARGS = {
    "inspect": {},
    "outline": {},
    "fields":  {},
    "verify":  {},
    "tables":  {"table": ("ident",)},
    "search":  {"pattern": ("str", 200, True)},
    "fill":    {"map": ("map", True), "out": ("out",)},
    # replace 는 메모·머리말·누름틀 값까지 바꾸므로 같은 파일의 성공한 search 가 먼저 있어야 한다
    "replace": {"map": ("map", True), "out": ("out",), "search_id": ("id", True)},
    # insert: 대상(path)의 제목 before 앞에 블록 명세(spec, 저장소 안 output_docs·review_docs 의 .md)를 끼워 새 파일(out)로
    "insert":  {"spec": ("str", 400, True), "before": ("str", 200, True), "out": ("out", True)},
    # merge: 대상(path, 통합본)의 절들을 부분 목록(parts — output_docs·review_docs 의 .json: file·start·end·page_before)의
    # 부분 문서로 바꿔 새 파일(out)로(drmHWP D-120)
    "merge":   {"parts": ("str", 400, True), "out": ("out", True)},
    # front: 대상(path, 이미 쓴 문서)에 목차·표목차·그림목차(한/글 차례 만들기)와 표지 그림(cover — 저장소 안 .hwpx 의 앞부분 첫
    # 1×1 그림 표를 통째로)을 채워 새 파일(out)로. no_toc 면 표지만(cover 필수) — drmHWP P-132 front_doc
    "front":   {"out": ("out", True), "cover": ("str", 400), "no_toc": ("bool",)},
    # figpack: 출처(path)의 그림 문단을 out_dir(output_docs·review_docs 아래 새 폴더)에 all.hwpx·figKK.hwpx 로(보호 문서)
    "figpack": {"out_dir": ("out", True), "only": ("str", 800)},
    # images: 문서에 포함된 그림을 out_dir(output_docs·review_docs 아래 새 폴더)에 평문 파일로
    "images":  {"out_dir": ("out", True)},
    # pdf: 문서(path)를 한/글로 열어 PDF(out — output_docs·review_docs 아래 새 .pdf, 없으면 path 옆 같은 이름)로. 보호 원본이면 PDF 도 보호본
    "pdf":     {"out": ("out",)},
}

for _op in ("protect", "replace", "fill"):
    ARGS[_op]["protection"] = ("choice", "preserve", "required")
# write: path = 내용 명세(.md, output_docs·review_docs 아래). 출력·템플릿·표 서식은 명세 json 머리(out·template·table_style).
# out 을 주면 머리의 out 대신 그 이름으로 쓴다(브리지가 넘기는 명세 사본의 머리만 바꾼다 — 명세 파일은 그대로, P1-2)
HWPX_ARGS["write"] = {"no_pictures": ("bool",), "out": ("out",)}
# publish(P1-2): 명세 하나로 write → front → (search → replace) → pdf 를 차례로 — 단계마다 보통 요청(id·결과·감사 기록)으로 돈다.
# out = 최종 .hwpx(없으면 명세 머리 out), new_version(기본 참) = 이름이 이미 있으면 _rN 을 올려 새 판으로,
# front(기본 참)·cover·no_toc = front 단계, replace = 쓴 뒤 바꿀 글자(키 → 값, search 를 먼저 한다), pdf(기본 참)·plaintext = pdf 단계
HWPX_ARGS["publish"] = {"out": ("out",), "new_version": ("bool",), "front": ("bool",), "cover": ("str", 400),
                        "no_toc": ("bool",), "replace": ("map",), "pdf": ("bool",), "plaintext": ("bool",),
                        "no_pictures": ("bool",), "protection": ("choice", "preserve", "required")}
# sdd: path = 설계 모델(model.json, output_docs·review_docs 아래). step all = gen·lint·render·check·build(명세 out), doctor = 환경 점검,
# merge = path + models(나머지 model.json 목록)를 모아 전체 실행 개념도(merge_out 폴더 — EXEC_ALL 그림·보고, P-084)
HWPX_ARGS["sdd"] = {"step": ("choice",) + SDD_STEPS, "profile": ("str", 64), "out": ("out",), "relayout": ("bool",),
                    "models": ("paths",), "merge_out": ("out",)}
# icd: path = ICD 그림 원본 폴더(이름 uml, output_docs·review_docs 아래). 그림은 옆 img/, 보고는 옆 icd_render_report.json.
# templates = 견본 이름(IFC_*)·자리 글자 허용(템플릿 폴더 검사), profile = 그림 크기 규칙 프로파일 id. 초안(--draft)은 없다
HWPX_ARGS["icd"] = {"templates": ("bool",), "profile": ("str", 64)}
for _op in ("verify", "fill", "replace", "insert", "figpack", "write", "pdf", "merge", "front"):
    HWPX_ARGS[_op]["protection"] = ("choice", "preserve", "required")
# pdf plaintext: 보호 원본이어도 평문 PDF 를 out 에 남긴다(사용자 지시 — 열람용 사본, 지우기는 사용자가 판단, drmHWP P-174)
HWPX_ARGS["pdf"]["plaintext"] = ("bool",)


class Reject(Exception):
    pass


def _norm(p):
    return os.path.normcase(p)


def resolve_inside(root, p):
    """p 를 실경로로 풀어 root 안인지 검사한다 (.., 심볼릭 링크, 드라이브 변형 포함)."""
    if not isinstance(p, str) or not p or len(p) > 400 or _CTRL_LINE.search(p):
        raise Reject("경로 형식이 올바르지 않다")
    cand = p if os.path.isabs(p) else os.path.join(root, p)
    real = os.path.realpath(cand)
    r = os.path.realpath(root)
    try:
        inside = os.path.commonpath([_norm(real), _norm(r)]) == _norm(r)
    except ValueError:
        inside = False
    if not inside:
        raise Reject("저장소 밖 경로는 쓸 수 없다")
    return real


def _top_dir(root, real):
    rel = os.path.relpath(real, os.path.realpath(root))
    return _norm(rel.replace("\\", "/").split("/")[0])


def _check_str(name, v, maxlen, body=False):
    if not isinstance(v, str) or not v:
        raise Reject("%s: 비어 있지 않은 문자열이어야 한다" % name)
    if len(v) > maxlen:
        raise Reject("%s: 너무 길다(최대 %d)" % (name, maxlen))
    if (_CTRL_BODY if body else _CTRL_LINE).search(v):
        raise Reject("%s: 제어문자가 들어 있다" % name)


def _resolve_out(root, out, src_real, exts=None, default_ext=None):
    exts = exts or OFFICE_EXT
    stem, ext = os.path.splitext(os.path.basename(src_real))
    if out is None:
        out = "output_docs/%s_out%s" % (stem, default_ext or ext)
    real = resolve_inside(root, out)
    if os.path.splitext(real)[1].lower() not in exts:
        raise Reject("out: 허용되지 않은 확장자")
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS]:
        raise Reject("out: %s 아래에만 쓸 수 있다" % ", ".join(OUT_DIRS))
    if not os.path.isdir(os.path.dirname(real)):
        raise Reject("out: 폴더가 없다")
    if _norm(real) == _norm(src_real):
        raise Reject("out: 원본과 같다 (덮어쓰기는 지원하지 않는다)")
    if os.path.lexists(real):
        raise Reject("out: 이미 있다 (덮어쓰기는 지원하지 않는다)")
    return real


def backend_for(req, op):
    """연산과 확장자로 백엔드를 고른다. purge 는 파일이 없어 None."""
    if op == "purge":
        return None
    p = req.get("path")
    ext = os.path.splitext(p)[1].lower() if isinstance(p, str) else ""
    if ext in HWPX_EXT:
        if op not in HWPX_OPS:
            raise Reject("연산 %s 는 한/글 문서에 쓸 수 없다" % op)
        return "hwpx"
    if ext in OFFICE_EXT:
        if op not in OFFICE_OPS:
            raise Reject("연산 %s 는 오피스 문서에 쓸 수 없다" % op)
        return "office"
    # 확장자를 모르면 연산이 속한 쪽으로 보내 기존 오류(경로·확장자)가 나게 한다
    return "office" if op in OFFICE_OPS else "hwpx"


def split_patterns(text):
    """검색어 글 → 검색어 목록. 쉼표가 구분자, 검색어 안의 쉼표는 '\\,'('\\\\' = 역슬래시 하나), 그 밖의 역슬래시는 그대로,
    앞뒤 빈칸은 지우고 빈 검색어는 뺀다. hwpx-drm 의 hwpx_drm.split_patterns 와 같은 규칙(P-052 — 시험 TestRealCli 가 견준다)."""
    out, cur, i = [], [], 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text) and text[i + 1] in ",\\":
            cur.append(text[i + 1])
            i += 2
            continue
        if c == ",":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return [p for p in (x.strip() for x in out) if p]


def check_search_precondition(root, search_id, mapping, src_real):
    """hwpx replace 의 선행조건: 같은 파일(내용 해시 동일)에 대해, 이 키들을 모두 찾은 성공한 search 가 있어야 한다.
    AllReplace 가 메모·머리말·각주·누름틀 값까지 바꾸므로, 어디가 바뀔지 위치를 본 뒤에만 허용한다."""
    b = os.path.join(root, "bridge")
    try:
        with open(os.path.join(b, "done", search_id + ".json"), encoding="utf-8") as f:
            sreq = json.load(f)
        outp = os.path.join(b, "outbox", search_id + ".json")
        with open(outp, encoding="utf-8") as f:
            sres = json.load(f)
        age = time.time() - os.path.getmtime(outp)
    except (OSError, ValueError):
        raise Reject("search_id: 해당 search 요청·결과가 없다 — 같은 파일에 search 를 먼저 실행한다")
    if not isinstance(sreq, dict) or not isinstance(sres, dict) or sreq.get("op") != "search" \
            or sres.get("op") != "search" or sres.get("status") != "ok":
        raise Reject("search_id: 성공한 search 요청이 아니다")
    try:
        same = _norm(resolve_inside(root, sreq.get("path"))) == _norm(src_real)
    except Reject:
        same = False
    if not same:
        raise Reject("search_id: 다른 파일에 대한 search 다")
    if age > SEARCH_MAX_AGE_SEC:
        raise Reject("search_id: 24시간이 지난 search 다 — 다시 실행한다")
    a = sreq.get("args")
    pats = set(split_patterns(str(a.get("pattern", "") if isinstance(a, dict) else "")))
    missing = [k for k in mapping if k not in pats]
    if missing:
        raise Reject("search_id: search 하지 않은 키가 있다: %s" % ", ".join(missing[:5]))
    if sres.get("src_sha256") != sha256_of(src_real):
        raise Reject("search_id: search 이후 파일이 바뀌었다 — search 를 다시 실행한다")


def insert_fingerprint(skills=None):
    """작성 도구 코드 폴더(*.py)의 배포 지문 — skills 폴더 기준. doc-writer(작성기·HWP backend)는 늘, sdd-uml(작성기·PlantUML
    backend)·icd-writer(ICD 그림 도구)는 설치돼 있을 때만 싣는다."""
    out = {}
    for d in INSERT_PIN_DIRS + SDD_PIN_DIRS + ICD_PIN_DIRS:
        sha = tree_sha(os.path.join(skills or SKILLS_DIR, *d))
        if sha is not None or d in INSERT_PIN_DIRS:
            out["/".join(d)] = sha
    return out


def write_pin(skills=None):
    """현재 작성 도구 지문을 insert_pin.json 에 적는다(도구를 검토한 뒤 — 설치본은 라이브러리가 적은 지문을 함께 싣는다)."""
    with open(INSERT_PIN, "w", encoding="utf-8") as f:
        json.dump({"dirs": insert_fingerprint(skills)}, f, indent=1)
        f.write("\n")


def check_insert(root, spec):
    """insert 선행조건 → (명세 실경로, 도구 실경로, 명세 글). 명세는 저장소 안 output_docs·review_docs 의 .md(UTF-8), 그 안의
    그림 줄은 좁은 꼴(INSERT_FIG_LINE·INSERT_IMG_LINE)이고 출처는 저장소 안·bridge/·.git 밖의 문서 또는 그림 파일이어야 한다. 도구는 이 저장소의
    스킬 doc-writer/runtime 이고, 도구 코드 지문이 배포 때 적은 값(insert_pin.json)과 같아야 한다."""
    real = resolve_inside(root, spec)
    if os.path.splitext(real)[1].lower() not in SPEC_EXT:
        raise Reject("spec: .md 만 쓸 수 있다")
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS]:
        raise Reject("spec: %s 아래 명세만 쓸 수 있다" % ", ".join(OUT_DIRS))
    if not os.path.isfile(real):
        raise Reject("spec: 파일이 없다")
    if os.path.getsize(real) > MAX_REQ_BYTES:
        raise Reject("spec: 너무 크다")
    try:
        with open(real, "rb") as f:
            text = f.read().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise Reject("spec: UTF-8 로 읽지 못했다")
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    srcs, imgs = [], []
    for ln in body.splitlines():
        ln = ln.rstrip()
        if "](hwpx:" in ln or ln.lstrip().startswith("!["):
            g = INSERT_FIG_LINE.match(ln)
            i = None if g or "](hwpx:" in ln else INSERT_IMG_LINE.match(ln)
            if not g and not i:
                raise Reject("spec 그림 줄 꼴이 틀렸다(줄 처음 '![캡션](hwpx:경로#번호 \"가로x세로\")' 또는 "
                             "'![캡션](그림.png \"가로x세로\")', 경로에 '#' 없음)")
            if i:
                imgs.append(i.group(1))
            else:
                srcs.append(g.group(1))
    for src in srcs:
        try:
            fig = resolve_inside(root, src.strip())
        except Reject:
            raise Reject("spec 그림 출처: 저장소 밖 경로는 쓸 수 없다")
        if os.path.splitext(fig)[1].lower() not in HWPX_EXT:
            raise Reject("spec 그림 출처: 허용되지 않은 확장자")
        if _top_dir(root, fig) in [_norm(d) for d in BLOCKED_SRC_DIRS]:
            raise Reject("spec 그림 출처: 이 위치의 파일은 입력으로 쓸 수 없다")
        if not os.path.isfile(fig):
            raise Reject("spec 그림 출처: 파일이 없다")
    for src in imgs:
        try:
            fig = resolve_inside(root, src.strip())
        except Reject:
            raise Reject("spec 그림 파일: 저장소 밖 경로는 쓸 수 없다")
        if os.path.splitext(fig)[1].lower() not in IMG_EXT:
            raise Reject("spec 그림 파일: 허용되지 않은 확장자")
        if _top_dir(root, fig) in [_norm(d) for d in BLOCKED_SRC_DIRS]:
            raise Reject("spec 그림 파일: 이 위치의 파일은 입력으로 쓸 수 없다")
        if not os.path.isfile(fig):
            raise Reject("spec 그림 파일: 파일이 없다")
    return real, check_tool(root, INSERT_SCRIPT, "insert"), text


def check_merge(root, parts):
    """merge 선행조건 → (부분 목록 실경로, 도구 실경로, 목록 글, 부분 중 보호본 있음). 목록은 저장소 안 output_docs·review_docs 의
    .json(UTF-8, {"parts": [{"file", "start", "end", "page_before"}]}), 부분 문서는 저장소 안·bridge/·.git 밖의 .hwpx 여야 한다.
    제목 꼴 등 나머지는 도구(merge_doc.load_parts)가 다시 본다."""
    real = resolve_inside(root, parts)
    if os.path.splitext(real)[1].lower() not in PARTS_EXT:
        raise Reject("parts: .json 만 쓸 수 있다")
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS]:
        raise Reject("parts: %s 아래 목록만 쓸 수 있다" % ", ".join(OUT_DIRS))
    if not os.path.isfile(real):
        raise Reject("parts: 파일이 없다")
    if os.path.getsize(real) > MAX_REQ_BYTES:
        raise Reject("parts: 너무 크다")
    try:
        with open(real, "rb") as f:
            text = f.read().decode("utf-8-sig")
        listing = json.loads(text)
        items = listing.get("parts")
    except (OSError, UnicodeDecodeError, ValueError, AttributeError):
        raise Reject("parts: UTF-8 json {\"parts\": [...]} 로 읽지 못했다")
    if not isinstance(items, list) or not items:
        raise Reject("parts: parts 목록이 비었다")
    drm = check_cover(root, listing)                         # 표지 그림(앞부분 고치기) — write 머리와 같은 규칙
    for it in items:
        f = it.get("file") if isinstance(it, dict) else None
        if not isinstance(f, str):
            raise Reject("parts: 부분마다 file 경로가 있어야 한다")
        try:
            doc = resolve_inside(root, f.strip())
        except Reject:
            raise Reject("parts 부분 문서: 저장소 밖 경로는 쓸 수 없다")
        if os.path.splitext(doc)[1].lower() not in HWPX_OUT_EXT:
            raise Reject("parts 부분 문서: .hwpx 만 쓸 수 있다")
        if _top_dir(root, doc) in [_norm(d) for d in BLOCKED_SRC_DIRS]:
            raise Reject("parts 부분 문서: 이 위치의 파일은 입력으로 쓸 수 없다")
        if not os.path.isfile(doc):
            raise Reject("parts 부분 문서: 파일이 없다")
        drm = drm or drm_signature(doc) is True
    return real, check_tool(root, MERGE_SCRIPT, "merge"), text, drm


def check_front(root, src, args):
    """front 선행조건 → (표지 출처 실경로 | None, 표지 출처가 보호본). 표지 출처는 저장소 안·bridge/·.git 밖의 있는 .hwpx 이고
    대상과 달라야 한다. no_toc 면 표지 출처가 있어야 한다(할 일이 없다). 표 꼴(1×1·그림 하나)은 도구가 본다."""
    cover = args.get("cover")
    if args.get("no_toc") and not cover:
        raise Reject("front: no_toc 이면 cover(표지 출처)가 있어야 한다 — 할 일이 없다")
    if not cover:
        return None, False
    try:
        real = resolve_inside(root, cover.strip())
    except Reject:
        raise Reject("cover: 저장소 밖 경로는 쓸 수 없다")
    if os.path.splitext(real)[1].lower() not in HWPX_OUT_EXT:
        raise Reject("cover: .hwpx 만 쓸 수 있다")
    if _top_dir(root, real) in [_norm(d) for d in BLOCKED_SRC_DIRS]:
        raise Reject("cover: 이 위치의 파일은 입력으로 쓸 수 없다")
    if not os.path.isfile(real):
        raise Reject("cover: 파일이 없다")
    if _norm(real) == _norm(src):
        raise Reject("cover: 대상과 같은 파일이다")
    return real, drm_signature(real) is True


def check_tool(root, script, op):
    """고정된 공용/설치 도구의 실경로와 배포 지문을 검사한다. 작업 프로젝트는 별도 CLI 인자로 전달한다."""
    tool = os.path.realpath(os.path.join(SKILLS_DIR, *script))
    if not os.path.isfile(tool):
        raise Reject("%s: 스킬에 %s 가 없다 — %s 스킬을 runtime 까지 설치한다" % (op, "/".join(script), script[0]))
    try:
        with open(INSERT_PIN, encoding="utf-8") as f:
            pin = json.load(f)
    except (OSError, ValueError):
        raise Reject("%s: 배포 지문(insert_pin.json)이 없다 — 현재 도구 검토 후 지문을 기록한다" % op)
    cur = insert_fingerprint()
    keys = ["/".join(d) for d in PIN_DIRS_BY_SKILL[script[0]]]
    dirs = pin.get("dirs") if isinstance(pin, dict) else None
    if not isinstance(dirs, dict) or any(cur.get(k) is None or dirs.get(k) != cur.get(k) for k in keys):
        raise Reject("%s: 도구 코드가 배포 때와 다르다(insert_pin.json 지문) — 변경 검토 후 지문을 갱신한다" % op)
    return tool


def _spec_head(text):
    m = re.search(r"```json[ \t]*\r?\n(.*?)\r?\n```", text, re.S)
    try:
        head = json.loads(m.group(1)) if m else None
    except ValueError:
        head = None
    if not isinstance(head, dict):
        raise Reject("명세: ```json 머리({이름: 값})를 읽지 못했다")
    return head


def _inside_file(root, p, what, exts):
    if not isinstance(p, str) or not p:
        raise Reject("명세 %s: 경로 글자여야 한다" % what)
    try:
        real = resolve_inside(root, p.strip())
    except Reject:
        raise Reject("명세 %s: 저장소 밖 경로는 쓸 수 없다" % what)
    if exts is not None and os.path.splitext(real)[1].lower() not in exts:
        raise Reject("명세 %s: 허용되지 않은 확장자" % what)
    if _top_dir(root, real) in [_norm(d) for d in BLOCKED_SRC_DIRS]:
        raise Reject("명세 %s: 이 위치의 파일은 입력으로 쓸 수 없다" % what)
    return real


def check_cover(root, head):
    """json 머리(write 명세)·merge 부분 목록의 cover_picture(표지 그림 — doc-writer front_edit) 경로를 본문 그림과 같은 자리 규칙으로 본다:
    저장소 안·bridge/·.git 밖의 있는 그림 파일. 그 밖의 꼴(크기 등)은 작성기가 본다. → 그 그림이 보호 파일인가."""
    cover = head.get("cover_picture") if isinstance(head, dict) else None
    if cover is None:
        return False
    if not isinstance(cover, dict):
        raise Reject("명세 cover_picture: {file, size} 이어야 한다")
    fig = _inside_file(root, cover.get("file"), "cover_picture", IMG_EXT)
    if not os.path.isfile(fig):
        raise Reject("명세 cover_picture: 파일이 없다")
    return drm_signature(fig) is True


def _read_spec(root, real):
    """작성 명세(output_docs·review_docs 아래 UTF-8 .md) → (글, json 머리)."""
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS]:
        raise Reject("path: 작성 명세는 %s 아래 .md 만 쓸 수 있다" % ", ".join(OUT_DIRS))
    if os.path.getsize(real) > MAX_REQ_BYTES:
        raise Reject("path: 명세가 너무 크다")
    try:
        with open(real, "rb") as f:
            text = f.read().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise Reject("path: 명세를 UTF-8 로 읽지 못했다")
    return text, _spec_head(text)


def _set_head_out(text, out):
    """명세 글의 첫 ```json 머리에서 out 만 바꾼 글(나머지 글자는 그대로)."""
    m = re.search(r"```json[ \t]*\r?\n(.*?)\r?\n```", text, re.S)
    head = json.loads(m.group(1))
    head["out"] = out
    return text[:m.start(1)] + json.dumps(head, ensure_ascii=False) + text[m.end(1):]


def check_write(root, real, out=None):
    """write 선행조건 → {spec_text, out, template, protection_required}. 명세(path)는 output_docs·review_docs 아래 UTF-8 .md,
    json 머리의 template(.hwpx·.hwp·.package.zip)·table_style(.json)은 저장소 안 실제 파일, profile 은 설치된 이름 또는 저장소 안
    .json, 그림 줄의 경로는 저장소 안·bridge/·.git 밖(있는 파일은 그림 확장자 — 없으면 작성기가 자리 표시), 머리 cover_picture 도
    같은 자리(있어야 한다), out 은 output_docs·review_docs 아래 아직 없는 .hwpx. out 을 주면 머리 out 대신 쓰고, spec_text 는
    머리 out 을 그 이름으로 바꾼 글이다(작성기가 받는 사본)."""
    text, head = _read_spec(root, real)
    if out is not None:
        head["out"] = out
    tpl = _inside_file(root, head.get("template"), "template", HWPX_EXT | {".zip"})
    if not os.path.isfile(tpl):
        raise Reject("명세 template: 파일이 없다")
    if head.get("table_style") is not None:
        ts = _inside_file(root, head["table_style"], "table_style", {".json"})
        if not os.path.isfile(ts):
            raise Reject("명세 table_style: 파일이 없다")
    prof = head.get("profile")
    if prof is not None and not (isinstance(prof, str) and PROFILE_RE.match(prof)):
        if not os.path.isfile(_inside_file(root, prof, "profile", {".json"})):
            raise Reject("명세 profile: 파일이 없다")
    if head.get("protection", "preserve") not in ("preserve", "required"):
        raise Reject("명세 protection: preserve 또는 required")
    if not isinstance(head.get("out"), str):
        raise Reject("명세 out: 경로 글자여야 한다")
    out = _resolve_out(root, head["out"], tpl, HWPX_OUT_EXT, ".hwpx")
    required = head.get("protection") == "required" or drm_signature(tpl) is True
    required = check_cover(root, head) or required
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for ln in body.splitlines():
        g = FIG_LINE.match(ln.rstrip())
        paths = [g.group(2)] if g and g.group(2).strip() else []  # 없는 그림은 작성기가 자리 표시로 둔다 — 있는 파일만 확장자를 본다
        if ln.lstrip().startswith("|"):                          # 표 칸 그림(P-114 — 칸 글자 '<br>' 사이 그림 줄)
            paths += [x for x in CELL_FIG.findall(ln) if x.strip()]
        for path in paths:
            fig = _inside_file(root, path, "그림", None)
            if os.path.isfile(fig) and os.path.splitext(fig)[1].lower() not in IMG_EXT:
                raise Reject("명세 그림: 허용되지 않은 확장자")
            if drm_signature(fig) is True:
                required = True
    if head["out"] != _spec_head(text).get("out"):
        text = _set_head_out(text, head["out"])
    return {"spec_text": text, "out": out, "template": tpl, "protection_required": required}


def _pattern_of(keys):
    """search 검색어 글(split_patterns 의 거꾸로) — 쉼표·역슬래시를 '\\' 로 막는다."""
    return ",".join(k.replace("\\", "\\\\").replace(",", "\\,") for k in keys)


def _next_free(root, names, new_version):
    """publish 출력 이름들 {단계: 저장소 기준 경로}. 하나라도 이미 있으면 new_version 일 때 모두의 줄기에 _rN 을 올려 다시 본다."""
    def taken(d):
        return any(os.path.lexists(os.path.join(root, p)) for p in d.values())
    if not taken(names) or not new_version:
        return names
    final = names["final"][:-len(".hwpx")]
    m = VERSION_RE.match(final)
    base, n = (m.group(1), int(m.group(2))) if m else (final, 1)
    for k in range(n + 1, n + 1 + VERSION_TRIES):
        cand = {s: base + "_r%d" % k + p[len(final):] for s, p in names.items()}
        if not taken(cand):
            return cand
    raise Reject("out: _r%d 까지 모두 이미 있다 — out 을 새 이름으로 준다" % (n + VERSION_TRIES))


def check_publish(root, real, args):
    """publish 선행조건 → 단계 계획. 출력 이름은 최종본(F = out 또는 명세 머리 out) 줄기에서 정한다:
    write → F_본문.hwpx(front·replace 가 없으면 F), front → F_목차.hwpx(replace 가 없으면 F), replace → F, pdf → F 줄기.pdf.
    모든 단계의 출력이 아직 없어야 한다(new_version 이면 _rN 을 올린다). 각 단계 요청은 돌 때 다시 검사한다."""
    text, head = _read_spec(root, real)
    final = args.get("out") if args.get("out") is not None else head.get("out")
    if not isinstance(final, str) or not final.strip():
        raise Reject("out: 최종 .hwpx 이름이 없다 — args.out 이나 명세 머리 out 을 준다")
    final = final.strip().replace("\\", "/")
    if os.path.splitext(final)[1].lower() not in HWPX_OUT_EXT:
        raise Reject("out: 최종본은 .hwpx 여야 한다")
    stem = final[:-len(".hwpx")]
    front, rep, pdf = args.get("front", True), args.get("replace"), args.get("pdf", True)
    if not front and (args.get("cover") or args.get("no_toc")):
        raise Reject("front: front 가 거짓이면 cover·no_toc 를 줄 수 없다")
    if rep and len(_pattern_of(rep)) > HWPX_ARGS["search"]["pattern"][1]:
        raise Reject("replace: 키를 모은 검색어가 너무 길다(최대 %d자) — 나눠서 replace 를 따로 요청한다"
                     % HWPX_ARGS["search"]["pattern"][1])
    names = {"write": stem + ("_본문" if front or rep else "") + ".hwpx"}
    if front:
        names["front"] = stem + ("_목차" if rep else "") + ".hwpx"
    if rep:
        names["replace"] = stem + ".hwpx"
    names["final"] = stem + ".hwpx"
    if pdf:
        names["pdf"] = stem + ".pdf"
    names = _next_free(root, names, args.get("new_version", True))
    w = check_write(root, real, out=names["write"])
    for step in ("front", "replace", "pdf"):
        if step in names:
            _resolve_out(root, names[step], real, PDF_EXT if step == "pdf" else HWPX_OUT_EXT)
    drm = False
    if front:
        _, drm = check_front(root, os.path.realpath(os.path.join(root, names["write"])), args)
        check_tool(root, FRONT_SCRIPT, "front")
    check_tool(root, WRITE_SCRIPT, "write")
    check_tool(root, FAKE_SCRIPT, "write")
    return {"names": names, "asked": stem + ".hwpx", "spec_rel": _rel(root, real),
            "protection_required": w["protection_required"] or drm}


def _write_report(out, no_pictures=False):
    stem, _ = os.path.splitext(out)
    return stem + (".nopic" if no_pictures else "") + ".write_report.md"


def _write_md(out):
    return os.path.join(os.path.dirname(out), "md", os.path.splitext(os.path.basename(out))[0] + ".md")


def gate_verdict(path):
    """가짜 쓰기 결과 JSON → (통과, 실패한 판정 이름들, template_modeled). 템플릿 모형 일치(template_modeled)는 판정에서 뺀다 —
    프로젝트 고유·보호 템플릿은 모형이 없어도 작성 논리(인용·캡션·번호·표 여백·글자 검사)는 공통 모형으로 본다."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return False, ["결과 JSON 없음"], None
    if not isinstance(d, dict) or d.get("tool") != FAKE_MARK or d.get("error") or not isinstance(d.get("checks"), dict):
        return False, ["가짜 쓰기 오류"], None
    checks = d["checks"]
    modeled = (checks.get("spec") or {}).get("template_modeled")
    failed = ["%s.%s" % (g, k) for g, c in sorted(checks.items()) if isinstance(c, dict)
              for k, v in sorted(c.items()) if v is not True and k != "template_modeled"]
    groups = {"pictures=True", "pictures=False", "newnum_ignored"}
    if not groups <= set(checks):
        failed.append("판정 묶음 없음")
    return not failed, failed, modeled


def _sdd_model(root, real, name):
    """sdd 모델 파일 검사 — output_docs·review_docs 아래 UTF-8 JSON, schema sdd-uml/1. → 모델 dict."""
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS]:
        raise Reject("%s: 설계 모델은 %s 아래 model.json 만 쓸 수 있다" % (name, ", ".join(OUT_DIRS)))
    if os.path.splitext(real)[1].lower() != ".json":
        raise Reject("%s: 설계 모델은 .json" % name)
    if os.path.getsize(real) > MAX_REQ_BYTES:
        raise Reject("%s: 모델이 너무 크다" % name)
    try:
        with open(real, "rb") as f:
            model = json.loads(f.read().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Reject("%s: 모델을 UTF-8 JSON 으로 읽지 못했다" % name)
    if not isinstance(model, dict) or model.get("schema") != "sdd-uml/1":
        raise Reject('%s: sdd-uml 모델이 아니다(schema "sdd-uml/1")' % name)
    return model


def check_sdd(root, real, args):
    """sdd 선행조건 → {spec, profile, model_dir}. 모델(path)은 output_docs·review_docs 아래 UTF-8 JSON(schema sdd-uml/1) — 그 폴더에
    uml/·img/·보고가 생긴다. 명세 out(.md)은 output_docs·review_docs 아래, 없거나 sdd 가 만든 명세(첫 줄 표지)여야 한다(다시 그리기).
    프로파일은 args.profile 또는 모델의 "profile"(없으면 도구 기본값). 워커에 SDD_UML_FONT·GRAPHVIZ_DOT 이 있으면 거절한다."""
    model = _sdd_model(root, real, "path")
    prof = args.get("profile", model.get("profile"))
    if prof is not None and not (isinstance(prof, str) and PROFILE_RE.match(prof)):
        raise Reject("profile: 영문 소문자·숫자·하이픈 이름(설치된 프로파일 id)이어야 한다")
    bad = [k for k in SDD_ENV_BLOCK if os.environ.get(k)]
    if bad:
        raise Reject("워커 환경에 %s 가 있다 — 팀 고정 그림(맑은 고딕·jar 내장 dot)이 아니다. 변수를 지우고 워커를 다시 켠다"
                     % ", ".join(bad))
    mdir = os.path.dirname(real)
    spec = None
    if args.get("step", "all") == "merge":                   # 전체 실행 개념도(P-084) — 모델들은 같은 검사, 결과는 merge_out 폴더
        if "models" not in args or "merge_out" not in args:
            raise Reject("step merge: models(나머지 model.json 목록)와 merge_out(결과 폴더)이 필요하다")
        extra = []
        for x in args["models"]:
            mp = resolve_inside(root, x)
            if not os.path.isfile(mp):
                raise Reject("models: 파일이 없다: %s" % x)
            _sdd_model(root, mp, "models")
            if mp == real or mp in extra:
                raise Reject("models: 같은 모델이 두 번 있다: %s" % x)
            extra.append(mp)
        mo = resolve_inside(root, args["merge_out"])
        if _top_dir(root, mo) not in [_norm(d) for d in OUT_DIRS]:
            raise Reject("merge_out: %s 아래에만 쓸 수 있다" % ", ".join(OUT_DIRS))
        if not os.path.isdir(os.path.dirname(mo)):
            raise Reject("merge_out: 부모 폴더가 없다")
        if os.path.lexists(mo) and (not os.path.isdir(mo) or (os.listdir(mo) and not os.path.isfile(
                os.path.join(mo, "sdd_uml_merge_report.json")))):
            raise Reject("merge_out: 이미 있는 폴더가 비어 있지 않고 merge 결과도 아니다 (덮어쓰지 않는다)")
        if any(a in ("out", "relayout") for a in args):
            raise Reject("step merge 에는 out·relayout 을 쓰지 않는다(결과는 merge_out)")
        return {"spec": None, "profile": prof, "model_dir": mdir, "merge_models": extra, "merge_out": mo}
    if args.get("step", "all") == "all":
        out = args.get("out") or os.path.join(os.path.relpath(mdir, os.path.realpath(root)),
                                              "%s_SDD45_spec.md" % os.path.basename(mdir))
        spec = resolve_inside(root, out)
        if os.path.splitext(spec)[1].lower() not in SPEC_EXT or not os.path.basename(spec).endswith("_spec.md"):
            raise Reject("out: '<이름>_spec.md' 꼴이어야 한다(한/글 파일 = <이름>.hwpx)")
        if _top_dir(root, spec) not in [_norm(d) for d in OUT_DIRS]:
            raise Reject("out: %s 아래에만 쓸 수 있다" % ", ".join(OUT_DIRS))
        if not os.path.isdir(os.path.dirname(spec)):
            raise Reject("out: 폴더가 없다")
        if os.path.lexists(spec):
            try:
                with open(spec, encoding="utf-8-sig") as f:
                    first = f.readline()
            except (OSError, UnicodeDecodeError):
                first = ""
            if not os.path.isfile(spec) or SDD_SPEC_MARK not in first:
                raise Reject("out: 이미 있는 파일이 sdd 가 만든 명세가 아니다 (덮어쓰지 않는다)")
    return {"spec": spec, "profile": prof, "model_dir": mdir}


_LINK_TAGS = (0xA000000C, 0xA0000003)    # Windows reparse 태그: 심볼릭 링크·연결 지점(junction). 클라우드 자리 표시 등은 아님


def _linked(p):
    """심볼릭 링크·연결 지점(junction)이거나 하드 링크(이름이 둘 이상인 파일)면 참. 없는 자리는 거짓."""
    try:
        st = os.lstat(p)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) in _LINK_TAGS:
        return True
    return stat.S_ISREG(st.st_mode) and st.st_nlink > 1


def check_icd(root, real, args):
    """icd 선행조건 → {img_dir, report, profile}. path(real)는 output_docs·review_docs 아래 ICD 그림 원본 폴더(이름 uml — 링크 없는
    .puml 이 하나 이상). 그림은 옆 폴더 img/, 보고는 옆 파일 icd_render_report.json(없거나 그 도구가 만든 보고 — 다시 그리기).
    워커에 SDD_UML_FONT·GRAPHVIZ_DOT 이 있으면 거절한다(sdd 와 같은 팀 고정 그림)."""
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS]:
        raise Reject("path: ICD 그림 원본은 %s 아래 uml 폴더만 쓸 수 있다" % ", ".join(OUT_DIRS))
    if not os.path.isdir(real) or _norm(os.path.basename(real)) != "uml":
        raise Reject("path: icd 는 그림 원본 폴더(이름 uml — 예 output_docs/ICD/<장비명>/uml) 경로다")
    names = os.listdir(real)
    if any(_linked(os.path.join(real, n)) for n in names):
        raise Reject("path: uml 폴더에 링크(심볼릭·연결 지점·하드 링크)가 있다 — 실제 파일만 쓴다")
    figs = [n for n in names if n.lower().endswith(".puml") and n.lower() != "icd_style.puml"
            and os.path.isfile(os.path.join(real, n))]
    if not figs:
        raise Reject("path: uml 폴더에 그림 원본(.puml)이 없다")
    if len(figs) > ICD_MAX_FIGS:
        raise Reject("path: 그림 원본이 너무 많다(%d개 넘음) — 폴더를 나눈다" % ICD_MAX_FIGS)
    prof = args.get("profile")
    if prof is not None and not PROFILE_RE.match(prof):
        raise Reject("profile: 영문 소문자·숫자·하이픈 이름(설치된 프로파일 id)이어야 한다")
    bad = [k for k in SDD_ENV_BLOCK if os.environ.get(k)]
    if bad:
        raise Reject("워커 환경에 %s 가 있다 — 팀 고정 그림(맑은 고딕·jar 내장 dot)이 아니다. 변수를 지우고 워커를 다시 켠다"
                     % ", ".join(bad))
    parent = os.path.dirname(real)
    img = os.path.join(parent, "img")
    if os.path.lexists(img) and (_linked(img) or not os.path.isdir(img)):
        raise Reject("img: 그림 폴더 자리(uml 옆 img)에 폴더가 아닌 것이 있다")
    rep = os.path.join(parent, ICD_REPORT)
    if os.path.lexists(rep):
        try:
            with open(rep, encoding="utf-8-sig") as f:
                head = f.read(400)
        except (OSError, UnicodeDecodeError):
            head = ""
        if _linked(rep) or not os.path.isfile(rep) or ICD_REPORT_MARK not in head:
            raise Reject("보고: 이미 있는 %s 이 icd 도구 보고가 아니다 (덮어쓰지 않는다)" % ICD_REPORT)
    return {"img_dir": img, "report": rep, "profile": prof}


def check_out_dir(root, out_dir):
    """figpack 출력 폴더 → 실경로: 저장소 안 output_docs·review_docs 아래, 아직 없는 새 폴더, 부모 폴더는 있음."""
    real = resolve_inside(root, out_dir)
    if _top_dir(root, real) not in [_norm(d) for d in OUT_DIRS] or _norm(real) in [
            _norm(os.path.join(os.path.realpath(root), d)) for d in OUT_DIRS]:
        raise Reject("out_dir: %s 아래 새 폴더만 쓸 수 있다" % ", ".join(OUT_DIRS))
    if os.path.lexists(real):
        raise Reject("out_dir: 이미 있다 (덮어쓰기는 지원하지 않는다)")
    if not os.path.isdir(os.path.dirname(real)):
        raise Reject("out_dir: 부모 폴더가 없다")
    return real


def validate_request(raw, name_id, root):
    """(req, plan) 반환. 문제가 있으면 Reject. raw 는 bytes."""
    if len(raw) > MAX_REQ_BYTES:
        raise Reject("요청이 너무 크다")
    try:
        req = json.loads(raw.decode("utf-8"))
    except Exception:
        raise Reject("요청이 UTF-8 JSON 이 아니다")
    if not isinstance(req, dict):
        raise Reject("요청은 JSON 객체여야 한다")
    extra = set(req) - TOP_KEYS
    if extra:
        raise Reject("알 수 없는 키: %s" % ", ".join(sorted(extra)))
    rid = req.get("id")
    if not isinstance(rid, str) or not ID_RE.match(rid) or rid != name_id:
        raise Reject("id 가 형식에 맞지 않거나 파일명과 다르다")
    op = req.get("op")
    if op not in OPS:
        raise Reject("알 수 없는 연산: %r" % (op,))
    backend = backend_for(req, op)
    _check_str("reason", req.get("reason"), 200)
    _check_str("plan_ref", req.get("plan_ref"), 300)
    args = req.get("args", {})
    if not isinstance(args, dict):
        raise Reject("args 는 객체여야 한다")
    spec = (HWPX_ARGS if backend == "hwpx" else ARGS)[op]
    unknown = set(args) - set(spec)
    if unknown:
        raise Reject("%s 에서 허용하지 않는 인자: %s" % (op, ", ".join(sorted(unknown))))
    clean = {}
    for name, s in spec.items():
        kind = s[0]
        required = s[-1] is True
        if name not in args:
            if required:
                raise Reject("%s: 필수 인자" % name)
            continue
        v = args[name]
        if kind == "str":
            _check_str(name, v, s[1])
        elif kind == "int":
            if isinstance(v, bool) or not isinstance(v, int) or not (s[1] <= v <= s[2]):
                raise Reject("%s: %d~%d 정수여야 한다" % (name, s[1], s[2]))
        elif kind == "bool":
            if not isinstance(v, bool):
                raise Reject("%s: true/false 여야 한다" % name)
        elif kind == "cell":
            if not isinstance(v, str) or not CELL_RE.match(v):
                raise Reject("cell: A1 형식이어야 한다")
        elif kind == "id":
            if not isinstance(v, str) or not ID_RE.match(v):
                raise Reject("%s: 요청 id 형식이어야 한다" % name)
        elif kind == "ident":
            if not isinstance(v, str) or not IDENT_RE.match(v):
                raise Reject("%s: 영문·숫자·점·밑줄 64자 이하여야 한다" % name)
        elif kind == "out":
            _check_str(name, v, 400)
        elif kind == "choice":
            if v not in s[1:]:
                raise Reject("%s: %s 중 하나여야 한다" % (name, ", ".join(s[1:])))
        elif kind == "map":
            if not isinstance(v, dict) or not v:
                raise Reject("map: 비어 있지 않은 객체여야 한다")
            for k, val in v.items():
                _check_str("map 키", k, 200, body=True)
                if not isinstance(val, str) or len(val) > 20000 or _CTRL_BODY.search(val):
                    raise Reject("map 값이 올바르지 않다")
            if len(json.dumps(v, ensure_ascii=False)) > MAX_BODY_CHARS:
                raise Reject("map 이 너무 크다")
        elif kind == "csv":
            _check_str(name, v, MAX_BODY_CHARS, body=True)
        elif kind == "paths":
            if not isinstance(v, list) or not v or len(v) > SDD_MERGE_MAX:
                raise Reject("%s: 경로 1~%d개 목록이어야 한다" % (name, SDD_MERGE_MAX))
            for x in v:
                _check_str(name, x, 400)
        clean[name] = v

    plan = {"op": op, "id": rid, "args": clean, "backend": backend}
    if op == "purge":
        if "path" in req:
            raise Reject("purge 에는 path 가 없다")
        return req, plan
    src = resolve_inside(root, req.get("path"))
    if op == "icd":                                          # path = 그림 원본 폴더(파일이 아니다) — 확장자·보호 서명을 보지 않는다
        plan["src"] = src
        plan.update(check_icd(root, src, clean))
        plan["protection_required"] = False
        if os.path.isfile(os.path.join(SKILLS_DIR, *ICD_SCRIPT)) and not os.path.isfile(os.path.join(SKILLS_DIR, *SDD_SCRIPT)):
            raise Reject("icd: 같은 skills 폴더에 sdd-uml 스킬(그리기 엔진·jar)이 없다 — sdd-uml 을 함께 설치한다")
        plan["script"] = check_tool(root, ICD_SCRIPT, "icd")
        return req, plan
    exts = SPEC_EXT if op in ("write", "publish") else {".json"} if op == "sdd" else (HWPX_EXT if backend == "hwpx" else OFFICE_EXT)
    if os.path.splitext(src)[1].lower() not in exts:
        raise Reject("path: 허용되지 않은 확장자" + (" — write·publish 는 내용 명세 .md" if op in ("write", "publish") else
                                                     " — sdd 는 설계 모델 model.json" if op == "sdd" else ""))
    if _top_dir(root, src) in [_norm(d) for d in BLOCKED_SRC_DIRS]:
        raise Reject("path: 이 위치의 파일은 입력으로 쓸 수 없다")
    if not os.path.isfile(src):
        raise Reject("path: 파일이 없다")
    plan["src"] = src
    plan["protection_required"] = op == "protect" or clean.get("protection") == "required" or drm_signature(src) is True
    if op == "sdd":
        plan.update(check_sdd(root, src, clean))
        plan["protection_required"] = False
        plan["script"] = check_tool(root, SDD_SCRIPT, "sdd")
        return req, plan
    if op == "publish":
        p = check_publish(root, src, clean)
        plan["protection_required"] = plan["protection_required"] or p.pop("protection_required")
        plan.update(p)
        return req, plan
    if op == "write":
        w = check_write(root, src, out=clean.get("out"))
        plan["out"], plan["spec_text"] = w["out"], w["spec_text"]
        plan["protection_required"] = plan["protection_required"] or w["protection_required"]
        plan["script"] = check_tool(root, WRITE_SCRIPT, "write")
        plan["fake"] = check_tool(root, FAKE_SCRIPT, "write")
        return req, plan
    if backend == "hwpx":
        if op in ("fill", "replace", "insert", "merge", "front"):
            plan["out"] = _resolve_out(root, clean.get("out"), src, HWPX_OUT_EXT, ".hwpx")
        if op == "front":
            plan["cover"], drm = check_front(root, src, clean)
            plan["protection_required"] = plan["protection_required"] or drm
            plan["script"] = check_tool(root, FRONT_SCRIPT, "front")
        if op == "merge":
            plan["parts"], plan["script"], plan["parts_text"], drm = check_merge(root, clean["parts"])
            plan["protection_required"] = plan["protection_required"] or drm
        if op == "pdf":                                      # 기본은 원본 옆 같은 이름 .pdf(원본이 output_docs·review_docs 아래일 때)
            plan["out"] = _resolve_out(root, clean.get("out") or os.path.relpath(os.path.splitext(src)[0] + ".pdf", root),
                                       src, PDF_EXT, ".pdf")
        if op == "insert":
            plan["spec"], plan["script"], plan["spec_text"] = check_insert(root, clean["spec"])
            body = re.sub(r"<!--.*?-->", "", plan["spec_text"], flags=re.S)
            for line in body.splitlines():
                match = INSERT_FIG_LINE.match(line.rstrip())
                if match and drm_signature(resolve_inside(root, match.group(1).strip())) is True:
                    plan["protection_required"] = True
        if op == "images":
            plan["out_dir"] = check_out_dir(root, clean["out_dir"])
        if op == "figpack":
            if "only" in clean and not ONLY_RE.match(clean["only"]):
                raise Reject("only: 쉼표로 구분한 그림 번호(빈칸 없이)여야 한다")
            plan["out_dir"] = check_out_dir(root, clean["out_dir"])
            plan["script"] = check_tool(root, FIGPACK_SCRIPT, "figpack")
        if op == "replace":
            check_search_precondition(root, clean["search_id"], clean["map"], src)
    elif op in ("protect", "replace", "fill"):
        plan["out"] = _resolve_out(root, clean.get("out"), src)
    elif op == "render":
        if "pages" in clean and not PAGES_RE.match(clean["pages"]):
            raise Reject("pages: 쉼표로 구분한 번호·범위(1,3-5 — 빈칸 없이)여야 한다")
        if "out_dir" in clean:
            plan["out_dir"] = check_out_dir(root, clean["out_dir"])
        else:
            plan["out_dir"] = os.path.join(_qdir(root), "%s_render" % rid)
            if os.path.lexists(plan["out_dir"]):
                raise Reject("out_dir: quarantine 의 이 요청 폴더가 이미 있다")
    return req, plan


def _qdir(root):
    return os.path.join(root, "bridge", "quarantine")


def _build_hwpx(plan, root, python, scripts):
    """한/글: hwpx_drm.py <명령> <파일> … 읽기 결과 .md 는 요청별 폴더(<id>_md)로 받는다
    (스크립트가 <파일이름>.<명령>.md 로 쓰므로 요청끼리 이름이 부딪히지 않게)."""
    op, rid, a = plan["op"], plan["id"], plan["args"]
    policy = "required" if plan.get("protection_required") else "preserve"
    q = _qdir(root)
    work = os.path.join(root, "bridge", "work")
    outbox = os.path.join(root, "bridge", "outbox")
    project = ["--project-root=" + os.path.realpath(root)]
    if op == "figpack":                                      # 보고(캡션 글이 들어 있다)는 quarantine 으로
        rep = os.path.join(q, "%s_pack_report.md" % rid)
        cmd = [python, plan["script"], plan["src"], "--out-dir=" + plan["out_dir"], "--report=" + rep,
               "--timeout=%d" % HWPX_COM_TIMEOUT, "--protection=" + policy] + project + (["--only=" + a["only"]] if "only" in a else [])
        return {"cmd": cmd, "pre": [], "cleanup": [], "outputs": [rep], "outputs_dirs": [plan["out_dir"]]}
    if op == "sdd":                                          # SDD 4·5장 그림·검사·명세 — 결과(그림·명세·보고)는 모델 폴더(설계 내용, 문서 글자 아님)
        prof = ["--profile=" + plan["profile"]] if plan.get("profile") else []
        if a.get("step", "all") == "doctor":
            return {"cmd": [python, plan["script"], "doctor", plan["src"]] + prof + project, "pre": [], "cleanup": [], "outputs": [],
                    "outputs_dirs": [], "timeout": SDD_TIMEOUT_SEC}
        if a.get("step") == "merge":
            mo = plan["merge_out"]
            return {"cmd": [python, plan["script"], "merge", plan["src"]] + plan["merge_models"] + ["--out=" + mo] + prof + project,
                    "pre": [], "cleanup": [], "timeout": SDD_TIMEOUT_SEC,
                    "outputs": [os.path.join(mo, "sdd_uml_merge_report.json"), os.path.join(mo, "uml", "EXEC_ALL.puml")],
                    "outputs_dirs": [os.path.join(mo, "img")]}
        cmd = [python, plan["script"], "all", plan["src"], "--out=" + plan["spec"], "--strict-text"] + prof + project \
            + (["--relayout"] if a.get("relayout") else [])
        md = plan["model_dir"]
        return {"cmd": cmd, "pre": [], "cleanup": [], "timeout": SDD_TIMEOUT_SEC,
                "outputs": [plan["spec"], os.path.join(md, "sdd_uml_report.json"), os.path.join(md, "uml", "layout.json")],
                "outputs_dirs": [os.path.join(md, "img")]}
    if op == "icd":                                          # ICD 그림·검사 — 결과(그림·보고)는 uml 폴더 옆(설계 내용, 문서 글자 아님)
        cmd = [python, plan["script"], plan["src"], "--out=" + plan["img_dir"], "--report=" + plan["report"], "--summary"] \
            + (["--templates"] if a.get("templates") else []) + (["--profile=" + plan["profile"]] if plan.get("profile") else []) \
            + project
        return {"cmd": cmd, "pre": [], "cleanup": [], "timeout": ICD_TIMEOUT_SEC,
                "outputs": [plan["report"], os.path.join(plan["src"], "icd_style.puml")], "outputs_dirs": [plan["img_dir"]]}
    if op == "write":                                        # 가짜 쓰기 게이트 → 실제 쓰기. 보고·결과 md(문서 글자)는 끝나면 quarantine 으로
        spec = os.path.join(work, "%s_spec.md" % rid)       # 검사한 글 그대로를 넘긴다(검사 뒤 명세가 바뀌어도 — D1-06)
        fake = os.path.join(q, "%s_fake.json" % rid)
        cmd = [python, plan["script"], spec, "--timeout=%d" % WRITE_COM_TIMEOUT, "--protection=" + policy] + project \
            + (["--no-pictures"] if a.get("no_pictures") else [])
        rep = _write_report(plan["out"], a.get("no_pictures"))
        return {"cmd": cmd, "pre": [(spec, plan["spec_text"])], "cleanup": [spec], "outputs": [fake, plan["out"]],
                "outputs_dirs": [], "timeout": WRITE_TIMEOUT_SEC,
                "gate": {"cmd": [python, plan["fake"], spec, fake, "--dummy"] + project, "result": fake, "timeout": FAKE_TIMEOUT_SEC},
                "move": [(rep, os.path.join(q, "%s_write_report.md" % rid)),
                         (_write_md(plan["out"]), os.path.join(q, "%s_write.md" % rid))]}
    if op == "insert":                                       # 보고(넣은 글자가 들어 있다)는 quarantine 으로
        rep = os.path.join(q, "%s_insert_report.md" % rid)
        spec = os.path.join(work, "%s_spec.md" % rid)       # 검사한 글 그대로를 넘긴다(검사 뒤 명세가 바뀌어도 — D1-06)
        cmd = [python, plan["script"], plan["src"], "--spec=" + spec, "--before=" + a["before"],
               "--out=" + plan["out"], "--report=" + rep, "--timeout=%d" % HWPX_COM_TIMEOUT, "--protection=" + policy] + project
        return {"cmd": cmd, "pre": [(spec, plan["spec_text"])], "cleanup": [spec], "outputs": [rep, plan["out"]],
                "outputs_dirs": []}
    if op == "merge":                                        # 보고(제목 글자가 들어 있다)는 quarantine 으로
        rep = os.path.join(q, "%s_merge_report.md" % rid)
        parts = os.path.join(work, "%s_parts.json" % rid)   # 검사한 목록 그대로를 넘긴다
        cmd = [python, plan["script"], plan["src"], "--parts=" + parts, "--out=" + plan["out"], "--report=" + rep,
               "--timeout=%d" % MERGE_COM_TIMEOUT, "--protection=" + policy] + project
        return {"cmd": cmd, "pre": [(parts, plan["parts_text"])], "cleanup": [parts], "outputs": [rep, plan["out"]],
                "outputs_dirs": [], "timeout": MERGE_TIMEOUT_SEC}
    if op == "front":                                        # 보고(목차 항목 = 제목·캡션 글자)는 quarantine 으로
        rep = os.path.join(q, "%s_front_report.md" % rid)
        cmd = [python, plan["script"], plan["src"], "--out=" + plan["out"], "--report=" + rep,
               "--timeout=%d" % FRONT_COM_TIMEOUT, "--protection=" + policy] + project \
            + (["--cover=" + plan["cover"]] if plan.get("cover") else []) + (["--no-toc"] if a.get("no_toc") else [])
        return {"cmd": cmd, "pre": [], "cleanup": [], "outputs": [rep, plan["out"]], "outputs_dirs": [],
                "timeout": FRONT_TIMEOUT_SEC}
    if op == "pdf":                                          # 기록은 파일 이름·COM 시간만(본문 없음) — outbox
        log = os.path.join(outbox, "%s.log.md" % rid)
        cmd = [python, scripts["hwpx"], "pdf", plan["src"], "--timeout=%d" % PDF_COM_TIMEOUT, "--protection=" + policy,
               "--out=" + plan["out"], "--log=" + log] + (["--allow-plaintext"] if plan["args"].get("plaintext") else [])
        return {"cmd": cmd, "pre": [], "cleanup": [], "outputs": [log, plan["out"]], "outputs_dirs": [],
                "timeout": PDF_TIMEOUT_SEC}
    cmd = [python, scripts["hwpx"], op, plan["src"], "--timeout=%d" % HWPX_COM_TIMEOUT]
    if op in ("verify", "fill", "replace"):
        cmd.append("--protection=" + policy)
    pre, cleanup, outputs, dirs = [], [], [], []
    if op in ("fill", "replace", "images"):
        log = os.path.join(outbox, "%s.log.md" % rid)        # 건수·키 이름·파일 이름만 (본문 없음)
    else:
        log = os.path.join(q, "%s_hwpxlog.md" % rid)
    cmd.append("--log=" + log)
    outputs.append(log)
    if op in ("inspect", "outline", "tables", "fields", "search"):
        md_dir = os.path.join(q, "%s_md" % rid)
        cmd.append("--md-dir=" + md_dir)
        dirs.append(md_dir)
        if op == "search":
            cmd.append("--pattern=" + a["pattern"])
        if op == "tables" and "table" in a:
            cmd.append("--table=" + a["table"])
    elif op == "images":                                     # 평문 그림은 out_dir 에(D-062) — 목록 images.md 에 캡션 글
        cmd.append("--out-dir=" + plan["out_dir"])
        dirs.append(plan["out_dir"])
    elif op in ("fill", "replace"):
        m = os.path.join(work, "%s_map.json" % rid)
        pre.append((m, json.dumps(a["map"], ensure_ascii=False)))
        cleanup.append(m)
        cmd += ["--map=" + m, "--out=" + plan["out"]]
        outputs.append(plan["out"])
    return {"cmd": cmd, "pre": pre, "cleanup": cleanup, "outputs": outputs, "outputs_dirs": dirs}


def build_command(plan, root, python, scripts):
    """plan -> {'cmd':[...], 'pre':[(path,text)], 'cleanup':[path], 'outputs':[path]}"""
    if plan.get("backend") == "hwpx":
        return _build_hwpx(plan, root, python, scripts)
    op, rid, a = plan["op"], plan["id"], plan["args"]
    q = _qdir(root)
    work = os.path.join(root, "bridge", "work")
    outbox = os.path.join(root, "bridge", "outbox")
    cmd, pre, cleanup, outputs = [python], [], [], []
    if op in ("read", "search", "dump"):
        # dump 의 --log 와 --dump 는 서로 다른 파일이어야 한다(같으면 두 핸들이 한 파일을 덮어써 깨진다)
        log = os.path.join(q, "%s_%s.md" % (rid, "dumplog" if op == "dump" else op))
        cmd += [scripts["read"], plan["src"], "--log=" + log]
        outputs.append(log)
        if op == "search":
            cmd.append("--pattern=" + a["pattern"])
        if op == "read" and "preview" in a:
            cmd.append("--preview=%d" % a["preview"])
        for key, opt in (("max_rows", "--max-rows"), ("max_cols", "--max-cols")):
            if key in a:
                cmd.append("%s=%d" % (opt, a[key]))
        if "sheet" in a:
            cmd.append("--sheet=" + a["sheet"])
        if a.get("fill_merged"):
            cmd.append("--fill-merged")
        if op == "dump":
            dump = os.path.join(q, "%s_dump.md" % rid)
            cmd.append("--dump=" + dump)
            outputs.append(dump)
    elif op == "render":                                     # 평문 그림(문서 글자 없음 — 목록은 번호·파일·크기·해시)
        log = os.path.join(outbox, "%s.log.md" % rid)       # 원본 경로·건수·파일 이름만
        cmd += [scripts["render"], plan["src"], "--out-dir=" + plan["out_dir"], "--log=" + log]
        if "pages" in a:
            cmd.append("--pages=" + a["pages"])
        if "width" in a:
            cmd.append("--width=%d" % a["width"])
        outputs.append(log)
        return {"cmd": cmd, "pre": pre, "cleanup": cleanup, "outputs": outputs, "outputs_dirs": [plan["out_dir"]]}
    elif op in ("protect", "replace", "fill"):
        log = os.path.join(outbox, "%s.log.md" % rid)
        cmd += [scripts["write"], plan["src"], "--mode=" + op, "--out=" + plan["out"], "--log=" + log]
        cmd.append("--protection=" + ("required" if plan.get("protection_required") else "preserve"))
        outputs += [plan["out"], log]
        if op == "replace":
            m = os.path.join(work, "%s_map.json" % rid)
            pre.append((m, json.dumps(a["map"], ensure_ascii=False)))
            cleanup.append(m)
            cmd.append("--map=" + m)
        if op == "fill":
            d = os.path.join(work, "%s_data.csv" % rid)
            pre.append((d, a["data"]))
            cleanup.append(d)
            cmd.append("--data=" + d)
            if "sheet" in a:
                cmd.append("--sheet=" + a["sheet"])
            if "cell" in a:
                cmd.append("--cell=" + a["cell"])
            if a.get("no_header"):
                cmd.append("--no-header")
    return {"cmd": cmd, "pre": pre, "cleanup": cleanup, "outputs": outputs}


def project_root(explicit=None):
    """클라이언트/워커의 작업 프로젝트. 공용 스킬 설치 경로와 독립적이다."""
    selected = explicit if explicit is not None else os.environ.get("AI_PROJECT_ROOT")
    if selected:
        root = Path(selected).expanduser().resolve()
        if not root.is_dir():
            raise ValueError("작업 프로젝트 폴더가 없다: %s" % root)
        return str(root)
    cwd = Path.cwd().resolve()
    folders = []
    for folder in [cwd, *cwd.parents]:
        if folder != cwd and (folder / "ai_skills" / "skills" / "pipelines.json").is_file():
            break
        folders.append(folder)
    for folder in folders:
        if (folder / ".git").exists():
            return str(folder)
    for folder in folders:
        if any((folder / mark).exists() for mark in ("PROJECT_RULES.md", "AGENTS.md", "CLAUDE.md", "bridge")):
            return str(folder)
    return str(cwd)


def default_runner(cmd, timeout):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    try:
        p = subprocess.run(cmd, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return -9, "FAILED: 시간 초과(%d초) — 남은 EXCEL/WINWORD/POWERPNT/Hwp 프로세스를 확인한다" % timeout
    return p.returncode, p.stdout.decode("utf-8", "replace")


def hwp_running():
    """한/글(Hwp.exe)이 떠 있는가 — doc-writer hwp_session.hwp_pids 와 같은 tasklist 조회. Windows 밖·조회 실패는 거짓."""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Hwp.exe", "/FO", "CSV", "/NH"], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, errors="replace", timeout=30).stdout
    except Exception:
        return False
    return any(len(row) > 1 and row[0].lower() == "hwp.exe" for row in csv.reader(io.StringIO(out)))


class HwpWaiter(object):
    """한/글을 띄우는 연산 앞에서 Hwp.exe 가 닫히기를 기다린다(P1-2). 작성기는 한/글이 떠 있으면 사용자 문서를 지키려고
    바로 멈추므로(종료코드 2), 사용자가 결과를 보려고 한/글을 켜 둔 동안 들어온 요청이 실패하지 않게 워커가 앞에서 기다린다.
    max_wait <= 0 이면 기다리지 않는다(옛 동작). on_state(dict|None): 기다림 시작·끝을 워커 하트비트·콘솔에 알린다."""
    def __init__(self, max_wait=HWP_WAIT_SEC, poll=HWP_WAIT_POLL, busy=None, sleep=None, clock=None, on_state=None):
        self.max_wait, self.poll = max_wait, poll
        self.busy = busy or hwp_running
        self.sleep, self.clock = sleep or time.sleep, clock or time.time
        self.on_state = on_state

    def wait(self, rid, op):
        """→ (실행해도 되는가, 기다린 초)."""
        if self.max_wait <= 0:
            return True, 0.0
        start = self.clock()
        told, ok = False, False
        try:
            while self.busy():
                waited = self.clock() - start
                if waited >= self.max_wait:
                    return False, waited
                if not told and self.on_state:
                    self.on_state({"id": rid, "op": op, "state": "hwp_wait", "since": start, "max_wait": self.max_wait})
                told = True
                self.sleep(self.poll)
            ok = True
            return True, self.clock() - start
        finally:
            if told and self.on_state:
                self.on_state({"id": rid, "op": op, "state": "running" if ok else "hwp_wait_timeout"})


def run_tool(cmd, timeout, runner, waiter, res, rid, op, out_path=None):
    """작성기·백엔드 한 번 실행. waiter 가 있으면(한/글을 띄우는 연산) 먼저 한/글이 닫히기를 기다리고, 빨리 실패했는데
    그때 한/글이 떠 있으면(확인과 실행 사이에 켬) 출력이 없을 때만 다시 기다렸다가 한 번 더 한다. → (rc, out) | None(기다림 초과)."""
    for attempt in (1, 2):
        if waiter is not None:
            ok, waited = waiter.wait(rid, op)
            res["hwp_wait_sec"] = round(res.get("hwp_wait_sec", 0) + waited, 1)
            if not ok:
                return None
        t0 = time.time()
        rc, out = runner(cmd, timeout)
        if rc == 0 or waiter is None or waiter.max_wait <= 0 or attempt == 2:
            return rc, out
        if time.time() - t0 > HWP_RETRY_WINDOW or (out_path and os.path.lexists(out_path)) or not waiter.busy():
            return rc, out
        res["hwp_retry"] = True
    return rc, out


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def drm_signature(path):
    try:
        with open(path, "rb") as f:
            return f.read(11) == b"BMS DocuRay"
    except OSError:
        return None


def known_pdf_signature(path):
    """pdf 결과: 보호 컨테이너(DocuRay) 또는 평문 PDF 선두만 받아들인다."""
    try:
        with open(path, "rb") as stream:
            head = stream.read(16)
        return head.startswith((b"BMS DocuRay", b"%PDF-"))
    except OSError:
        return False


def known_document_signature(path, hwpx=False):
    """Accept only a protected container or a supported plain document container."""
    try:
        with open(path, "rb") as stream:
            head = stream.read(16)
        return head.startswith((b"BMS DocuRay", b"PK\x03\x04")) or (
            not hwpx and head.startswith(b"\xd0\xcf\x11\xe0"))
    except OSError:
        return False


def _rel(root, p):
    return os.path.relpath(p, os.path.realpath(root)).replace("\\", "/")


def safe_tail(text):
    """문서 내용이 outbox JSON 으로 새지 않게 상태 줄만 남긴다."""
    keep = [ln.strip() for ln in text.splitlines() if ln.strip().startswith(STATUS_PREFIX)]
    return "\n".join(keep[-12:])


def tree_sha(d, ext=".py"):
    """백엔드 스크립트 폴더(*.py)의 지문 — 배포 사본이 실측 때와 달라졌는지 감사 기록으로 본다(icd 는 그림 원본 *.puml).
    줄 끝은 LF 로 맞춰 센다 — git autocrlf·복사 방법에 따라 CRLF/LF 만 다른 같은 코드가 다른 지문이 되지 않게(P-208)."""
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(ext))
    except OSError:
        return None
    h = hashlib.sha256()
    for n in names:
        h.update(n.encode("utf-8") + b"\0")
        with open(os.path.join(d, n), "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def safe_tail_hwpx(text, op=None):
    if op in ("sdd", "icd"):                                 # 도구 요약(규칙 위반·겹침·글자 크기·작성 필요 수) — 설계 이름만, 문서 글자 없음
        keep = [ln.rstrip()[:300] for ln in text.splitlines() if ln.strip()]
        return "\n".join(keep[-(60 if op == "icd" else 40):])
    if op in TOOL_OPS:
        keep = [ln.strip()[:300] if ln.strip().startswith(STATUS_PREFIX_INSERT) else "FAIL — 사유는 quarantine 의 보고"
                for ln in text.splitlines() if ln.strip().startswith(STATUS_PREFIX_INSERT + ("FAIL",))]
        return "\n".join(keep[-20:])
    keep = [ln.strip()[:300] for ln in text.splitlines() if ln.strip().startswith(STATUS_PREFIX_HWPX)]
    return "\n".join(keep[-20:])


def _remove(p):
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p)
    else:
        os.remove(p)


def _latest_mtime(p):
    t = os.path.getmtime(p)
    if os.path.isdir(p):
        for n in os.listdir(p):
            t = max(t, os.path.getmtime(os.path.join(p, n)))
    return t


def purge_target(root, target):
    removed = []
    for d in (_qdir(root), os.path.join(root, "bridge", "work")):
        if not os.path.isdir(d):
            continue
        for n in os.listdir(d):
            p = os.path.join(d, n)
            if n.startswith(target + "_") and (os.path.isfile(p) or os.path.isdir(p)) and not os.path.islink(p):
                _remove(p)
                removed.append(_rel(root, p))
    return removed


def purge_old(root, hours, now=None):
    now = now or time.time()
    removed = []
    for d in (_qdir(root), os.path.join(root, "bridge", "work")):
        if not os.path.isdir(d):
            continue
        for n in os.listdir(d):
            p = os.path.join(d, n)
            if (os.path.isfile(p) or os.path.isdir(p)) and not os.path.islink(p) \
                    and now - _latest_mtime(p) > hours * 3600:
                _remove(p)
                removed.append(_rel(root, p))
    return removed


def ensure_dirs(root):
    for d in ("inbox", "outbox", "quarantine", "work", "done"):
        os.makedirs(os.path.join(root, "bridge", d), exist_ok=True)


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def audit(root, rec):
    rec = dict(rec, ts=time.strftime("%Y-%m-%d %H:%M:%S"))
    with open(os.path.join(root, "bridge", "audit.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def new_sub_id(root):
    """publish 단계 요청 id — 보통 요청과 같은 꼴, 아직 쓰지 않은 것."""
    b = os.path.join(root, "bridge")
    while True:
        rid = "%s_%04x" % (time.strftime("%y%m%d_%H%M%S"), random.randrange(0x10000))
        if not any(os.path.lexists(os.path.join(b, d, rid + ".json")) for d in ("inbox", "outbox", "done")):
            return rid


def run_sub(root, parent, op, path, args, python, scripts, runner, waiter):
    """publish 의 단계 하나를 보통 요청으로 처리한다 — 요청은 done/, 결과는 outbox/, 감사 기록 한 줄(워커 process_one 과 같다).
    replace 의 search 선행조건도 이 기록을 본다."""
    sid = new_sub_id(root)
    r = {"id": sid, "op": op, "path": path, "args": args, "reason": "publish %s 의 %s 단계" % (parent["id"], op),
         "plan_ref": ("publish %s: %s" % (parent["id"], parent.get("plan_ref", "")))[:300]}
    raw = json.dumps(r, ensure_ascii=False).encode("utf-8")
    sres = handle_request(root, raw, sid, python, scripts, runner, None, waiter)
    sres["parent"] = parent["id"]
    write_json_atomic(os.path.join(root, "bridge", "outbox", sid + ".json"), sres)
    with open(os.path.join(root, "bridge", "done", sid + ".json"), "wb") as f:
        f.write(raw)
    audit(root, {"id": sid, "op": op, "status": sres["status"], "exit_code": sres.get("exit_code"), "parent": parent["id"],
                 "req_sha256": hashlib.sha256(raw).hexdigest(), "path": path,
                 "outputs": [o["path"] for o in sres.get("outputs", [])]})
    return sres


def run_publish(root, req, plan, res, python, scripts, runner, waiter):
    """publish: write → front → (search → replace) → pdf. 한 단계가 실패하면 멈추고, 앞 단계 결과는 남긴다(지우기는 사용자)."""
    a, names = plan["args"], plan["names"]
    common = {"protection": a["protection"]} if "protection" in a else {}
    res["names"] = dict(names)
    res["steps"], res["outputs"] = [], []
    steps = [("write", plan["spec_rel"], dict(common, out=names["write"], **({"no_pictures": True} if a.get("no_pictures") else {})))]
    cur = names["write"]
    if "front" in names:
        fa = dict(common, out=names["front"])
        fa.update({k: a[k] for k in ("cover", "no_toc") if k in a})
        steps.append(("front", cur, fa))
        cur = names["front"]
    if "replace" in names:
        steps.append(("search", cur, {"pattern": _pattern_of(a["replace"])}))
        steps.append(("replace", cur, dict(common, map=a["replace"], out=names["replace"])))
    if "pdf" in names:
        steps.append(("pdf", names["final"], dict(common, out=names["pdf"], **({"plaintext": True} if a.get("plaintext") else {}))))
    last = None
    for op, path, args in steps:
        if op == "replace":
            args = dict(args, search_id=last["id"])
        last = run_sub(root, req, op, path, args, python, scripts, runner, waiter)
        res["steps"].append({"op": op, "id": last["id"], "status": last["status"], "exit_code": last.get("exit_code"),
                             **({"hwp_wait_sec": last["hwp_wait_sec"]} if last.get("hwp_wait_sec") else {})})
        res["outputs"] += [o for o in last.get("outputs", []) if o not in res["outputs"]]
        res["hwp_wait_sec"] = round(res.get("hwp_wait_sec", 0) + last.get("hwp_wait_sec", 0), 1)
        res["exit_code"] = last.get("exit_code")
        if last["status"] != "ok":
            res["status"] = "error"
            res["notes"] = ["%s 단계에서 멈췄다(요청 %s — 결과 outbox/%s.json). 앞 단계 결과는 남아 있다: %s"
                            % (op, last["id"], last["id"], ", ".join(s["op"] for s in res["steps"][:-1]) or "없음")]
            return res
    if last.get("plaintext_outputs"):
        res["plaintext_outputs"] = True
    fin = os.path.join(root, names["final"])
    res["final"] = names["final"]
    res["drm_signature"] = drm_signature(fin)
    if names["final"] != plan["asked"]:
        res["notes"] = ["%s 가 이미 있어 새 판 이름 %s 로 썼다" % (plan["asked"], names["final"])]
    res["status"] = "ok"
    return res


def handle_request(root, raw, name_id, python, scripts, runner=default_runner, confirm=None, waiter=None):
    """요청 1건을 처리해 결과 dict 를 돌려준다. 예외를 밖으로 내지 않는다.
    waiter(HwpWaiter): 한/글을 띄우는 연산 앞에서 Hwp.exe 가 닫히기를 기다린다 — 없으면 바로 실행한다(시험·옛 동작)."""
    res = {"id": name_id, "status": "rejected", "worker_version": VERSION,
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    req = None
    try:
        req, plan = validate_request(raw, name_id, root)
        res["op"] = plan["op"]
        res["path"] = req.get("path")
        if confirm is not None and not confirm(req, plan):
            res["status"] = "denied"
            res["notes"] = ["사용자가 워커 콘솔에서 거부했다"]
            return res
        if plan["op"] == "purge":
            res["removed"] = purge_target(root, plan["args"]["target_id"])
            res["outputs"] = []
            res["status"] = "ok"
            return res
        hwpx = plan.get("backend") == "hwpx"
        res["protection_required"] = plan.get("protection_required", False)
        if plan["op"] == "publish":
            res["spec_sha256"] = sha256_of(plan["src"])
            return run_publish(root, req, plan, res, python, scripts, runner, waiter)
        if hwpx:
            if plan["op"] == "icd":                              # path 가 폴더 — 그림 원본(*.puml) 묶음 지문
                res["uml_sha"] = tree_sha(plan["src"], ".puml")
            else:
                res["src_sha256"] = sha256_of(plan["src"])        # replace 선행조건·변경 감지용
            res["backend_sha256"] = tree_sha(os.path.dirname(plan["script"] if plan["op"] in TOOL_OPS else scripts["hwpx"]))
            if plan["op"] in ("insert", "write"):
                res["spec_sha256"] = hashlib.sha256(plan["spec_text"].encode("utf-8")).hexdigest()
            if plan["op"] == "merge":
                res["parts_sha256"] = hashlib.sha256(plan["parts_text"].encode("utf-8")).hexdigest()
        built = build_command(plan, root, python, scripts)
        for p, text in built["pre"]:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        started = time.time()
        try:
            gate = built.get("gate")
            if gate:                                             # 실제 쓰기 앞 가짜 한/글 쓰기 — 판정이 하나라도 거짓이면 한/글을 띄우지 않는다
                grc, _ = runner(gate["cmd"], gate["timeout"])
                ok, failed, modeled = gate_verdict(gate["result"])
                res["gate"] = {"exit_code": grc, "ok": ok, "failed": failed[:20], "template_modeled": modeled}
                if not ok:
                    res["exit_code"] = grc
                    res["outputs"] = [{"path": _rel(root, gate["result"]), "bytes": os.path.getsize(gate["result"]),
                                       "sha256": sha256_of(gate["result"])}] if os.path.isfile(gate["result"]) else []
                    res["notes"] = ["가짜 쓰기 판정 실패 — 한/글을 띄우지 않았다. 판정은 quarantine 의 %s"
                                    % os.path.basename(gate["result"])]
                    res["status"] = "error"
                    return res
            ran = run_tool(built["cmd"], built.get("timeout") or (HWPX_TIMEOUT_SEC if hwpx else TIMEOUT_SEC), runner,
                           waiter if hwpx and plan["op"] not in NO_HWP_OPS else None, res, name_id, plan["op"],
                           plan.get("out"))
            if ran is None:                                      # 한/글이 기다림 한도 내내 켜져 있었다 — 실행하지 않았다
                res["outputs"] = [{"path": _rel(root, p), "bytes": os.path.getsize(p), "sha256": sha256_of(p)}
                                  for p in built["outputs"] if p.endswith("_fake.json") and os.path.isfile(p)]
                res["notes"] = ["한/글(Hwp.exe)이 %d초 동안 계속 켜져 있어 실행하지 않았다 — 한/글을 모두 닫고 다시 요청한다"
                                % (waiter.max_wait if waiter else 0)]
                res["status"] = "error"
                return res
            rc, out = ran
        finally:
            for p in built["cleanup"]:
                if os.path.exists(p):
                    os.remove(p)
        for src_, dst in built.get("move", []):                  # 작성기가 출력 옆에 쓴 보고·결과 md(문서 글자) → quarantine
            if os.path.isfile(src_) and os.path.getmtime(src_) >= started - 2:
                os.replace(src_, dst)
                built["outputs"].append(dst)
        res["exit_code"] = rc
        res["stdout_tail"] = safe_tail_hwpx(out, plan["op"]) if hwpx else safe_tail(out)
        moved = False
        if hwpx:
            res["exit_meaning"] = {"sdd": SDD_EXIT, "icd": ICD_EXIT}.get(plan["op"], HWPX_EXIT).get(
                rc, "브리지 시간 초과 — 한/글(Hwp.exe)이 남았는지 확인한다" if rc == -9 else "알 수 없는 종료코드")
            if plan["op"] in ("fill", "replace", "insert", "write", "pdf", "merge", "front") and os.path.isfile(plan["out"]):
                res["drm_signature"] = drm_signature(plan["out"])
                ext = os.path.splitext(plan["out"])[1].lower()
                known = known_pdf_signature(plan["out"]) if plan["op"] == "pdf" else known_document_signature(plan["out"], hwpx=True)
                plain_ok = (plan["op"] == "pdf" and plan["args"].get("plaintext") and rc == 0 and known
                            and res["drm_signature"] is not True)          # 사용자가 평문 PDF 를 허용(P-174)
                if plain_ok:
                    res["plaintext_outputs"] = True
                    res["notes"] = ["평문 PDF 다(plaintext 허용 — 사용자 지시). 보호되지 않은 열람용 사본이므로 지우기·반출은 "
                                    "사용자가 판단한다: %s" % _rel(root, plan["out"])]
                elif plan["protection_required"] and res["drm_signature"] is not True:
                    moved = os.path.join(_qdir(root), "%s_plaintext_out%s" % (name_id, ext))
                elif rc != 0 or not known:
                    moved = os.path.join(_qdir(root), "%s_unverified_out%s" % (name_id, ext))
                if moved:
                    os.replace(plan["out"], moved)
            if plan["op"] == "figpack" and os.path.isdir(plan["out_dir"]):
                bad = []                                         # 평문·확인 안 된 꾸러미 파일은 output 에 두지 않는다
                for n in sorted(os.listdir(plan["out_dir"])):
                    p = os.path.join(plan["out_dir"], n)
                    if os.path.isfile(p) and ((plan["protection_required"] and drm_signature(p) is not True)
                                              or not known_document_signature(p, hwpx=True) or n.endswith(".unverified.hwpx")):
                        bad.append(p)
                res["drm_signature"] = all(drm_signature(os.path.join(plan["out_dir"], n)) is True
                                           for n in os.listdir(plan["out_dir"]) if n.endswith(".hwpx"))
                for i, p in enumerate(bad):
                    dst = os.path.join(_qdir(root), "%s_unverified_%d_%s" % (name_id, i, os.path.basename(p)))
                    os.replace(p, dst)
                    built["outputs"].append(dst)
                    moved = moved or dst
        elif plan["op"] in ("protect", "replace", "fill") and os.path.isfile(plan["out"]):
            res["drm_signature"] = drm_signature(plan["out"])
            if (plan["protection_required"] and res["drm_signature"] is not True) or rc != 0 or not known_document_signature(plan["out"]):
                suffix = "plaintext" if plan["protection_required"] and res["drm_signature"] is not True else "unverified"
                moved = os.path.join(_qdir(root), "%s_%s_out%s" % (name_id, suffix, os.path.splitext(plan["out"])[1]))
                os.replace(plan["out"], moved)
        outs = []
        for p in list(dict.fromkeys(built["outputs"] + ([moved] if moved else []))):
            if os.path.isfile(p):
                outs.append({"path": _rel(root, p), "bytes": os.path.getsize(p), "sha256": sha256_of(p)})
        for d in built.get("outputs_dirs", []):
            if os.path.isdir(d):
                for n in sorted(os.listdir(d)):
                    p = os.path.join(d, n)
                    if os.path.isfile(p):
                        outs.append({"path": _rel(root, p), "bytes": os.path.getsize(p), "sha256": sha256_of(p)})
        res["outputs"] = outs
        if moved:
            res["notes"] = ["결과가 보호본이 아니거나(평문 — 반출 금지) 실패한 실행이 남긴 확인 안 된 파일이어서 output 에서 "
                            "quarantine 으로 옮겼다 (24시간 뒤 자동 삭제)"]
            res["status"] = "error"
            return res
        if hwpx and plan["op"] in ("fill", "replace", "insert", "write", "pdf", "merge", "front") and rc == 0 and not os.path.isfile(plan["out"]):
            res["notes"] = ["스크립트는 성공했으나 저장본이 없다"]
            res["status"] = "error"
            return res
        if plan["op"] in ("protect", "replace", "fill") and not hwpx:
            res["drm_signature"] = drm_signature(plan["out"])
            if rc == 0 and (not os.path.isfile(plan["out"]) or (plan["protection_required"] and res["drm_signature"] is not True)):
                res["notes"] = ["스크립트는 성공했으나 서명이 보호본이 아니다 — 평문 사본일 수 있다"]
                res["status"] = "error"
                return res
        if plan["op"] == "render":
            res["plaintext_outputs"] = True
            res["notes"] = ["평문 그림이다 — %s. 분석이 끝나면 purge(quarantine) 또는 현재 프로젝트의 취급 범위대로 정리한다"
                            % ("quarantine 의 %s_render/ (24시간 뒤 자동 삭제)" % name_id
                               if _norm(plan["out_dir"]).startswith(_norm(_qdir(root))) else "지정한 out_dir")]
        res["status"] = "ok" if rc == 0 else "error"
    except Reject as e:
        res["status"] = "rejected"
        res["notes"] = [str(e)]
    except Exception as e:                       # 워커를 죽이지 않는다
        res["status"] = "error"
        res["notes"] = ["내부 오류: %s: %s" % (type(e).__name__, e)]
    finally:
        res["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return res
