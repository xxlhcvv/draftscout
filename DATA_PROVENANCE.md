# Data provenance

DraftScout is built for the Cloud9 x JetBrains hackathon using the official
GRID starter dataset, obtained from the organizers' public starter repository.

- Raw GRID data is read locally from the path in `STL_DATA_DIR`. It is never
  committed to this repository, uploaded, or mirrored.
- Derived data (the local SQLite database, aggregates, caches) is generated
  on the user's machine and excluded via `.gitignore`. It is not published.
- The public demo runs on synthetic data produced by a generator that only
  uses coarse, non-reversible marginals (global champion frequency buckets,
  team tiers). It encodes no team-level or player-level real marginals.
- The only real-data numbers published are global aggregate evaluation
  metrics (accuracy, confidence intervals, sample counts, abstention rate).
  No team-level or champion-level real statistics are published.
