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
@check('committed_wal_snapshot_while_writer_open')
def wal():
    with tempfile.TemporaryDirectory() as d:
        src=Path(d)/'live.db';dst=Path(d)/'copy.db';writer=sqlite3.connect(src)
        try:
            writer.execute('PRAGMA journal_mode=WAL');writer.execute('PRAGMA wal_autocheckpoint=0')
            writer.execute('CREATE TABLE items(id INTEGER PRIMARY KEY,value TEXT)');writer.commit()
            writer.execute("INSERT INTO items VALUES(1,'committed')");writer.commit()
            writer.execute("INSERT INTO items VALUES(2,'pending')")
            m.backup_database(src,dst)
            with sqlite3.connect(dst) as read:
                eq(read.execute('SELECT * FROM items ORDER BY id').fetchall(),[(1,'committed')])
                eq(read.execute('PRAGMA integrity_check').fetchone(),('ok',))
            assert Path(str(src)+'-wal').exists()
            writer.rollback()
        finally:writer.close()
@check('existing_destination_and_source_still_usable')
def replace():
    with tempfile.TemporaryDirectory() as d:
        src=Path(d)/'a.db';dst=Path(d)/'b.db'
        with sqlite3.connect(src) as a:a.execute('CREATE TABLE wanted(x)');a.execute('INSERT INTO wanted VALUES(9)')
        with sqlite3.connect(dst) as b:b.execute('CREATE TABLE obsolete(x)')
        m.backup_database(src,dst)
        with sqlite3.connect(dst) as b:
            eq(b.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[('wanted',)])
            eq(b.execute('SELECT * FROM wanted').fetchall(),[(9,)])

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "sqlite-online-backup/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
