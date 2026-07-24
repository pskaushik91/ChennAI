"""ChennAI agent layer: shared runtime (_runtime) + specialists.

Specialists live in their component directories (e.g. agents/nse-stress/). Because those
directory names contain hyphens they are not importable packages; ``agents.load`` maps an
agent name to its module and loads it via importlib.
"""
