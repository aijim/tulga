# Compact reference implementation and AppWorld pilot

Reactive tasks can opt in with `compact_references=True`; the AppWorld experiment runner also accepts `--compact-references`. The parser, visibility and freshness checks, JSON-wrapper handling, escaping, type preservation and snapshot behavior are documented in [the public API](../../docs/public-api.md#compact-references). Existing structured references remain supported.

An offline scripted check used the actual AppWorld development environment, not a model. The agent retrieved the supervisor profile and password list, used references to those values to log in, then used a reference to the parsed access token in a song-library API call. All four AppWorld interactions succeeded. This tests deterministic integration, not model ability or an official task score.

One live run on development task `d4e9306_1` used `gpt-5.6-luna`, native function calls and 15 decisions with compact references enabled. It made 15 AppWorld interactions without recorded runtime errors, but failed the official evaluation (2 of 6 checks passed) and ended blocked at the decision limit. The recorded model tool calls contained no compact references. Consequently this run does not establish that the model can or will select the syntax, nor does it measure any benefit of the feature. It is one stochastic run, not an architecture comparison.

Raw trajectories and operational snapshots can contain simulated credentials and should remain private. No test-split cases were used in this pilot.
