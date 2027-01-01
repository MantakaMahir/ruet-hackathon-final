-- Golden Hour tables (docs/CONTRACT.md, section 2). Safe to run twice.
-- Money is whole Taka. Times are city time unless the name ends in _real.

CREATE TABLE IF NOT EXISTS runs (
    run_key            text PRIMARY KEY,
    city_url           text,
    city_run_id        text,
    status             text NOT NULL DEFAULT 'RUNNING',
    starts_at          timestamptz,
    ends_at            timestamptz,
    seconds_per_minute double precision,
    clock_city         timestamptz,
    clock_real         timestamptz,
    last_n             bigint NOT NULL DEFAULT 0,
    created_at_real    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS run_banks (
    run_key   text NOT NULL REFERENCES runs ON DELETE CASCADE,
    bank      text NOT NULL,
    token     text,
    connected boolean NOT NULL DEFAULT false,
    PRIMARY KEY (run_key, bank)
);

CREATE TABLE IF NOT EXISTS events (
    run_key           text NOT NULL REFERENCES runs ON DELETE CASCADE,
    n                 bigint NOT NULL,
    kind              text NOT NULL,
    at                timestamptz,
    payload           jsonb NOT NULL DEFAULT '{}',
    received_at_real  timestamptz NOT NULL DEFAULT now(),
    processed_at_real timestamptz,
    error             text,
    PRIMARY KEY (run_key, n)
);
CREATE INDEX IF NOT EXISTS events_waiting ON events (run_key, n) WHERE processed_at_real IS NULL;

CREATE TABLE IF NOT EXISTS cases (
    run_key           text NOT NULL REFERENCES runs ON DELETE CASCADE,
    case_id           text NOT NULL,
    victim_bank       text,
    status            text NOT NULL DEFAULT 'OPEN',
    outcome           text,
    stolen_amount     bigint NOT NULL DEFAULT 0,
    frozen_amount     bigint NOT NULL DEFAULT 0,
    confidence        integer,
    urgent            boolean NOT NULL DEFAULT false,
    unsure            boolean NOT NULL DEFAULT false,
    unsure_reason     text,
    message_to_caller text,
    report_to_bank    text,
    opened_at         timestamptz,
    closed_at         timestamptz,
    PRIMARY KEY (run_key, case_id)
);

CREATE TABLE IF NOT EXISTS messages (
    run_key       text NOT NULL REFERENCES runs ON DELETE CASCADE,
    message_id    text NOT NULL,
    at            timestamptz,
    bank          text,
    customer_id   text,
    text          text,
    transfer_ref  text,
    read_result   jsonb,
    reply_text    text,
    reply_status  text,
    reply_reason  text,
    reply_sources jsonb NOT NULL DEFAULT '[]',
    case_id       text,
    PRIMARY KEY (run_key, message_id)
);
CREATE INDEX IF NOT EXISTS messages_by_case ON messages (run_key, case_id);

-- Decides who may see a case.
CREATE TABLE IF NOT EXISTS case_banks (
    run_key text NOT NULL,
    case_id text NOT NULL,
    bank    text NOT NULL,
    role    text NOT NULL CHECK (role IN ('VICTIM', 'ON_PATH')),
    PRIMARY KEY (run_key, case_id, bank),
    FOREIGN KEY (run_key, case_id) REFERENCES cases ON DELETE CASCADE
);

-- bank = whose records this step used. points = [{"why", "points"}]. evidence = ["TX-1"].
CREATE TABLE IF NOT EXISTS steps (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_key      text NOT NULL,
    case_id      text NOT NULL,
    at           timestamptz,
    bank         text,
    type         text,
    title        text NOT NULL,
    reason       text,
    shared_text  text,
    document_id  text,
    evidence     jsonb NOT NULL DEFAULT '[]',
    confidence   integer,
    points       jsonb NOT NULL DEFAULT '[]',
    unsure_about text,
    result       text,
    ok           boolean,
    FOREIGN KEY (run_key, case_id) REFERENCES cases ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS steps_by_case ON steps (run_key, case_id, at, id);
-- Only for a decision on one account: {"account_id", "first_receiver", "signs", "correction_id", "followed"}.
ALTER TABLE steps ADD COLUMN IF NOT EXISTS about jsonb;

CREATE TABLE IF NOT EXISTS actions (
    key        text PRIMARY KEY,
    run_key    text NOT NULL REFERENCES runs ON DELETE CASCADE,
    case_id    text,
    type       text NOT NULL,
    body       jsonb NOT NULL DEFAULT '{}',
    account_id text,
    amount     bigint,
    action_id  text,
    status     text NOT NULL DEFAULT 'READY'
               CHECK (status IN ('READY', 'SENDING', 'UNKNOWN', 'WAITING', 'DONE', 'FAILED')),
    sent_at    timestamptz,
    attempts   integer NOT NULL DEFAULT 0,
    error      text,
    ready_at   timestamptz,
    result     jsonb
);
CREATE INDEX IF NOT EXISTS actions_by_case ON actions (run_key, case_id);
CREATE INDEX IF NOT EXISTS actions_by_status ON actions (status);

CREATE TABLE IF NOT EXISTS jobs (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_key           text NOT NULL REFERENCES runs ON DELETE CASCADE,
    case_id           text,
    message_id        text,
    kind              text NOT NULL,
    payload           jsonb NOT NULL DEFAULT '{}',
    unique_key        text UNIQUE,
    due_at_real       timestamptz NOT NULL DEFAULT now(),
    locked_until_real timestamptz,
    attempts          integer NOT NULL DEFAULT 0,
    status            text NOT NULL DEFAULT 'READY',
    last_error        text
);
CREATE INDEX IF NOT EXISTS jobs_due ON jobs (status, due_at_real);

-- Insert here before opening a case, so one theft never opens two cases.
CREATE TABLE IF NOT EXISTS case_keys (
    run_key text NOT NULL REFERENCES runs ON DELETE CASCADE,
    key     text NOT NULL,
    case_id text,
    PRIMARY KEY (run_key, key)
);

CREATE TABLE IF NOT EXISTS evidence (
    run_key     text NOT NULL REFERENCES runs ON DELETE CASCADE,
    evidence_id text NOT NULL,
    kind        text,
    case_id     text,
    message_id  text,
    account_id  text,
    amount      bigint,
    read_result jsonb,
    at          timestamptz,
    PRIMARY KEY (run_key, evidence_id)
);
CREATE INDEX IF NOT EXISTS evidence_by_case ON evidence (run_key, case_id);

CREATE TABLE IF NOT EXISTS stolen_parts (
    run_key    text NOT NULL REFERENCES runs ON DELETE CASCADE,
    account_id text NOT NULL,
    case_id    text NOT NULL,
    theft_ref  text NOT NULL,
    amount     bigint NOT NULL,
    since      timestamptz,
    PRIMARY KEY (run_key, account_id, case_id, theft_ref)
);

CREATE TABLE IF NOT EXISTS freezes (
    run_key     text NOT NULL REFERENCES runs ON DELETE CASCADE,
    freeze_id   text NOT NULL,
    case_id     text,
    bank        text,
    account_id  text,
    amount      bigint NOT NULL DEFAULT 0,
    kind        text,
    status      text,
    document_id text,
    expires_at  timestamptz,
    PRIMARY KEY (run_key, freeze_id)
);
ALTER TABLE freezes ADD COLUMN IF NOT EXISTS since timestamptz;  -- city time of the request the bank accepted
CREATE INDEX IF NOT EXISTS freezes_by_case ON freezes (run_key, case_id);

CREATE TABLE IF NOT EXISTS hops (
    run_key       text NOT NULL REFERENCES runs ON DELETE CASCADE,
    case_id       text NOT NULL,
    transfer_ref  text NOT NULL,
    from_account  text,
    from_bank     text,
    to_account    text,
    to_bank       text,
    amount        bigint NOT NULL,
    stolen_amount bigint NOT NULL,
    at            timestamptz,
    hop           integer NOT NULL DEFAULT 1,
    PRIMARY KEY (run_key, case_id, transfer_ref)
);

CREATE TABLE IF NOT EXISTS rule_cards (
    run_key      text NOT NULL REFERENCES runs ON DELETE CASCADE,
    document_id  text NOT NULL,
    section      text NOT NULL DEFAULT '',
    action       text NOT NULL DEFAULT '',
    issuer       text,
    effective    date,
    withdrawn_at timestamptz,
    card         jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (run_key, document_id, section, action)
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_key    text REFERENCES runs ON DELETE CASCADE,
    case_id    text,
    message_id text,
    purpose    text,
    model      text,
    tokens_in  integer NOT NULL DEFAULT 0,
    tokens_out integer NOT NULL DEFAULT 0,
    cost_usd   numeric(12, 6),            -- NULL: the price is not known, which is not the same as free
    ms         integer,
    ok         boolean,
    at_real    timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE llm_calls ALTER COLUMN cost_usd DROP NOT NULL, ALTER COLUMN cost_usd DROP DEFAULT;
CREATE INDEX IF NOT EXISTS llm_calls_by_case ON llm_calls (run_key, case_id);

CREATE TABLE IF NOT EXISTS banks (
    bank   text PRIMARY KEY,
    status text NOT NULL DEFAULT 'NONE'
           CHECK (status IN ('NONE', 'PENDING', 'APPROVED', 'SUSPENDED'))
);

CREATE TABLE IF NOT EXISTS users (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email           text NOT NULL UNIQUE,
    password_hash   text NOT NULL,
    role            text NOT NULL CHECK (role IN ('ADMIN', 'OFFICER')),
    bank            text REFERENCES banks,
    approved        boolean NOT NULL DEFAULT false,
    created_at_real timestamptz NOT NULL DEFAULT now(),
    CHECK (role = 'ADMIN' OR bank IS NOT NULL)
);

-- An officer marks the decision on one account as wrong. Taking it back stops its use and keeps the record.
CREATE TABLE IF NOT EXISTS corrections (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_key            text NOT NULL,
    case_id            text NOT NULL,
    account_id         text NOT NULL,
    bank               text NOT NULL,      -- the bank that holds the account
    verdict            text NOT NULL CHECK (verdict IN ('HONEST', 'FREEZE')),
    why                text NOT NULL,      -- the officer's own words: only for this bank, never for the AI
    first_receiver     boolean NOT NULL,
    signs              jsonb NOT NULL,     -- the warning signs the officer saw
    user_id            bigint REFERENCES users ON DELETE SET NULL,
    made_at_real       timestamptz NOT NULL DEFAULT now(),
    taken_back_at_real timestamptz,
    FOREIGN KEY (run_key, case_id) REFERENCES cases ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS corrections_in_use ON corrections (run_key, case_id, account_id)
    WHERE taken_back_at_real IS NULL;

-- One row per sign-in. Signing out deletes it, so a copied cookie stops working at once.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash      text PRIMARY KEY,  -- never the token itself
    user_id         bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    created_at_real timestamptz NOT NULL DEFAULT now()
);

-- Wrong passwords and new sign-ups of the last minutes, to slow down guessing.
CREATE TABLE IF NOT EXISTS door_tries (
    ip      text NOT NULL,
    what    text NOT NULL,             -- the email, 'sign-up', or the mark of a known browser
    at_real timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS door_tries_by_ip ON door_tries (ip, at_real);

CREATE TABLE IF NOT EXISTS notices (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bank            text NOT NULL REFERENCES banks,
    title           text NOT NULL,
    body            text NOT NULL,
    created_at_real timestamptz NOT NULL DEFAULT now(),
    updated_at_real timestamptz NOT NULL DEFAULT now()
);
