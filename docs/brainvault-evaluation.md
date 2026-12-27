# BrainVault demo evaluation

Run `python -m bench.brainvault_recall_eval` from the repository root. The
report shows the retrieved memory IDs and pass or fail for each query. Four
cases check whether the expected memory appears in the top three results. One
checks that a query with no relevant memory returns no result.

This is a small synthetic regression set for the offline demo's lexical recall.
It does not evaluate the HippocampAI retrieval engine, answer quality, semantic
paraphrases, privacy, or LongMemEval performance. Add independent examples and
compare with an external benchmark before making quality claims.

To preview a saved export without sending any records to an API, run
`python restore_from_usb.py --vault-dir PATH --dry-run`. The command prompts for
the passphrase and prints the number of records and records with text. It does
not test whether the server would accept a restore or detect duplicates.

## Five-minute offline walkthrough

Install Python 3.11 and run the following in a private terminal. Use a new folder for each demo.

```sh
python -m pip install cryptography requests
python demo_brainvault.py --vault-dir demo-a
python restore_from_usb.py --vault-dir demo-a --inspect
python restore_from_usb.py --vault-dir demo-a --only 1 --edit 1 --save-copy demo-b
python restore_from_usb.py --vault-dir demo-b --dry-run
```

Copy demo-b to another machine and repeat the final command there. Use the same
passphrase. Inspection shows plaintext. Repeat --only to include more rows or use
--drop with --save-copy. Copies retain the passphrase. Edits leave earlier exports
intact. Choose --file explicitly when recovering an older snapshot. A wrong password
and damaged ciphertext can both prevent opening the file. Re-importing can duplicate
records. The API recreates memories with a 365-day TTL and new IDs.

```mermaid
flowchart LR
    Demo --> Vault[Encrypted file]
    API --> Export --> Vault
    Vault --> Inspect --> Copy[Edited snapshot]
    Copy --> Preview --> Restore --> API
```

The offline demo uses lexical recall. The full service uses HippocampAI and its
configured data stores. The team added the portable workflow and evaluation here.
For live sync use the synchronous app privately on loopback port 8000.
Its memory routes accept caller IDs. Keep that port inaccessible to other users.
For a single owner install fastapi, uvicorn and requests. Set BRAINVAULT_OWNER
and a random BRAINVAULT_TOKEN with at least 32 ASCII characters, then run
`uvicorn brainvault_gateway:create_app --factory --host 127.0.0.1 --port 8071`.
Set BRAINVAULT_GATEWAY and HIPPOCAMP_API_URL to http://127.0.0.1:8071
in the client with the same token. Use --user-id matching the owner for export.
The gateway only covers get and remember. Separate backends are needed for
mutually untrusted users. Export checks the user and session and rejects 1,001
or more returned rows. The backend may apply its own limits or expiry filters.

## LongMemEval Oracle

Install rank-bm25 and run `python -m bench.brainvault_longmem PATH_TO_JSON` on
[longmemeval_oracle.json](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned).
This run excluded 30 abstention or unlabeled cases. A hit means at least one
annotated evidence turn appeared in the first three results.

| Method | Hits / 470 | Mean ms including index construction | Mean context words |
| --- | ---: | ---: | ---: |
| Empty context | 0 | 0 | 0 |
| Demo | 300 | 1.544 | 682.3 |
| HippocampAI BM25 | 397 | 3.250 | 351.5 |

Oracle supplies relevant sessions. Timings depend on hardware. Words approximate
context size. Generated answer quality, billed tokens and full hybrid search remain
unmeasured. The selection experiment is a separate rule-based test and leaves the
existing demo gate active.
