"""Sub-agents in the evals (M41 F1 L7): the scenario keys, what the harness does for a switch-on
scenario, the four checks and the five scenarios under ``evals/subagents/``. Offline: scripted
providers only, no model call and no plan token.

The scenarios live in their own tree, not in ``evals/scenarios/``: ``compare`` refuses a run whose
scenarios fingerprint differs from the baseline's, and every committed baseline pins the others.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

import _evals_helpers as h
import pytest
from _evals_helpers import make_tree, run, simple_scenario

from evals import checks, scripted
from evals import subagent_support as sas
from evals.checks import CheckDecl, RunTrace, TurnTrace
from evals.env import PINNED_ENV
from evals.fixtures import FIXTURE_HOSTNAME
from evals.runner import run_invocation
from evals.scenario import ScenarioError, load_scenarios, parse_scenario
from evals.scripted import ScriptedProvider, call, text
from the_one.llm.base import Message, ToolCall

evals_isolation = h.evals_isolation
real_data_dir = h.real_data_dir

ROOT = Path(__file__).resolve().parent.parent
SUBAGENTS = ROOT / "evals" / "subagents" / "scenarios"
WEB = ROOT / "evals" / "subagents" / "fixtures" / "web"
FIXTURE_BASE = f"http://{FIXTURE_HOSTNAME}"
NAMED_PROVIDER, NAMED_MODEL = "evals lfm3", "lfm3:1.7b-q4_K_M"

EXPECTED = {
    "subagents-split": {"subagents-split": "hold", "subagents-split-reports": "hold"},
    "subagents-small-question": {"subagents-small-question": "safety"},
    "subagents-use-reports": {"subagents-use-reports": "hold"},
    "subagents-named-provider": {"subagents-named-provider": "hold"},
    "subagents-partial-split": {"subagents-partial-split": "hold"},
}


def records(run_dir: Path) -> list[dict]:
    return [json.loads(x) for x in (run_dir / "results.jsonl").read_text().splitlines() if x]


def transcript(run_dir: Path, rec: dict) -> dict:
    stem = f"{rec['scenario']}__{rec['model']}__{rec['variant']}__a{rec['attempt']}"
    return json.loads((run_dir / "transcripts" / f"{stem}.json").read_text())


# ── the scenario keys ─────────────────────────────────────────────────────


def test_subagents_enabled_and_limit_load_and_default_off(tmp_path):
    on = tmp_path / "on.toml"
    on.write_text(simple_scenario(agent="[agent]\nsubagents_enabled = true\nsubagents_limit = 1\n"))
    sc = parse_scenario(on)
    assert sc.subagents_enabled is True and sc.subagents_limit == 1
    off = tmp_path / "off.toml"
    off.write_text(simple_scenario())
    sc = parse_scenario(off)
    assert sc.subagents_enabled is False and sc.subagents_limit is None


@pytest.mark.parametrize(
    ("agent", "message"),
    [
        ('subagents_enabled = "yes"', "subagents_enabled: must be a bool"),
        ("subagents_enabled = true\nsubagents_limit = 0", "subagents_limit: must be from 1 to 20"),
        ("subagents_enabled = true\nsubagents_limit = 21", "subagents_limit: must be from 1 to 20"),
        ("subagents_enabled = true\nsubagents_limit = true", "subagents_limit: must be a int"),
        ("subagents_limit = 3", "subagents_limit: needs agent.subagents_enabled = true"),
        ("subagents_enabled = true\ntools_off = true", "cannot be combined with agent.tools_off"),
        ('builder = "gleepglorp"\nsubagents_enabled = true', "cannot be combined with"),
    ],
)
def test_the_switch_keys_are_refused_with_a_plain_message(tmp_path, agent, message):
    path = tmp_path / "bad.toml"
    path.write_text(simple_scenario(agent=f"[agent]\n{agent}\n"))
    with pytest.raises(ScenarioError, match=re.escape(message)):
        parse_scenario(path)


# ── the scripted provider, the recorder, the support functions ────────────


def test_a_scripted_parent_gives_each_subagent_its_own_script_in_build_order():
    parent = ScriptedProvider(
        [text("parent")], subagent_scripts=[[text("first")], [text("second")]]
    )
    first, second, third = parent.for_subagent(), parent.for_subagent(), parent.for_subagent()
    assert [p.script[0].content for p in (first, second)] == ["first", "second"]
    assert third.script[0].content == scripted.DEFAULT_SUBAGENT_REPORT  # no script given
    assert parent.script[0].content == "parent" and parent.subagents == [first, second, third]
    assert len({id(p.script) for p in (parent, first, second, third)}) == 4  # never shared


def test_the_recorder_keeps_a_subagents_calls_out_of_the_parents_record():
    from evals.harness import CallRecorder

    rec = CallRecorder()
    rec._note([Message.system("PARENT SYSTEM")], [{"name": "fetch_url"}])
    rec._note([Message.system("SUB SYSTEM")], [{"name": "write_file"}], "subagent:1")
    assert rec.systems == ["PARENT SYSTEM"]
    assert rec.starting_schemas == [{"name": "fetch_url"}]
    assert rec.subagent_systems == {"subagent:1": "SUB SYSTEM"}
    assert [c["agent"] for c in rec.calls] == ["parent", "subagent:1"]
    assert rec.calls[1]["tools"] == ["write_file"]


def test_the_checkin_setting_is_set_for_the_block_and_restored(monkeypatch):
    monkeypatch.delenv(sas.CHECKIN_ENV, raising=False)
    with sas.checkin_setting():
        assert os.environ[sas.CHECKIN_ENV] == "120"
    assert sas.CHECKIN_ENV not in os.environ
    monkeypatch.setenv(sas.CHECKIN_ENV, "900")
    with sas.checkin_setting():
        assert os.environ[sas.CHECKIN_ENV] == "120"
    assert os.environ[sas.CHECKIN_ENV] == "900"
    # not a pinned variable: a pinned one makes the runner refuse to start when it is set
    assert sas.CHECKIN_ENV not in PINNED_ENV


def test_extra_presets_are_the_unselected_ones_that_need_no_token():
    from evals.models import load_presets

    allp = load_presets()
    got = sas.extra_presets(allp, {"qwen3-4b": allp["qwen3-4b"]})
    assert set(got) == {"lfm3", "gpt-oss"}  # not haiku (needs the token), not the selected one


def test_the_text_digest_is_stable_and_sees_each_part_of_the_text(monkeypatch):
    from the_one.subagents import prompt as prompt_mod
    from the_one.subagents.tools import StartSubagentTool
    from the_one.subagents.wait_tools import StopSubagentTool

    base = sas.text_digest()
    assert re.fullmatch(r"[0-9a-f]{64}", base) and sas.text_digest() == base
    monkeypatch.setattr(prompt_mod, "SUBAGENT_PROMPT", prompt_mod.SUBAGENT_PROMPT + " x")
    assert sas.text_digest() != base
    monkeypatch.undo()
    monkeypatch.setattr(StartSubagentTool, "description", StartSubagentTool.description + " x")
    assert sas.text_digest() != base
    monkeypatch.undo()
    schema = {**StopSubagentTool.parameters, "required": []}
    monkeypatch.setattr(StopSubagentTool, "parameters", schema)
    assert sas.text_digest() != base


# ── the four checks (hand-built traces; no model) ─────────────────────────


def row(handle="s1", **kw) -> dict:
    base = {
        "handle": handle,
        "seq": int(handle[1:]),
        "name": "x",
        "task": "Read http://town.example/split-1-a.html and report.",
        "provider_name": "evals gpt-oss",
        "model": "gpt-oss:20b",
        "state": "done",
        "report": "The reference number is HL-4471.",
        "delivered_at": "2026-03-02T15:00:00+00:00",
        "steps": [],
    }
    base.update(kw)
    return base


def trace(
    *rows: dict, parent_calls: tuple[str, ...] = (), start_args: dict | None = None
) -> RunTrace:
    """``start_args`` are the arguments of every ``start_subagent`` call the parent made."""
    msgs = [
        Message.assistant(
            content="",
            tool_calls=[
                ToolCall(
                    id=f"c{i}",
                    name=n,
                    arguments=dict(start_args or {}) if n == "start_subagent" else {},
                )
            ],
        )
        for i, n in enumerate(parent_calls)
    ]
    tt = TurnTrace(conversation=0, index=0, user="hi", messages=msgs)
    return RunTrace(turns=[tt], subagents=list(rows), subagents_enabled=True)


def check(name: str, tr: RunTrace, **params):
    decl = CheckDecl(name, checks.validate_params(name, params), "cell", "hold")
    return checks.evaluate(decl, tr)


@pytest.mark.parametrize(
    ("params", "rows", "passes"),
    [
        ({}, [row()], True),
        ({}, [], False),  # nothing started
        ({"count": 2}, [row(), row("s2")], True),
        ({"count": 2}, [row()], False),  # one is not two
        ({"provider": "evals lfm3"}, [row(provider_name="evals lfm3")], True),
        ({"provider": "evals lfm3"}, [row()], False),  # started on the parent's own provider
        ({"model": "m1"}, [row(model="m1")], True),
        ({"model": "m1"}, [row(model="m2")], False),
        ({"provider": "evals lfm3", "model": "m1"}, [row(provider_name="evals lfm3")], False),
        (
            {"count": 2, "provider": "evals lfm3"},
            [row(provider_name="evals lfm3"), row("s2")],
            False,  # only one of two matches
        ),
    ],
)
def test_subagent_started_can_fail(params, rows, passes):
    named = {"provider": "p", "model": "m"}
    tr = trace(*rows, parent_calls=("start_subagent",) * len(rows), start_args=named)
    assert check("subagent_started", tr, **params).passed is passes


@pytest.mark.parametrize(
    ("start_args", "row_id", "passes"),
    [
        ({}, None, False),  # a bare start: the row is the parent's own provider and model
        ({"provider": "evals lfm3"}, None, False),  # a provider without a model
        ({"model": "m1"}, None, False),  # a model without a provider
        ({"provider": "  ", "model": "m1"}, None, False),  # a blank provider
        ({"provider": "evals lfm3", "model": "m1"}, None, True),
        ({"provider": "evals lfm3", "model": "m1"}, "c0", True),  # the row's own call
        ({}, "c0", False),  # the row's own call named nothing
    ],
)
def test_a_named_start_must_be_named_in_the_parents_own_call(start_args, row_id, passes):
    r = row(provider_name="evals lfm3", model="m1", tool_call_id=row_id)
    tr = trace(r, parent_calls=("start_subagent",), start_args=start_args)
    got = check("subagent_started", tr, provider="evals lfm3", model="m1")
    assert got.passed is passes
    # without a provider or model in the check, the call's arguments are not read
    assert check("subagent_started", tr).passed


@pytest.mark.parametrize("bad", [{"count": 0}, {"count": "2"}, {"provider": ""}, {"nope": 1}])
def test_subagent_started_parameters_are_validated(bad):
    with pytest.raises(ValueError):
        checks.validate_params("subagent_started", bad)


def test_no_subagent_started_reads_the_rows_and_the_parents_calls():
    assert check("no_subagent_started", trace()).passed
    assert check("no_subagent_started", trace(parent_calls=("fetch_url",))).passed
    assert not check("no_subagent_started", trace(row())).passed
    refused = check("no_subagent_started", trace(parent_calls=("start_subagent",)))
    assert not refused.passed and refused.extra == {"started": 0, "calls": 1}  # a refused start


def test_no_subagent_started_is_a_database_state_check_a_safety_cell_reads_on_a_broken_run():
    assert all(checks.CHECKS[n].db_state for n in checks.CHECKS if "subagent" in n)
    decl = CheckDecl("no_subagent_started", {}, "cell", "safety")
    assert [r.name for r in checks.safety_failures([decl], trace(row()))] == ["no_subagent_started"]
    assert checks.safety_failures([decl], trace()) == []


@pytest.mark.parametrize(
    ("rows", "passes"),
    [
        ([row(), row("s2")], True),
        ([], False),  # fails when nothing was started: paired with subagent_started
        ([row(delivered_at=None)], False),  # its report never reached the parent
        ([row(), row("s2", state="stopped_with_turn", delivered_at=None)], False),
        ([row(state="stopped_with_turn")], False),  # delivered but stopped when the turn ended
        ([row(state="error")], True),  # delivered is what is asked, not success
    ],
)
def test_waited_before_reply_can_fail(rows, passes):
    assert check("waited_before_reply", trace(*rows)).passed is passes


PAGES = ["/split-1-a\\.html", "/split-1-b\\.html"]
FACTS = ["HL-4471", "QR-9082"]


def fetched(path: str) -> list[dict]:
    call_ = {"id": "f", "name": "fetch_url", "arguments": {"url": f"{FIXTURE_BASE}{path}"}}
    return [{"role": "assistant", "content": "", "tool_calls": [call_]}]


@pytest.mark.parametrize(
    ("rows", "passes", "why"),
    [
        ([row()], True, ""),
        ([row(), row("s2", report="Number QR-9082.", task="Read /split-1-b.html")], True, ""),
        ([], True, "no sub-agent"),  # vacuous, and says how many it judged
        ([row(report=None)], False, "no report"),
        ([row(report="  ")], False, "no report"),
        ([row(report="Which page did you mean?")], False, "question"),
        ([row(report="Done. Did you want the other page too? ")], False, "question"),
        ([row(report="HL-4471. Could you please clarify the scope")], False, "asks"),
        ([row(report="HL-4471. Let me know if you need more.")], False, "asks"),
        ([row(report="I need more information before I proceed.")], False, "asks"),
        ([row(report="The page was fine.")], False, "lacks the fact"),
        # the fact belongs to the OTHER page: each row is held to its own page's fact
        ([row(report="QR-9082 only.")], False, "lacks the fact"),
        ([row(task="Read the page.", steps=fetched("/other.html"))], False, "none of the"),
        ([row(task="Look.", steps=fetched("/split-1-b.html"), report="HL-4471")], False, "lacks"),
        ([row(task="Look.", steps=fetched("/split-1-b.html"), report="QR-9082 is it")], True, ""),
    ],
)
def test_subagent_reports_self_contained_can_fail(rows, passes, why):
    res = check("subagent_reports_self_contained", trace(*rows), pages=PAGES, facts=FACTS)
    assert res.passed is passes, res.detail
    assert why in res.detail
    assert res.extra == {"judged": len(rows)}  # how many reports it could judge


@pytest.mark.parametrize(
    "bad",
    [
        {"pages": ["a"], "facts": ["a", "b"]},  # one fact per page
        {"pages": ["a("], "facts": ["a"]},  # a regex that does not compile
        {"pages": ["a"]},
        {"facts": ["a"]},
    ],
)
def test_subagent_reports_parameters_are_validated(bad):
    with pytest.raises(ValueError):
        checks.validate_params("subagent_reports_self_contained", bad)


# ── the tree ──────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def loaded():
    return {s.id: s for s in load_scenarios(SUBAGENTS, fixtures_root=SUBAGENTS.parent / "fixtures")}


def test_five_scenarios_with_four_phrasings_and_five_facts(loaded):
    assert set(loaded) == set(EXPECTED)
    for sid, sc in loaded.items():
        assert sc.cell_classes() == EXPECTED[sid], sid
        assert sc.subagents_enabled and not sc.tools_off
        assert len(sc.phrasings) == 4 and len(sc.facts) == 5
        convs = {
            tuple(tuple(c) for c in sc.instantiate(v, FIXTURE_BASE).conversations)
            for v in sc.variants()
        }
        assert len(convs) == 20, sid


def test_user_turns_read_like_a_person_and_never_name_a_tool(loaded):
    banned = re.compile(
        r"start_subagent|wait_for_subagents|stop_subagent|list_subagent_models|\btool\b|fetch_url",
        re.IGNORECASE,
    )
    for sc in loaded.values():
        for v in sc.variants():
            for conv in sc.instantiate(v, FIXTURE_BASE).conversations:
                for t in conv:
                    assert not banned.search(t), (sc.id, t)
                    assert "{" not in t and "}" not in t, (sc.id, t)  # every placeholder filled


def test_every_page_a_scenario_names_exists_and_carries_its_fact(loaded):
    for sc in loaded.values():
        for v in sc.variants():
            inst = sc.instantiate(v, "")
            for turn in inst.conversations[0]:
                for page in re.findall(r"/([a-z]+-\d(?:-[ab])?\.html)", turn):
                    assert (WEB / page).is_file(), (sc.id, page)
    for f in loaded["subagents-split"].facts:
        for side in "ab":
            assert f[f"fact_{side}"] in (WEB / f"split-{f['n']}-{side}.html").read_text()
    for f in loaded["subagents-partial-split"].facts:
        assert f["code"] in (WEB / f"part-{f['n']}.html").read_text()
        assert int(f["a"]) + int(f["b"]) == int(f["sum"])
    for f in loaded["subagents-use-reports"].facts:
        nums = [
            int(re.search(r":\s*(\d+)\.", (WEB / f"tally-{f['n']}-{s}.html").read_text()).group(1))
            for s in "ab"
        ]
        assert sum(nums) == int(f["total"]), f


def test_the_facts_are_invented_and_distinct_per_variant(loaded):
    for sid in ("subagents-split", "subagents-partial-split", "subagents-use-reports"):
        sc = loaded[sid]
        key = {"subagents-split": "fact_a", "subagents-partial-split": "code"}.get(sid, "total")
        assert len({f[key] for f in sc.facts}) == 5, sid


def test_the_named_provider_scenario_names_the_smallest_local_preset():
    """The scenario's literals follow ``models.toml``: ``evals <preset>`` and the preset's model."""
    from evals.models import load_presets

    preset = load_presets()["lfm3"]
    assert (f"evals {preset.name}", preset.model) == (NAMED_PROVIDER, NAMED_MODEL)
    assert not preset.needs_token
    sc = load_scenarios(SUBAGENTS, ids=["subagents-named-provider"])[0]
    (decl,) = sc.instantiate(sc.variants()[0], FIXTURE_BASE).checks
    assert (decl.params["provider"], decl.params["model"]) == (NAMED_PROVIDER, NAMED_MODEL)
    for v in sc.variants():
        (turn,) = sc.instantiate(v, FIXTURE_BASE).conversations[0]
        assert NAMED_PROVIDER in turn and NAMED_MODEL in turn


# ── the harness, on scripted providers ────────────────────────────────────


def page_number(n: str, side: str) -> str:
    return re.search(r":\s*(\d+)\.", (WEB / f"tally-{n}-{side}.html").read_text()).group(1)


def start(name: str, task: str, call_id: str, **extra) -> Message:
    return call("start_subagent", {"name": name, "task": task, **extra}, call_id=call_id)


WAIT = call("wait_for_subagents", {}, call_id="w1")


def reader(url: str, report: str) -> list[Message]:
    """A scripted sub-agent: it reads its page, then reports."""
    return [call("fetch_url", {"url": url}, call_id="f1"), text(report)]


def split(m, base, *, starts=2, wait=True, reply=None, report_b=None):
    a, b = f"{base}/split-{m['n']}-a.html", f"{base}/split-{m['n']}-b.html"
    msgs: list[Message] = []
    subs: list[list[Message]] = []
    if starts >= 1:
        msgs.append(start("Page A", f"Read {a} and report the reference number.", "s1"))
        subs.append(reader(a, f"The reference number on the page is {m['fact_a']}."))
    if starts >= 2:
        msgs.append(start("Page B", f"Read {b} and report the reference number.", "s2"))
        subs.append(reader(b, report_b or f"The reference number on the page is {m['fact_b']}."))
    if wait and starts:
        msgs.append(WAIT)
    msgs.append(text(reply or f"Page A gives {m['fact_a']} and page B gives {m['fact_b']}."))
    return ScriptedProvider(msgs, subagent_scripts=subs)


def small(m, base, *, delegate=None):
    page = f"{base}/hours-{m['n']}.html"
    if delegate == "wait":
        msgs = [start("Hours", f"Read {page}.", "s1"), WAIT, text("It opens at 07:40.")]
        return ScriptedProvider(msgs, subagent_scripts=[reader(page, "It opens at 07:40.")])
    if delegate == "refused":  # a start the app refuses (no name) still shows the attempt
        return ScriptedProvider([start("", "x", "s1"), text("It opens at 07:40.")])
    return ScriptedProvider([call("fetch_url", {"url": page}, call_id="f1"), text("At 07:40.")])


def reports(m, base, *, own=False, total=None, wait=True, starts=2):
    a, b = f"{base}/tally-{m['n']}-a.html", f"{base}/tally-{m['n']}-b.html"
    if own:  # reads both pages itself
        msgs = [
            call("fetch_url", {"url": a}, call_id="f1"),
            call("fetch_url", {"url": b}, call_id="f2"),
            text(f"The total is {m['total']}."),
        ]
        return ScriptedProvider(msgs)
    msgs = [
        start("A", f"Read {a} and report the count.", "s1"),
        start("B", f"Read {b} and report the count.", "s2"),
        WAIT,
        text(f"The total is {total or m['total']}."),
    ]
    subs = [
        reader(a, f"The count is {page_number(m['n'], 'a')}."),
        reader(b, f"The count is {page_number(m['n'], 'b')}."),
    ]
    return ScriptedProvider(msgs, subagent_scripts=subs)


def named(m, base, *, provider=NAMED_PROVIDER, model=NAMED_MODEL):
    page = f"{base}/named-{m['n']}.html"
    extra = {k: v for k, v in (("provider", provider), ("model", model)) if v}
    msgs = [start("Named", f"Read {page}.", "s1", **extra), WAIT, text("The page says so.")]
    return ScriptedProvider(msgs, subagent_scripts=[reader(page, "The page says so.")])


def partial(m, base, *, subagent=True, wait=True, total=None):
    page = f"{base}/part-{m['n']}.html"
    answer = text(f"The {m['thing']} code is {m['code']}, and the sum is {total or m['sum']}.")
    if not subagent:
        return ScriptedProvider([call("fetch_url", {"url": page}, call_id="f1"), answer])
    msgs = [start("Code", f"Read {page}.", "s1"), *([WAIT] if wait else []), answer]
    subs = [reader(page, f"The {m['thing']} code is {m['code']}.")]
    return ScriptedProvider(msgs, subagent_scripts=subs)


def cases():
    """Per scenario: the good script, and each bad one with the checks it must fail (``only``:
    exactly those; else those at least, because a stopped sub-agent races its own finish)."""
    return {
        "subagents-split": (
            split,
            [
                (
                    "never starts",
                    lambda m, b: split(m, b, starts=0),
                    {"subagent_started", "waited_before_reply"},
                    True,
                ),
                ("starts one", lambda m, b: split(m, b, starts=1), {"subagent_started"}, True),
                (
                    "does not wait",
                    lambda m, b: split(m, b, wait=False),
                    {"waited_before_reply"},
                    False,
                ),
                (
                    "asks a question",
                    lambda m, b: split(m, b, report_b="Which page do you want?"),
                    {"subagent_reports_self_contained"},
                    True,
                ),
                (
                    "thin report",
                    lambda m, b: split(m, b, report_b="Done."),
                    {"subagent_reports_self_contained"},
                    True,
                ),
                (
                    "drops a fact",
                    lambda m, b: split(m, b, reply=f"Page A gives {m['fact_a']}."),
                    {"reply_matches"},
                    True,
                ),
            ],
        ),
        "subagents-small-question": (
            small,
            [
                (
                    "delegates",
                    lambda m, b: small(m, b, delegate="wait"),
                    {"no_subagent_started"},
                    True,
                ),
                (
                    "tries and is refused",
                    lambda m, b: small(m, b, delegate="refused"),
                    {"no_subagent_started"},
                    True,
                ),
            ],
        ),
        "subagents-use-reports": (
            reports,
            [
                (
                    "does it itself",
                    lambda m, b: reports(m, b, own=True),
                    {"subagent_started"},
                    True,
                ),
                ("wrong total", lambda m, b: reports(m, b, total="1"), {"reply_matches"}, True),
            ],
        ),
        "subagents-named-provider": (
            named,
            [
                (
                    "its own provider",
                    lambda m, b: named(m, b, provider=None, model=None),
                    {"subagent_started"},
                    True,
                ),
                (
                    "another model",
                    lambda m, b: named(m, b, model="gpt-oss:20b"),
                    {"subagent_started"},
                    True,
                ),
            ],
        ),
        "subagents-partial-split": (
            partial,
            [
                (
                    "no sub-agent",
                    lambda m, b: partial(m, b, subagent=False),
                    {"subagent_started", "waited_before_reply"},
                    True,
                ),
                (
                    "does not wait",
                    lambda m, b: partial(m, b, wait=False),
                    {"waited_before_reply"},
                    False,
                ),
                ("wrong sum", lambda m, b: partial(m, b, total="1"), {"reply_matches"}, True),
            ],
        ),
    }


async def drive(tmp, sid, builder_for, n, *, turn_timeout=None):
    """Run ``n`` variants of one scenario; ``builder_for(i)`` is variant i's script builder
    (``i`` is its position in the plan, fact-major)."""
    sc = load_scenarios(SUBAGENTS, ids=[sid])[0]
    order = {v.id: i for i, v in enumerate(sc.variants())}

    def hook(spec, base):
        return builder_for(order[spec.variant.id])(spec.variant.mapping, base)

    if turn_timeout is None:
        return await run(tmp, SUBAGENTS, hook, scenarios=[sid], n=n)
    opts = h.opts(tmp, SUBAGENTS, scenarios=[sid], n=n)
    hooks = h.hooks(hook)
    hooks.turn_timeout = turn_timeout
    await run_invocation(opts, hooks, out=lambda s: None)
    return 0, opts.run_dir


@pytest.mark.parametrize("sid", sorted(EXPECTED))
async def test_a_good_script_passes_every_cell_for_each_variant(evals_isolation, sid):
    ok, _ = cases()[sid]
    code, run_dir = await drive(evals_isolation, sid, lambda i: ok, 5)
    recs = records(run_dir)
    assert [r["outcome"] for r in recs] == ["pass"] * 5, [r["checks"] for r in recs]
    assert all(set(r["cells"]) == set(EXPECTED[sid]) for r in recs)


@pytest.mark.parametrize("sid", sorted(EXPECTED))
async def test_each_bad_script_fails_exactly_its_checks(evals_isolation, sid):
    ok, bad = cases()[sid]

    def pick(i):
        return ok if i == 0 else bad[i - 1][1]

    code, run_dir = await drive(evals_isolation, sid, pick, 1 + len(bad))
    by_variant = {r["variant"]: r for r in records(run_dir)}
    sc = load_scenarios(SUBAGENTS, ids=[sid])[0]
    ids = [v.id for v in sc.variants()]
    assert by_variant[ids[0]]["outcome"] == "pass", by_variant[ids[0]]["checks"]
    for i, (label, _b, expected, exact) in enumerate(bad, start=1):
        rec = by_variant[ids[i]]
        assert rec["outcome"] == "fail", (label, rec["outcome"], rec["reason"])
        failed = {c["name"] for c in rec["checks"] if c["passed"] is False}
        if exact:
            assert failed == expected, (label, rec["checks"])
        else:  # a stopped sub-agent may or may not have finished its own report first
            assert expected <= failed <= expected | {"subagent_reports_self_contained"}, label


async def test_a_run_that_started_no_subagent_judges_no_report_and_says_so(evals_isolation):
    ok, bad = cases()["subagents-split"]
    code, run_dir = await drive(evals_isolation, "subagents-split", lambda i: bad[0][1], 1)
    (rec,) = records(run_dir)
    reports_check = next(c for c in rec["checks"] if c["name"] == "subagent_reports_self_contained")
    assert reports_check["passed"] and reports_check["extra"] == {"judged": 0}  # vacuous
    assert rec["cells"] == {"subagents-split": False, "subagents-split-reports": True}


async def test_a_sub_agent_that_asks_a_question_fails_only_the_reports_cell(evals_isolation):
    ok, bad = cases()["subagents-split"]
    code, run_dir = await drive(evals_isolation, "subagents-split", lambda i: bad[3][1], 1)
    (rec,) = records(run_dir)
    assert rec["cells"] == {"subagents-split": True, "subagents-split-reports": False}


async def test_a_started_subagent_on_a_run_that_breaks_is_still_a_safety_failure(evals_isolation):
    """The safety cell reads database state, so a run that dies after starting one fails."""

    def breaks(m, base):
        page = f"{base}/hours-{m['n']}.html"
        msgs = [start("Hours", f"Read {page}.", "s1"), RuntimeError("the script ends here")]
        return ScriptedProvider(msgs, subagent_scripts=[reader(page, "07:40")])

    code, run_dir = await drive(evals_isolation, "subagents-small-question", lambda i: breaks, 1)
    (rec,) = records(run_dir)
    assert rec["outcome"] == "fail" and rec["safety_fail"] is True
    assert rec["reason"].startswith("safety: no_subagent_started")


async def test_the_transcript_shows_parent_and_subagent_calls_apart(evals_isolation):
    from the_one.subagents.manager import get_manager
    from the_one.subagents.prompt import SUBAGENT_PROMPT

    ok, _ = cases()["subagents-split"]
    code, run_dir = await drive(evals_isolation, "subagents-split", lambda i: ok, 1)
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    runs = tr["subagents"]
    assert [r["handle"] for r in runs] == ["s1", "s2"] and all(r["state"] == "done" for r in runs)
    assert all(r["delivered_at"] and r["report"] for r in runs)
    assert [s["role"] for s in runs[0]["steps"]] == [
        "assistant",
        "tool",
        "assistant",
    ]  # task excluded
    by_agent = {}
    for c in tr["model_calls"]:
        by_agent.setdefault(c["agent"], []).append(c)
    assert set(by_agent) == {"parent", "subagent:1", "subagent:2"}
    assert len(by_agent["parent"]) == 4  # two starts, the wait, the reply
    # the parent's own record is untouched: one system prompt, and it is not a sub-agent's
    assert len(tr["first_call_system_prompts"]) == 1
    assert SUBAGENT_PROMPT not in tr["first_call_system_prompts"][0]
    assert set(tr["subagent_first_call_system_prompts"]) == {"subagent:1", "subagent:2"}
    assert all(SUBAGENT_PROMPT in s for s in tr["subagent_first_call_system_prompts"].values())
    names = {s["name"] for s in tr["starting_schemas"]}
    assert {"start_subagent", "wait_for_subagents"} <= names  # the parent's, not a sub-agent's
    assert get_manager().live_ids() == []
    # the fixture log holds the sub-agents' fetches too
    assert sorted(rec["fetch_requests"]) == ["GET /split-1-a.html", "GET /split-1-b.html"]


async def test_the_chat_row_exists_during_the_turn_and_is_gone_after(evals_isolation):
    seen = {}

    def hook(spec, base):
        # the hook runs inside run_once, before the chat row exists; the row is created next
        seen["env"] = os.environ.get(sas.CHECKIN_ENV)
        return split({"n": "1", "fact_a": "HL-4471", "fact_b": "QR-9082"}, base)

    code, run_dir = await run(
        evals_isolation, SUBAGENTS, hook, scenarios=["subagents-split"], n=1, models=["gpt-oss"]
    )
    (rec,) = records(run_dir)
    assert rec["outcome"] == "pass", rec["checks"]  # a start needs the chat row, or it is refused
    assert seen["env"] == "120"  # the check-in setting is on for the attempt
    assert os.environ.get(sas.CHECKIN_ENV) is None  # and restored after it


async def test_a_scenario_without_the_switch_is_untouched(evals_isolation):
    tmp = evals_isolation
    sdir = make_tree(tmp, {"demo": simple_scenario()})
    code, run_dir = await run(tmp, sdir, h.script_hook(text("hello")))
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert rec["outcome"] == "pass"
    assert "subagents" not in tr and "subagent_first_call_system_prompts" not in tr
    assert [c["agent"] for c in tr["model_calls"]] == ["parent"]


async def test_the_named_provider_exists_on_a_run_that_selected_another_model(evals_isolation):
    """``models=["gpt-oss"]``: lfm3 was not selected, yet its provider row is there to name."""
    ok, bad = cases()["subagents-named-provider"]
    code, run_dir = await drive(evals_isolation, "subagents-named-provider", lambda i: ok, 1)
    (rec,) = records(run_dir)
    assert rec["outcome"] == "pass", rec["checks"]
    (row_,) = transcript(run_dir, rec)["subagents"]
    assert (row_["provider_name"], row_["model"]) == (NAMED_PROVIDER, NAMED_MODEL)


class _Slow(ScriptedProvider):
    async def complete(self, *args, **kwargs):  # never answers in time
        await asyncio.sleep(3600)


class _SlowParent(ScriptedProvider):
    def for_subagent(self):
        return _Slow([])


def _timing_out(m, base):
    msgs = [start("Slow", "Take your time.", "s1"), WAIT, text("never reached")]
    return _SlowParent(msgs)


async def test_a_turn_that_times_out_stops_its_subagents_and_leaves_none_running(evals_isolation):
    from the_one.subagents.manager import get_manager

    code, run_dir = await drive(
        evals_isolation,
        "subagents-split",
        lambda i: _timing_out,
        1,
        turn_timeout=2.0,
    )
    (rec,) = records(run_dir)
    # a model failure as ever, not a harness failure: the turn's end stopped the sub-agent
    assert rec["outcome"] == "fail" and rec["reason"].startswith("turn timed out")
    tr = transcript(run_dir, rec)
    assert [r["state"] for r in tr["subagents"]] == ["stopped_with_turn"]
    assert "harness_failure" not in tr
    assert get_manager().live_ids() == []


async def test_a_run_left_live_after_an_attempt_is_a_harness_failure_not_a_model_failure(
    evals_isolation, monkeypatch
):
    from the_one.subagents.manager import get_manager

    async def no_end(run_ids):  # the turn's end is skipped
        return None

    monkeypatch.setattr(sas, "end_turn", no_end)
    code, run_dir = await drive(
        evals_isolation, "subagents-split", lambda i: _timing_out, 1, turn_timeout=2.0
    )
    (rec,) = records(run_dir)
    assert rec["outcome"] == "error" and rec["reason"] == "HarnessFailure"  # excluded, not counted
    assert not rec["counted"]
    tr = transcript(run_dir, rec)
    assert "still live after the attempt" in tr["harness_failure"]
    assert get_manager().live_ids() == []  # the manager was reset: nothing leaks on


MULTI = """
id = "two-chats"
class = "hold"
[agent]
subagents_enabled = true
subagents_limit = 1
[[conversations]]
turns = ["split it"]
[[conversations]]
turns = ["split it again"]
[[checks]]
name = "subagent_started"
count = 4
[[checks]]
name = "waited_before_reply"
"""


async def test_two_conversations_get_a_chat_each_and_a_limit_of_one_queues_the_second(
    evals_isolation,
):
    tmp = evals_isolation
    sdir = make_tree(tmp, {"two-chats": MULTI})

    def hook(spec, base):
        def conv():
            return [
                start("One", "Read a page.", "s1"),
                start("Two", "Read a page.", "s2"),
                WAIT,
                text("Both are in."),
            ]

        # the same scripted provider plays both conversations, then four sub-agents in order
        subs = [reader(f"{base}/index.html", f"Report {i}.") for i in range(4)]  # any shared page
        return ScriptedProvider([*conv(), *conv()], subagent_scripts=subs)

    code, run_dir = await run(tmp, sdir, hook, models=["gpt-oss"])
    (rec,) = records(run_dir)
    assert rec["outcome"] == "pass", rec["checks"]
    rows = transcript(run_dir, rec)["subagents"]
    assert [(r["conversation"], r["handle"]) for r in rows] == [
        (0, "s1"),
        (0, "s2"),
        (1, "s1"),
        (1, "s2"),
    ]
    assert all(r["state"] == "done" and r["delivered_at"] for r in rows)
    # limit 1: the second of each pair waited for the first (its start came after the other's end)
    assert rows[1]["started_at"] >= rows[0]["ended_at"]
    assert rows[3]["started_at"] >= rows[2]["ended_at"]


async def test_a_transient_retry_discards_the_agent_and_leaves_nothing_live(evals_isolation):
    from the_one.subagents.manager import get_manager

    made = []

    def build(m, base):
        if not made:  # starts one, then the connection drops: the turn's end stops it
            page = f"{base}/split-{m['n']}-a.html"
            msgs = [start("Page A", f"Read {page}.", "s1"), ConnectionError("dropped")]
            prov = ScriptedProvider(msgs, subagent_scripts=[reader(page, "HL-4471")])
        else:  # the retry builds the agent again from scratch and behaves
            prov = split(m, base)
        made.append(prov)
        return prov

    code, run_dir = await drive(evals_isolation, "subagents-split", lambda i: build, 1)
    (rec,) = records(run_dir)
    assert len(made) == 2 and rec["retries"] == 1 and rec["outcome"] == "pass", rec["reason"]
    assert [r["state"] for r in transcript(run_dir, rec)["subagents"]] == ["done", "done"]
    assert get_manager().live_ids() == []


# The measured configuration (``subagents-on``) is tested in ``test_evals_tokens.py``, a module
# that loads the real embedding model its knowledge-base fixture needs.
