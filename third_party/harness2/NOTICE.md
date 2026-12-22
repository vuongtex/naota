# Harness2

Some NAOTA code and prompt text is adapted from Harness2 by Google Research
(https://github.com/google-research/harness2), Copyright 2026 Google LLC, used under the Apache
License, Version 2.0. The full license text is in `LICENSE` next to this file. The upstream
repository carries no NOTICE file.

NAOTA changed every file listed here: code was renamed, restructured and reworded, and unrelated
parts were left out.

Files in NAOTA with code or text adapted from Harness2 (and the Harness2 source each one follows):

- `server/improvement_generation_protocol.py`: `harness2/core/prompts.py` (diagnosis and attribution method)
- `server/improvement_round_brief.py`: `harness2/core/prompts.py` (the brief for one compose round)
- `server/improvement_verdict_guard.py`: `harness2/core/context.py` (markers of grader output)
- `server/improvement_experience_library.py`: `harness2/core/library.py`
- `server/improvement_surface_tree.py`: `harness2/core/tree.py`
- `server/improvement_recipe_snapshot.py`: built on the two files above
- `server/workflow_runner.py` (`_LESSON_RULE`): `harness2/core/prompts.py` (what a reusable lesson looks like)
