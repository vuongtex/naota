"""Real app numbers for test_docs_bilingual.py, read without starting the app: bare Python is enough."""
import ast, runpy


def ai_provider_count(root):  # one row of PROVIDER_DEFS is one card on the Models page
    rows = {getattr(node.targets[0], "id", ""): node.value for node in ast.parse(
        (root / "server/provider_cards.py").read_text(encoding="utf-8")).body if isinstance(node, ast.Assign)}
    return len(rows["PROVIDER_DEFS"].elts)


def sidebar_group_count(root):  # tests/js/test_ui_actions.js keeps GROUPS equal to the sidebar's own list
    return len(runpy.run_path(str(root / "server/ui_targets.py"))["GROUPS"])
