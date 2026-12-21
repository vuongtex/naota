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
   itself keeps working.

3. Startup and shutdown hooks of a group are attached inside `register()` with
   `app.on_event('startup')(fn)`, so they keep their old position in `app.router.on_startup`.
   Hooks run in the order they were added, like routes.

4. A name that tests or other modules read as `main.<name>` is imported back into main.py right
   after the `register` call, under its old name. Never move a variable that some function
   rebinds with `global`: main would keep a stale copy. Leave it in main.py, or turn it into a
   container (a dict, a class) that is changed in place.

Many tests read the TEXT of main.py. They go through `main_family_source()` in
tests/python/_paths.py (and `mainFamilySource()` in tests/js/_main_source.js), which joins main.py
with the modules listed in MAIN_PARTS. A module split out of main.py is added to both lists in the
same commit that creates it."""
