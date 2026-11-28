#!/usr/bin/env python3
"""Run content specifications through a synthetic COM model without starting HWP.

Usage: python tools/doc-writer/fake_write.py <spec.md> <report.json> [--dummy]
The selected profile binds template and model by SHA-256. Unknown or changed
templates produce template_modeled=false. All document writes stay in a temporary
directory. This checks authoring logic, not HWP application or layout compatibility.
--sum-negative-control is a legacy numbering stress-fixture option used in tests.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path, PureWindowsPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _paths import project_root  # noqa: E402
ROOT = project_root(HERE)
T = HERE / "tests"
MARK = "doc-writer/fake_write"                                 # 결과 JSON 표지 — 지난 가짜 쓰기 결과만 덮는다(검토 D7-②-01)
sys.path.insert(0, str(T))
sys.path.insert(0, str(HERE))
_FAKES = HERE.parent / "backends" / "hwp" / "tests"     # 가짜 한/글 — 스킬 안이 있으면 그것만
sys.path.insert(0, str(_FAKES if _FAKES.is_dir() else ROOT / "tools" / "hwpx-drm" / "tests"))
import write_doc as wd                      # noqa: E402
import hwp_session as hs                    # noqa: E402
import hwpx_api as api                      # noqa: E402
import table_style as ts                    # noqa: E402
import template_model
from fake_hwp import FakeHwp, make_env, DECL16   # noqa: E402


def template(profile=None):
    """Load the selected profile's simulation model; never open the document in COM."""
    data = wd.profiles.load_profile(profile, ROOT)
    return (Path(data["_path"]).parent / data["model_hwpml"]).read_text(encoding="utf-8")


def profile_for_template(path):
    """명세에 profile 이 없을 때 — 템플릿 파일 해시(template_sha256)가 같은 설치 프로파일(프로젝트 document_templates/* 먼저, 그다음
    스킬 templates/*)을 흉내 모형으로 고른다. 프로젝트 고유·보호 템플릿도 그 프로젝트가 모형을 두면 가짜 쓰기가 같은 표지 키로 돈다.
    → 프로파일 dict 또는 None."""
    try:
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None
    for d in (ROOT / "document_templates", HERE.parent / "templates"):
        for pj in sorted(d.glob("*/profile.json")):
            try:
                data = wd.profiles.load_profile(str(pj.resolve()), ROOT)
            except (OSError, ValueError, KeyError, TypeError):
                continue                                       # 다른 꼴의 프로파일(sdd-uml 등)은 건너뛴다
            if data.get("template_sha256") == digest and data.get("model_hwpml"):
                return data
    return None


COMMON = "document_templates/technical-report/template.package.zip"
PARASHAPE_RX = re.compile(r'<P\b[^>]*?\bParaShape="(\d+)"')


class PathRefused(Exception):
    """명세 경로가 저장소 밖을 가리킬 수 있다 — 가짜 쓰기는 임시 폴더 밖에 쓰지 않는다(검토 P-051 D2-②-01)."""


def inside(tmp, p):
    """명세 경로 p → 임시 폴더 tmp 안 경로. 절대 경로·드라이브·'..'(wd.outside) 이거나 풀어 보니 tmp 밖이면 PathRefused."""
    q = (tmp / p).resolve()
    if wd.outside(p) or tmp.resolve() not in q.parents:
        raise PathRefused(p)
    return q


class Extra(FakeHwp):
    """실측 P-027(F-100): 표를 만들면 한/글이 표 문단 뒤에 빈 문단을 하나 더 둔다 — 작성기는 거기에 다음 항목을 쓴다."""
    def GetHeadingString(self):
        """FakeHwp.GetHeadingString 과 같은 셈(개요 문단을 문서 처음부터 수준별로, '1.2.1.' 꼴) — 문서를 한 번만 훑어 쓴 HWPML 이
        바뀔 때까지 둔다(FakeHwp 판은 문단마다 문서를 다시 훑어 SUM 크기에서 느리다)."""
        if getattr(self, "_hs_doc", None) is not self.hwpml:
            shapes = {k: self._head_attrs(v) for k, v in self._head_items(self.hwpml, "PARASHAPE").items()}
            count, nums = [0] * 7, []
            for s_, _ in self._top_paras():
                ps = PARASHAPE_RX.match(self.hwpml, s_)
                a = shapes.get(ps.group(1) if ps else "0") or {}
                if a.get("HeadingType") != "Outline":
                    nums.append("")
                    continue
                lvl = int(a.get("Level", "0"))
                count[lvl] += 1
                count[lvl + 1:] = [0] * (6 - lvl)
                nums.append(".".join(str(n) for n in count[:lvl + 1]) + ".")
            self._hs_doc, self._hs_nums = self.hwpml, nums
        return self._hs_nums[self.caret] if self.caret < len(self._hs_nums) else ""

    def _table_create(self, rows, cols):
        ok = FakeHwp._table_create(self, rows, cols)
        a = self._para_el(self.cell["para"])
        e = self._top_paras()[self.cell["para"]][1]
        self.hwpml = self.hwpml[:e] + '<P ParaShape="%s" Style="%s"><TEXT CharShape="0"/></P>' % (
            a.get("ParaShape", "0"), a.get("Style", "0")) + self.hwpml[e:]
        return ok


