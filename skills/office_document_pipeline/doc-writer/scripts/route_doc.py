#!/usr/bin/env python3
"""문서 수정·작성 요청의 첫 단계 — 파일이 DRM 보호본인지, 이 PC 가 DRM 환경인지 판별해 따를 지침 갈래를 알려 준다.

앱(COM)을 띄우지 않고 파일 머리 바이트와 설치 흔적만 본다. 문서 내용은 읽지 않고 출력하지 않는다.

    python route_doc.py <파일...> [--drm-env auto|docuray|none] [--json]

갈래(route)
  protected  보호 원본(DocuRay 선두 또는 미상 래퍼). 허용 앱 경유(office-drm-bridge 워커)만, 결과도 보호본.
  decrypted  평문 원본 + DRM 환경. 같은 도구를 쓰되, 새 파일은 다시 보호될 수 있어 사용자가 말한 그 파일에 제자리 저장.
  plain      평문 원본 + DRM 없는 환경. 같은 결정론적 도구(명세→문서·지문·대조·감사)를 보호 단계 없이 쓴다.
  new        아직 없는 출력 파일(새 문서 작성). 환경만 본다 — DRM 환경이면 decrypted 와 같은 저장 규칙.
  unknown    읽지 못했거나 판정 불가. 사용자에게 확인한다.

환경 판정(auto): 환경변수 DOC_DRM_ENV(docuray|none)가 있으면 그것, 없으면 Windows 의 DocuRay 설치 폴더
(%ProgramFiles%\\DocuRay, %ProgramFiles(x86)%\\DocuRay). 다른 DRM 제품은 --drm-env 로 알린다.

종료코드: 0 = 판정함(갈래는 출력), 2 = 사용법 오류.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backends", "office-reader", "scripts"))
import probe_format as pf  # noqa: E402  (OOXML·HWPX·OLE2 상세 판정 — 같은 스킬 안)

DOCURAY = b"BMS DocuRay"
PDF = b"%PDF-"
DOC_EXT = {".hwpx", ".hwp", ".docx", ".xlsx", ".pptx", ".doc", ".xls", ".ppt", ".pdf"}

GUIDE = {
    "protected": "office-drm-bridge 워커로만(허용 앱 COM). protection=preserve 로 보호 유지, 판독 결과는 quarantine 평문 → 반영 뒤 purge. "
                 "PDF 는 보호본(평문 열람본은 plaintext:true 로 사용자 판단).",
    "decrypted": "도구는 같다(브리지 write·front·merge·replace·pdf, 지문·감사). 새 이름으로 저장하면 DRM 이 다시 걸릴 수 있다 — "
                 "사용자가 지정한 그 파일에 제자리 저장(백업 먼저). PDF 사본은 plaintext:true. 평문 결과의 반출·삭제는 사용자 판단.",
    "plain": "같은 결정론적 도구를 보호 단계 없이 쓴다 — 판독은 앱 없이 ZIP·XML·python 라이브러리로 직접, "
             "한/글 조판이 필요한 쓰기·PDF 는 한/글이 있는 PC 의 브리지 워커. 새 파일·새 판 이름(r1, r2…) 자유, quarantine·purge 불필요.",
    "new": "새 문서 — 환경 규칙을 따른다: DRM 환경이면 결과가 보호될 수 있음을 알리고 출력 위치를 사용자와 정한다, 아니면 plain 과 같다.",
    "unknown": "판정하지 못했다 — 사용자에게 원본 상태(보호·복호화)를 확인한다.",
}


def drm_env(mode="auto"):
    """('docuray'|'none'|'other', 근거)."""
    if mode in ("docuray", "none", "other"):
        return mode, "--drm-env"
    env = os.environ.get("DOC_DRM_ENV", "").strip().lower()
    if env in ("docuray", "none", "other"):
        return env, "DOC_DRM_ENV"
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(var)
        if base and os.path.isdir(os.path.join(base, "DocuRay")):
            return "docuray", "%s\\DocuRay" % var
    return "none", "설치 흔적 없음"


def head_kind(path):
    """파일 머리 → (kind, detail). kind: docuray·plain_zip·plain_ole2·plain_pdf·other_wrapper·missing·unreadable·empty."""
    if not os.path.exists(path):
        return "missing", "파일 없음"
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError as e:
        return "unreadable", str(e)
    if not head:
        return "empty", "빈 파일"
    if head.startswith(DOCURAY):
        return "docuray", "DocuRay 보호 컨테이너"
    if head.startswith(pf.ZIP):
        return "plain_zip", pf._probe_zip(path)[1]
    if head.startswith(pf.OLE2):
        verdict, detail, _ = pf._probe_ole2(path)
        return ("other_wrapper" if verdict == "ole2_encrypted" else "plain_ole2"), detail
    if head.startswith(PDF):
        return "plain_pdf", "PDF"
    sig = "".join(chr(b) if 32 <= b < 127 else "." for b in head[:12])
    return "other_wrapper", "미상 머리 %r — 다른 DRM 래퍼일 수 있다" % sig


def route(path, env):
    kind, detail = head_kind(path)
    if kind == "missing":
        r = "new"
    elif kind in ("docuray", "other_wrapper"):
        r = "protected"
    elif kind.startswith("plain_"):
        r = "decrypted" if env != "none" else "plain"
    else:
        r = "unknown"
    return {"path": path, "head": kind, "detail": detail, "route": r, "guide": GUIDE[r]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="문서 DRM 판별과 지침 갈래")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--drm-env", default="auto", choices=("auto", "docuray", "none", "other"))
    ap.add_argument("--json", action="store_true", help="JSON 한 덩어리로 출력")
    a = ap.parse_args(argv)
    env, why = drm_env(a.drm_env)
    rows = [route(p, env) for p in a.paths]
    if a.json:
        print(json.dumps({"drm_env": env, "drm_env_basis": why, "files": rows}, ensure_ascii=False, indent=1))
        return 0
    print("DRM 환경: %s (%s)" % (env, why))
    for r in rows:
        ext = os.path.splitext(r["path"])[1].lower()
        print(r["path"])
        print("  갈래 : %s   (머리 %s — %s)%s" % (r["route"], r["head"], r["detail"],
                                                 "" if ext in DOC_EXT or r["route"] == "new" else "  * 문서 확장자가 아님"))
        print("  지침 : %s" % r["guide"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
