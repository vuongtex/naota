"""Bundled plugin chong-dang-trung: puts server/post_guard.py in front of every tool call."""

import post_guard


def register(ctx):
    post_guard.register(ctx)
