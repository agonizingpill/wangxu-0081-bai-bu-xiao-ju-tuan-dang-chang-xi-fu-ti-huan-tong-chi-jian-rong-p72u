CREATE TABLE fitting_batches (
    code text PRIMARY KEY,
    based_on text REFERENCES fitting_batches(code),
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','reviewed','active','superseded')),
    holdout_size integer NOT NULL DEFAULT 0 CHECK (holdout_size >= 0),
    holdout_misjudgments integer CHECK (holdout_misjudgments >= 0),
    created_by text NOT NULL REFERENCES users(username),
    reviewed_by text REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz,
    activated_at timestamptz
);
CREATE UNIQUE INDEX one_active_fitting_batch ON fitting_batches(state) WHERE state = 'active';
CREATE TABLE fitting_entries (
    batch text NOT NULL REFERENCES fitting_batches(code),
    ref text NOT NULL,
    chest_gap integer NOT NULL CHECK (chest_gap >= 0),
    height_gap integer NOT NULL CHECK (height_gap >= 0),
    stretch integer NOT NULL CHECK (stretch BETWEEN 0 AND 4),
    palette_match boolean NOT NULL,
    silhouette_match boolean NOT NULL,
    quick_fit boolean NOT NULL,
    accepted boolean NOT NULL,
    held_out boolean NOT NULL DEFAULT false,
    PRIMARY KEY (batch, ref)
);
ALTER TABLE backup_ranks ADD COLUMN batch text REFERENCES fitting_batches(code);
