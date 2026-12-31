"""Foreground, bounded 30 s sampler. A fixed UTC grid survives restarts."""

import fcntl
import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone

from pilot_probe import sample

STEP = 30
WEEK = 7 * 86400
PHASES = (
    ("warmup", 1),
    ("idle", 25),
    ("match1", 29),
    ("cool1", 32),
    ("match2", 36),
    ("cool2", 39),
    ("match3", 43),
    ("cool3", 46),
    ("review", 48),
    ("mixed", 120),
    ("recovery", 168),
)
MARKS = ("reboot", "failure", "restore", "deploy", "rollback", "reconnect", "end")


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


def phase(offset):
    return next((name for name, end in PHASES if offset < end * 3600), "finished")


def signature(c):
    return hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()


def database(folder, mode):
    if mode == "start":
        folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.stat()
    if folder.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError
    file = folder / "pilot.sqlite"
    if file.is_symlink() or (
        file.exists() and (not file.is_file() or file.stat().st_mode & 0o077)
    ):
        raise ValueError
    access = {"start": "rwc", "mark": "rw", "stop": "rw"}.get(mode, "ro")
    db = sqlite3.connect(file.absolute().as_uri() + "?mode=" + access, uri=True)
    db.row_factory = sqlite3.Row
    return db


def state(db):
    return dict(db.execute("SELECT * FROM pilot WHERE id=1").fetchone())


def rows(db, limit=20160):
    return [
        json.loads(r[0])
        for r in reversed(
            db.execute(
                "SELECT body FROM samples ORDER BY slot DESC LIMIT ?", (limit,)
            ).fetchall()
        )
    ]


def status(s, now):
    finish = s["start"] + WEEK
    end = min(finish, s["stopped"] or now)
    elapsed = max(0, end - s["start"])
    last = s["last"]
    return dict(
        start=utc(s["start"]),
        expected_finish=utc(finish),
        elapsed_s=elapsed,
        remaining_s=WEEK - elapsed,
        phase=phase(elapsed),
        last_sample=utc(last) if last else None,
        runs=s["run"],
        clock_changes=s["clocks"],
        stop_requested=bool(s["stop"]),
        next_checkpoint=next(
            (utc(s["start"] + h * 3600) for _, h in PHASES if h * 3600 > elapsed), None
        ),
        status="finished"
        if elapsed == WEEK
        else "stopped"
        if s["stopped"]
        else "stale"
        if now - (last or s["start"]) > 60
        else "running",
    )


def mark(db, event, now):
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = state(db)
        if (
            event not in MARKS
            or s["stopped"]
            or not s["start"] <= now < s["start"] + WEEK
            or db.execute("SELECT count(*) FROM marks").fetchone()[0] >= 256
        ):
            raise ValueError
        db.execute("INSERT INTO marks VALUES(?,?)", (now, event))


def begin(db, c, now):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS pilot(
         id INTEGER PRIMARY KEY,start INT,config TEXT,run INT,last INT,stop INT,stopped INT,clocks INT)""")
        db.execute(
            "CREATE TABLE IF NOT EXISTS samples(slot INTEGER PRIMARY KEY,body TEXT)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS marks(at INT,event TEXT)")
        db.execute(
            "INSERT OR IGNORE INTO pilot VALUES(1,?,?,0,NULL,0,NULL,0)",
            (now, signature(c)),
        )
        s = state(db)
        if (
            s["config"] != signature(c)
            or now < (s["last"] or s["start"])
            or now >= s["start"] + WEEK
            or s["run"] >= 20160
        ):
            raise ValueError
        db.execute("UPDATE pilot SET run=run+1,stop=0,stopped=NULL")
    return state(db)


def collect(folder, db, c, once):
    # Lock the private directory, never send signals to a saved PID.
    lock = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        s = begin(db, c, int(time.time()))
        try:
            loop(db, c, s, once)
        finally:
            with db:
                # Do not credit an abrupt forward clock step as elapsed time.
                if state(db)["clocks"] != s["clocks"]:
                    db.execute("UPDATE pilot SET stopped=coalesce(last,start)")
                else:
                    db.execute(
                        "UPDATE pilot SET stopped=max(start,coalesce(last,start),?)",
                        (int(time.time()),),
                    )
    finally:
        os.close(lock)


def clock_changed(wall, mono):
    return abs(wall - mono) > 3


def loop(db, c, s, once):
    origin = s["start"]
    wall = time.time()
    mono = time.monotonic()
    previous = -1 if s["last"] is None else (s["last"] - origin) // STEP
    while not state(db)["stop"]:
        now = time.time()
        if clock_changed(now - wall, time.monotonic() - mono):
            with db:
                db.execute("UPDATE pilot SET clocks=clocks+1")
            raise ValueError
        offset = int(now) - origin
        if offset >= WEEK:
            return
        slot = offset // STEP
        if slot <= previous or offset % STEP > 3:
            if once:
                raise ValueError
            time.sleep(1)
            continue
        name = phase(offset)
        # Idle and cooldowns have no synthetic API workload.
        active = name.startswith("match") or name in ("warmup", "mixed", "recovery")
        cfg = c if active else {k: v for k, v in c.items() if k != "api_port"}
        row = sample(cfg, True, application=active)
        row.update(at=int(now), slot=slot, run=s["run"])
        if clock_changed(time.time() - wall, time.monotonic() - mono):
            with db:
                db.execute("UPDATE pilot SET clocks=clocks+1")
            raise ValueError
        with db:
            db.execute("INSERT INTO samples VALUES(?,?)", (slot, json.dumps(row)))
            db.execute("UPDATE pilot SET last=?", (int(now),))
        previous = slot
        if once:
            return
