import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS fetch_event(id INTEGER PRIMARY KEY,kind,provider,sanitized_url,request_at,response_at,http_status,body_sha256,error_class,requested_n,returned_n);
CREATE TABLE IF NOT EXISTS cohort(id TEXT PRIMARY KEY,network,sample_policy_version,provider,scheduled_at,t0,earliest_created,latest_created,raw_count,invalid_count,duplicate_count,N,membership_sha,status,discovery_id REFERENCES fetch_event);
CREATE TABLE IF NOT EXISTS member(cohort_id REFERENCES cohort,address TEXT,network,rank_in_response,base_mint,quote_mint,dex_id,created_at,baseline_r_usd REAL,baseline_evidence_id REFERENCES fetch_event,reported_name,PRIMARY KEY(cohort_id,address),UNIQUE(network,address));
CREATE TABLE IF NOT EXISTS observation(cohort_id,address,h INTEGER,attempt_id INTEGER,target_at,observed_at,fetch_id REFERENCES fetch_event,read_status,reserve_usd REAL,volume_h1 REAL,buys_h1,sells_h1,migration_to,dex_id,PRIMARY KEY(cohort_id,address,h,attempt_id),FOREIGN KEY(cohort_id,address) REFERENCES member);
CREATE TABLE IF NOT EXISTS summary(cohort_id REFERENCES cohort,h,T,universe,version,A,B,U,N,coverage,lower,upper,known_only,pair_count,median_change,as_of,source_hash,PRIMARY KEY(cohort_id,h,T,universe,version));
"""


def connect(state):
    Path(state).mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(Path(state) / "cohorts.sqlite")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    return db


def insert(db, table, row):
    marks = ",".join("?" for _ in row)
    return db.execute(
        f"INSERT INTO {table} ({','.join(row)}) VALUES ({marks})", tuple(row.values())
    ).lastrowid
