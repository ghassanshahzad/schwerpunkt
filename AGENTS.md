# Development guidance

Read DESIGN.md and IMPLEMENTATION.md before changing rules. Keep the headless
engine and UI separate. Do not add dependency-heavy frameworks without a good
reason. Use scenario data instead of hardcoded historical content. Preserve
manual counter orders and side-filtered observations. Test new mechanics with
`python3 -m unittest discover -s tests -v`. Document significant rule changes
and distinguish prototype choices from historically calibrated rules.
