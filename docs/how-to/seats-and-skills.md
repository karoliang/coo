# Seats and skills

coo has three skill files. A skill is a written set of rules that an agent
session reads before it acts. coo does not start these sessions for you.

| Skill | File | What it is for |
| --- | --- | --- |
| CEO seat | `skills/ceo/SKILL.md` | one seat for one product repository: roadmap, tickets, labels, merge of accepted tier A and B work when seat merge is on, release and close out |
| CTO seat | `skills/cto/SKILL.md` | one seat across repositories: tier C reads, review stamps, merges, tooling, standing rules, and reports to the owner |
| Worker | `skills/worker/SKILL.md` | one short decision or one ticket, then exit; used for authors, reviewers, spec writers, and one-off reads |

The full role descriptions are in [how coo works](../how-coo-works.md) and
the loop pages [CEO loop](../ceo-loop.md) and [CTO loop](../cto-loop.md).

## What a seat is

A seat is a long-lived agent session. It reads its skill file, checks the
mailbox and the repository state, and takes one action per pass. The CEO
seat owns one product repository. The CTO seat owns the system and the
owner gates that need a second read. Workers are short sessions that finish
one task; they are not seats.

Seats talk through files in the mailbox directory. They do not call each
other directly. The owner (you) is not a seat. Money, legal text,
credentials, production data, sudo, and app grants stay with you.

## How to start a seat

Start your agent program in the coo clone in the usual way, then give it
the matching skill file. A prompt that works with any agent is:

```text
Read skills/ceo/SKILL.md and follow it for the repository <repo-name>.
Use coo.toml in this folder. Read the mailbox at the configured path.
```

Use `skills/cto/SKILL.md` for the CTO seat. Give the seat the time and
permissions it needs to read GitHub and run the coo tools. Do not give a
seat access to secrets it does not need. The skill files are plain text,
so you can read them before you start.

## When you do not need seats

One person with one repository can use coo without seats at all. Run the
two loops with timers, follow [getting started](../getting-started.md), and
run the check, review, and merge steps yourself or through the loops. Start
a CEO seat when you want an agent to own the ticket queue and roadmap for a
repository. Start a CTO seat when you have several repositories, tier C
changes that need a separate stamp, or a team that needs one rule keeper.

Workers are started by the loops and the reference launcher. You do not
start a worker by hand unless you are testing a lane command.
