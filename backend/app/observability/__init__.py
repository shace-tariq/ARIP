"""Observability layer (§28): trace propagation, metrics, structured events.

M0 ships the cross-cutting foundation — a trace-id per request bound into
logs, plus a Prometheus metrics endpoint. Token/cost/cache instrumentation
is layered on in later milestones (see Appendix B).
"""
