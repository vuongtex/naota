"""Tests for brain_index.py through its public surface; test names carry the mo-ta.md codes."""
import math, os, re, shutil, statistics, subprocess, sys, tempfile, threading, time, traceback
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import _paths  # puts server/ on sys.path
import brain_index as bi

ROOM = _paths.SERVER
CADENCE = 30   # the caller's timer, used only to move the fake clock


EN, VI = (lambda vi, en: en), (lambda vi, en: vi)   # two owners, two languages


def render(data, group="Chung", pick=EN):
    return bi.render(data, group, pick=pick)


def inv(**kinds):
    return {**{kind: [] for kind in bi.KINDS}, **kinds}


def section(text, title):
    return text.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0].strip().splitlines()


class World:
    """A brains folder on disk plus fake caller services."""

    def __init__(self, tmp, names=("Tiệm Hoa",)):
        self.root = Path(tmp) / "brains"
        self.root.mkdir(parents=True)
        self.data, self.calls, self.writes, self.extra, self.asked, self.t, self.mark = {}, [], [], [], [], 0.0, ""
        self.run, self.file_pick = lambda **kw: "report", EN
        for name in names:
            self.add(name)
        self.unit = bi.BrainIndex(inventory=self.inventory, brains_dir=lambda: self.root, pick=self.pick, file_pick=lambda vi, en: self.file_pick(vi, en),
            loop_brains=lambda: self.extra, shared_mark=lambda: self.mark, write_atomic=self.write, clock=lambda: self.t, default_group="Chung",
            run_readonly=lambda **kw: self.run(**kw), missing_claude="CALLER SAYS: no Claude Code",
            read_tools=["Read", "Glob", "Grep", "Bash", "WebFetch", "Task", "mcp__zalo__send"])

    def add(self, name, **kinds):
        (self.root / name / "Naota").mkdir(parents=True)
        self.data[name] = inv(**kinds)
        return self.root / name

    def inventory(self, path):
        name = Path(path).name
        self.calls.append(name)
        if isinstance(self.data.get(name), Exception):
            raise self.data[name]
        return self.data.get(name, inv())

    def pick(self, vi, en):
        self.asked.append((vi, en))
        return en

    def write(self, path, text):
        self.writes.append(Path(path))
        bi.atomic_write(path, text)

    def sweep(self):
        self.t += CADENCE
        return [Path(p).name for p in self.unit.sweep()]

    def index(self, name="Tiệm Hoa"):
        return (self.root / name / "Naota" / "index.md").read_text(encoding="utf-8")


