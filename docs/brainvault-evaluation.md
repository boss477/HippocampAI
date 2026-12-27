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
