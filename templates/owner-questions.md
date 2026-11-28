# Questions for the owner: the full text

<!-- The full text of each open question; a short digest page can list each in one line with its recommendation.
     `<tod>/tools/tod/questions_check.py` parses this file:
     - An entry starts with a bold id paragraph (`**1. ...`, `**R1. ...`) or a `## <id>. ...` section, and runs to the
       next entry or the next `## ` heading.
     - An entry that gives a number carries `checked by <Name>Tod` (a helper other than the one that built it) or
       `numbers unchecked`; else the lane check prints OWNER QUESTION WITHOUT A CHECK.
     - A total with its split in brackets, "<N> things (<a> ..., <b> ...)", must add up; else SPLIT DOESN'T ADD UP.
     - A decided entry is marked `**Answered YYYY-MM-DD HH:MM:** <the owner's words>` (or `**Withdrawn**`) in place,
       and is skipped.
     The shape: the situation first, as the owner lives it, in one sentence; what happens today; each option as a
     letter and at most three words, with one gain and one cost, each with one number; the recommendation and why.
     One feature per question; say which feature it isn't when a word could point to another. About 300 characters
     of question text; details below it. No internal codes or file names. -->

## The first topic

**1. When the new check runs**
When you open a saved item after editing it elsewhere, the app may show the old copy.
Today: it reloads only on restart.
- (a) On open: always current; adds about 200 ms to each open. (recommended)
- (b) On restart: no delay; stale for 1 open in 20.
Why: the delay is under the threshold users notice; stale copies caused lost edits. Measured on 400 opens, checked by MeasureTod.

**2. An answered question looks like this**
**Answered 2026-01-01 00:00:** "(a)".
When you ...
