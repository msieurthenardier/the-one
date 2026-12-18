"""Sub-agents (Mission 41): workers another agent starts for one task.

``prompt`` is the fixed sub-agent text, ``config`` copies a parent's stored config for one,
``manager`` runs sub-agents as tasks under a per-chat limit and stops them, ``driver`` runs one
sub-agent's loop and stores its steps. Nothing here imports from ``the_one.interfaces``.
"""
