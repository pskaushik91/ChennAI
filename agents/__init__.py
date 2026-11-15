"""ChennAI agent layer: shared runtime (``_runtime``), domain constants (``domain``), the roster,
and the specialists.

Each specialist is a package (``agents/nse_stress/``) whose ``agent`` module ``agents.roster``
names; ``agents.load.load_agent_module`` imports it by the agent's wire name (``"nse-stress"``).
"""