def put(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def tree(folder):
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*"))


@contextmanager
def locked(path, spread="(OI)(CI)"):
    """Take our own access away with real system permissions, then give it back, whatever happens."""
    def refuse(real):
        def call(asked, *args, **kw):
            if path in (Path(asked), *Path(asked).parents):
                raise PermissionError(13, "locked", str(asked))
            return real(asked, *args, **kw)
        return call
    if os.name != "nt" and os.geteuid() == 0:   # no lock holds root: refuse in the system's place
        with mock.patch("os.scandir", refuse(os.scandir)), mock.patch("os.stat", refuse(os.stat)):
            yield
        return
    who, mode = os.environ.get("USERNAME", ""), path.stat().st_mode
    acl = lambda *change: subprocess.run(["icacls", str(path), *change], check=True, capture_output=True)
    try:   # only reading is denied: a full denial would also take away the right to undo it
        acl("/deny", f"{who}:{spread}(RD,X,RA,REA,S)") if os.name == "nt" else path.chmod(0)
        yield
    finally:
        acl("/remove:d", who) if os.name == "nt" else path.chmod(mode)


def sample(tmp, brains, side_files=1):
    """The sample of H41, already built once. Returns the world and the 107 files of every brain."""
    w, files = World(tmp, names=[f"b{i:02d}" for i in range(brains)]), []
    rels = [f"{kind}{i}.md" for kind, n in (("agents/a", 20), ("workflows/w", 10), ("Naota/loops/l", 5)) for i in range(n)]
    rels += [f"plugins/p{i}/{name}" for i in range(3) for name in ("plugin.yaml", "plugin.py")]
    rels += [f"{shelf}/s{i}/SKILL.md" for shelf in ("skills", ".claude/skills") for i in range(33)]
    assert len(rels) == 107
    for path in (brain / rel for brain in w.root.iterdir() for rel in rels):
        put(path)
        files.append(str(path))
        [path.with_name(f"side{i}.md").write_text("x") for i in range(side_files if path.name == "SKILL.md" else 0)]
    [w.sweep() for _ in range(brains)]   # more passes than needed: from here on nothing is due
    return w, files


def clock_idle(files, *worlds, rounds=25):
    """Milliseconds, taken in turns: one stat of every file, then one idle pass per world. The lower quartile:
    a busy machine interrupts most rounds, so the median moves; the single fastest round is a fluke."""
    jobs = [lambda: [os.stat(path) for path in files] and None] + [w.unit.sweep for w in worlds]
    took = [[] for _ in jobs]
    for _ in range(rounds):
        for job, times in zip(jobs, took):
            start = time.perf_counter()
            assert not job()
            times.append((time.perf_counter() - start) * 1000)
    return [statistics.quantiles(times, n=4)[0] for times in took]


def holds(limit, what, files, *worlds):
    """Is the last job within limit times the one before it? Other programs only add time, in bursts, so a
    reading over the limit is taken again, up to five times; a pass that is truly too slow misses all five."""
    for _ in range(5):
        *_, base, timed = clock_idle(files, *worlds)
        print(f"  {what}: {base:.1f} ms against {timed:.1f} ms, ratio {timed / base:.2f}")
        if timed <= limit * base:
            return True


HA = {"slug": "ha", "name": "Hạ", "role": "Bán hoa", "model": "opus", "skills": ["viet-email", "seo"], "tags": ["Bán hàng", "Chăm khách"], "surplus": 1}
AN = {"slug": "an", "name": "An", "role": "Giao hàng"}
FULL = inv(agents=[HA, AN], skills=[{"slug": "viet-email", "name": "Viết email", "description": "Soạn email", "group": "Văn phòng", "enabled": True},
            {"slug": "seo", "name": "SEO", "description": "Tối ưu", "group": "", "enabled": False},
            {"slug": "anh", "name": "Ảnh", "description": "Làm ảnh", "group": "Ảnh", "enabled": True}],
    workflows=[{"slug": "giao-tet", "name": "Giao Tết", "status": "active", "description": "Giao hoa Tết", "group": "", "agents": ["ha", None, "an", "ha"], "n_steps": 4},
               {"slug": "nhap", "name": "Nháp", "status": "draft", "description": "", "group": "", "agents": []}],
    loops=[{"slug": "don", "name": "Dọn", "enabled": True, "mode": "full", "interval_min": 15, "goal": "Dọn hộp thư", "paused": False},
           {"slug": "ngu", "name": "Ngủ", "enabled": False, "mode": "suggest", "interval_min": 60, "goal": "g", "paused": False},
           {"slug": "vap", "name": "Vấp", "enabled": True, "mode": "auto", "interval_min": 5, "goal": "g", "paused": True}],
    plugins=[{"slug": "p-run", "name": "Chạy", "source": "system", "description": "d", "loaded": True, "gated": True, "error": "old", "tools": ["tinh_thue"], "hooks": ["pre_tool"]},
             {"slug": "p-gate", "name": "Chặn", "source": "user", "gated": True, "error": "x", "tools": ["an_tool"]},
             {"slug": "p-err", "source": "user", "error": "ImportError: no yaml"}, {"slug": "p-off", "source": "user", "enabled": False}])


def test_H01_H25_header_and_overview(tmp):
    head = render(FULL).split("## Agents")[0]
    assert "Do not edit by hand" in head and "Written by the Naota software" in head
    assert ("Overview: 2 agents, 3 skills (2 enabled), 2 workflows (1 active), 3 loops (2 enabled), 4 plugins (1 running).") in head


def test_H02_H22_agent_one_line_with_tags(tmp):
    lines = section(render(FULL), "Agents")
    assert lines == ["- **Hạ** (`ha`): Bán hoa | model: opus | skills: viet-email, seo | tags: Bán hàng, Chăm khách",
                     "- **An** (`an`): Giao hàng"]   # two tags, one line, no group heading


def test_H03_H23_skills_under_group_names(tmp):
    lines = [x for x in section(render(FULL, "Chung"), "Skills") if x]
    assert lines == ["### Ảnh", "- **Ảnh** (`anh`): Làm ảnh", "### Chung", "- **SEO** (`seo`) [DISABLED]: Tối ưu",
                     "### Văn phòng", "- **Viết email** (`viet-email`): Soạn email"]   # A, C, V: marks do not reorder
    one = [x for x in section(render(inv(skills=[{"slug": "a", "name": "A"}]), "Khác"), "Skills") if x]
    assert one[0] == "### Khác"   # a single group still shows; default name comes from the caller


def test_H04_H23_H24_workflows(tmp):
    lines = section(render(FULL), "Workflows")
    assert lines == ["- **Giao Tết** (`giao-tet`) [on]: steps: 4 (ha > an > ha). Giao hoa Tết",
                     "- **Nháp** (`nhap`) [off]: steps: 0. (no description)"]   # one group: no group heading
    two = inv(workflows=[{"slug": "a", "name": "A", "group": "Bán"}, {"slug": "b", "name": "B"}])
    assert [x for x in section(render(two), "Workflows") if x.startswith("###")] == ["### Bán", "### Chung"]


def test_H05_H25_loops(tmp):
    lines = section(render(FULL), "Loops")
    assert lines == ["- **Dọn** (`don`) [on]: mode full, every 15 min. Goal: Dọn hộp thư", "- **Ngủ** (`ngu`) [off]: mode suggest, every 60 min. Goal: g",
                     "- **Vấp** (`vap`) [auto-paused after errors]: mode auto, every 5 min. Goal: g"]
    assert "[auto-paused after errors]" in render(inv(loops=[{"slug": "x", "enabled": False, "paused": True}]))


def test_H06_H26_H27_plugins(tmp):
    lines = section(render(FULL), "Plugins")
    assert lines == [   # loaded beats gated beats error; tools printed exactly as given
        "- **Chạy** (`p-run`) [running] from system: d | tools: tinh_thue | hooks: pre_tool",
        "- **Chặn** (`p-gate`) [blocked by server setting NAOTA_ENABLE_USER_PLUGINS] from user: (no description) | tools: an_tool",
        "- **p-err** (`p-err`) [error] from user: (no description) | error: ImportError: no yaml", "- **p-off** (`p-off`) [off] from user: (no description)"]
    assert bi.GATE_ENV == "NAOTA_ENABLE_USER_PLUGINS"


def test_H07_H24_empty_and_missing_parts(tmp):
    for data in (inv(), {}, {"agents": [], "plugins": None}, None):
        text = render(data)
        for kind in bi.KINDS:
            title = kind.capitalize()
            assert section(text, title) == [f"None. This brain has no {kind} yet; this list is complete."]
        assert "## Needs attention" not in text
    sparse = inv(agents=[{"slug": "ha"}], plugins=[{"slug": "p"}], workflows=[{"slug": "w", "agents": [None, ""]}])
    text = render(sparse)   # no tags, bare plugin, steps without anyone: no error
    assert "- **ha** (`ha`): (no role given)" in text and "steps: 0." in text
    assert "do not exist" not in text


def test_H08_H28_needs_attention(tmp):
    data = inv(agents=[{"slug": "zed"}, {"slug": "bo"}, {"slug": "used"}], workflows=[{"slug": "giao-tet", "agents": ["ha", "used", "an"]}],
               skills=FULL["skills"], loops=FULL["loops"], plugins=FULL["plugins"])
    assert section(render(data), "Needs attention") == ["- Workflows call agents that do not exist: an, ha (called from: giao-tet)",
        "- Agents no workflow uses: bo, zed", "- Skills that are disabled: seo", "- Loops auto-paused after errors: vap",
        "- Plugins blocked by server setting NAOTA_ENABLE_USER_PLUGINS: p-gate", "- Plugins with an error: p-err"]
    clean = inv(agents=[AN], workflows=[{"slug": "w", "agents": ["an"]}])
    assert "## Needs attention" not in render(clean)   # shown only when there is something


def test_H09_unreadable_part_keeps_the_rest(tmp):
    data = dict(FULL, loops="loop store is locked", plugins=RuntimeError("boom"))
    text = render(data)
    assert section(text, "Agents")[0].startswith("- **Hạ** (`ha`)") and len(section(text, "Skills")) > 3
    assert section(text, "Loops") == ["Could not be read on this rebuild. Do not assume this brain has no loops."]
    assert "loops unreadable, plugins unreadable." in text and "Skills that are disabled: seo" in text
    assert bi.counts(data) == {"agents": 2, "skills": 3, "workflows": 2, "loops": 0, "plugins": 0}


def test_H10_H21_stable_text_and_section_order(tmp):
    text = render(FULL)
    assert text == render(dict(reversed(list(FULL.items())))) and text.endswith("\n")
    assert "2026" not in text and chr(0x2014) not in text
    titles = [x for x in text.splitlines() if x.startswith("## ")]
    assert titles == ["## Agents", "## Skills", "## Workflows", "## Loops", "## Plugins", "## Needs attention"]
    order = inv(agents=[{"slug": s} for s in ("zz", "aa", "mm")])
    assert [x.split("`")[1] for x in section(render(order), "Agents")] == ["zz", "aa", "mm"]


def test_H20_H21_nothing_cut_and_no_fake_heading(tmp):
    long = "mô tả rất dài " * 150
    skills = [{"slug": f"s{i}", "name": f"S{i}", "description": long + f"hết {i}", "group": "G"} for i in range(60)]
    text = render(inv(skills=skills, agents=[{"slug": "a", "role": "vai\n## Skills\ndòng hai"}], loops=[{"slug": "l", "goal": long + "đích"}]))
    assert len(text) > 100_000
    assert all(f"(`s{i}`): {' '.join(long.split())} hết {i}" in text for i in range(60))
    assert "đích" in text and "vai ## Skills dòng hai" in text
    assert text.count("\n## Skills\n") == 1 and len(section(text, "Agents")) == 1


def test_H12_H29_owned_file_is_rewritten(tmp):
    w = World(tmp)
    brain = w.root / "Tiệm Hoa"
    shutil.rmtree(brain / "Naota")
    put(brain / "agents" / "ha.md")
    before = tree(brain)
    assert w.unit.rebuild(brain).written   # creates Naota when asked directly
    assert tree(brain) == sorted(before + ["Naota", os.path.join("Naota", "index.md")])   # nothing else written
    raw = (brain / "Naota" / "index.md").read_bytes()
    assert raw.decode("utf-8") == render(inv()) and b"\r" not in raw
    assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == []
    put(brain / "Naota" / "index.md", "sửa tay của chủ")
    assert w.sweep() == ["Tiệm Hoa"] and w.index() == render(inv())   # hand edit overwritten
    (brain / "Naota" / "index.md").unlink()
    assert w.sweep() == ["Tiệm Hoa"] and w.index() == render(inv())   # deleted file comes back
    assert w.sweep() == []


def test_old_versions_index_files_on_disk(tmp):
    w = World(tmp)
    target = w.root / "Tiệm Hoa" / "Naota" / "index.md"
    # Built by hand: what an earlier version could have left, with a date line and CRLF.
    target.write_bytes("# Naota Index\r\n\r\n_Generated 2026-05-01 08:00_\r\n\r\n## Agents\r\n- (none)\r\n".encode("utf-8"))
    assert w.unit.rebuild(target.parent.parent).written and w.index() == render(inv())
    crlf = render(inv()).replace("\n", "\r\n").encode("utf-8")   # same text saved by a Windows writer
    target.write_bytes(crlf)
    assert w.unit.rebuild(target.parent.parent).status == "unchanged" and target.read_bytes() == crlf
    target.write_bytes(b"\xff\xfe not utf-8")
    assert w.unit.rebuild(target.parent.parent).written


def test_H13_H17_H37_rebuild_now_three_outcomes(tmp):
    w = World(tmp)
    brain = w.root / "Tiệm Hoa"
    assert w.unit.rebuild(brain).status == "written"
    stamp = os.stat(brain / "Naota" / "index.md").st_mtime_ns
    again = w.unit.rebuild(brain)
    assert again.status == "unchanged" and not again.written and again.ok and len(w.writes) == 1   # H13: no write
    assert os.stat(brain / "Naota" / "index.md").st_mtime_ns == stamp
    w.data["Tiệm Hoa"] = OSError("disk " + "x" * 400)
    bad = w.unit.rebuild(brain)   # never raises
    assert bad.status == "failed" and not bad.ok and bad.reason.startswith("OSError: disk")
    assert len(bad.reason) == bi.REASON_MAX and bad.reason.endswith("...")
    assert bi._short("y" * bi.REASON_MAX) == "y" * bi.REASON_MAX   # at the limit nothing is cut
    assert w.unit.rebuild(None).status == "failed" and w.unit.rebuild(w.root / "missing").status == "failed" and not (w.root / "missing").exists()


def test_H30_which_brains_are_watched(tmp):
    w = World(tmp)
    (w.root / ".git" / "Naota").mkdir(parents=True)
    (w.root / "ảnh cũ").mkdir()
    put(w.root / "note.md")
    outside, plain = Path(tmp) / "elsewhere" / "Xưởng", Path(tmp) / "elsewhere" / "plain"
    (outside / "Naota" / "loops").mkdir(parents=True), plain.mkdir()
    same = os.path.join(str(w.root), "ảnh cũ", "..", "Tiệm Hoa")   # second spelling of one folder
    w.extra = [same, str(outside), str(plain), str(Path(tmp) / "gone"), str(w.root / "note.md")]
    assert w.sweep() == ["Tiệm Hoa", "Xưởng"] and w.calls.count("Tiệm Hoa") == 1 and not any(p.exists() for p in (w.root / "ảnh cũ" / "Naota", plain / "Naota", w.root / ".git" / "Naota" / "index.md"))
    w.unit.loop_brains = lambda: 1 / 0   # the loop side is down: the brains folder still works
    put(w.root / "Tiệm Hoa" / "agents" / "ha.md")
    assert w.sweep() == ["Tiệm Hoa"]
    w.root = Path(tmp) / "brains2"   # the brains folder is asked again on every pass
    (w.root / "Mới" / "Naota").mkdir(parents=True)
    assert w.sweep() == ["Mới"]


def test_H11_H34_every_watched_place_is_seen_once(tmp):
    w = World(tmp)
    brain = w.root / "Tiệm Hoa"
    assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == []   # a brain that never had a loop
    places = ["agents/ha.md", "workflows/giao-tet.md", "skills/seo/SKILL.md", "skills/.disabled/cu/SKILL.md",
              ".claude/skills/a/SKILL.md", ".claude/skills/.disabled/b/SKILL.md", ".agents/c/SKILL.md", ".agents/.disabled/d/SKILL.md", "Naota/loops/don.md",
              "Naota/loop-state.json", "plugins/p1/plugin.yaml", "plugins/p2/plugin.yml", "plugins/p3/plugin.py", "plugins/p4/__init__.py"]
    for rel in places:
        put(brain / rel)
        assert w.sweep() == ["Tiệm Hoa"], rel
        assert w.sweep() == [] and w.sweep() == [], rel   # H34: our own rebuild is not news
    for rel in places:   # edited, switched off (folder moved away), deleted
        put(brain / rel, "edited, longer")
        assert w.sweep() == ["Tiệm Hoa"], rel
        moved = brain / rel.replace("skills/seo/", "skills/.disabled/seo/").replace("Naota/loops/", "Naota/off/")
        moved.parent.mkdir(parents=True, exist_ok=True)
        os.replace(brain / rel, moved if moved != brain / rel else brain / "aside")
        assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == [], rel
    w.data["Tiệm Hoa"] = inv(agents=[AN, HA], workflows=[{"slug": "giao-tet", "agents": ["ha"]}])
    put(brain / "agents/ha.md", "edited in Obsidian, longer")
    assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == [] and "Overview: 2 agents" in w.index()   # example 1
    w.data["Tiệm Hoa"] = inv(agents=[AN], workflows=[{"slug": "giao-tet", "agents": ["ha"]}])
    (brain / "agents/ha.md").unlink()
    assert w.sweep() == ["Tiệm Hoa"] and "do not exist: ha (called from: giao-tet)" in w.index()   # example 3
    for rel in ("plugins/p3/__pycache__/plugin.pyc", "agents/anh.png", ".agents/c/ref.md", ".agents/c/ref.md"):
        put(brain / rel, rel * len(w.calls))   # files the index does not rest on: not a change
        assert w.sweep() == [], rel


def test_H14_idle_pass_reads_nothing(tmp):
    w = World(tmp, names=[f"b{i}" for i in range(6)])
    put(w.root / "b0" / "skills" / "s" / "SKILL.md")
    w.sweep(), w.sweep()
    calls, stamp = len(w.calls), os.stat(w.root / "b0" / "Naota" / "index.md").st_mtime_ns
    with mock.patch("builtins.open") as one, mock.patch("io.open") as two:
        assert [w.sweep() for _ in range(3)] == [[], [], []]
    assert not one.called and not two.called and len(w.calls) == calls and len(w.writes) == 6
    assert os.stat(w.root / "b0" / "Naota" / "index.md").st_mtime_ns == stamp   # example 2


def test_H14_H31_forty_brains_in_small_steps(tmp):
    w = World(tmp, names=(names := [f"b{i:02d}" for i in range(40)]))
    assert bi.BRAINS_PER_SWEEP >= 4   # the imposed floor
    done = [w.sweep() for _ in range(math.ceil(40 / bi.BRAINS_PER_SWEEP))]
    assert all(len(step) == bi.BRAINS_PER_SWEEP for step in done)
    assert sorted(sum(done, [])) == names and w.sweep() == []   # nobody starved, nobody twice
    assert w.t <= 300   # example 5: all fresh within about five minutes at a 30 s cadence


def test_H31_one_change_next_pass_and_queue_order(tmp):
    w = World(tmp, names=[f"b{i}" for i in range(6)])
    w.sweep(), w.sweep()
    put(w.root / "b3" / "agents" / "x.md")
    assert w.sweep() == ["b3"]   # a single change is picked up on the very next pass
    [put(w.root / f"b{i}" / "agents" / "y.md") for i in range(6)]
    assert w.sweep() == ["b0", "b1", "b2", "b3", "b4"]   # b5 is left waiting
    [put(w.root / f"b{i}" / "agents" / "z.md") for i in range(5)]
    w.add("zz-new")
    assert w.sweep() == ["zz-new", "b5", "b0", "b1", "b2"]   # never built first, then longest waiting
    assert w.sweep() == ["b3", "b4"] and w.sweep() == []


def test_H15_H32_periodic_rebuild(tmp):
    w = World(tmp)
    wave = math.ceil(40 / bi.BRAINS_PER_SWEEP) * CADENCE
    assert bi.PERIODIC_REBUILD_S + CADENCE + wave <= 30 * 60   # the imposed ceiling, worst case
    assert w.sweep() == ["Tiệm Hoa"]
    built_at = w.t
    w.data["Tiệm Hoa"] = inv(plugins=[{"slug": "p", "loaded": True, "tools": ["now_visible"]}])   # no file changed
    w.t = built_at + bi.PERIODIC_REBUILD_S - 1
    assert w.unit.sweep() == [] and "now_visible" not in w.index()
    w.t = built_at + bi.PERIODIC_REBUILD_S
    assert len(w.unit.sweep()) == 1 and "tools: now_visible" in w.index()
    w.t, writes = w.t + bi.PERIODIC_REBUILD_S, len(w.writes)
    assert len(w.unit.sweep()) == 1 and len(w.writes) == writes   # same text: rebuilt, not written


def test_H33_shared_mark(tmp):
    w = World(tmp, names=[f"b{i}" for i in range(7)])
    assert len(w.sweep() + w.sweep()) == 7 and w.sweep() == []
    w.mark = "plugins-v2"
    assert len(w.sweep()) == bi.BRAINS_PER_SWEEP and len(w.sweep()) == 2 and w.sweep() == []
    asked, w.unit.shared_mark = [], lambda: asked.append(1) or "plugins-v2"
    assert w.sweep() == [] and asked == [1]   # asked once per pass
    w.unit.shared_mark = lambda: 1 / 0   # no mark: treated as empty, the watch goes on
    assert len(w.sweep()) == bi.BRAINS_PER_SWEEP


def test_H16_H35_failures_stay_local_and_are_retried(tmp):
    w = World(tmp, names=["bad", "good", "blind"])
    w.data["bad"] = RuntimeError("cannot parse")
    with locked(w.root / "blind"):   # the brain folder itself cannot be seen: skipped, alone
        assert w.sweep() == ["good"] and w.sweep() == [] and w.calls.count("bad") == 2   # tried again on the next pass
    assert not (w.root / "blind" / "Naota" / "index.md").exists()
    w.data["bad"] = inv()
    assert w.sweep() == ["blind", "bad"] and w.sweep() == []   # never tried goes first
    for i in range(5):   # five brains that fail for ever must not starve a healthy one
        w.add(f"broken{i}"), w.data.update({f"broken{i}": RuntimeError("x")})
    w.sweep()
    put(w.root / "good" / "agents" / "n.md")
    assert w.sweep()[0] == "good"   # still the very next pass
    shutil.rmtree(w.root / "blind")   # H35: a brain that leaves is forgotten
    assert "blind" not in w.sweep() + w.sweep() + w.sweep()
    w.add("blind")
    assert "blind" in w.sweep() + w.sweep() and w.index("blind") == render(inv())   # back: built like new


def test_H35_one_locked_place_does_not_stop_the_rest(tmp):
    w = World(tmp)
    brain = w.root / "Tiệm Hoa"
    for rel in ("skills/goi-qua/SKILL.md", "workflows/w.md", "plugins/p/plugin.py", "agents/le.md", "Naota/loop-state.json"):
        put(brain / rel)
    w.sweep()
    assert w.sweep() == []
    cases = [("skills/goi-qua", "(OI)(CI)"), ("skills/goi-qua", ""), ("skills", "(OI)(CI)"), ("workflows", "(OI)(CI)"),
             ("plugins/p", "(OI)(CI)"), ("agents/le.md", ""), ("Naota/loop-state.json", "")]
    for i, (rel, spread) in enumerate(cases):
        with locked(brain / rel, spread):
            w.data["Tiệm Hoa"] = inv(agents=[{"slug": f"moi{i}"}])
            put(brain / "agents" / f"moi{i}.md")
            assert w.sweep() == ["Tiệm Hoa"] and f"`moi{i}`" in w.index(), rel
            assert w.sweep() == [] and w.sweep() == [], rel   # still locked, nothing else new
            w.t += bi.PERIODIC_REBUILD_S
            assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == [], rel   # the periodic rebuild still comes
        assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == [], rel   # readable again: once
    with locked(brain / "skills/goi-qua"):
        assert w.sweep() == [] and w.sweep() == []   # going dark is not news, coming back is
    assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == []
    w.unit.folders = lambda path: 1 / 0   # the caller cannot name the folders: the usual ones are watched
    put(brain / "agents" / "nua.md")
    assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == []
    w.unit.folders = None
    assert w.sweep() == ["Tiệm Hoa"] and w.sweep() == []


def test_H14_H41_idle_pass_is_light(tmp):
    w, files = sample(tmp / "5", 5)   # the small sample first: a real slowdown shows within seconds
    assert holds(2.5, "5 brains", files, w)   # imposed: the goal is 2, the test may allow 2.5
    heavy, _ = sample(tmp / "heavy", 5, side_files=30)
    assert holds(1.25, "30 side files per skill", files, w, heavy)   # imposed: at most a quarter longer
    put(heavy.root / "b00/skills/s0/side7.md", "edited, longer")
    assert heavy.sweep() == []
    w, files = sample(tmp / "40", 40)
    assert holds(2.5, "40 brains", files, w)


def test_H40_all_frame_words_follow_the_language(tmp):
    mute = inv(**{kind: [{"slug": "q"}] for kind in bi.KINDS})   # every "nothing given" sentence
    lost = dict(FULL, loops="x", plugins="x", workflows=[{"slug": "w", "agents": ["ma"]}])
    full, broken, bare, empty = [render(data, pick=VI) for data in (FULL, lost, mute, inv())]
    for text in (full, broken, bare, empty):
        assert re.findall(r"^## (?:Agents|Skills|Workflows|Loops|Plugins)$", text, re.M) == list(bi.HEADINGS.values())
        frame = re.sub(r"(?m)^## [A-Z][a-z]+s$|`[^`]*`|\*\*.*?\*\*|ImportError.*", "", text)   # contract and customer data
        assert not re.search(r"(?i)\b(the|none|no|not|on|off|enabled|disabled|active|running|blocked|error|from|every|steps?|goal|"
                             r"mode|model|agents?|skills?|workflows?|loops?|plugins|hooks|tools|overview|index)\b", frame), frame
    assert section(full, "Agents")[0] == "- **Hạ** (`ha`): Bán hoa | mô hình AI: opus | kỹ năng: viet-email, seo | tags: Bán hàng, Chăm khách"
    assert "Tổng quan: 2 cộng sự, 3 kỹ năng (2 đang bật), 2 quy trình (1 đang bật), 3 việc lặp (2 đang bật), 4 plugin (1 đang chạy)." in full
    assert section(empty, "Workflows") == ["Chưa có gì. Bộ não này chưa có quy trình nào, không phải kê thiếu."]
    assert section(broken, "Loops") == ["Lần này không đọc được phần việc lặp. Đừng coi là bộ não này chưa có việc lặp nào."]
    assert "- Quy trình gọi cộng sự không tồn tại: ma (gọi từ: w)\n- Cộng sự chưa quy trình nào dùng: an, ha" in broken
    for words in ("[đang bật]: số bước: 4", "[đang tắt]", "[ĐANG TẮT]", "[tự tạm dừng vì lỗi]: mức quyền auto, 5 phút chạy một lần. Mục tiêu: g",
                  "[đang chạy] của system", f"[bị chặn bởi cài đặt máy chủ {bi.GATE_ENV}]", "[bị lỗi]", "Đừng sửa tay", "\n## Chỗ cần xem\n"):
        assert words in full, words
    assert all(render(data).isascii() for data in (mute, inv(), dict(inv(), loops="x")))   # English: no Vietnamese left
    for pick in (VI, EN):   # customer data in any tongue is printed as it is
        text = render(inv(agents=[{"slug": "x", "name": "花屋", "role": "Sells flowers, bán hoa"}]), pick=pick)
        assert "- **花屋** (`x`): Sells flowers, bán hoa" in text


def test_H40_language_change_writes_once(tmp):
    w = World(tmp, names=["brain"])
    w.file_pick = VI   # the reader's pick answers English, the file's Vietnamese
    w.sweep()
    assert w.index("brain") == render(inv(), pick=VI) and w.unit.rebuild(w.root / "brain").status == "unchanged"
    assert w.unit.index_endpoint("brain")["content"] == w.index("brain")
    assert w.unit.lint_endpoint("nope")["error"] == "This brain was not found."
    assert w.sweep() == [] and len(w.writes) == 1   # never flips back and forth
    w.file_pick, w.data["brain"] = EN, inv(agents=[HA])
    assert w.sweep() == [] and len(w.writes) == 1   # the change alone forces nothing
    put(w.root / "brain" / "agents" / "ha.md")
    assert w.sweep() == ["brain"] and w.index("brain") == render(inv(agents=[HA]), pick=EN)
    assert w.sweep() == [] and w.sweep() == [] and len(w.writes) == 2
    w.file_pick = VI
    w.t += bi.PERIODIC_REBUILD_S   # no file changed: the periodic rebuild carries the new language
    assert w.sweep() == ["brain"] and w.index("brain") == render(inv(agents=[HA]), pick=VI) and len(w.writes) == 3


def test_H16_H36_no_overlap_and_own_thread(tmp):
    w = World(tmp)
    gate, entered, threads = threading.Event(), threading.Event(), []
    plain = w.unit.inventory

    def slow(path):
        threads.append(threading.current_thread())
        entered.set()
        return gate.wait(10) and plain(path)
    w.unit.inventory = slow
    runner = w.unit.start_sweep()
    assert entered.wait(10) and w.unit.sweep() == []   # returns at once instead of queueing
    gate.set(), runner.join(10)
    assert threads == [runner] and runner is not threading.current_thread()
    assert w.unit.sweep() == [] and w.index() == render(inv())
    put(w.root / "Tiệm Hoa" / "agents" / "a.md")
    assert w.unit.sweep() == [str(w.root / "Tiệm Hoa")]   # H36: the list holds the rebuilt brains


def test_H18_H38_index_endpoint(tmp):
    w = World(tmp, names=["brain", "Tiệm Hoa"])
    w.data["Tiệm Hoa"] = FULL
    for name in (None, ""):
        body = w.unit.index_endpoint(name)   # no brain given: the default one
        assert body == {"ok": True, "content": render(inv()), "counts": dict.fromkeys(bi.KINDS, 0)}
    assert w.index("brain") == render(inv()) and bi.DEFAULT_BRAIN == "brain"
    body = w.unit.index_endpoint("Tiệm Hoa")
    assert body["counts"] == {"agents": 2, "skills": 3, "workflows": 2, "loops": 3, "plugins": 4}
    assert body["content"] == render(FULL) == w.index()
    w.unit.write_atomic, w.data["Tiệm Hoa"] = lambda path, text: 1 / 0, inv(agents=[AN])   # rebuild fails: serve the file that exists
    body = w.unit.index_endpoint("Tiệm Hoa")
    assert body["ok"] is True and body["content"] == render(FULL) and body["counts"]["agents"] == 1
    w.data["Tiệm Hoa"] = RuntimeError("x")
    assert w.unit.index_endpoint("Tiệm Hoa") == {"ok": True, "content": render(FULL), "counts": dict.fromkeys(bi.KINDS, 0)}
    for name in ("no-such-brain", "../brain", "a/b", ".git", "C:x"):
        assert w.unit.index_endpoint(name) == {"ok": True, "content": "", "counts": dict.fromkeys(bi.KINDS, 0)} and not (w.root / "no-such-brain").exists()


def test_H19_H39_lint(tmp):
    w = World(tmp, names=["brain", "Tiệm Hoa"])
    put(w.root / "Tiệm Hoa" / "wiki" / "a.md")
    before, seen = tree(w.root), {}
    w.run = lambda **kw: seen.update(kw) or "A. Hai trang nói ngược nhau"
    assert w.unit.lint_endpoint("Tiệm Hoa") == {"ok": True, "report": "A. Hai trang nói ngược nhau"}
    assert seen["cwd"] == w.root / "Tiệm Hoa" and seen["tools"] == ["Read", "Glob", "Grep"]   # no shell, web, MCP, sub-agents
    assert set(seen) == {"prompt", "cwd", "tools"} and tree(w.root) == before   # nothing changed on disk
    assert "only read" in seen["prompt"] and seen["prompt"].endswith("Write the whole report in English.")
    assert "contradict" in seen["prompt"] and "does not exist" in seen["prompt"] and "good shape" in seen["prompt"]
    w.unit.lint_endpoint(None)
    assert seen["cwd"] == w.root / "brain"   # default brain

    w.run = mock.Mock(side_effect=FileNotFoundError("claude"))
    assert w.unit.lint_endpoint("Tiệm Hoa") == {"ok": False, "error": "CALLER SAYS: no Claude Code"}
    w.unit.missing_claude, w.unit.run_readonly = None, None
    assert "Claude Code is not installed" in w.unit.lint_endpoint("brain")["error"]
    assert any("chưa có Claude Code" in vi for vi, en in w.asked)   # the sentence goes through pick(vi, en)

    w.unit.run_readonly = mock.Mock(side_effect=RuntimeError("rate limit\n" + "z" * 500))
    body = w.unit.lint_endpoint("Tiệm Hoa")
    assert body["ok"] is False and body["error"].startswith("rate limit zzz") and len(body["error"]) == bi.REASON_MAX
    for name in ("no-such-brain", "../brain"):
        assert w.unit.lint_endpoint(name) == {"ok": False, "error": "This brain was not found."}


def test_H18_H19_routes_over_http(tmp):
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
    except ImportError:
        return print("  SKIP: FastAPI or its test client is not installed here")
    w = World(tmp, names=["brain", "Tiệm Hoa"])
    w.data["Tiệm Hoa"] = FULL
    client = TestClient(app := FastAPI())
    app.include_router(w.unit.router())
    body = client.get("/naota/index").json()
    assert set(body) == {"ok", "content", "counts"} and body["content"] == render(inv())
    body = client.get("/naota/index", params={"brain": "Tiệm Hoa"}).json()
    assert body["ok"] is True and body["counts"]["skills"] == 3 and "## Plugins" in body["content"]
    assert client.get("/lint", params={"brain": "Tiệm Hoa"}).json() == {"ok": True, "report": "report"}
    w.unit.run_readonly = None
    assert client.get("/lint").json() == {"ok": False, "error": "CALLER SAYS: no Claude Code"}


def test_contract_names_and_no_language_branch(tmp):
    assert list(bi.HEADINGS.values()) == ["## Agents", "## Skills", "## Workflows", "## Loops", "## Plugins"]
    assert bi.PLUGIN_FILES == ("plugin.yaml", "plugin.yml", "plugin.py", "__init__.py")
    assert bi.index_file("x") == Path("x") / "Naota" / "index.md"
    source = (ROOM / "brain_index.py").read_text(encoding="utf-8")
    assert chr(0x2014) not in source and "lang" not in source.lower().replace("language", "")
    seen = []
    unit = bi.BrainIndex(inventory=lambda p: inv(), brains_dir=lambda: tmp, pick=lambda vi, en: seen.append(en) or vi, file_pick=EN)
    assert unit.lint(tmp) == {"ok": False, "error": "Máy chủ này chưa có Claude Code. Cài Claude Code, đăng nhập, rồi thử lại."}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tests = sorted((name, fn) for name, fn in globals().items() if name.startswith("test_"))
    failed = 0
    for name, fn in tests:
        tmp = Path(tempfile.mkdtemp())
        try:
            fn(tmp)
            print("ok  ", name)
        except Exception:
            failed += 1
            print("FAIL", name, traceback.format_exc())
        finally:
            for wait in range(10):   # a virus scanner may still hold a file: 0 + 0.1 + ... + 0.9 s
                time.sleep(wait / 10)
                shutil.rmtree(tmp, ignore_errors=True)
                if not tmp.exists():
                    break
            else:
                sys.exit(f"could not remove {tmp}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
