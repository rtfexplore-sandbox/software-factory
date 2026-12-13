# Install the Software Factory on a repository

Follow these steps in order. They take about 15 minutes. At the end, a check prints a list with a tick against everything the factory needs.

You need:

- A GitHub account. The repository can be under your personal account or an organization where you are an owner.
- A Claude Pro or Max subscription, for the token the factory's coding agent signs in with.
- Somewhere to run a few commands: a Codespace in your browser, or your own terminal. See "Where you run the commands" below.

Steps 1 and 2 are clicks on github.com. Steps 3 and 4 run a few commands. Your secrets are pasted into GitHub by you in step 3 and never pass through the factory's scripts.

## Where you run the commands

Pick one. Both run the same commands; the steps below say when a step differs.

**A Codespace, in your browser (no laptop setup).** A Codespace is a computer in the cloud that GitHub opens in a browser tab, with a terminal. You open one on your new repository at the end of step 1. It comes with `git` and `gh`; you add Claude Code with one command. A personal GitHub account's free monthly Codespaces hours cover it many times over.

**Your own terminal.** Mac, Linux, or Windows with WSL, with `git`, the GitHub CLI `gh` ([install it](https://cli.github.com)) and Claude Code ([install it](https://code.claude.com/docs/en/setup)).

## 1. Create the repository

1. On GitHub, click **New repository**.
2. Name it, choose **Public**, and tick **Add a README**.
3. Click **Create repository**.

The README matters: the install step opens a pull request, and a pull request needs a `main` branch to go into.

**If you chose the Codespace,** open it now:

1. On your repository's page, click **Code**, then the **Codespaces** tab, then **Create codespace on main**. It takes a minute or two to start.
2. When the editor opens, find the **Terminal** panel at the bottom (if it isn't there, open the menu ☰ > **Terminal** > **New Terminal**).
3. Run these three commands in it, one at a time:

   ```
   unset GITHUB_TOKEN
   ```

   ```
   cd ~
   ```

   ```
   npm install --global @anthropic-ai/claude-code
   ```

   The first stops the Codespace's built-in GitHub sign-in from getting in the way of yours: it can't change your repository's settings. The second moves to your home folder, where the steps below put their files. The third installs Claude Code.

4. Keep the tab open until step 6. If you open a new terminal, run the first two commands again.

When you've finished step 6, delete the Codespace: open [your Codespaces](https://github.com/codespaces), click **⋯** beside it, then **Delete**. That also deletes the GitHub sign-in you made inside it.

If GitHub says it "couldn't create your Codespace from your current network" (`CS_NET_01`), turn off any VPN or iCloud Private Relay, or try another network, then try again.

## 2. Create your GitHub App and install it

The factory's automation acts as a GitHub App that you own, so its pull requests and comments show as your App, not as you.

1. Open the link for where your repository lives. It fills in the App's settings for you.
   - Personal account: [create the App](https://github.com/settings/apps/new?name=my-sf-builder&url=https://github.com/rtfexplore-sandbox/software-factory&public=false&webhook_active=false&contents=write&issues=write&pull_requests=write)
   - Organization: the same link with `settings/apps/new` changed to `organizations/YOUR-ORG/settings/apps/new`
2. Change the name if you like (it must be unique on GitHub). Check that the page shows these repository permissions: **Contents**, **Issues** and **Pull requests**, each **Read and write**. **Webhook** is not ticked.
3. Click **Create GitHub App**.
4. On the App's page, copy the **Client ID**. You need it in step 3.
5. In the left menu, open **Credentials**, then the **Key pairs** tab, and click **New key**. A `.pem` file downloads. Keep it until step 3, then delete it.
6. In the left menu, click **Install App**, then **Install**. Choose **Only select repositories**, pick your new repository, and click **Install**.

## 3. Add the three secrets

First make the Claude token. In the Codespace or your terminal, run:

```
claude setup-token
```

It opens a browser to sign in to Claude, then prints a token. Copy it.

In a Codespace, ignore any page that opens by itself: it tries to reach `localhost` and fails with "This site can't be reached". Instead, copy the long URL the terminal prints just above the prompt to paste a code, open it in a new tab, click **Authorize**, and paste the code that page shows back into the terminal.

Then, on GitHub, open your repository's **Settings > Secrets and variables > Actions** and click **New repository secret** three times:

| Name | Value |
|---|---|
| `SF_APP_CLIENT_ID` | The Client ID from step 2 |
| `SF_APP_PRIVATE_KEY` | The whole contents of the `.pem` file, including the `BEGIN` and `END` lines |
| `CLAUDE_CODE_OAUTH_TOKEN` | The token `claude setup-token` printed |

Now delete the `.pem` file from your computer.

## 4. Run the install script

In the Codespace or your terminal, run these one at a time.

Sign in to GitHub, if you haven't already:

```
gh auth login
```

Choose **GitHub.com**, then **HTTPS**, then **Login with a web browser**. It prints a one-time code: copy it, press Enter, and enter the code on the page that opens (in a Codespace, open https://github.com/login/device yourself).

Let that sign-in add workflow files. GitHub refuses any change to `.github/workflows/` without this:

```
gh auth refresh --scopes workflow
```

Get the latest released version of the factory. The first command finds its name (such as `v0.1.0`), the second copies that version:

```
gh release view --repo rtfexplore-sandbox/software-factory --json tagName --jq .tagName
```

```
gh repo clone rtfexplore-sandbox/software-factory -- --branch v0.1.0
```

Put the name the first command printed in place of `v0.1.0`. Git then prints a note about a "detached HEAD": that is normal for a copy of a release. The install pins your repository to this version: every call to the factory names its exact commit, so a later change to the factory can't reach your builds until you accept it (see "Moving to a new factory version").

Run the install, with your repository's name in place of `you/your-repo`:

```
software-factory/install/sf-install --repo you/your-repo
```

It prints what it does, step by step:

1. Creates the factory's labels.
2. Opens a pull request, "Set up the Software Factory", that adds the factory's files, pinned to the version you copied.
3. Imports two rulesets: `sf-protect-main` (changes reach `main` only through a reviewed pull request with the checks green) and `sf-agent-branches` (the App may write only to `cc/` branches).
4. Lets only collaborators open pull requests, and makes every outside contributor's pull request wait for your approval before it runs any workflow. The factory trusts only people with a role on the repository; these two settings keep everyone else out of the way.
5. On a public repository, turns on the free security settings: private vulnerability reporting, Dependabot alerts and security updates, secret scanning with push protection, and CodeQL.
6. Runs the check, `sf-check`.

You can run it again at any time. Anything already in place is left as it is.

## 5. Merge the setup pull request

If the script said "no setup PR is needed" (the files were already there), skip this step.

1. Open the pull request the script printed. Wait for its checks to go green (about a minute).
2. GitHub asks for an approval first, and you can't approve your own pull request. Tick **Merge without waiting for requirements to be met (bypass rules)** (you can, as the repository's admin), click **Squash and merge**, then confirm.

## 6. Check everything

```
software-factory/install/sf-check --repo you/your-repo
```

Every line should start with `ok`. A `MISSING` line says what to do. A `?` line is something your gh sign-in can't see: the App's installation is one, and your first build shows it instead, because the App comments on the PR Order.

## Working with other people

- **On your own:** nothing to do. The rulesets let the repository's admins merge their own pull requests, such as an Input Document change, without a second person's approval. The App's pull requests you approve in the normal way.
- **With one colleague, in an organization:** invite them to the repository with the **Admin** role. They are covered by the same rule.
- **With one colleague, on a personal account:** invite them in **Settings > Collaborators**. A personal account's repository has only two roles, owner and collaborator, so they can't be an admin. The factory still trusts them (a collaborator can write), but their own pull requests need your approval to merge, and yours need theirs or the bypass.
- **With a team:** in an organization, run the install with `--bypass-team TEAM`, where TEAM is the team's short name from its URL. The team can then merge without a second approval, without being admins.

## Moving to a new factory version

Your repository calls the factory at one exact commit, written in five `uses:` lines in `.github/workflows/` with the version name in a comment:

```
uses: rtfexplore-sandbox/software-factory/.github/workflows/build-pr.yml@<40-character commit id> # v0.1.0
```

Nobody can change what that commit holds, so the factory your builds run changes only when you merge a change to those lines.

- **The usual way:** when a new factory version is released, Dependabot opens one pull request, "Bump the software-factory group", that moves all five lines. Read the release notes it links to, wait for the checks, and merge it. Dependabot makes most updates wait 3 days after a release, but the template's `dependabot.yml` exempts the factory, so its PR comes at Dependabot's next look. Dependabot looks once a week; to look now, open **Insights > Dependency graph > Dependabot** and click **Check for updates** beside `.github/dependabot.yml`.
- **By hand:** change the commit id and the comment on all five lines to the new release's, in one pull request. `install/sf-check` says `ok factory version` when all five match, and `MISSING` if one still says `@main` or two versions are mixed.
- **In a Codespace:** after merging, run `bash .devcontainer/get-factory.sh` (or rebuild the Codespace) so `/sf:build-pr` matches too.

## What's next

Write your Input Documents in `input-docs/`, fill in `scripts/setup`, `scripts/test` and `scripts/lint` for your project's language, and create your first PR Orders with the **PR Order** issue form.
