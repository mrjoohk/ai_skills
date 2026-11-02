"""Template presets shared by generation, insertion and validation."""
import hashlib
import json
from pathlib import Path
import re

DEFAULT_ID = "technical-report"
# 쪽 배치 규칙(P-066·P-068, drmHWP D-069) — 프로파일 "layout" 또는 명세 json "layout" 으로 켠다. 모두 기본 꺼짐.
#   section_gap            내용이 있는 절 뒤 다음 제목 앞에 본문 스타일 빈 문단 한 줄(제목 바로 뒤 제목 앞에는 없음)
#   table_float            표를 글자처럼 취급하지 않고(쪽 경계에서 나뉘게) 자리 차지·문단 기준 가운데·글과 함께 움직임,
#                          쪽 경계 '셀 단위로 나눔'·'제목 줄 자동 반복'
#   table_header_row       모든 표 1행 칸을 제목 셀로(제목 줄 자동 반복이 듣게)
#   table_caption_required 모든 표에 '표: 캡션' 줄 — 없으면 명세 오류
#   figure_heading_keep    그림 바로 앞 제목 문단에 '다음 문단과 함께'(제목이 앞 쪽 끝에 홀로 남지 않게)
#   object_gap             표·그림 뒤 다음 내용 앞에 빈 줄 한 줄(P-074 — 배치 표는 표가 든 문단 줄이 그 빈 줄이라 빈 문단을 넣지 않는다)
#   table_keep             표 바로 앞 문단(본문 하나면 그 앞 제목까지)에 '다음 문단과 함께' — 한 쪽에 드는 짧은 표는 나누지 않는
#                          글자처럼 취급 표로 써서 앞 문단과 함께 다음 쪽으로 넘어가게(P-074 PoC N1·N2: 배치 표는 나누지 않아도
#                          뒤 문단이 앞질러 앞 쪽에 남는다). 긴 표만 배치 표(셀 단위로 나눔)
LAYOUT_KEYS = ("section_gap", "table_float", "table_header_row", "table_caption_required", "figure_heading_keep",
               "object_gap", "table_keep")


def profile_path(profile=None, root=None):
    if profile and (str(profile).endswith(".json") or Path(profile).is_absolute()):
        path = Path(profile)
        return path if path.is_absolute() else Path(root or Path.cwd()) / path
    name = profile or DEFAULT_ID
    if not re.fullmatch(r"[a-z0-9-]+", str(name)):
        raise ValueError("Invalid template profile: " + str(name))
    here = Path(__file__).resolve().parent
    candidates = [
        Path(root or here.parents[1]) / "document_templates" / name / "profile.json",
        here.parents[1] / "document_templates" / name / "profile.json",
        here.parent / "templates" / name / "profile.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("Template profile not installed: " + str(name))


def load_profile(profile=None, root=None):
    path = profile_path(profile, root).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not re.fullmatch(r"[a-z0-9-]+", str(data.get("id", ""))):
        raise ValueError("Template profile needs a safe id")
    styles = data.get("styles")
    required = {"heading", "para", "item", "need", "caption", "th", "td", "anchor", "figure"}
    if not isinstance(styles, dict) or not required <= styles.keys():
        raise ValueError("Template profile is missing style roles")
    if not all(isinstance(value, str) and value for value in styles.values()):
        raise ValueError("Template styles must be nonempty strings")
    heading_pattern(styles)
    check_layout(data.get("layout"), "profile " + str(data["id"]))
    data["_path"] = str(path)
    return data


def check_layout(layout, where="layout"):
    """쪽 배치 칸 검사 — {이름: true|false} 만, 이름은 LAYOUT_KEYS. 틀리면 ValueError."""
    if layout is None:
        return {}
    if not isinstance(layout, dict):
        raise ValueError("%s: layout must be an object {name: true|false}" % where)
    bad = sorted(k for k in layout if k not in LAYOUT_KEYS)
    if bad:
        raise ValueError("%s: unknown layout keys %s (allowed %s)" % (where, bad, list(LAYOUT_KEYS)))
    if not all(isinstance(v, bool) for v in layout.values()):
        raise ValueError("%s: layout values must be true or false" % where)
    return dict(layout)


def layout_of(data):
    """프로파일(dict | None) → 쪽 배치 {이름: bool} (빠진 칸은 False)."""
    got = check_layout((data or {}).get("layout"), "profile " + str((data or {}).get("id")))
    return {k: bool(got.get(k, False)) for k in LAYOUT_KEYS}


def profile_for_template(path, root=None, skipped=None):
    """템플릿 파일 해시(template_sha256)가 같은 설치 프로파일 — 프로젝트 document_templates/* 먼저, 그다음 스킬 templates/*.
    명세에 profile 이 없을 때 그 템플릿의 스타일·쪽 배치를 정한다. 읽지 못한 profile.json 은 skipped(목록)에 남긴다 — 그 파일이
    이 템플릿의 프로파일이면 쪽 배치가 꺼진 채 쓰이므로 작성기가 경고한다. → 프로파일 dict 또는 None."""
    try:
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None
    here = Path(__file__).resolve().parent
    for d in (Path(root or here.parents[1]) / "document_templates", here.parent / "templates"):
        for pj in sorted(d.glob("*/profile.json")):
            try:
                raw = json.loads(pj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                if skipped is not None:
                    skipped.append(str(pj))
                continue                                       # 읽지 못하는 파일은 건너뛴다(작성기가 경고)
            if isinstance(raw, dict) and raw.get("template_sha256") == digest:
                return load_profile(str(pj.resolve()), root)   # 해시가 같은데 틀린 프로파일은 오류(조용히 끄지 않는다)
    return None


def resolve_styles(profile=None, overrides=None, root=None):
    styles = dict(load_profile(profile, root)["styles"])
    styles.update(overrides or {})
    if not all(isinstance(value, str) and value for value in styles.values()):
        raise ValueError("Template styles must be nonempty strings")
    heading_pattern(styles)
    return styles


def heading_pattern(styles):
    template = styles["heading"]
    if template.count("{level}") != 1:
        raise ValueError("Heading style must contain one {level} placeholder")
    # Other replacement fields are not supported by the heading-level contract.
    template.format(level=1)
    return re.compile("^" + re.escape(template).replace(re.escape("{level}"), "([1-7])") + "$")


def heading_level(style, styles):
    match = heading_pattern(styles).fullmatch(style or "")
    return int(match.group(1)) if match else None
