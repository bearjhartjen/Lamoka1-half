This is an automated beehest step, not an interactive session. Do not ask questions. Fix the findings now.

Fix each problem in the findings below, within these limits:

- NEVER route copper: no tracks, vias, pours or zones on any .kicad_pcb, and never move components. The user routes ALL copper, and only after the component is defined in HARDWARE/DESIGN_NOTES.md.
- An agent may fix link/pad/DRC annotation errors and edit docs, checklists and scripts.
- If a finding needs routing, or a component that DESIGN_NOTES.md does not yet define, do not do it. Describe what is needed in your commit body instead.

Run the checks of the project.

The engine commits for you; do not run git commit. Before you finish, write your commit message to {{ .output_file }} with a command like:

    printf '%s' '{"commit_subject":"one line","commit_body":"plain sentences"}' > {{ .output_file }}

A step that leaves no output file fails and runs again.

## The task

{{ .item.id }}: {{ .item.title }}

{{ .item.body }}

## The findings

{{ .findings }}
