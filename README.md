# Enterprise Data Architecture (EDA) – Insurance Database Project

NYU Courant · CSCI-GA.2433-001 Database Systems · Fall 2026 · Beckham Joe Roshan Francis Xavier (bf2568)

| Folder | Deliverable |
|---|---|
| `part1/` | Conceptual model and ER diagram (DBML, PDF/PNG) |
| `part2/` | Logical schema (PostgreSQL), data-lake design and catalogue |
| `part3/` | Physical design (partitions, indexes, clustering, materialised views), benchmark, ML models, Azure scripts |
| `part4/` | End-to-end solution: quote-to-policy workflow application (Flask + SQLAlchemy ORM) and the data-driven module (lake watcher, re-training, champion/challenger gate) |

**Hosted demo:** https://eda-insurance-project.vercel.app/ (workflow application on a reduced copy of the data; the training pipeline runs offline, see `part4/hosted/VERCEL.md`).

Start with `part4/README.md` – `part4/setup_db.sh` rebuilds the whole database from the Part III scripts and the Part IV migration.
