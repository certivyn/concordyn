# Development notes: what broke, and the fix

Problems found while building Concordyn, how they showed up, and the fix. Each fix has a test.

| Problem | How it showed up | Fix |
|---|---|---|
| ProtoScreen's hold-out was too small for subgroup checks | The 500-patient hold-out has 61 eligible patients, so no subgroup could reach 30 eligible on both sides of a comparison. Every FNR gap would have been skipped. | The reference pack uses all 3,500 synthetic patients (423 eligible). ProtoScreen's frozen hold-out is untouched. |
| A reference value in a test was wrong | One interval test failed: it expected a lower bound of 0.0026 for 6/7 vs 2/7. | Checked against statsmodels, which agreed with Concordyn (0.0582). The remembered value was wrong, not the code. Every reference value in the tests is now checked against statsmodels. |
| Equal rates hid the comparison | On the precise run, every group's FNR was 0, and the "largest gap" line disappeared, which read as "not checked". | The comparison now picks two different groups, so equal rates show a gap of 0. |
| Windows line endings would break things | A Windows checkout can turn `\n` into `\r\n`, which changes file checksums and shifts every citation position by one character per line. | `.gitattributes` keeps `\n`, and the reader and checksum code also turn `\r\n` into `\n`. A test copies the pack with Windows line endings and checks that it still verifies. |
| The schema check would fail for no reason | Comparing the exact JSON Schema text would fail on a newer Pydantic that formats schemas slightly differently. | The test compares the contract (field names, required fields, allowed values). A separate check confirms that renaming a field is still caught. |
| MCP tests could hide CLI tests | The tests skip themselves when FastMCP is missing. Because they shared a file with the CLI tests, those would have been skipped too. | Separate test files, so the CLI tests always run. |
| v2 changed the fingerprint of v1 data | The compatibility test found that v1 records got a new input fingerprint in v2, because the new empty schema 1.1 fields were included in the hash. The numbers were identical, but the fingerprint no longer identified the same input. | Empty new-in-1.1 fields are left out of the hash, so v1.0 data keeps exactly the fingerprint Concordyn 1.0 gave it. A test checks this against the 1.0 reports. |
| The pack README could break the pack | Adding a README after writing checksums made the pack fail verification, and a rebuild would have deleted it. | The build script writes the README too. Two rebuilds from scratch give identical files. |
