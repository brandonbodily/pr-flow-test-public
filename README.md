# pr-flow-test-public

A test of the pull-request flow in `plans/First version spec.md`. It is not a real project.

- `tasks/<id>.toml` is one task. A task is open while `work/<id>.js` does not exist.
- A pull request may add exactly one file, `work/<id>.js`, in exactly one commit.
- `.github/workflows/authoritative.yml` checks it and merges or closes it. Nobody reviews anything by hand.
- `.github/workflows/whole-project.yml` checks every accepted file again and removes any that fail.
