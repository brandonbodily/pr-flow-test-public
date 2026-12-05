# pr-flow-test-public

A test of the pull-request flow in `plans/First version spec.md`. It is not a real project.

- `tasks/<id>.toml` is one task. A task is open while `work/<id>.js` does not exist.
- A pull request may add exactly one file, `work/<id>.js`, in exactly one commit.
- `.github/workflows/check.yml` checks every open pull request and merges or closes it. Nobody reviews anything by hand.
- Pull requests labelled `maintenance` are changes to the project itself and are skipped by that check.
- `.github/workflows/whole-project.yml` checks every accepted file again and removes any that fail.
