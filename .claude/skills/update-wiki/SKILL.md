---
name: update-wiki
description: Update the project GitHub wiki. Use after a PR is merged into main, or when asked to edit wiki pages or diagrams.
---

# Update the wiki

After a PR is merged into `main`, update the GitHub wiki (`git@github.com:taskin-saadman/drive-thru-assistant.wiki.git`, a separate repo cloned outside this working tree): add or update the milestone's page (what was built, design decisions and why, how to verify, PR link), and keep `Home`, `Milestones`, `Architecture`, `Decisions` and `_Sidebar` current. Write in a professional, explanatory tone for someone new to the project. The wiki follows the same attribution rule as the app: no McDonald's mention outside `README.md`. Wiki diagrams are PlantUML, never ASCII: commit the `.puml` source next to the rendered SVG in the wiki's `images/` folder and embed the SVG. Render locally with the official PlantUML jar (`java -jar plantuml.jar -tsvg <file>.puml`; use `!pragma layout smetana` for diagrams that would need Graphviz), not a public rendering server, and use the `DESIGN.md` palette (accent `#FFBC0D` marks what is built).
