#!/usr/bin/env python3
"""Check and schedule a .ganttly project file without running the app.

    ganttly.py check    FILE            validate; exit 1 on errors
    ganttly.py schedule FILE [--json]   worked-out dates for every task

A line-for-line port of src/lib/io/project_file.dart (loading) and
src/lib/engine/scheduler.dart + work_calendar.dart (dates). If those change,
change this too. Python 3.9+, standard library only.
"""
import argparse
import datetime as dt
import json
import re
import sys

FORMAT_VERSION = 1
STATUSES = ("notStarted", "started", "done", "cancelled")
_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


class FileError(Exception):
    pass


# ---------------------------------------------------------------- loading


def _parse_date(s):
    m = _DATE.match(s) if isinstance(s, str) else None
    if not m:
        raise FileError('Bad date "%s" (expected YYYY-MM-DD).' % (s,))
    try:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        raise FileError('Bad date "%s".' % s)


def load(path):
    """The project as the app reads it, plus warnings the app would not show."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    try:
        j = json.loads(text)
    except json.JSONDecodeError as e:
        raise FileError("Not a Ganttly project file (%s)." % e)
    if not isinstance(j, dict) or j.get("format") != "ganttly":
        raise FileError("Not a Ganttly project file.")
    v = j.get("version")
    if not isinstance(v, int) or isinstance(v, bool) or v > FORMAT_VERSION:
        raise FileError("This file needs a newer Ganttly (file version %s)." % v)
    if "start" not in j:
        raise FileError('Missing "start".')

    warnings = []
    tasks = []
    for n, t in enumerate(j.get("tasks") or [], 1):
        if not isinstance(t, dict):
            raise FileError("Task #%d is not an object." % n)
        tid = t.get("id")
        if not isinstance(tid, int) or isinstance(tid, bool):
            raise FileError("Task #%d has no integer id." % n)
        deps = []
        for d in t.get("dependsOn") or []:
            if isinstance(d, int) and not isinstance(d, bool):
                deps.append((d, 0))
            elif isinstance(d, dict) and isinstance(d.get("id"), int):
                lag = d.get("lag", 0)
                if not isinstance(lag, int):
                    raise FileError("Task %d: lag must be an integer." % tid)
                deps.append((d["id"], lag))
            else:
                raise FileError("Task %d: bad dependsOn entry %r." % (tid, d))
        for key, typ in (("duration", int), ("level", int), ("percentComplete", int), ("name", str), ("notes", str)):
            if key in t and t[key] is not None and (not isinstance(t[key], typ) or isinstance(t[key], bool)):
                raise FileError("Task %d: %s must be %s." % (tid, key, "an integer" if typ is int else "a string"))
        status = t.get("status", "notStarted")
        if status not in STATUSES:
            warnings.append('Task %d: status "%s" is unknown and reads as notStarted.' % (tid, status))
            status = "notStarted"
        task = {
            "id": tid,
            "name": t.get("name") or "",
            "duration": t.get("duration", 1) if t.get("duration") is not None else 1,
            "level": t.get("level") or 0,
            "deps": deps,
            "snet": _parse_date(t["startNoEarlierThan"]) if t.get("startNoEarlierThan") is not None else None,
            "percent": t.get("percentComplete") or 0,
            "notes": t.get("notes") or "",
            "status": status,
        }
        if task["duration"] < 0:
            warnings.append("Task %d: negative duration." % tid)
        if task["level"] < 0:
            warnings.append("Task %d: negative level." % tid)
        if not 0 <= task["percent"] <= 100:
            warnings.append("Task %d: percentComplete is outside 0-100." % tid)
        if tasks and task["level"] > tasks[-1]["level"] + 1:
            warnings.append("Task %d: level jumps by more than one (the app only indents one step at a time)." % tid)
        if not tasks and task["level"] != 0:
            warnings.append("Task %d: the first task is not at level 0." % tid)
        tasks.append(task)
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids):
        raise FileError("Two tasks share an id.")

    project = {
        "name": j.get("name") or "Untitled project",
        "start": _parse_date(j["start"]),
        "deadline": _parse_date(j["deadline"]) if j.get("deadline") is not None else None,
        "holidays": {_parse_date(h) for h in (j.get("holidays") or [])},
        "tasks": tasks,
    }
    for h in sorted(project["holidays"]):
        if h.weekday() >= 5:
            warnings.append("Holiday %s is a weekend day (weekends are always off)." % h)
    return project, warnings


# ---------------------------------------------------------------- calendar


class WorkCalendar:
    def __init__(self, holidays):
        self.holidays = set(holidays)

    def is_workday(self, d):
        return d.weekday() <= 4 and d not in self.holidays

    def on_or_after(self, d):
        while not self.is_workday(d):
            d += dt.timedelta(days=1)
        return d

    def add_workdays(self, d, n):
        """Like Excel WORKDAY: n working days after d (before when negative)."""
        step = dt.timedelta(days=1 if n >= 0 else -1)
        left = abs(n)
        while left > 0:
            d += step
            if self.is_workday(d):
                left -= 1
        return d


# ---------------------------------------------------------------- scheduler


class _Circular(Exception):
    pass


class Scheduler:
    def __init__(self, p):
        self.p = p
        self.tasks = p["tasks"]
        self.cal = WorkCalendar(p["holidays"])
        self.done = {}
        self.visiting = set()
        self.index = {t["id"]: i for i, t in enumerate(self.tasks)}

    def is_summary(self, i):
        return i + 1 < len(self.tasks) and self.tasks[i + 1]["level"] > self.tasks[i]["level"]

    def descendants(self, i):
        level = self.tasks[i]["level"]
        j = i + 1
        while j < len(self.tasks) and self.tasks[j]["level"] > level:
            yield j
            j += 1

    def ancestors(self, i):
        level = self.tasks[i]["level"]
        j = i - 1
        while j >= 0 and level > 0:
            if self.tasks[j]["level"] < level:
                yield j
                level = self.tasks[j]["level"]
            j -= 1

    def run(self):
        for t in self.tasks:
            self.dates(t["id"])
        return self.done

    def dates(self, tid):
        if tid in self.done:
            return self.done[tid]
        i = self.index[tid]
        if tid in self.visiting:
            raise _Circular(tid)
        self.visiting.add(tid)
        try:
            r = self.summary(i) if self.is_summary(i) else self.leaf(i)
            self.done[tid] = r
            return r
        finally:
            self.visiting.discard(tid)

    def summary(self, i):
        start = finish = None
        for j in self.descendants(i):
            d = self.dates(self.tasks[j]["id"])
            if start is None or d["start"] < start:
                start = d["start"]
            if finish is None or d["finish"] > finish:
                finish = d["finish"]
        _, problem = self.earliest(self.tasks[i], [])
        return {"start": start, "finish": finish, "summary": True, "milestone": False, "problem": problem}

    def leaf(self, i):
        task = self.tasks[i]
        problems = []
        earliest, _ = self.earliest(task, problems)
        for a in self.ancestors(i):
            from_anc, _ = self.earliest(self.tasks[a], problems)
            if from_anc > earliest:
                earliest = from_anc
        problem = "; ".join(dict.fromkeys(problems)) or None
        start = self.cal.on_or_after(earliest)
        if task["duration"] == 0:
            return {"start": start, "finish": start, "summary": False, "milestone": True, "problem": problem}
        finish = self.cal.add_workdays(start, task["duration"] - 1)
        return {"start": start, "finish": finish, "summary": False, "milestone": False, "problem": problem}

    def earliest(self, task, problems):
        earliest = self.p["start"]
        if task["snet"] is not None and task["snet"] > earliest:
            earliest = task["snet"]
        problem = None
        for dep_id, lag in task["deps"]:
            if dep_id not in self.index or dep_id == task["id"]:
                problem = "Depends on itself" if dep_id == task["id"] else "Unknown predecessor %d" % dep_id
                problems.append(problem)
                continue
            try:
                pred = self.dates(dep_id)
            except _Circular:
                problem = "Circular dependency on %d" % dep_id
                problems.append(problem)
                continue
            pred_task = self.tasks[self.index[dep_id]]
            start_of_day_marker = pred["milestone"] and not pred_task["deps"]
            nxt = pred["finish"] if task["duration"] == 0 or start_of_day_marker else self.cal.add_workdays(pred["finish"], 1)
            allowed = nxt if lag == 0 else self.cal.add_workdays(nxt, lag)
            if allowed > earliest:
                earliest = allowed
        return earliest, problem


def summary_status(tasks, sched, i):
    if not sched.is_summary(i):
        return tasks[i]["status"]
    under = [tasks[j]["status"] for j in sched.descendants(i)
             if not sched.is_summary(j) and tasks[j]["status"] != "cancelled"]
    if not under:
        return "cancelled"
    if all(s == "done" for s in under):
        return "done"
    if any(s != "notStarted" for s in under):
        return "started"
    return "notStarted"


def schedule(p):
    sys.setrecursionlimit(max(10000, 20 * len(p["tasks"]) + 1000))
    s = Scheduler(p)
    dates = s.run()
    rows = []
    for i, t in enumerate(p["tasks"]):
        d = dates[t["id"]]
        rows.append({
            "row": i + 1,
            "id": t["id"],
            "name": t["name"],
            "level": t["level"],
            "kind": "summary" if d["summary"] else ("milestone" if d["milestone"] else "task"),
            "start": d["start"].isoformat(),
            "finish": d["finish"].isoformat(),
            "duration": None if d["summary"] else t["duration"],
            "status": summary_status(p["tasks"], s, i),
            "pinnedStart": t["snet"].isoformat() if t["snet"] else None,
            "dependsOn": [dep if lag == 0 else "%d%+d" % (dep, lag) for dep, lag in t["deps"]],
            "problem": d["problem"],
        })
    finish = max([p["start"]] + [d["finish"] for d in dates.values()])
    start = min([p["start"]] + [d["start"] for d in dates.values()])
    late = p["deadline"] is not None and finish > p["deadline"]
    return {
        "name": p["name"],
        "start": start.isoformat(),
        "finish": finish.isoformat(),
        "deadline": p["deadline"].isoformat() if p["deadline"] else None,
        "late": late,
        "tasks": rows,
    }


# ---------------------------------------------------------------- CLI


def _print_table(r):
    print("%s  %s -> %s" % (r["name"], r["start"], r["finish"]), end="")
    if r["deadline"]:
        print("  deadline %s%s" % (r["deadline"], "  LATE" if r["late"] else "  on time"), end="")
    print()
    print("%4s %4s  %-44s %-10s %-10s %4s  %-10s %s" % ("row", "id", "name", "start", "finish", "days", "status", "after"))
    for t in r["tasks"]:
        name = "  " * t["level"] + t["name"]
        if t["kind"] == "summary":
            name += " [summary]"
        elif t["kind"] == "milestone":
            name += " <>"
        if t["pinnedStart"]:
            name += " (pin %s)" % t["pinnedStart"]
        line = "%4d %4d  %-44s %-10s %-10s %4s  %-10s %s" % (
            t["row"], t["id"], name[:44], t["start"], t["finish"],
            "" if t["duration"] is None else t["duration"], t["status"],
            ", ".join(str(d) for d in t["dependsOn"]))
        if t["problem"]:
            line += "  !! " + t["problem"]
        print(line.rstrip())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "schedule"])
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true", help="schedule: print JSON instead of a table")
    a = ap.parse_args(argv)
    try:
        p, warnings = load(a.file)
    except (FileError, OSError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1
    r = schedule(p)
    problems = [t for t in r["tasks"] if t["problem"]]
    if a.command == "check":
        for w in warnings:
            print("warning: " + w)
        for t in problems:
            print("warning: task %d (%s): %s" % (t["id"], t["name"], t["problem"]))
        print("OK: %d tasks, %s -> %s%s" % (len(r["tasks"]), r["start"], r["finish"],
                                             " (LATE: deadline %s)" % r["deadline"] if r["late"] else ""))
        return 0
    if a.json:
        r["warnings"] = warnings
        json.dump(r, sys.stdout, indent=2)
        print()
    else:
        for w in warnings:
            print("warning: " + w, file=sys.stderr)
        _print_table(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
