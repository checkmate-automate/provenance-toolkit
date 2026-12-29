# Forward verification of published examples

Run `python -m provenance run studies/forward-verification` from the checkout. Use `--pdf` with the optional PDF dependency for a printable summary. This is a known-answer check. Each case names its procedure and supplies its inputs and independently recorded expected output. The suite never selects a procedure by testing alternatives.

## Coverage

- The first four entries use the decimal message representatives in [X9.62 Annex J transcriptions](../recycled-secrets/snapshot/data/x962_annexJ.csv) converted to 20-byte hex. All four are the same digest. The check uses the three bytes of the [RFC 3174 §7.3](https://www.rfc-editor.org/rfc/rfc3174.txt) reference message abc. Agreement is a consistency check only. The test suite cross-checks each expected digest against the pinned CSV.
- [RFC 5869 Appendix A](https://www.rfc-editor.org/rfc/rfc5869.html#appendix-A) supplies seven public HKDF test cases. Each gives two checks, the extract result PRK and final output OKM. The expansion uses the computed PRK. Tests include empty inputs, default salt and outputs longer than a single digest.

This adapter does not determine how any input was chosen, establish historical authorship, or verify the generation of any curve parameter. SHA-1 is supported for historical test vectors.

## New public test studies

Use a new folder with a study.json containing `{"format":"mechanism-v1","title":"My test vectors"}`. Provide vectors.json as a nonempty array of cases. This example uses one published reference message.

```json
[
  {
    "document": "RFC 3174",
    "location": "7.3 TEST1",
    "procedure": "SHA-1",
    "inputs": {"message":"616263"},
    "expected": {"digest":"a9993e364706816aba3e25717850c26c9cd0d89d"}
  }
]
```

Each document and location pair must be unique. Byte strings use even-length hex without spaces or a prefix. Empty strings are valid input bytes. Supported names are SHA-1, SHA-256, SHA-384 and SHA-512, with the HKDF- prefix for RFC 5869. HKDF requires ikm, salt, info and integer length in bytes. An explicit null salt means RFC default. Use PRK and/or OKM in expected. The implementation limits each output to 1–1024 bytes. Use only public test material. All inputs are written to evidence exports.

The bundled study pins vectors.json with source_sha256. For a new study that field is optional. When present it is the SHA-256 of the exact file bytes. The general expected-count regression gates still apply when configured.

## Outcomes

| Status | Meaning |
| --- | --- |
| Reproduced | All bytes of this field agree. |
| Contradicted | Computed and recorded bytes differ. Check the transcription and declared procedure. |
| Underspecified | A required input is absent. |
| Unverified | The named procedure is unsupported. |

Validate checks format and inputs. Run and report export each comparison to forward.csv, evidence.json and the SQLite forward table. The HTML report shows the full bytes in expandable rows. Exit code 0 means all checks matched, 1 indicates invalid input or a failed regression gate, 2 indicates a mismatch, and 3 indicates incomplete verification without a mismatch. A mismatch takes precedence over missing inputs. Codes 2 and 3 still produce reports.
