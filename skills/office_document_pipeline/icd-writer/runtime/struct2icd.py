#!/usr/bin/env python3
"""C 구조체 → ICD 데이터 요소 표 초안(ICD 작성 규격 T-3·T-10) — icd-writer 스킬 runtime. 멤버 목록·오프셋·크기·비트 위치는 컴파일러가 만든
디버그 정보(DWARF)에서 읽는다 — 소스를 줄 단위로 흉내 내지 않으므로 포인터·한 줄 여러 선언·비트필드·#ifdef·
익명 struct/union·여러 줄 주석이 있어도 컴파일러가 본 그대로다. 소스 주석·묶음 이름만 헤더 글에서 가져온다.

사용(저장소 루트에서):
  python <skills>/icd-writer/runtime/struct2icd.py <헤더.h> <구조체> [<구조체> ...] [-I <폴더>]... [-D 이름[=값]]...
         [--root .] [--format t3|raw] [--expand] [--md <출력.md>] [--json <출력.json>] [--expect-abi x86_64-linux-gnu]
  <구조체> 는 typedef 이름이나 struct·union 태그. --format t3 = ICD 표 T-3 꼴(기본), raw = 분석용(C 형·묶음 칸).
  --expand = 이름 있는 하위 구조체 멤버를 '바깥.안' 으로 펼친다.
준비물: gcc 와 readelf(binutils). 크기·정렬은 그 gcc 의 ABI 값이다 — 정본 측정은 대상과 같은 ABI(MHS: x86_64-linux-gnu)로
  한다. 다른 ABI 면 경고를 내고 결과에 ABI 를 적는다(Windows 는 WSL 이나 대상 장비에서 실행).
끝 코드: 0 성공 · 1 실패(컴파일·구조체 없음·크기 불일치) · 2 사용법.
"""
import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


class Fail(Exception):
    pass


def run(cmd, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    except FileNotFoundError:
        raise Fail("%s 를 찾지 못했다 — gcc·binutils(readelf)가 있는 Linux(대상 ABI)에서 실행한다" % cmd[0])


def read_text(p):
    b = open(p, "rb").read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "replace")


def rel(p, root):
    try:
        return os.path.relpath(os.path.abspath(p), os.path.abspath(root)).replace(os.sep, "/")
    except ValueError:                                     # Windows 에서 드라이브가 다르면
        return os.path.abspath(p).replace(os.sep, "/")


# ---------------------------------------------------------------- 헤더 글: 줄마다 (종류, 코드, 주석)
def scan_lines(text):
    out, in_block = [], False
    for raw in text.replace("\r\n", "\n").split("\n"):
        code, com, i, s = [], [], 0, raw
        while i < len(s):
            if in_block:
                j = s.find("*/", i)
                if j < 0:
                    com.append(s[i:]); i = len(s)
                else:
                    com.append(s[i:j]); i = j + 2; in_block = False
            elif s.startswith("//", i):
                com.append(s[i + 2:]); break
            elif s.startswith("/*", i):
                in_block = True; i += 2
            elif s[i] in "\"'":
                q, j = s[i], i + 1
                while j < len(s) and s[j] != q:
                    j += 2 if s[j] == "\\" else 1
                code.append(s[i:j + 1]); i = j + 1
            else:
                code.append(s[i]); i += 1
        c = " ".join(x.strip(" \t*/") for x in com if x.strip(" \t*/"))
        k = "code" if "".join(code).strip() else ("comment" if c else "blank")
        out.append((k, "".join(code), c))
    return out


def comment_for(lines, ln, name):
    """(멤버 줄 주석, 바로 위 주석 덩어리 [첫 줄, 나머지…]) — 줄 글에 멤버 이름이 없으면 주석을 쓰지 않는다."""
    if not ln or ln > len(lines):
        return "", []
    k, code, c = lines[ln - 1]
    if not re.search(r"\b%s\b" % re.escape(name), code):
        return "", []
    block, j = [], ln - 2
    while j >= 0 and lines[j][0] == "comment":
        block.insert(0, lines[j][2]); j -= 1
    return c, block


# ---------------------------------------------------------------- DWARF(readelf) 읽기
HDR = re.compile(r"^\s*<(\d+)><([0-9a-f]+)>: Abbrev Number: (\d+)(?: \((DW_TAG_\w+)\))?")
ATTR = re.compile(r"^\s*<[0-9a-f]+>\s+(DW_AT_\w+)\s*:\s?(.*)$")


