# Board CI

What runs automatically for this repository on every push and pull request, and how to run the same checks yourself.

## Where it runs

The KiCad work runs on `cactuslab`, the self-hosted GitHub Actions runner on this laptop (service `github-runner.service`, label `cactuslab`, starts at boot). It has to run locally because `HARDWARE/Kicadfiles/Lamoka1-half/sym-lib-table` and the board's 3D models point into `~/Flamingo&Cactus/Lamoka1-NOTDISTRIBUTE`, which is deliberately not distributed. On a GitHub-hosted runner those paths do not exist: ERC reports hundreds of violations there against 25 on the machine that has the files, and `tools/render_3d.py` refuses to render because 31 models are missing. Any report or render produced off this laptop would be wrong.

The board also refers to `${KIPRJMOD}/components/3dmodels`, which `.gitignore` keeps out of the repo. `actions/checkout` deletes ignored files, so the workflow links that folder back from this checkout before rendering. Without the link the renderer refuses to run rather than commit a bare-board picture.

A fork pull request never touches the laptop. Fork PRs run only the hosted `fork-check` job, which fails when a board edit arrives without new renders.

## What the workflow does

`.github/workflows/board-checks.yml`, job `board`:

1. **ERC** — `kicad-cli sch erc --severity-all --output reports/erc.rpt`. This repo has 0 errors today, so any `; error` fails the job.
2. **DRC** — `kicad-cli pcb drc --severity-all --refill-zones --output reports/drc.rpt`. 0 errors today; also fails on unconnected items. `--refill-zones` stops a stale zone fill from turning one real clearance into hundreds.
3. **Schematic PDF** — re-exported to `Build/Schematic_Lamoka1-half.pdf` only when a `.kicad_sch` changed or the PDF is missing.
4. **3D renders** — `python3 tools/render_3d.py`. The top-view gate always runs (a clean checkout does not prove the committed pictures are current) and writes all three views only when the top view really changed. It then renders the 60 turntable frames and assembles the light/dark rotating GIFs the README shows.
5. **Interactive BOM** — clones InteractiveHtmlBom at a pinned commit and regenerates `HARDWARE/Kicadfiles/Lamoka1-half/BOM/ibom.html` headlessly.

## Push vs pull request

- **Push to `master`**: the job commits the regenerated files itself as `github-actions[bot]` with `[skip ci]`, so the artifacts in the repo always match the board. That commit step runs even when ERC or DRC fails, so a red check cannot leave the published renders stale.
- **Pull request from a branch in this repo**: the job regenerates the same files and **fails** if they differ from what was committed, printing the command to run.
- **Fork pull request**: hosted file check only (security: fork code must not run on the laptop).

## Run the checks yourself

From the repository root:

```sh
mkdir -p reports
kicad-cli sch erc --severity-all --output reports/erc.rpt "HARDWARE/Kicadfiles/Lamoka1-half/Lamoka1-half.kicad_sch"
kicad-cli pcb drc --severity-all --refill-zones --output reports/drc.rpt "HARDWARE/Kicadfiles/Lamoka1-half/Lamoka1-half.kicad_pcb"
python3 tools/render_3d.py            # always checks the top view; writes only if it changed
python3 tools/ci_gate.py              # the same checks CI uses, as a gate
```

Interactive BOM:

```sh
git clone --depth 1 https://github.com/openscopeproject/InteractiveHtmlBom /tmp/ibom
INTERACTIVE_HTML_BOM_NO_DISPLAY=1 python3 /tmp/ibom/InteractiveHtmlBom/generate_interactive_bom.py \
  --no-browser --dest-dir BOM --name-format ibom "HARDWARE/Kicadfiles/Lamoka1-half/Lamoka1-half.kicad_pcb"
```

The ERC and DRC reports land in `reports/`, which is git-ignored, and CI uploads them as a `board-reports` artifact.

## If the laptop is rebuilt

Settings → Actions → Runners → New self-hosted runner on this repository gives you the token and download. Configure it unattended with `--labels cactuslab`, then start it as a systemd user service pointing at `bin/runsvc.sh`. Keep the label `cactuslab`; the workflow selects runners by label.
