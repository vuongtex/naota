# Harness2

Parts of NAOTA were adapted from Harness2 by Google Research
(https://github.com/google-research/harness2), Copyright 2026 Google LLC, used under the Apache
License, Version 2.0. The full license text is in `LICENSE` next to this file. The upstream
repository carries no NOTICE file.

NAOTA releases up to 1.174.0 contain such parts, modified by NAOTA, in the self-learning modules
(`server/improvement_*.py`), `server/verify_rubric.py` and the lesson rule in
`server/workflow_runner.py`. They have since been removed or written anew. This notice stays until
an independent review confirms that nothing derived from Harness2 remains. Known leftovers are short
labels that stored data depends on: the outcome names in `server/improvement_recipe_schema.py` and
the decision names `kept`, `revised`, `dropped` in `server/improvement_compose_protocol.py`.