def parse_dwarf(path):
    r = run(["readelf", "--debug-dump=info", "--wide", path])
    if r.returncode:
        raise Fail("readelf 실패: " + r.stderr[-500:])
    dies, stack, cur = {}, [], None
    for line in r.stdout.splitlines():
        m = HDR.match(line)
        if m:
            lvl, off, tag = int(m.group(1)), int(m.group(2), 16), m.group(4)
            if not tag:
                cur = None
                continue
            d = {"off": off, "tag": tag, "lvl": lvl, "a": {}, "kids": []}
            dies[off] = d
            while stack and stack[-1]["lvl"] >= lvl:
                stack.pop()
            if stack:
                stack[-1]["kids"].append(off)
            stack.append(d)
            cur = d
            continue
        m = ATTR.match(line)
        if m and cur is not None:
            cur["a"][m.group(1)] = m.group(2).strip()
    return dies


FORM = re.compile(r"^\([a-z_0-9]+\)\s*")                  # readelf 가 값 앞에 적는 형식 이름 '(data1)'·'(strp)'


def _v(v):
    return FORM.sub("", (v or "").strip(), count=1)


def s_val(v):
    v = _v(v)
    m = re.match(r"^\([^)]*\):\s*(.*)$", v)                # '(indirect string, offset: 0x5): 이름' · '(offset: 0x9): 이름'
    return (m.group(1) if m else v).strip()


def i_val(v, d=None):
    if v is None:
        return d
    v = _v(v)
    m = re.search(r"DW_OP_plus_uconst:\s*(\d+)", v)
    if m:
        return int(m.group(1))
    m = re.match(r"\s*(-?0x[0-9a-fA-F]+|-?\d+)", v)
    return int(m.group(1), 0) if m else d


def ref(v):
    m = re.search(r"<0x([0-9a-f]+)>", v or "")
    return int(m.group(1), 16) if m else None


class Types:
    def __init__(self, dies):
        self.d = dies

    def die(self, off):
        return self.d.get(off)

    def strip(self, off):
        """typedef·const·volatile 을 걷은 DIE."""
        t = self.die(off)
        while t and t["tag"] in ("DW_TAG_typedef", "DW_TAG_const_type", "DW_TAG_volatile_type",
                                 "DW_TAG_restrict_type", "DW_TAG_atomic_type"):
            t = self.die(ref(t["a"].get("DW_AT_type")))
        return t

    def dims(self, t):
        out = []
        for k in t["kids"]:
            s = self.die(k)
            if s["tag"] == "DW_TAG_subrange_type":
                ub, cnt = i_val(s["a"].get("DW_AT_upper_bound")), i_val(s["a"].get("DW_AT_count"))
                out.append(cnt if cnt is not None else (ub + 1 if ub is not None else 0))
        return out

    def size(self, off):
        t = self.die(off)
        if t is None:
            return 0
        if "DW_AT_byte_size" in t["a"]:
            return i_val(t["a"]["DW_AT_byte_size"], 0)
        if t["tag"] == "DW_TAG_array_type":
            n = 1
            for x in self.dims(t):
                n *= x
            return n * self.size(ref(t["a"].get("DW_AT_type")))
        if t["tag"] in ("DW_TAG_typedef", "DW_TAG_const_type", "DW_TAG_volatile_type",
                        "DW_TAG_restrict_type", "DW_TAG_atomic_type"):
            return self.size(ref(t["a"].get("DW_AT_type")))
        return 0

    def cname(self, off):
        t = self.die(off)
        if t is None:
            return "void"
        tag, a = t["tag"], t["a"]
        nm = s_val(a.get("DW_AT_name"))
        if tag in ("DW_TAG_base_type", "DW_TAG_typedef"):
            return nm
        if tag == "DW_TAG_pointer_type":
            return self.cname(ref(a.get("DW_AT_type"))) + "*"
        if tag == "DW_TAG_const_type":
            return "const " + self.cname(ref(a.get("DW_AT_type")))
        if tag == "DW_TAG_volatile_type":
            return "volatile " + self.cname(ref(a.get("DW_AT_type")))
        if tag == "DW_TAG_array_type":
            return self.cname(ref(a.get("DW_AT_type"))) + "".join("[%d]" % x for x in self.dims(t))
        kw = {"DW_TAG_structure_type": "struct", "DW_TAG_union_type": "union", "DW_TAG_enumeration_type": "enum"}.get(tag)
        if kw:
            return "%s %s" % (kw, nm) if nm else "(익명 %s)" % kw
        return nm or tag

    def ltype(self, off):
        """언어 독립 형(ICD 규격 1.3.3 표기 규약)."""
        t = self.die(off)
        if t is None:
            return "void"
        tag, a = t["tag"], t["a"]
        if tag in ("DW_TAG_typedef", "DW_TAG_const_type", "DW_TAG_volatile_type",
                   "DW_TAG_restrict_type", "DW_TAG_atomic_type"):
            return self.ltype(ref(a.get("DW_AT_type")))
        if tag == "DW_TAG_base_type":
            enc, sz, nm = i_val(a.get("DW_AT_encoding"), 0), i_val(a.get("DW_AT_byte_size"), 0), s_val(a.get("DW_AT_name"))
            if enc == 2:
                return "bool"
            if enc == 4:
                return {4: "float32", 8: "float64"}.get(sz, "float(%d B)" % sz)
            if enc in (6, 8) and nm == "char":
                return "char"
            if enc in (5, 6):
                return "int%d" % (sz * 8)
            if enc in (7, 8):
                return "uint%d" % (sz * 8)
            return nm
        if tag == "DW_TAG_pointer_type":
            return "pointer(%d B)" % self.size(off)
        if tag == "DW_TAG_array_type":
            return self.ltype(ref(a.get("DW_AT_type"))) + "".join("[%d]" % x for x in self.dims(t))
        if tag == "DW_TAG_enumeration_type":
            return "enum %s(int%d)" % (s_val(a.get("DW_AT_name")) or "(익명)", self.size(off) * 8)
        return self.cname(off)


