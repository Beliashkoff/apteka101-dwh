from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from . import check
from .sim import Sim
from .sqlout import DATABASES, LOAD_ORDER, build_script
from .world import World

DEFAULT_PSQL = "docker compose exec -T pg-master psql -U postgres"


class Psql:
    def __init__(self, command: str):
        self.base = shlex.split(command)

    def query(self, db: str, sql: str):
        proc = subprocess.run(self.base + ["-X", "-q", "-At", "-F", "\t", "-v", "ON_ERROR_STOP=1", "-d", db, "-c", sql],
                              capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            raise SystemExit(f"seed: query to {db} failed:\n{proc.stderr.strip()}")
        return [line.split("\t") for line in proc.stdout.splitlines() if line]

    def run_script(self, db: str, script: str):
        proc = subprocess.run(self.base + ["-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", db, "-f", "-"],
                              input=script.encode("utf-8"), capture_output=True)
        if proc.returncode != 0:
            raise SystemExit(f"seed: loading into {db} failed:\n{proc.stderr.decode('utf-8', 'replace').strip()}")


def read_logs(psql: Psql):
    logs = {}
    for svc, db in DATABASES.items():
        rows = psql.query(db, "SELECT run_no, mode, seed, coalesce(receipts::text, ''), first_day, last_day "
                              "FROM util.seed_run ORDER BY run_no")
        logs[svc] = {
            int(r[0]): (r[1], int(r[2]), int(r[3]) if r[3] else None, date.fromisoformat(r[4]), date.fromisoformat(r[5]))
            for r in rows
        }
    return logs


def plan(logs, seed: int, receipts):
    runs = {}
    for svc, entries in logs.items():
        for run_no, entry in entries.items():
            if run_no in runs and runs[run_no] != entry:
                raise SystemExit(f"seed: run {run_no} is recorded differently in different databases: {runs[run_no]} vs {entry}")
            runs[run_no] = entry
    if sorted(runs) != list(range(len(runs))):
        raise SystemExit(f"seed: run journal has gaps: {sorted(runs)}")

    def missing(run_no):
        return [svc for svc in LOAD_ORDER if run_no not in logs[svc]]

    if receipts is None:
        if 0 not in runs:
            return 0, "base", seed, None, [], LOAD_ORDER
        if runs[0][1] != seed:
            raise SystemExit(f"seed: base data is already loaded with --seed {runs[0][1]}; reset the stand to use another seed")
        todo = missing(0)
        if not todo:
            return None
        return 0, "base", seed, None, [], todo

    if 0 not in runs or missing(0):
        raise SystemExit("seed: base data is not fully loaded; run ./scripts/seed.sh --seed <N> first")
    last = max(runs)
    todo = missing(last)
    if todo:
        mode, s, n, _, _ = runs[last]
        if (mode, s, n) != ("delta", seed, receipts):
            raise SystemExit(f"seed: run {last} is loaded only partially (missing in {todo}); repeat it with "
                             f"--seed {s} --receipts {n}")
        history = [(k, runs[k]) for k in range(last)]
        return last, "delta", seed, receipts, history, todo
    history = [(k, runs[k]) for k in range(last + 1)]
    return last + 1, "delta", seed, receipts, history, LOAD_ORDER


def replay(history):
    base_seed = history[0][1][1]
    world = World(base_seed)
    sim = Sim(world)
    for run_no, (mode, seed, receipts, first_day, last_day) in history:
        result = sim.run_base(seed) if mode == "base" else sim.run_delta(run_no, seed, receipts)
        if (result.first_day, result.last_day) != (first_day, last_day):
            raise SystemExit(f"seed: replay of run {run_no} gave days {result.first_day}..{result.last_day}, "
                             f"journal has {first_day}..{last_day}; generator code changed since the data was "
                             f"loaded, reset the stand with 'docker compose down -v'")
    return world, sim


def print_stats(results):
    rows = check.merge(results)
    violations, volumes, realism, realism_ok, po_status = check.validate(rows)
    print("volumes:")
    for view, n in volumes.items():
        need = check.MIN_ROWS[view]
        print(f"  {view:24s} {n:8d}  (min {need}){'' if n >= need else '  <-- TOO FEW'}")
    print(f"purchase orders by status: {dict(po_status)}")
    print("realism:")
    for k, v in realism.items():
        print(f"  {k:22s} {v:8.3f}  {'ok' if realism_ok[k] else 'FAIL'}")
    bad = {k: v for k, v in violations.items() if v}
    print(f"violations: {bad if bad else 'none'} ({len(violations)} checks)")
    return not bad and all(realism_ok.values())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="seed", description="Apteka 101 source data generator")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--receipts", type=int, help="append a delta with this many receipts after the loaded history")
    ap.add_argument("--dry-run", action="store_true", help="simulate without a database and validate the result")
    ap.add_argument("--delta-seed", type=int, default=777, help="dry-run only: seed of the simulated delta")
    ap.add_argument("--emit-dir", help="write SQL scripts to this directory instead of loading them")
    ap.add_argument("--psql", default=os.environ.get("APTEKA_PSQL", DEFAULT_PSQL))
    args = ap.parse_args(argv)
    if args.receipts is not None and args.receipts <= 0:
        ap.error("--receipts must be positive")
    started = time.time()

    if args.dry_run:
        sim = Sim(World(args.seed))
        results = [sim.run_base(args.seed)]
        if args.receipts:
            results.append(sim.run_delta(1, args.delta_seed, args.receipts))
        for r in results:
            print(f"run {r.run_no} {r.mode}: {r.first_day}..{r.last_day}, receipts {r.n_receipts}")
        ok = print_stats(results)
        if args.emit_dir:
            emit(results[-1], args.emit_dir)
        print(f"done in {time.time() - started:.1f}s")
        return 0 if ok else 1

    psql = Psql(args.psql)
    decision = plan(read_logs(psql), args.seed, args.receipts)
    if decision is None:
        print(f"seed: base data with --seed {args.seed} is already loaded, nothing to do")
        return 0
    run_no, mode, seed, receipts, history, todo = decision
    if history:
        world, sim = replay(history)
    else:
        sim = Sim(World(seed))
    result = sim.run_base(seed) if mode == "base" else sim.run_delta(run_no, seed, receipts)
    print(f"seed: run {run_no} ({mode}) covers {result.first_day}..{result.last_day}, receipts {result.n_receipts}")
    if args.emit_dir:
        emit(result, args.emit_dir, todo)
        return 0
    for svc in todo:
        t = time.time()
        psql.run_script(DATABASES[svc], build_script(svc, result.rows, result))
        print(f"seed: {DATABASES[svc]} loaded in {time.time() - t:.1f}s")
    print(f"seed: done in {time.time() - started:.1f}s")
    return 0


def emit(result, directory, services=LOAD_ORDER):
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    for svc in services:
        f = path / f"run{result.run_no:03d}_{svc}.sql"
        f.write_text(build_script(svc, result.rows, result), encoding="utf-8")
        print(f"written {f}")


if __name__ == "__main__":
    sys.exit(main())
