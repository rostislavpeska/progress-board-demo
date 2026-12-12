# Progress board demo

This site hosts a fictional multi-wave build. It serves static HTML, works on a phone, and requires no account to read. The landing page lists no boards. Anyone who receives a board link can copy it.

## Publishing

A publisher with repository access generates the **whole current site** from its approved records and runs:

```sh
python publish.py publish path/to/generated-site --repo OWNER/REPOSITORY
```

The command stores the compressed, generated HTML in the Actions secret named `PROGRESS_SITE` so page contents are masked in workflow logs, then starts the Pages workflow. The stored value contains public output only. The command uses the publisher's existing GitHub CLI sign-in. It sends no project plans, source snapshots, or credentials to the site.

Use one publisher for the complete collection. A later publication replaces the site. To retire a board, keep its retirement marker in the source collection, regenerate, and publish. Other active boards keep their links. To retry a failed deployment, publish the current collection again. GitHub Pages and browsers can cache previous responses.

The demo accepts the renderer's unlisted landing and error pages plus a single `index.html` under each opaque board ID. Only the publisher and workflow are stored in public Git. Enrolling another project's data requires its own publishing decision.