def walk(T, sdie, base=0, prefix="", union=False, expand=False):
    """구조체 DIE → 멤버 행들(선언 차례). 익명 struct/union 은 펼친다, --expand 면 이름 있는 하위 구조체도."""
    rows = []
    is_union = sdie["tag"] == "DW_TAG_union_type"
    for k in sdie["kids"]:
        m = T.die(k)
        if m["tag"] != "DW_TAG_member":
            continue
        a = m["a"]
        nm, toff = s_val(a.get("DW_AT_name")), ref(a.get("DW_AT_type"))
        bits = i_val(a.get("DW_AT_bit_size"))
        if "DW_AT_data_bit_offset" in a:
            bitoff = i_val(a["DW_AT_data_bit_offset"])
            off = base + bitoff // 8
        else:
            off = base + (i_val(a.get("DW_AT_data_member_location"), 0) or 0)
            bitoff = None
            if bits is not None and "DW_AT_bit_offset" in a:     # DWARF 2·3 (빅 엔디언 기준 표기) → 리틀 엔디언 비트 위치
                store = i_val(a.get("DW_AT_byte_size"), T.size(toff))
                bitoff = (off - base) * 8 + store * 8 - i_val(a["DW_AT_bit_offset"]) - bits
                off = base + bitoff // 8
        inner = T.strip(toff)
        if not nm and inner and inner["tag"] in ("DW_TAG_structure_type", "DW_TAG_union_type"):
            rows += walk(T, inner, off, prefix, union or is_union, expand)
            continue
        if expand and nm and inner and inner["tag"] in ("DW_TAG_structure_type", "DW_TAG_union_type") and \
                T.die(toff)["tag"] != "DW_TAG_array_type":
            rows += walk(T, inner, off, prefix + nm + ".", union or is_union, expand)
            continue
        rows.append({"name": prefix + (nm or "(이름 없음)"), "leaf": nm, "ctype": T.cname(toff), "type": T.ltype(toff),
                     "offset": off, "size": (T.size(toff) if bits is None else None), "bits": bits,
                     "bit": (bitoff % 8 if bitoff is not None and bits is not None else None),
                     "union": union or is_union, "line": i_val(a.get("DW_AT_decl_line"))})
    return rows


