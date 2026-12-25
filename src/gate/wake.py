"""Drain a job queue when woken by a hint, without losing a wakeup.

A service manager starts the worker when the hint exists, and starts it again if the hint still exists
when the worker exits. The hint carries nothing and authorises nothing: the queue is the record, and a
lost hint only delays a job until a backstop timer runs the worker anyway.

Tigerstyle: fixed bounds, assertions at boundaries, no recursion, no hidden state.
"""
import time

BATCH = 8           # jobs per run at most
DEADLINE = 10.0     # seconds; no new job is started after this, well inside the unit's start timeout


def drain(run_one, hint, batch=BATCH, deadline=DEADLINE, clock=time.monotonic):
    """Run queued jobs until the queue is empty or a bound is reached. Returns 'empty' or 'bound'.

    run_one() runs the oldest queued job and returns False when there was none. hint has clear() and
    set(). The hint is cleared before every check for the next job, never after it: a job queued after
    the last, empty check sets it again and is picked up by the next run, and a job queued before the
    check is found in the queue whether or not its hint survived. It is cleared before anything else, so
    a run that fails leaves no hint and the service manager cannot restart it in a loop.
    """
    assert 0 < batch <= 64 and 0 < deadline <= 60
    hint.clear()
    start = clock()
    for _ in range(batch):
        hint.clear()
        if not run_one():
            return 'empty'
        if clock() - start >= deadline:
            break
    hint.set()      # more may be queued: the next run takes over when this one exits
    return 'bound'
