"""Groups of routes moved out of main.py, one module per group.

Each module copies the shape the feature modules already have (reminders.py, tasks.py,
self_improve.py, learn.py): it builds an APIRouter and exposes `register(app, deps)`, which
mounts that router with `app.include_router`.

Two rules here are not optional, and breaking them goes wrong quietly:

1. Do not `import main` from these modules. main.py builds the app and imports them, so the
   reverse import would loop. Whatever they need from main is handed in as `deps`, exactly as
   the feature modules get theirs.

2. In main.py every `register(app, ...)` call stays at the very spot of the route block it took
   over. Starlette tries routes in the ORDER they were added, and tests/python/route_table.json
   records that order, so a call in the wrong place breaks the route table test while the app
   itself keeps working."""
