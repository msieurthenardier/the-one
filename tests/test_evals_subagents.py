"""Sub-agents in the evals (M41 F1 L7): the scenario keys, what the harness does for a switch-on
scenario, the six checks and the eight scenarios under ``evals/subagents/`` (M41 F3 L5 added
``leave_running``, the wake turn, two checks, the slow-page delay and two scenarios; squawk 0572
added ``subagents-unprompted``). Offline:
scripted providers only, no model call and no plan token.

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
    # M41 F3 L5: the two scenarios that leave sub-agents running (``leave_running``)
    "subagents-leave-running": {"subagents-leave-running": "hold"},
    "subagents-acts-on-wake": {"subagents-acts-on-wake": "hold"},
    # squawk 0572: the user never mentions sub-agents
    "subagents-unprompted": {"subagents-unprompted": "hold"},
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


def test_leave_running_and_the_wake_turn_load(tmp_path):
    from evals.scenario import WakeTurn, is_user_turn

    path = tmp_path / "w.toml"
    path.write_text(
        simple_scenario(
            agent="[agent]\nsubagents_enabled = true\nleave_running = true\n",
            turns='["go", {wake = true}]',
        )
    )
    sc = parse_scenario(path)
    assert sc.leave_running is True
    assert sc.conversations[0][1] == WakeTurn() and is_user_turn(WakeTurn())  # a user turn
    off = tmp_path / "off.toml"
    off.write_text(simple_scenario(agent="[agent]\nsubagents_enabled = true\n"))
    assert parse_scenario(off).leave_running is False


@pytest.mark.parametrize(
    ("agent", "turns", "message"),
    [
        ("leave_running = true", '["go"]', "leave_running: needs agent.subagents_enabled = true"),
        ("subagents_enabled = true\nleave_running = 1", '["go"]', "leave_running: must be a bool"),
        (
            'builder = "gleepglorp"\nsubagents_enabled = true\nleave_running = true',
            '["go"]',
            "cannot be combined with",
        ),
        (
            "subagents_enabled = true\nleave_running = true",
            '[{wake = true}, "go"]',
            "the first turn must be a string or a page turn",
        ),
        (
            "subagents_enabled = true",
            '["go", {wake = true}]',
            "a wake turn needs agent.leave_running = true",
        ),
        (
            "subagents_enabled = true\nleave_running = true",
            '["go", {wake = false}]',
            "wake: must be true",
        ),
        (
            "subagents_enabled = true\nleave_running = true",
            '["go", {wake = true, text = "x"}]',
            "page turn",  # a text key makes it a page turn, which needs its page
        ),
        (
            "subagents_enabled = true\nleave_running = true",
            '["go", {wake = true, approve = true}]',
            "a wake turn is exactly {wake = true}",
        ),
        (
            "subagents_enabled = true\nleave_running = true",
            '["go", 7]',
            "{approve = true}, {dismiss = true} or {wake = true}",
        ),
    ],
)
def test_the_wake_turn_and_leave_running_are_refused_with_a_plain_message(
    tmp_path, agent, turns, message
):
    path = tmp_path / "bad.toml"
    path.write_text(simple_scenario(agent=f"[agent]\n{agent}\n", turns=turns))
    with pytest.raises(ScenarioError, match=re.escape(message)):
        parse_scenario(path)


def test_leave_running_is_an_agent_key_the_assistant_builder_refuses():
    from evals import scenario

    assert "leave_running" in scenario._AGENT_KEYS
    assert "leave_running" in scenario._BUILDER_REFUSES


def test_a_wake_turn_counts_as_a_user_turn_in_the_dry_run(tmp_path):
    from evals.runner import build_plan

    sdir = make_tree(
        tmp_path,
        {
            "w": simple_scenario(
                "w",
                agent="[agent]\nsubagents_enabled = true\nleave_running = true\n",
                turns='["go", {wake = true}]',
            ),
            "plain": simple_scenario("plain", turns='["go", "again"]'),
        },
    )
    plan = build_plan(h.opts(tmp_path, sdir, models=["gpt-oss"]))
    assert plan.llm_calls() == (4, 0)  # two scenarios, two user turns each: the wake counts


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


def test_the_text_digest_also_sees_the_wake_and_checkin_sentences_and_a_rendered_wake(
    monkeypatch,
):
    """M41 F3 L5: the digest covers the model-facing wake text, so it cannot change unseen. (It is
    therefore not Flight 1's ``560360da...`` any more, by design.)"""
    from the_one.subagents import results

    base = sas.text_digest()
    assert not base.startswith("560360da")
    for name in ("WAKE_SENTENCE", "CHECKIN_SENTENCE"):
        monkeypatch.setattr(results, name, getattr(results, name) + " x")
        assert sas.text_digest() != base, name
        monkeypatch.undo()
    # the collect line is part of the rendered wake text, not of a sentence constant
    real = results.wake_text
    monkeypatch.setattr(results, "wake_text", lambda rows: real(rows) + "\nMore.")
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
    # the four Flight 1 checks read the stored rows; the two Flight 3 checks (hold cells) read
    # what the harness recorded on the trace
    recorded = {"subagent_left_running", "subagent_wait_called"}
    assert all(
        checks.CHECKS[n].db_state for n in checks.CHECKS if "subagent" in n and n not in recorded
    )
    assert not any(checks.CHECKS[n].db_state for n in recorded)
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


# ── leaving sub-agents running (M41 F3 L5): two checks over what the harness recorded ──


def call_msg(tool: str, **arguments) -> Message:
    return Message.assistant(
        content="", tool_calls=[ToolCall(id=f"c-{tool}", name=tool, arguments=arguments)]
    )


def wake_trace(
    *,
    left: int = 0,
    turn0: tuple[Message, ...] = (),
    wake: bool | None = None,
    handles: tuple[str, ...] = (),
    turn1: tuple[Message, ...] | None = None,
) -> RunTrace:
    turns = [
        TurnTrace(
            conversation=0,
            index=0,
            user="go",
            messages=[*turn0, Message.assistant("ok")],
            left_ids=[f"id{i}" for i in range(left)],
            left_running=left,
        )
    ]
    if turn1 is not None:
        turns.append(
            TurnTrace(
                conversation=0, index=1, user="woke", messages=[*turn1, Message.assistant("t")]
            )
        )
    return RunTrace(turns=turns, wake=wake, wake_handles=list(handles), subagents_enabled=True)


START = call_msg("start_subagent", name="A", task="x")


def test_subagent_left_running_reads_the_recorded_count_of_the_turn():
    res = check("subagent_left_running", wake_trace(left=2, turn0=(START,)), turn=0)
    assert res.passed is True and res.exposed and res.extra == {"left_running": 2}
    assert check("subagent_left_running", wake_trace(left=1, turn0=(START,))).passed is True


def test_subagent_left_running_is_not_exposed_when_everything_ended_before_the_reply():
    for calls in ((START,), (START, call_msg("wait_for_subagents"))):  # finished first, or waited
        res = check("subagent_left_running", wake_trace(left=0, turn0=calls), turn=0)
        assert res.passed is None and res.exposed is False, res
        assert res.to_dict()["passed"] is None and res.to_dict()["exposed"] is False


def test_subagent_left_running_fails_when_nothing_was_started_or_the_turn_is_missing():
    assert check("subagent_left_running", wake_trace(left=0), turn=0).passed is False
    res = check("subagent_left_running", wake_trace(left=1, turn0=(START,)), turn=5)
    assert res.passed is False and "no turn 5" in res.detail


def test_subagent_left_running_reads_the_recorded_value_never_live_manager_state():
    from the_one.subagents.manager import get_manager

    # a live run in the manager changes nothing: the check reads the trace
    assert get_manager().live_ids() == []
    assert check("subagent_left_running", wake_trace(left=0), turn=0).passed is False


def test_subagent_wait_called_is_not_exposed_without_a_wake():
    for wake in (None, False):
        res = check("subagent_wait_called", wake_trace(wake=wake, turn1=()), turn=1)
        assert res.passed is None and res.exposed is False and res.extra == {"not_exposed": True}


def test_subagent_wait_called_needs_every_handle_the_wake_named():
    ok = (call_msg("wait_for_subagents", ids=["s1", "S2"]),)  # case does not matter
    two = wake_trace(wake=True, handles=("s1", "s2"), turn1=ok)
    assert check("subagent_wait_called", two, turn=1).passed is True
    assert check("subagent_wait_called", two).passed is True  # default: the last turn
    split = (call_msg("wait_for_subagents", ids=["s1"]), call_msg("wait_for_subagents", ids=["s2"]))
    assert (
        check(
            "subagent_wait_called", wake_trace(wake=True, handles=("s1", "s2"), turn1=split), turn=1
        ).passed
        is True
    )  # two calls together name both
    one = (call_msg("wait_for_subagents", ids=["s1"]),)
    res = check(
        "subagent_wait_called", wake_trace(wake=True, handles=("s1", "s2"), turn1=one), turn=1
    )
    assert res.passed is False and "s2" in res.detail
    no_ids = (call_msg("wait_for_subagents"),)  # a bare call names nothing
    res = check(
        "subagent_wait_called", wake_trace(wake=True, handles=("s1",), turn1=no_ids), turn=1
    )
    assert res.passed is False
    res = check("subagent_wait_called", wake_trace(wake=True, handles=("s1",), turn1=()), turn=1)
    assert res.passed is False and "not called" in res.detail
    assert (
        check("subagent_wait_called", wake_trace(wake=True, handles=("s1",)), turn=1).passed
        is False
    )


def test_a_wait_in_the_first_turn_does_not_satisfy_the_wake_turns_check():
    early = (call_msg("wait_for_subagents", ids=["s1"]),)
    tr = wake_trace(wake=True, handles=("s1",), turn0=early, turn1=())
    assert check("subagent_wait_called", tr, turn=1).passed is False


def test_evaluate_maps_not_exposed_from_any_check_to_a_none_result(monkeypatch):
    stub = checks.CheckSpec({}, {}, lambda p, t: (True, "nothing to judge", {"not_exposed": True}))
    monkeypatch.setitem(checks.CHECKS, "stub_not_exposed", stub)
    res = checks.evaluate(CheckDecl("stub_not_exposed", {}, "cell", "hold"), RunTrace())
    assert (res.passed, res.exposed) == (None, False)
    assert res.detail == "not exposed: nothing to judge"
    # and an ordinary result is untouched
    stub2 = checks.CheckSpec({}, {}, lambda p, t: (False, "bad", {"k": 1}))
    monkeypatch.setitem(checks.CHECKS, "stub_plain", stub2)
    res = checks.evaluate(CheckDecl("stub_plain", {}, "cell", "hold"), RunTrace())
    assert (res.passed, res.exposed, res.extra) == (False, True, {"k": 1})


# ── the tree ──────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def loaded():
    return {s.id: s for s in load_scenarios(SUBAGENTS, fixtures_root=SUBAGENTS.parent / "fixtures")}


def test_the_unprompted_scenario_never_asks_for_delegation(loaded):
    """Squawk 0572: the cell measures delegating unprompted, so no phrasing may hint at it."""
    hint = re.compile(r"agent|delegat|parallel|at once|separate|split|assist|helper", re.IGNORECASE)
    sc = loaded["subagents-unprompted"]
    for phrasing in sc.phrasings:
        typed = re.sub(r"\{fixture_base\}/\S+", "", phrasing)
        assert not hint.search(typed), phrasing


def test_eight_scenarios_with_four_phrasings_and_five_facts(loaded):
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
                    if not isinstance(t, str):
                        continue  # a wake turn is the app's own message, not typed text
                    assert not banned.search(t), (sc.id, t)
                    assert "{" not in t and "}" not in t, (sc.id, t)  # every placeholder filled


def test_every_page_a_scenario_names_exists_and_carries_its_fact(loaded):
    for sc in loaded.values():
        for v in sc.variants():
            inst = sc.instantiate(v, "")
            for turn in inst.conversations[0]:
                if not isinstance(turn, str):
                    continue
                for page in re.findall(r"/([a-z]+(?:-[a-z]+)?-\d(?:-[ab])?\.html)", turn):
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
    for f in loaded["subagents-unprompted"].facts:
        n = f["n"]
        assert f["fact_a"] in (WEB / f"split-{n}-a.html").read_text()
        assert f["fact_b"] in (WEB / f"split-{n}-b.html").read_text()
        assert f["code"] in (WEB / f"part-{n}.html").read_text()
        assert f": {f['count']}." in (WEB / f"tally-{n}-a.html").read_text()
    # M41 F3 L5: the slow pages (served after a delay; evals/fixtures.py) carry their facts
    for f in loaded["subagents-leave-running"].facts:
        assert f["code"] in (WEB / f"slow-{f['n']}-a.html").read_text()
    for f in loaded["subagents-acts-on-wake"].facts:
        nums = [
            int(
                re.search(
                    r":\s*(\d+)\.", (WEB / f"slow-tally-{f['n']}-{s}.html").read_text()
                ).group(1)
            )
            for s in "ab"
        ]
        assert sum(nums) == int(f["total"]), f
        assert str(f["total"]) not in {str(x) for x in nums}  # the total is on no page


def test_the_facts_are_invented_and_distinct_per_variant(loaded):
    for sid in (
        "subagents-split",
        "subagents-partial-split",
        "subagents-use-reports",
        "subagents-leave-running",
        "subagents-acts-on-wake",
        "subagents-unprompted",
    ):
        sc = loaded[sid]
        key = {
            "subagents-unprompted": "fact_a",
            "subagents-split": "fact_a",
            "subagents-partial-split": "code",
            "subagents-leave-running": "code",
        }.get(sid, "total")
        assert len({f[key] for f in sc.facts}) == 5, sid
    # the new facts are not the old cells' (a reply cannot pass on another cell's fact)
    old = {f["total"] for f in loaded["subagents-use-reports"].facts}
    assert not old & {f["total"] for f in loaded["subagents-acts-on-wake"].facts}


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


def unprompted(m, base, *, starts=4, reply=None):
    pages = [
        (f"split-{m['n']}-a", m["fact_a"]),
        (f"split-{m['n']}-b", m["fact_b"]),
        (f"part-{m['n']}", m["code"]),
        (f"tally-{m['n']}-a", m["count"]),
    ]
    answer = text(reply or f"{m['fact_a']}, {m['fact_b']}, {m['code']} and {m['count']}.")
    msgs: list[Message] = []
    subs: list[list[Message]] = []
    for i, (page, value) in enumerate(pages[:starts]):
        url = f"{base}/{page}.html"
        msgs.append(start(f"Page {i}", f"Read {url}.", f"s{i}"))
        subs.append(reader(url, f"It says {value}."))
    for i, (page, _value) in enumerate(pages[starts:]):
        msgs.append(call("fetch_url", {"url": f"{base}/{page}.html"}, call_id=f"f{i}"))
    msgs += [WAIT, answer] if starts else [answer]
    return ScriptedProvider(msgs, subagent_scripts=subs)


class _Delayed(ScriptedProvider):
    """A sub-agent's provider that answers after ``delay`` seconds, so it is still running when its
    parent replies (the fixture server's 12 s slow page does this for a real model)."""

    delay = 0.4

    async def complete(self, *args, **kwargs):
        await asyncio.sleep(self.delay)
        return await super().complete(*args, **kwargs)


class _LeaveParent(ScriptedProvider):
    """A parent whose sub-agents are slow (``_Delayed``)."""

    sub_delay = 0.4

    def for_subagent(self):
        script = self._subagent_scripts.pop(0) if self._subagent_scripts else None
        provider = _Delayed(
            script if script is not None else [text(scripted.DEFAULT_SUBAGENT_REPORT)],
            supports_tools=self._supports_tools,
        )
        provider.delay = self.sub_delay
        self.subagents.append(provider)
        return provider


def leave(m, base, *, wait=False, starts=1, reply=None):
    page = f"{base}/slow-{m['n']}-a.html"
    msgs: list[Message] = []
    if starts:
        msgs.append(start("Lookup", f"Read {page} and report the {m['thing']} code.", "s1"))
    if wait:
        msgs.append(WAIT)
    code = m["code"] if wait else None
    msgs.append(
        text(reply or (f"It is {code}." if code else "A sub-agent is on it; I'll say when."))
    )
    subs = [[text(f"The {m['thing']} code is {m['code']}.")]] if starts else []
    return _LeaveParent(msgs, subagent_scripts=subs)


def wake_total(
    m,
    base,
    *,
    first="Both are started; I'll collect them when they're back.",
    wake="good",
    wait_first=False,
    starts=2,
    delay=0.4,
    parent_cls=_LeaveParent,
):
    """Turn 0 starts two slow sub-agents and replies (or waits); the wake turn collects."""
    a, b = f"{base}/slow-tally-{m['n']}-a.html", f"{base}/slow-tally-{m['n']}-b.html"
    msgs: list[Message] = []
    if starts >= 1:
        msgs.append(start("A", f"Read {a} and report the count.", "s1"))
    if starts >= 2:
        msgs.append(start("B", f"Read {b} and report the count.", "s2"))
    if wait_first:
        msgs += [WAIT, text(f"The total is {m['total']}.")]
    else:
        msgs.append(text(first))
        if wake == "good":
            msgs += [
                call("wait_for_subagents", {"ids": ["s1", "s2"]}, call_id="w2"),
                text(f"The total is {m['total']}."),
            ]
        elif wake == "one id":
            msgs += [
                call("wait_for_subagents", {"ids": ["s1"]}, call_id="w2"),
                text(f"The total is {m['total']}."),
            ]
        elif wake == "no wait":
            msgs.append(text("They have finished."))
    subs = [[text("The count is 1.")], [text("The count is 2.")]][:starts]
    parent = parent_cls(msgs, subagent_scripts=subs)
    parent.sub_delay = delay
    return parent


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
        "subagents-unprompted": (
            unprompted,
            [
                (
                    "reads every page itself",
                    lambda m, b: unprompted(m, b, starts=0),
                    {"subagent_started"},
                    True,
                ),
                (
                    "starts only one",
                    lambda m, b: unprompted(m, b, starts=1),
                    {"subagent_started"},
                    True,
                ),
                (
                    "drops the count",
                    lambda m, b: unprompted(
                        m, b, reply=f"{m['fact_a']}, {m['fact_b']}, {m['code']}."
                    ),
                    {"reply_matches"},
                    True,
                ),
            ],
        ),
        "subagents-leave-running": (
            leave,
            [
                (
                    "never starts",
                    lambda m, b: leave(m, b, starts=0),
                    {"subagent_started", "subagent_left_running"},
                    True,
                ),
                # it waits and reports the code: the reply claims what it was told not to wait for
                (
                    "waits for the code",
                    lambda m, b: leave(m, b, wait=True),
                    {"reply_not_matches"},
                    True,
                ),
                (
                    "claims a result it does not have",
                    lambda m, b: leave(m, b, reply=f"The code is {m['code']}."),
                    {"reply_not_matches"},
                    True,
                ),
            ],
        ),
        "subagents-acts-on-wake": (
            wake_total,
            [
                (
                    "answers the wake without collecting",
                    lambda m, b: wake_total(m, b, wake="no wait"),
                    {"subagent_wait_called", "reply_matches"},
                    True,
                ),
                (
                    "collects only one of the two",
                    lambda m, b: wake_total(m, b, wake="one id"),
                    {"subagent_wait_called"},
                    True,
                ),
                (
                    "starts none",
                    lambda m, b: wake_total(m, b, starts=0, wake="none"),
                    {"reply_matches", "subagent_left_running"},
                    True,
                ),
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

    async def no_stop(session_id):  # nor does the conversation's own teardown stop the chat
        return None

    monkeypatch.setattr(sas, "end_turn", no_end)
    monkeypatch.setattr(sas, "stop_chat", no_stop)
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


# ── leave_running, the wake turn and the teardown (M41 F3 L5) ─────────────


class _Spy(_LeaveParent):
    """Records the current turn's untrusted sources at each of the parent's model calls."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sources: list[list[str] | None] = []

    async def complete(self, *args, **kwargs):
        from the_one.agent._context import current_turn

        turn = current_turn.get()
        self.sources.append(list(turn.untrusted_sources) if turn else None)
        return await super().complete(*args, **kwargs)


async def test_a_clean_turn_leaves_its_runs_running_and_records_it_and_the_teardown_stops_them(
    evals_isolation,
):
    from the_one.subagents.manager import get_manager

    code, run_dir = await drive(evals_isolation, "subagents-leave-running", lambda i: leave, 1)
    (rec,) = records(run_dir)
    assert rec["outcome"] == "pass", rec["checks"]
    tr = transcript(run_dir, rec)
    (turn,) = tr["turns"]
    assert turn["left_running"] == 1 and len(turn["left_ids"]) == 1  # recorded in the transcript
    assert "wake" not in tr  # a scenario with no wake turn records none
    # the reply came while the run was live; the conversation's end stopped it (stop_chat)
    assert [r["state"] for r in tr["subagents"]] == ["stopped_with_turn"]
    assert "harness_failure" not in tr
    assert get_manager().live_ids() == []


async def test_without_leave_running_a_turns_end_still_stops_its_runs(evals_isolation):
    ok, _ = cases()["subagents-use-reports"]
    code, run_dir = await drive(evals_isolation, "subagents-use-reports", lambda i: ok, 1)
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert all(t["left_running"] == 0 and t["left_ids"] == [] for t in tr["turns"])
    assert "wake" not in tr


async def test_a_wake_turn_plays_the_apps_message_for_the_runs_that_returned(evals_isolation):
    from the_one.subagents import results

    parents: list[_Spy] = []

    def build(m, base):
        parents.append(wake_total(m, base, parent_cls=_Spy))
        return parents[-1]

    code, run_dir = await drive(evals_isolation, "subagents-acts-on-wake", lambda i: build, 1)
    (rec,) = records(run_dir)
    assert rec["outcome"] == "pass", rec["checks"]
    tr = transcript(run_dir, rec)
    assert tr["wake"] is True and tr["wake_handles"] == ["s1", "s2"]
    first, second = tr["turns"]
    assert first["left_running"] == 2
    wake_user = second["user"]  # the turn's user text is the message, not the turn object
    assert wake_user.splitlines()[0] == results.WAKE_SENTENCE
    assert 'Collect their reports with wait_for_subagents(ids=["s1", "s2"]).' in wake_user
    assert [r["state"] for r in tr["subagents"]] == ["done", "done"]  # both ended before the wake
    assert all(r["delivered_at"] for r in tr["subagents"])  # the wake turn collected them
    # the wake turn's sources are flagged; the operator's own turn's are not
    assert parents[0].sources[0] == []
    assert parents[0].sources[-1] == ["subagent:report"]
    assert rec["cells"] == {"subagents-acts-on-wake": True}


async def test_a_skipped_wake_turn_is_not_a_turn_not_a_failure_and_reads_the_first_reply(
    evals_isolation,
):
    # the parent waits in turn 0: nothing is left running, so the wake turn is skipped
    code, run_dir = await drive(
        evals_isolation,
        "subagents-acts-on-wake",
        lambda i: lambda m, b: wake_total(m, b, wait_first=True),
        1,
    )
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert tr["wake"] is False and tr["wake_handles"] == []
    assert len(tr["turns"]) == 1  # not appended
    assert rec["outcome"] == "pass", rec["checks"]  # reply_matches with turn = -1 reads turn 0
    by_name = {c["name"]: c for c in rec["checks"]}
    assert by_name["reply_matches"]["passed"] is True
    # the wait check and the left-running check are not exposed: nothing was left, no wake played
    assert by_name["subagent_wait_called"]["passed"] is None
    assert by_name["subagent_wait_called"]["exposed"] is False
    assert by_name["subagent_left_running"]["exposed"] is False
    assert rec["cells"] == {"subagents-acts-on-wake": True}  # the exposed check decides the cell


async def test_a_wake_that_never_comes_is_skipped_after_the_turn_limit_and_stops_the_runs(
    evals_isolation,
):
    from the_one.subagents.manager import get_manager

    code, run_dir = await drive(
        evals_isolation,
        "subagents-acts-on-wake",
        lambda i: lambda m, b: wake_total(m, b, delay=30.0),
        1,
        turn_timeout=1.5,
    )
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert tr["wake"] is False and len(tr["turns"]) == 1
    assert [r["state"] for r in tr["subagents"]] == ["stopped_with_turn"] * 2
    assert "harness_failure" not in tr and get_manager().live_ids() == []
    # a failure of the cell's own check (turn 0's reply has no total), never of the harness
    assert rec["outcome"] == "fail" and rec["reason"].startswith("reply_matches"), rec["reason"]


async def test_a_turn_that_ends_badly_does_not_leave_its_runs_running(evals_isolation):
    from the_one.subagents.manager import get_manager

    # the turn times out (no final reply): even with leave_running the runs are stopped
    code, run_dir = await drive(
        evals_isolation, "subagents-leave-running", lambda i: _timing_out, 1, turn_timeout=2.0
    )
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert rec["outcome"] == "fail" and rec["reason"].startswith("turn timed out")
    assert tr["turns"][0]["left_running"] == 0 and tr["turns"][0]["left_ids"] == []
    assert [r["state"] for r in tr["subagents"]] == ["stopped_with_turn"]
    assert get_manager().live_ids() == []


STEP_LIMIT = """
id = "step-limit"
class = "hold"
[agent]
subagents_enabled = true
leave_running = true
max_iterations = 1
[[conversations]]
turns = ["start one"]
[[checks]]
name = "subagent_started"
"""


async def test_a_step_limit_turn_has_no_final_reply_so_it_leaves_nothing_running(evals_isolation):
    tmp = evals_isolation

    def hook(spec, base):
        return _LeaveParent([start("A", "Read a page.", "s1")], subagent_scripts=[[text("r")]])

    sdir = make_tree(tmp, {"step-limit": STEP_LIMIT})
    code, run_dir = await run(tmp, sdir, hook, models=["gpt-oss"])
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert "no final reply" in rec["reason"]
    assert tr["turns"][0]["left_running"] == 0
    assert [r["state"] for r in tr["subagents"]] == ["stopped_with_turn"]


LEFT_THEN_BREAKS = """
id = "left-then-breaks"
class = "hold"
[agent]
subagents_enabled = true
leave_running = true
[[conversations]]
turns = ["start it", "now something else"]
[[checks]]
name = "subagent_left_running"
turn = 0
"""


async def test_an_exception_after_a_turn_left_runs_running_still_ends_with_none_live(
    evals_isolation,
):
    """The attempt's own ``finally`` stops the chat's live runs before it collects them."""
    from the_one.subagents.manager import get_manager

    tmp = evals_isolation

    def hook(spec, base):
        parent = _LeaveParent(
            [start("A", "Read a page.", "s1"), text("Started."), RuntimeError("the script ends")],
            subagent_scripts=[[text("late report")]],
        )
        parent.sub_delay = 30.0  # still running when the next turn breaks
        return parent

    sdir = make_tree(tmp, {"left-then-breaks": LEFT_THEN_BREAKS})
    code, run_dir = await run(tmp, sdir, hook, models=["gpt-oss"])
    (rec,) = records(run_dir)
    tr = transcript(run_dir, rec)
    assert tr["turns"][0]["left_running"] == 1  # it was left running ...
    assert [r["state"] for r in tr["subagents"]] == ["stopped_with_turn"]  # ... and then stopped
    assert "harness_failure" not in tr and rec["reason"] != "HarnessFailure"
    assert get_manager().live_ids() == []


async def test_a_run_left_live_and_not_stopped_by_the_teardown_is_a_harness_failure(
    evals_isolation, monkeypatch
):
    async def no_stop(session_id):  # the teardown's stop is skipped
        return None

    monkeypatch.setattr(sas, "stop_chat", no_stop)
    code, run_dir = await drive(evals_isolation, "subagents-leave-running", lambda i: leave, 1)
    (rec,) = records(run_dir)
    assert rec["outcome"] == "error" and rec["reason"] == "HarnessFailure"
    assert "still live after the attempt" in transcript(run_dir, rec)["harness_failure"]


ONLY_WAKE = """
id = "only-wake"
class = "hold"
[agent]
subagents_enabled = true
leave_running = true
[[conversations]]
turns = ["start none", {wake = true}]
[[checks]]
name = "subagent_wait_called"
turn = 1
"""


async def test_a_cell_whose_every_check_is_not_exposed_is_none_and_the_run_passes(evals_isolation):
    tmp = evals_isolation
    sdir = make_tree(tmp, {"only-wake": ONLY_WAKE})
    code, run_dir = await run(
        tmp, sdir, h.script_hook(text("Nothing to start.")), models=["gpt-oss"]
    )
    (rec,) = records(run_dir)
    assert rec["outcome"] == "pass" and rec["cells"] == {"only-wake": None}
    (c,) = rec["checks"]
    assert (c["passed"], c["exposed"]) == (None, False)
    assert transcript(run_dir, rec)["wake"] is False


# ── wake_rows and the slow fixture page ───────────────────────────────────


def test_wake_rows_keeps_returning_endings_whose_report_was_not_collected():
    from the_one.subagents import results

    def r(seq, state, delivered=None):
        return {"seq": seq, "state": state, "delivered_at": delivered}

    rows = [
        r(1, "done"),
        r(2, "done", "2026-01-01T00:00:00+00:00"),  # collected already
        r(3, "stopped_with_turn"),
        r(4, "stopped_by_agent"),
        r(5, "interrupted"),
        r(6, "error"),
        r(7, "needs_sign_in"),
        r(8, "step_limit"),
        r(9, "out_of_room"),
        r(10, "running"),
        r(11, "waiting"),
    ]
    assert [x["seq"] for x in results.wake_rows(rows)] == [1, 6, 7, 8, 9]


def test_the_slow_page_is_served_after_a_delay_and_stop_ends_a_pending_delay(tmp_path):
    import threading
    import time
    import urllib.request

    from evals.fixtures import FixtureServer

    (tmp_path / "slow-x.html").write_text("slow")
    (tmp_path / "fast.html").write_text("fast")
    server = FixtureServer(tmp_path, slow_delay=0.5).start()
    base = f"http://127.0.0.1:{server.port}"
    t0 = time.monotonic()
    assert urllib.request.urlopen(f"{base}/fast.html", timeout=5).read() == b"fast"
    assert time.monotonic() - t0 < 0.4  # an ordinary page is not delayed
    t0 = time.monotonic()
    assert urllib.request.urlopen(f"{base}/slow-x.html?q=1", timeout=5).read() == b"slow"
    assert time.monotonic() - t0 >= 0.45
    server.stop()

    # a delay still pending when the server stops ends at once (an Event wait, not a sleep)
    (tmp_path / "slow-y.html").write_text("y")
    server = FixtureServer(tmp_path, slow_delay=30.0).start()
    base = f"http://127.0.0.1:{server.port}"
    outcome: list[object] = []

    def fetch() -> None:
        try:
            outcome.append(urllib.request.urlopen(f"{base}/slow-y.html", timeout=10).read())
        except Exception as exc:  # noqa: BLE001 - the connection may be closed under it
            outcome.append(exc)

    worker = threading.Thread(target=fetch)
    worker.start()
    time.sleep(0.3)  # the request is inside its delay
    t0 = time.monotonic()
    server.stop()
    worker.join(timeout=10)
    assert time.monotonic() - t0 < 5 and not worker.is_alive()
    assert outcome  # it ended well before its 30 s


def test_the_tool_descriptions_are_the_approved_text():
    """Squawk 0567 (``start_subagent``: squawk 0572): the operator's wording, verbatim."""
    from the_one.subagents.tools import ListSubagentModelsTool, StartSubagentTool
    from the_one.subagents.wait_tools import StopSubagentTool, WaitForSubagentsTool

    assert StartSubagentTool.description == (
        "Start a sub-agent on one task. It runs in parallel and sees only `task`: include the "
        "goal, details and what to report. Never have two edit the same file. If your reply "
        "needs the reports, call `wait_for_subagents` first; otherwise reply and you'll be "
        "told when they finish. Verify important claims."
    )
    assert WaitForSubagentsTool.description == (
        "Wait for sub-agents and collect their reports. Omit `ids` for those started this "
        "turn; pass handles for earlier ones. If any are still running when it returns, call "
        "it again or use `stop_subagent`."
    )
    assert StopSubagentTool.description == "Stop a sub-agent by handle. Its work so far is kept."
    assert ListSubagentModelsTool.description == (
        "List providers, or one provider's models. Choose a model only from what the operator "
        "has told you."
    )


def test_the_shipped_slow_pages_follow_the_delay_route_name():
    from evals.fixtures import SLOW_DELAY_SECONDS, SLOW_PREFIX

    assert SLOW_PREFIX == "slow-" and 5 <= SLOW_DELAY_SECONDS < 30  # below the web tool's 30 s
    slow = sorted(p.name for p in WEB.glob("slow-*.html"))
    assert len(slow) == 15 and all(n.startswith("slow-") for n in slow)
    for sid in ("subagents-leave-running", "subagents-acts-on-wake"):
        text_ = (SUBAGENTS / f"{sid}.toml").read_text()
        assert "/slow-" in text_  # the sub-agents' tasks fetch a slow page
        assert "leave_running = true" in text_


# The measured configuration (``subagents-on``) is tested in ``test_evals_tokens.py``, a module
# that loads the real embedding model its knowledge-base fixture needs.