def padding(rows, size):
    cov, pos, gaps = sorted((r["offset"], r["offset"] + (r["size"] if r["size"] is not None else
                                                          -(-((r["bit"] or 0) + r["bits"]) // 8))) for r in rows), 0, []
    for s, e in cov:
        if s > pos:
            gaps.append((pos, s - pos))
        pos = max(pos, e)
    if size > pos:
        gaps.append((pos, size - pos))
    return gaps


# ---------------------------------------------------------------- 측정
def probe(header, names, incs, defs, workdir):
    forms = {}
    for n in names:                                        # typedef 이름인지, struct/union 태그인지
        for form in (n, "struct " + n, "union " + n):
            src = os.path.join(workdir, "f.c")
            open(src, "w", encoding="utf-8").write('#include "%s"\n%s *__s2i_p;\n' % (os.path.abspath(header), form))
            r = run(["gcc", "-fsyntax-only", src] + sum([["-I", i] for i in incs], []) + ["-D" + d for d in defs])
            if r.returncode == 0:
                full = open(src.replace("f.c", "f2.c"), "w", encoding="utf-8")
                full.write('#include "%s"\nint __s2i_t[(int)sizeof(%s)];\n' % (os.path.abspath(header), form)); full.close()
                if run(["gcc", "-fsyntax-only", src.replace("f.c", "f2.c")] + sum([["-I", i] for i in incs], []) +
                       ["-D" + d for d in defs]).returncode == 0:
                    forms[n] = form
                    break
        if n not in forms:
            raise Fail("구조체 '%s' 를 이 헤더에서 쓸 수 없다(이름·include 폴더·-D 확인)" % n)
    c = ['#include <stdio.h>', '#include "%s"' % os.path.abspath(header)]
    for i, n in enumerate(names):
        c.append("%s __s2i_v%d;" % (forms[n], i))
    c.append("int main(void){")
    for i, n in enumerate(names):
        c.append('printf("S%d %%lu %%lu\\n", (unsigned long)sizeof(%s), (unsigned long)_Alignof(%s));' % (i, forms[n], forms[n]))
    c.append("return 0;}")
    src, exe = os.path.join(workdir, "p.c"), os.path.join(workdir, "p.exe" if os.name == "nt" else "p")
    open(src, "w", encoding="utf-8").write("\n".join(c) + "\n")
    r = run(["gcc", "-g", "-O0", "-std=gnu11", "-fno-eliminate-unused-debug-types", "-o", exe, src] +
            sum([["-I", i] for i in incs], []) + ["-D" + d for d in defs])
    if r.returncode:
        raise Fail("gcc 실패:\n" + r.stderr[-3000:])
    out = run([exe]).stdout
    meas = {int(m.group(1)): (int(m.group(2)), int(m.group(3))) for m in re.finditer(r"S(\d+) (\d+) (\d+)", out)}
    return forms, meas, exe


def measure(header, names, incs, defs, expand=False):
    work = tempfile.mkdtemp(prefix="s2i_")
    try:
        forms, meas, exe = probe(header, names, incs, defs, work)
        dies = parse_dwarf(exe)
        T = Types(dies)
        var = {s_val(d["a"].get("DW_AT_name")): d for d in dies.values() if d["tag"] == "DW_TAG_variable"}
        res = []
        for i, n in enumerate(names):
            v = var.get("__s2i_v%d" % i)
            sdie = T.strip(ref(v["a"].get("DW_AT_type"))) if v else None
            if not sdie or sdie["tag"] not in ("DW_TAG_structure_type", "DW_TAG_union_type"):
                raise Fail("디버그 정보에서 '%s' 를 찾지 못했다" % n)
            size, align = meas[i]
            dsz = i_val(sdie["a"].get("DW_AT_byte_size"))
            if dsz != size:
                raise Fail("'%s' 크기 불일치: sizeof %d, 디버그 정보 %s" % (n, size, dsz))
            rows = walk(T, sdie, expand=expand)
            res.append({"struct": n, "form": forms[n], "size": size, "align": align, "line": i_val(sdie["a"].get("DW_AT_decl_line")),
                        "members": rows, "padding": padding(rows, size)})
        return res
    finally:
        shutil.rmtree(work, ignore_errors=True)


def attach_comments(res, header_text):
    lines = scan_lines(header_text)
    for r in res:
        group, gnotes = "", {}
        for m in r["members"]:
            c, block = comment_for(lines, m["line"], m["leaf"] or "")
            if block:
                group = block[0]
                if len(block) > 1:
                    gnotes[group] = " / ".join(block[1:])
            m["comment"], m["group"] = c, group
        r["group_notes"] = gnotes


# ---------------------------------------------------------------- 출력
def cell(x):
    return str(x).replace("|", "/").replace("\n", " ").strip()


def sz_text(m):
    return ("%d bit" % m["bits"]) if m["bits"] is not None else str(m["size"])


def off_text(m):
    return ("%d (비트 %d~%d)" % (m["offset"], m["bit"], m["bit"] + m["bits"] - 1)) if m["bits"] is not None else str(m["offset"])


def to_md(res, meta, fmt):
    L = []
    for r in res:
        pad = ", ".join("%d+%d" % g for g in r["padding"]) or "없음"
        L.append("### %s — %d B (%s:%s, 정렬 %d, 패딩 %s)" % (r["struct"], r["size"], meta["header"], r["line"], r["align"], pad))
        L.append("")
        if fmt == "raw":
            L.append("| # | 묶음 | 필드 | C 형 | 형 | 오프셋 | 크기 | 소스 주석 |")
            L.append("|---|---|---|---|---|---|---|---|")
            for i, m in enumerate(r["members"], 1):
                L.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
                    i, cell(m["group"]), cell(m["name"]), cell(m["ctype"]), cell(m["type"]), off_text(m), sz_text(m),
                    cell(m["comment"] + (" (공용체 멤버)" if m["union"] else ""))))
        else:
            L.append("표: %s 데이터 요소" % r["struct"])
            L.append("| 순번 | 데이터 요소 | 의미 | 형 | 오프셋 | 크기 | 단위 | 범위·허용값 | 정확도·분해능 | 보안 | 비고 |")
            L.append("|---|---|---|---|---|---|---|---|---|---|---|")
            last = None
            for i, m in enumerate(r["members"], 1):
                note = []
                if m["group"] and m["group"] != last:
                    note.append("묶음: " + m["group"])
                    last = m["group"]
                if m["comment"]:
                    note.append("소스 주석: " + m["comment"])
                if m["union"]:
                    note.append("공용체 멤버")
                L.append("| %d | %s | 확인 필요 | %s | %s | %s | 확인 필요 | 확인 필요 | 확인 필요 | 확인 필요 | %s |" % (
                    i, cell(m["name"]), cell(m["type"]), off_text(m), sz_text(m), cell(" · ".join(note)) or "-"))
        if r["group_notes"]:
            L.append("")
            for g, t in r["group_notes"].items():
                L.append("- 묶음 '%s' 주석: %s" % (cell(g), cell(t)))
        L.append("")
    L.append("표: 소스 대조 기록")
    L.append("| 구조체 | 정의 위치 | 헤더 지문 | 실측 크기 | ICD 길이 | 대조 일자 | 결과 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in res:
        L.append("| %s | %s:%s | %s | %d B | 확인 필요 | %s | 확인 필요 |" % (r["struct"], meta["header"], r["line"], meta["sha16"],
                                                                     r["size"], meta["date"]))
    L.append("")
    L.append("- 측정: %s · ABI %s%s" % (meta["gcc"], meta["abi"], ("" if meta["abi_ok"] else " — **대상 ABI(%s)와 다르다: 크기·정렬을 대상에서 다시 잰다**" % meta["expect_abi"])))
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="C 구조체 → ICD 데이터 요소 표(DWARF)")
    ap.add_argument("header")
    ap.add_argument("structs", nargs="+")
    ap.add_argument("-I", dest="incs", action="append", default=[])
    ap.add_argument("-D", dest="defs", action="append", default=[])
    ap.add_argument("--root", default=".")
    ap.add_argument("--format", choices=("t3", "raw"), default="t3")
    ap.add_argument("--expand", action="store_true")
    ap.add_argument("--md")
    ap.add_argument("--json")
    ap.add_argument("--expect-abi", default="x86_64-linux-gnu")
    a = ap.parse_args(argv)
    try:
        if not os.path.isfile(a.header):
            raise Fail("헤더가 없다: %s" % a.header)
        incs = a.incs + [os.path.dirname(os.path.abspath(a.header))]
        res = measure(a.header, a.structs, incs, a.defs, a.expand)
        text = read_text(a.header)
        attach_comments(res, text)
        abi = run(["gcc", "-dumpmachine"]).stdout.strip()
        meta = {"header": rel(a.header, a.root), "sha16": hashlib.sha256(open(a.header, "rb").read()).hexdigest()[:16],
                "date": datetime.date.today().isoformat(), "gcc": run(["gcc", "--version"]).stdout.splitlines()[0],
                "abi": abi, "expect_abi": a.expect_abi, "abi_ok": abi == a.expect_abi or a.expect_abi.lower() == "any"}
        if not meta["abi_ok"]:
            print("주의: 측정 ABI %s ≠ 대상 %s — long·정렬이 다를 수 있다" % (abi, a.expect_abi), file=sys.stderr)
        md = to_md(res, meta, a.format)
        if a.json:
            json.dump({"meta": meta, "structs": res}, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if a.md:
            open(a.md, "w", encoding="utf-8").write(md)
        else:
            print(md, end="")
        return 0
    except Fail as e:
        print("실패: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
