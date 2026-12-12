# Progress boards

This static GitHub Pages host serves build-progress reports from a shared reporting skill. Each enrolled build has its own unlisted link. Anyone with a link can read it signed out on a phone or desktop. The landing page lists no boards.

## Publication

A publisher runs its reporting skill's `publish` command with the build's approved progress record. It renders a single page, sends the generated HTML to a masked Actions input, and atomically updates the corresponding entry in `slots/`. Each entry contains an irreversible hash of the reader ID and a reference to the current output. Titles, reader IDs, task lists, private plans and evidence links stay out of public Git history.

The workflow assembles the latest registered pages together, validates the static HTML, and deploys a single Pages artifact. Retired entries stay in the registry so delayed updates cannot restore their URLs. A source project may retry the current milestone. No product release is required. GitHub keeps temporary Actions artifacts for one day; anyone who has already read a page can keep a copy.

Publishers need write access to this repository. Only public-safe records belong here. The source project owns its task evidence, board ID and retirement decision.