PLACEHOLDER_PIC = '<PICTURE><SHAPEOBJECT NumberingType="Figure"/></PICTURE>'


def free_cover(x):
    """흉내 모델의 표지 칸(첫 표, 1×1) 자리 표시 그림(크기 없음 — 앞부분 개체가 그림 번호에 세어지는 것을 흉내)을 같은 문단의 표
    앞으로 옮긴다: 실제 템플릿 표지 칸은 비어 있어 cover_picture 를 받는데 모델 칸은 차 있어 관문이 늘 막는다(번호 셈은 그대로). 자리
    표시가 아닌 그림(크기 있음)이나 다른 꼴이면 그대로 — 작성기가 실제 쓰기와 같이 거절한다."""
    i = x.find("<TABLE")
    j = x.find("</TABLE>", i)
    if i < 0 or j < 0:
        return x
    tbl = x[i:j]
    if not re.match(r'<TABLE\b(?=[^>]*\bColCount="1")(?=[^>]*\bRowCount="1")', tbl) or tbl.count(PLACEHOLDER_PIC) != 1:
        return x
    return x[:i] + PLACEHOLDER_PIC + tbl.replace(PLACEHOLDER_PIC, "") + x[j:]


def want_newnums(blocks, pics, float_tables=False):
    """명세 블록 → 작성기가 넣어야 할 새 번호 [[개체 태그, [[종류, 번호]]]] — 작성기 plan 과 따로 같은 규칙을 센다: 첫 그림(그림
    넣기일 때) 그림 1 · 첫 캡션 표 표 1 · 캡션 없는 표 뒤 첫 캡션 표 그 명세 번호. float_tables(layout.table_float): 배치 표에는
    표 새 번호를 넣지 않는다(drmHWP P-071 실측 F-322 — 표 뒤에 놓여 다음 표 번호를 되돌림)."""
    out, nt, after_plain, fig, nf, after_cpic = [], 0, True, False, 0, False
    for b in blocks[1:]:
        if b["kind"] == "table" and pics and any(wd.cell_pic(ln) for row in b["rows"] for c in row for ln in c.split("\n")):
            after_cpic = True                  # 칸 그림이 든 표 뒤 첫 그림 — 그 명세 번호(P-114)
        if b["kind"] == "figure":
            nf += 1
        if b["kind"] == "table" and float_tables:
            continue
        if b["kind"] == "table" and b["caption"]:
            nt += 1
            if after_plain:
                out.append(["TABLE", [["Table", str(nt)]]])
            after_plain = False
        elif b["kind"] == "table":
            after_plain = True
        elif b["kind"] == "figure" and pics and (not fig or after_cpic):
            fig, after_cpic = True, False
            out.append(["PICTURE", [["Figure", str(nf)]]])
        elif b["kind"] == "figure":
            after_cpic = False
    return out


def caption_numbers(caps):
    nums = {"TABLE": [], "PICTURE": []}
    for c in caps:
        m = re.match(r"(표|그림) (\d+) ", c["text"] or "")
        if m:
            nums[c["tag"]].append(int(m.group(2)))
    return nums


