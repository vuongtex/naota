"""Entry of the bundled plugin naota-workflow: joins the history tool to Naota's run store.

`run_history.py` holds the tool and knows nothing about the app. The store, the owner's clock and
the screen language are handed to it here, before the loader calls `register`.
"""

from pathlib import Path

import localefmt
import workflow_runs

from . import run_history

run_history.connect(
    run_history.Ports(
        list_runs=lambda brain, slug, limit: workflow_runs.get_store().gan_nhat(
            brain, slug=slug or None, limit=limit
        ),
        get_run=lambda run_id: workflow_runs.get_store().lay(run_id),
        timezone=localefmt.tz,
        language=localefmt.ngon_ngu_giao_dien,
        brain_of=lambda root: str(Path(root).resolve()),
    )
)

register = run_history.register
