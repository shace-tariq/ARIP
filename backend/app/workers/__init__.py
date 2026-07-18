"""Async worker tier (§4): arq task definitions.

M0 registers only a no-op health task so the worker container has a valid
WorkerSettings and a running event loop. Real tasks (parse_resume,
embed_batch, generate_report, …) are added at their milestones.
"""
