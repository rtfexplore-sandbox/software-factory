# Releasing a factory version

Projects never call the factory at `main`. Each one calls it at the exact commit of a release, such as `v0.1.0`, and moves to a newer release only by merging a pull request (`install/README.md`, "Moving to a new factory version"). So a change merged into `main` here reaches no project until it is released and each project's owner accepts it.

## Release a version

Only the repository's admins can do this (see the ruleset below).

1. Merge the pull requests that make up the version, with their checks green.
2. On GitHub, open **Releases > Draft a new release**.
3. Under **Choose a tag**, type the new version, such as `v0.1.1`, and pick **Create new tag on publish**. Leave the target as `main`.
4. Click **Generate release notes**, then add a line at the top saying what a project needs to do, if anything.
5. Click **Publish release**.

Each project's Dependabot then opens one pull request that moves it to the new version, within a week.

Version names are `vMAJOR.MINOR.PATCH`. While the factory is v0, raise PATCH for a fix that needs nothing from a project, and MINOR when a project must also change something (the release notes say what).

## The tag ruleset

`sf-protect-tags.json` lets only the repository's admins create a `v…` tag, and stops anyone else from moving or deleting one. Projects are safe without it, because they pin a commit id, not a tag. It keeps the version names honest: Dependabot and `install/sf-install` trust that `v0.1.1` is the commit an admin released.

Import it once, in **Settings > Rules > Rulesets > New ruleset > Import a ruleset**, and pick this file.
