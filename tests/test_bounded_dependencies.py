import os
import time

from chemlab.evidence.bounded import dependency_call, dependency_session


def delayed_result(seconds):
    time.sleep(seconds)
    return {"status": "pass", "pid": os.getpid()}


def abrupt_worker_exit():
    os._exit(7)


def test_dependency_deadline_interrupts_worker_and_next_operation_recovers():
    with dependency_session():
        before = dependency_call(delayed_result, (0,))
        result = dependency_call(delayed_result, (3,), timeout=0.1)
        assert result == {
            "status": "error",
            "reason": "dependency_operation_timeout",
            "timeout_seconds": 0.1,
        }
        after = dependency_call(delayed_result, (0,))
    assert before["status"] == after["status"] == "pass"
    assert before["pid"] != after["pid"]


def test_crashed_worker_is_error_and_cannot_poison_following_checks():
    with dependency_session():
        result = dependency_call(abrupt_worker_exit, ())
        assert result["status"] == "error"
        assert result["reason"] == "dependency_worker_error"
        assert dependency_call(delayed_result, (0,))["status"] == "pass"


def test_the_spawn_context_satisfies_what_pebble_asks_of_a_context():
    """The runtime side of a typing suppression in `bounded`.

    pebble accepts a context structurally. On Windows the static match fails
    because typeshed types `SpawnContext.Pipe` as returning `PipeConnection`,
    so the call carries a narrow `type: ignore`. What must stay true is the
    actual contract: the members pebble uses exist, the start method is spawn,
    and a pool built on it runs a task.
    """
    import multiprocessing

    from pebble import ProcessPool

    context = multiprocessing.get_context("spawn")
    assert context.get_start_method() == "spawn"
    for member in ("Pipe", "RLock", "get_start_method"):
        assert callable(getattr(context, member))
    first, second = context.Pipe()
    try:
        first.send("ping")
        assert second.recv() == "ping"
    finally:
        first.close()
        second.close()
    with ProcessPool(max_workers=1, context=context) as pool:
        assert pool.schedule(delayed_result, args=(0,)).result()["status"] == "pass"
