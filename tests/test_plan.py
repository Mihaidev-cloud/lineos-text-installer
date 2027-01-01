import pytest

from lineos_installer.engine.plan import Plan


def test_steps_run_in_order_and_finish_done():
    order = []
    plan = Plan()
    plan.add("first", lambda: order.append(1))
    plan.add("second", lambda: order.append(2))
    plan.run()
    assert order == [1, 2]
    assert [s.status for s in plan.steps] == ["done", "done"]


def test_failure_stops_plan_and_propagates():
    ran = []

    def boom():
        raise RuntimeError("disk error")

    plan = Plan()
    plan.add("ok", lambda: ran.append("ok"))
    plan.add("bad", boom)
    plan.add("never", lambda: ran.append("never"))

    with pytest.raises(RuntimeError, match="disk error"):
        plan.run()

    assert ran == ["ok"]
    assert [s.status for s in plan.steps] == ["done", "failed", "pending"]


def test_progress_callback_sees_each_transition():
    seen = []
    plan = Plan()
    plan.add("only", lambda: None)
    plan.run(on_update=lambda s: seen.append(s.status))
    assert seen == ["running", "done"]
