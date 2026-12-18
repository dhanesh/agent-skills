"""Design tool (not shipped): exact-once spec edits that surface stale criteria.

Reviews 23, 25, 26 and 28 each found a criterion left stale by a rule change. `Editor.R(old,
new)` replaces exactly one occurrence, then prints every acceptance-criterion clause that
shares a backticked token with `old` but is not part of the edit, so the editor reads each
one before committing. Usage from a script:
    from spec_edit import Editor; e = Editor(path); e.R(old, new); ...; e.save()
"""
import re


class Editor:
    def __init__(self, path):
        self.path, self.s, self.touched = path, open(path).read(), []

    def R(self, old, new):
        n = self.s.count(old)
        assert n == 1, (n, old[:90])
        self.s = self.s.replace(old, new)
        self.touched.append((old, new))

    def related(self):
        # criteria and requirement bodies both (diff review 44 #7: a stale rule sentence in
        # the Requirements section was missed when only criteria were scanned)
        crit = ""
        for sec in ("Requirements", "Acceptance criteria"):
            m = re.search(r"^## %s\n(.*?)(?=^## )" % sec, self.s, re.M | re.S)
            crit += (m.group(1) if m else "") + "\n"
        clauses = [c.strip() for line in crit.split("\n") for c in re.split(r";|(?<=\.) ", line) if c.strip()]
        out = []
        for old, new in self.touched:
            # a short plain word (`test`, `DONE`) matches most of the spec and hides the signal
            toks = {t for t in re.findall(r"`([^`]{3,})`", old) if len(t) >= 6 or re.search(r"[-_ .:]", t)}
            for c in clauses:
                if c in new or c in old:
                    continue
                hit = sorted(t for t in toks if t in c)
                if hit:
                    out.append((hit, c[:160]))
        return out

    def save(self):
        open(self.path, "w").write(self.s)
        seen = set()
        for hit, c in self.related():
            if c not in seen:
                seen.add(c)
                print("RELATED-CRITERION %s :: %s" % (",".join(hit), c))


if __name__ == "__main__":  # self-test: a stale criterion that shares a token is surfaced
    import os, tempfile
    d = tempfile.mkdtemp(); p = os.path.join(d, "s.md")
    open(p, "w").write("## Requirements\n- R1: a dead run prints `WAIT:` for ever.\n## Acceptance criteria\n- R1: a dead run prints `WAIT:`; a live run passes.\n## End\n")
    e = Editor(p); e.R("a dead run prints `WAIT:` for ever.", "a dead run is lost.")
    hits = e.related()
    ok = any("WAIT:" in h for h, _ in hits)
    print("SPEC_EDIT_SELFTEST:", "PASS" if ok else "FAIL"); raise SystemExit(0 if ok else 1)
