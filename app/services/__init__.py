"""
Use cases called by the routers: resolve, apply domain rules, write, commit, serialize.

One service call is one database transaction: services are the only place that
commits. See docs/CONVENTIONS.md.
"""
