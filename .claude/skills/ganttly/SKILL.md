---
name: ganttly
description: Create, edit, read and check Ganttly project plans (.ganttly files) and work out their task dates without opening the app. Use when the user asks to build or change a project plan, schedule or Gantt chart in Ganttly; to add, move, link, indent or update tasks (status, durations, pinned starts, holidays, deadline); to answer "when does X finish / are we late / what's the critical chain" for a .ganttly file; or to turn a task list, spreadsheet or notes into a Ganttly plan.
---

# Working with Ganttly plans

Ganttly is a desktop Gantt planner (Flutter, this repo). It has no CLI or API: agents work with it through its project files. A `.ganttly` file is UTF-8 JSON holding **only what the user typed**. Start and finish dates are never stored; the app works them out on open. So to know a date, run the scheduler script below. Never compute dates by hand and never write them into the file.

The full format spec is `docs/file-format.md`; the bundled sample is `src/assets/samples/website-relaunch.ganttly`.

## The script

`scripts/ganttly.py` (next to this file; Python 3.9+, no packages) is a port of the app's loader and scheduler. It gives the same dates the app shows.

```sh
S=.claude/skills/ganttly/scripts/ganttly.py
python3 $S check    plan.ganttly          # would the app open it? link problems? late? exit 1 = app refuses it
python3 $S schedule plan.ganttly          # table: row, id, name, start, finish, days, status, predecessors
python3 $S schedule plan.ganttly --json   # same, machine-readable, plus "late" and "warnings"
```

Run `check` after **every** edit you make to a file, and `schedule` whenever you report dates to the user.

## File shape

```json
{
  "format": "ganttly",
  "version": 1,
  "name": "Website relaunch",
  "start": "2026-11-02",
  "deadline": "2026-12-18",
  "holidays": ["2026-11-26", "2026-11-27"],
  "tasks": [
    { "id": 1, "name": "Discovery", "duration": 1 },
    { "id": 2, "name": "Stakeholder interviews", "duration": 3, "level": 1, "status": "done" },
    { "id": 3, "name": "Requirements signed off", "duration": 0, "level": 1, "dependsOn": [2] },
    { "id": 4, "name": "Design", "duration": 5, "dependsOn": [{ "id": 3, "lag": 2 }], "startNoEarlierThan": "2026-11-09" }
  ]
}
```

Required: `format` (`"ganttly"`), `version` (`1`), `start`, and an integer `id` on every task. Dates are always `YYYY-MM-DD`. Task fields: `name`, `duration` (working days, default 1; `0` = milestone), `level` (outline depth, default 0), `dependsOn`, `startNoEarlierThan`, `percentComplete` (0–100), `notes`, `status` (`notStarted` | `started` | `done` | `cancelled`). Leave out fields at their defaults, as the app does when saving.

## Scheduling rules (what the dates mean)

- Working days are Monday to Friday, minus `holidays`. List only weekday holidays.
- `duration` counts working days, start and finish included. A 5-day task starting Monday finishes Friday.
- Links are **finish-to-start only**. A successor starts the working day after its predecessor finishes. `lag` adds working days; a negative lag overlaps the two. `{ "id": 5, "lag": 3 }` is shown in the app's After column as `5+3`.
- A **milestone** (`duration: 0`) after work falls on that work's last day, and its successors start the next day. A milestone with no predecessors marks the start of its day.
- `startNoEarlierThan` pins a task so it starts no earlier than that day. It never pulls a task earlier than its links allow. This is the only way to fix a date; there is no "must start on" or "finish no later than".
- Every task starts on or after the project `start`.
- **Summaries:** a task followed by tasks with a deeper `level` is a summary. Its dates span the tasks under it, and its own `duration` and `status` are ignored. Its `dependsOn` and `startNoEarlierThan` hold back **every** task under it. Linking a whole phase is often cleaner than linking each child.
- A summary's status comes from its tasks, with cancelled ones left out: all done → done; any started or done → started; all cancelled → cancelled.
- Status and percent complete **do not change dates**. Marking a task done does not pull its successors in. To show work that finished early or late, change `duration` or pin the successor's start.
- The plan is **late** when any task finishes after `deadline`.
- A circular, self or unknown link does not stop the plan. The app ignores that link and flags the task, and `check` lists these. Fix them; don't leave them in.

## Editing rules

1. **Ids are permanent.** Links point at ids, not row positions. A new task gets `max(id) + 1`. Never renumber, and never reuse a deleted task's id.
2. **Array order is display order.** Outline structure comes from order plus `level`. Children follow their summary directly. Each task's `level` is at most one more than the row above it. To move a summary, move it together with all rows under it.
3. **Deleting a task:** also remove its id from every `dependsOn`. To keep the chain, give its successors the deleted task's own predecessors.
4. **Row numbers vs ids:** the app's grid shows ids in the After column and on the chart. They are not row numbers once tasks have been moved or deleted. Refer to tasks by name, with the id when it helps.
5. Keep the formatting the app writes: 2-space indent, holidays sorted. Writing one task object per line, as the sample does, is fine too; the app reads both.
6. Unknown fields are ignored on load and **dropped on the next save** from the app. Don't store extra data in the file and expect it to last.
7. Converting from another tool (MS Project, a spreadsheet, a list): map each row to a task, durations to working days, and predecessors to `dependsOn` ids. Turn fixed dates into `startNoEarlierThan`. Put anything the format can't hold (resources, costs, other link types) in `notes`, and tell the user what you mapped that way.

## With the app

- **Don't edit a file the user has open in Ganttly.** The app doesn't watch the file. Their next save overwrites your changes, and the app's undo history won't include them. Ask the user to close the file, or to reopen it (⌘O) after you finish.
- The app takes no file argument. The user opens a file with ⌘O, or the app reopens the last file opened or saved. That path is `lastProject` in `settings.json`, in `~/Library/Application Support/Ganttly` (macOS), `%APPDATA%\Ganttly` (Windows) or `~/.config/ganttly` (Linux). Change that setting only if the user asks you to.
- To show the user the chart: `scripts/run.sh` (repo root) runs the app from source. The PNG export (⌘E) is done in the app; there is no headless export.

## Workflow

1. Read the file, or start from the shape above for a new plan. Name it `<something>.ganttly`.
2. Make the edit, following the editing rules.
3. Run `check`. Fix any error or link warning.
4. Run `schedule`, then tell the user the outcome: the finish date, late or on time against the deadline, and the dates that moved. Give dates with weekday names ("Fri Dec 18") when that helps.

## If the app changes

The script mirrors `src/lib/io/project_file.dart`, `src/lib/engine/scheduler.dart` and `src/lib/engine/work_calendar.dart`. If you change any of them (new field, new link type, new rule), update `scripts/ganttly.py` and this file in the same change. Then check that `schedule` on the sample still gives the dates that `src/test/engine/scheduler_test.dart` expects: go-live Fri 2026-12-18, the plan late (announcement 12-21).
