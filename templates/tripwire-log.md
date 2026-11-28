# Tripwire log

One line per tripwire run (`<tod>/prompts/tripwire.md`, Claude Sonnet 5.5), newest last, exactly in this shape:

`- YYYY-MM-DDTHH:MMZ · <base>..<head> (<branch>) · <what was asked> · <result>`

The result starts `NONE` or `<n> lead(s)[, <m> fixed]`, then one line on what was found. `<what was asked>` names the run: the helper's own diff, Tod's run on a helper's commits "after its own" run, or a release's "seam". The time comes from `date -u` when the row is written. `lanes.py` reads this file for the last run, and for each release with a seam that neither a pre-ship review nor a row covers; `tally.py` counts Tod's runs and their catches; `tod_event.py` writes Tod's rows in this form.

<!-- An example row (rows start at the line's first column; this one is indented so no tool reads it):
     - YYYY-MM-DDTHH:MMZ · abc1234..def5678 (tod/fix) · FixTod's own diff, complete, the reviewer's fixes included · 2 leads, 1 fixed: a test that could not fail now fails on the base; one false positive -->
