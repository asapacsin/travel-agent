# V5.2 work in progress

This directory is an **unfinished checkpoint**, not a validated release. Read the repository-root `SPEC.md` and `PROGRESS.md` for the acceptance boundary and exact status.

The draft expands retrieval to seven text HTTP nodes, adds explicit required events and destination fields, extends date/time parsing, and introduces preliminary city blocks. The built graph has 19 nodes. A live run reached extraction after seven successful searches and 40 normalized sources; it was interrupted before any model response or final output.

The copied `test_workflow.py`, `simulate.py`, and `live_probe.py` still contain V5.1 paths or expectations. Their presence does not establish that V5.2 has passed. The copied setup script has not been validated for this directory. Reconcile those paths and add semantic acceptance checks before using them to claim success.

Known issues include aggressive equal prefix truncation, cross-script identity matching, missing closure and realistic border-transfer checks, disagreement between visual and required-event flags, late-rendered warnings, and unverified image accessibility/subject identity. These are recorded explicitly in `PROGRESS.md`.

`dist/trip-planner-v5.2.ifpkg` and `.yaml` are secret-free draft exports. Do not publish or describe them as ready until native Dify and unattended real-model acceptance pass.