def run(spec_path, dummy=False, sum_negative=False):
    """명세 파일 → 판정 dict(out["all_ok"]). 쓰기는 임시 폴더(작성기 ROOT 를 잠시 바꿈) — 저장소는 건드리지 않는다. 명세 경로가
    저장소 밖을 가리킬 수 있으면 아무것도 쓰기 전에 PathRefused."""
    spec = Path(spec_path).read_text(encoding="utf-8-sig")
    meta, blocks = wd.parse_spec(spec)
    figs = [b for b in blocks if b["kind"] == "figure"]
    cfigs = [{"source": pic[0]} for b in blocks if b["kind"] == "table" for row in b["rows"] for c in row
             for ln in c.split("\n") for pic in [wd.cell_pic(ln)] if pic]          # 칸 그림(P-114) — 흉내 파일만(판정 셈 밖)
    profile = wd.profiles.load_profile(meta.get("profile"), ROOT)
    template_source = ROOT / PureWindowsPath(meta["template"]).as_posix()
    auto = None if meta.get("profile") or wd.outside(meta["template"]) else profile_for_template(template_source)
    if auto and auto["_path"] != profile["_path"]:
        profile = auto
    else:
        auto = None
    profile_dir = Path(profile["_path"]).parent
    modeled = (not wd.outside(meta["template"]) and template_source.is_file()
               and hashlib.sha256(template_source.read_bytes()).hexdigest() == profile.get("template_sha256")
               and hashlib.sha256((profile_dir / profile["model_hwpml"]).read_bytes()).hexdigest() == profile.get("model_sha256"))
    styles = wd.profiles.resolve_styles(meta.get("profile") or (profile["_path"] if auto else None), meta.get("styles"), ROOT)
    modeled = modeled and styles == profile["styles"]
    model_check = (template_model.compare_model(template_source, profile_dir / profile["model_hwpml"])
                   if modeled else {"passed": False, "reason": "Template/model hash binding or style mapping differs"})
    modeled = modeled and model_check["passed"]
    tmp = Path(tempfile.mkdtemp())
    old_root = wd.ROOT
    try:
        paths = [meta["template"], meta["out"]] + ([meta["table_style"]] if meta.get("table_style") else []) \
            + [b["source"] for b in figs + cfigs if b["source"]]
        cover = (meta.get("cover_picture") or {}).get("file")   # 표지 그림(머리 — 본문 그림과 같게 흉내 파일로, P-175)
        paths += [cover] if cover else []
        for p_ in paths:                       # 먼저 모두 본다 — 하나라도 밖이면 아무것도 쓰지 않는다
            inside(tmp, p_)
        tpl = inside(tmp, meta["template"])
        tpl.parent.mkdir(parents=True, exist_ok=True)
        tpl.write_bytes(b"BMS DocuRay\x03\x01" + b"\x00" * 40)
        if meta.get("table_style"):
            q = inside(tmp, meta["table_style"])
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / meta["table_style"], q)
        dummies = []
        for b in figs + cfigs:                 # 저장소에 있는 그림만 흉내 파일로(--dummy 면 .png 출처 모두) — 없는 출처는 자리 표시
            if b["source"] and ((ROOT / b["source"]).is_file() or (dummy and b["source"].lower().endswith(".png"))):
                q = inside(tmp, b["source"])
                q.parent.mkdir(parents=True, exist_ok=True)
                q.write_bytes(b"\x89PNG")
                dummies.append(b["source"])
        if cover and (ROOT / cover).is_file():  # 저장소에 없으면 만들지 않는다 — 작성기가 실제 쓰기와 같은 명세 오류를 낸다
            q = inside(tmp, cover)
            q.parent.mkdir(parents=True, exist_ok=True)
            q.write_bytes(b"\x89PNG")
        # Copy only the selected preset; the simulation never mutates source resources.
        profile_target = tmp / "document_templates" / profile["id"]
        shutil.copytree(profile_dir, profile_target, dirs_exist_ok=True)
        sim_meta = dict(meta, profile=str(profile_target / "profile.json"))
        wd.ROOT = tmp
        out = {"spec": Path(spec_path).as_posix(), "dummy_all_png": dummy, "figure_files": len(dummies),
               "sum_negative_control": sum_negative, "model_check": model_check,
               "checks": {"spec": {"template_modeled": modeled}}}   # '\\' 꼴도(D2F-N03)
        if auto:
            tpl_hwpml = (profile_dir / profile["model_hwpml"]).read_text(encoding="utf-8")
            out["profile_auto"] = profile["id"]
        else:
            tpl_hwpml = template() if not meta.get("profile") or meta.get("profile") == "technical-report" else template(meta["profile"])
        if cover:
            tpl_hwpml = free_cover(tpl_hwpml)
        modes = ((True, "ok"), (False, "ok"), (True, "ignore"))
        for pics, mode in modes:
            f = Extra(docs={tpl.name: tpl_hwpml})
            f.newnum_mode = mode
            f.strict_block = True                  # 셀 블록을 풀지 않고 글자·칸 이동하면 오류(Cancel 확인)
            d, p, k, _ = make_env(f)
            t0 = time.time()
            with api.HwpxSession(session=hs.HwpSession(dispatch=d, pids=p, killer=k, sleep=lambda t: None)) as s:
                r = wd.write(s, sim_meta, blocks, log=lambda m: None, force=True, pictures=pics)
                last = s.last_hwpml                   # 쓴 뒤 대조에 쓴 HWPML(저장을 거절해도 남는다)
            x = f.docs.get(Path(meta["out"]).name) if r["ok"] else last
            m = wd.hp.parse(x)
            broot = r["body_root"]   # 흉내 템플릿: 앞 구역 문단 수 = 본문 첫 장 제목 루트 번호
            caps = wd.written_captions(x, broot)
            nums = caption_numbers(caps)
            _, _, elems = ts.load(x)
            margins = [[ts.hp._int(t_.find("INSIDEMARGIN").get(k_)) for k_ in ("Left", "Right", "Top", "Bottom")]
                       for tid, t_, _ in elems if tid.count(".") == 1 and int(tid.split(".")[0][1:]) == len(m["stats"]["section_paras"]) - 1]
            planned = [t_["inside_margin"] for t_ in (r.get("table_style") or {}).get("tables", [])]
            refs = sorted({(kind, int(n)) for b in wd.top_paras(m) for kind, n in re.findall(r"(그림|표) (\d+)", b["text"])})
            plain_fig = [b["text"] for b in wd.top_paras(m) if b.get("style") == styles["caption"]]
            have = ({("표", n) for n in nums["TABLE"]} | {("그림", n) for n in nums["PICTURE"]}
                    | {("그림", int(re.match(r"그림 (\d+) ", t_).group(1))) for t_ in plain_fig if re.match(r"그림 (\d+) ", t_)})
            key = "pictures=%s" % pics if mode == "ok" else "newnum_ignored"
            out[key] = {"ok": r["ok"], "error": r.get("error"), "plan": r["plan"], "warnings": r["warnings"],
                        "captions_check": r["check"]["captions"], "needs": len(r["needs"]), "sec": round(time.time() - t0, 1),
                        "caption_numbers": nums, "refs_in_text": len(refs), "refs_missing": [list(x_) for x_ in refs if x_ not in have],
                        "inside_margins": margins, "planned_margins": planned, "text_check": r.get("text_check"),
                        "newnum_written": [[c["tag"], c["newnum"]] for c in caps if c["newnum"]], "page": r["check"].get("page"),
                        "headings": r["check"].get("headings")}
            want_fig = list(range(1, len(figs) + 1)) if pics else []    # 명세 그림 블록에서 센다(작성기 plan 이 아니라 — D2-③-01)
            want_tab = list(range(1, sum(1 for b in blocks if b["kind"] == "table" and b["caption"]) + 1))
            in_order = nums["TABLE"] == want_tab and nums["PICTURE"] == want_fig
            if mode == "ignore":
                c = {"fail_closed": r["ok"] is False or (in_order and not r["check"]["captions"]["mismatch"])}
                if sum_negative:                   # SUM 꼴 전용 기대(17.sum_step7 [W2] 실측과 같은 꼴)
                    bad = r["check"]["captions"]["mismatch"]
                    c.update({"refused": r["ok"] is False,
                              "places_eq_pictures": "표·그림 캡션이 명세와 다르다(%d곳)" % len(figs) in (r.get("error") or ""),
                              "pictures_plus_one": nums["PICTURE"] == [n + 1 for n in want_fig],
                              "tables_right": nums["TABLE"] == want_tab,
                              "first_mismatch_like_step7": bool(bad) and bad[0]["want"].replace("그림 1 ", "그림 2 ", 1) == bad[0]["got"]})
                out["checks"][key] = c
                continue
            want_nn = want_newnums(blocks, pics, bool((r.get("layout") or {}).get("table_float")))
            out["checks"][key] = {
                "ok": r["ok"] is True,
                "no_warnings": not r["warnings"],
                "captions_clean": not r["check"]["captions"]["mismatch"] and not r["check"]["captions"]["warn"],
                "captions_written_eq_plan": r["check"]["captions"]["written"] == r["plan"]["captions"],
                "sides": all(c_["side"] == ("Top" if c_["tag"] == "TABLE" else "Bottom") for c_ in caps if c_["text"]),
                "numbers_in_order": in_order,
                "plan_pictures_eq_spec": r["plan"]["pictures"] == len(want_fig),
                "plain_figure_captions": len(plain_fig) == (0 if pics else len(figs)),
                "refs_resolved": not out[key]["refs_missing"],
                "margins_half_char": margins == planned and all(mg[2:] == [500, 500] for mg in margins),
                "newnum_as_planned": sorted(out[key]["newnum_written"]) == sorted(want_nn)
                                     and r["check"]["captions"]["newnum"] == r["check"]["captions"]["newnum_inserted"]
                                     == len(want_nn) == r["plan"]["newnums"],
                "page_kept": r["check"]["page"] == {"body_first": [1, 1], "reads": [[1, 1], [1, 1]]},
                "text_checks_clean": r.get("text_check") is not None and not wd.text_check_problems(r["text_check"]),
            }
            o = tmp / meta["out"]
            if o.exists():
                o.unlink()
        out["all_ok"] = all(v for c in out["checks"].values() for v in c.values())
        return out
    finally:
        wd.ROOT = old_root
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    global ROOT
    from _console import configure_console
    configure_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec")
    parser.add_argument("report")
    parser.add_argument("--project-root", help="작업 프로젝트(기본: AI_PROJECT_ROOT 또는 실행 프로젝트)")
    parser.add_argument("--dummy", action="store_true")
    parser.add_argument("--sum-negative-control", action="store_true")
    try:
        opt = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code
    if opt.project_root:
        ROOT = project_root(HERE, explicit=opt.project_root)
        wd.ROOT = ROOT
    args = [str(ROOT / opt.spec), str(ROOT / opt.report)]
    flags = {name for name, on in (("--dummy", opt.dummy), ("--sum-negative-control", opt.sum_negative_control)) if on}
    res = Path(args[1])

    def dump(o):
        res.write_text(json.dumps(dict({"tool": MARK}, **o), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if res.exists():                                           # 덮는 것은 지난 가짜 쓰기 결과(표지 tool)뿐 — 명세·템플릿·표 서식·
        try:                                                   # 실측 판정 JSON 을 결과 자리로 준 오타가 그 파일을 지우지 않게
            old = json.loads(res.read_text(encoding="utf-8-sig"))   # (검토 D5-②-08·D6-②-01·D7-②-01, BOM 은 메모장 저장 — D6F-N02)
        except (OSError, ValueError):                          # 폴더·글자가 아닌 파일·JSON 아님
            old = None
        if not (isinstance(old, dict) and old.get("tool") == MARK):
            print("결과 자리에 가짜 쓰기 결과가 아닌 것이 있다 — 덮지 않는다(다른 경로를 준다): %s" % args[1])
            return 2
    try:                                                       # 지난 실행의 all_ok true 가 남지 않게 먼저 덮는다(검토 D4-②-03)
        dump({"spec": Path(args[0]).as_posix(), "all_ok": False, "error": "실행 중 — 이 줄이 남았으면 가짜 쓰기가 끝나지 않았다"})
    except OSError as e:                                       # 결과 자리를 못 쓴다(폴더 없음 등) — 끝 코드 2(D5-③-06)
        print("결과 JSON 을 쓰지 못했다: %s" % e)
        return 2
    try:
        out = run(args[0], dummy="--dummy" in flags, sum_negative="--sum-negative-control" in flags)
    except (PathRefused, OSError, UnicodeDecodeError, hs.HwpError) as e:
        # 아무것도 쓰지 않았다 — 결과 JSON 은 남긴다(종료코드 2 = 명세 쪽: 경로·명세 오류·키 값 안 키·출력이 템플릿·없는 파일·
        # UTF-8 아님 — 작성기 종료코드 2 와 같은 갈래 hs.HwpError code 2, D5-②-04). 명세 쪽이 아닌 흉내 오류는 그대로 올린다
        if isinstance(e, hs.HwpError) and e.code != 2:
            raise
        out = {"spec": Path(args[0]).as_posix(), "all_ok": False}
        if isinstance(e, PathRefused):
            out.update(refused_path=str(e), error="명세 경로가 저장소 밖을 가리킬 수 있다(절대 경로·드라이브·'..') — 가짜 쓰기는 "
                                                  "저장소 안 상대 경로만: %s" % e)
        elif isinstance(e, wd.SpecError):
            out["error"] = "명세 오류: %s" % e
        else:
            out["error"] = "명세 오류(%s): %s" % (type(e).__name__, e)
        dump(out)
        print(out["error"])
        return 2
    dump(out)
    print("all_ok", out["all_ok"], json.dumps(out["checks"], ensure_ascii=False))
    return 0 if out["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
