import asyncio
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import signal
import time
import tempfile

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
checks, details = {}, {}
def check(name):
    def run(fn):
        if m is None:
            checks[name] = None
            details[name] = "Not run: the candidate module could not be imported."
            return fn
        def expired(signum, frame):
            raise TimeoutError("independent check exceeded 20 seconds")
        previous_handler=signal.signal(signal.SIGALRM,expired)
        previous_timer=signal.setitimer(signal.ITIMER_REAL,20)
        started=time.monotonic()
        try:
            fn()
            checks[name] = True
        except Exception as error:
            checks[name] = False
            details[name] = type(error).__name__ + ": " + str(error)
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
            signal.signal(signal.SIGALRM,previous_handler)
            if previous_timer[0]:
                signal.setitimer(signal.ITIMER_REAL,max(.001,previous_timer[0]-(time.monotonic()-started)),previous_timer[1])
        return fn
    return run

def eq(actual, expected):
    assert actual == expected, f"{actual!r} != {expected!r}"

def raises(kind, fn):
    try:
        fn()
    except kind:
        return
    raise AssertionError(f"expected {kind.__name__}")

try:
    spec = importlib.util.spec_from_file_location("candidate_solution", root / "solution.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    checks["import"] = True
except Exception as error:
    m = None
    checks["import"] = False
    details["import"] = type(error).__name__ + ": " + str(error)

import sqlite3
def database():
    c=sqlite3.connect(':memory:');c.execute('PRAGMA foreign_keys=ON')
    c.executescript('CREATE TABLE parent(id INTEGER PRIMARY KEY,name TEXT); CREATE TABLE child(id INTEGER PRIMARY KEY,parent_id INTEGER REFERENCES parent(id) ON DELETE CASCADE,value TEXT);')
    c.execute("INSERT INTO parent VALUES(1,'old')");c.execute("INSERT INTO child VALUES(8,1,'keep')");c.commit();return c
@check('parent_update_keeps_child_identity')
def children():
    c=database()
    try:
        eq(m.save_parent(c,1,'new'),None);eq(c.execute('SELECT * FROM child').fetchall(),[(8,1,'keep')])
        eq(c.execute('SELECT * FROM parent').fetchall(),[(1,'new')])
    finally:c.close()
@check('insert_and_caller_transaction')
def transactions():
    c=database()
    try:
        m.save_parent(c,2,'second');m.save_parent(c,1,'change');c.rollback()
        eq(c.execute('SELECT * FROM parent').fetchall(),[(1,'old')]);eq(c.execute('SELECT * FROM child').fetchall(),[(8,1,'keep')])
    finally:c.close()

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "sqlite-parent-update/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
