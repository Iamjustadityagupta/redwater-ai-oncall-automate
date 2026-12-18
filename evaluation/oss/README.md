# Pinned optional-field benchmark

The five source snapshots are unmodified Python modules from the installed upstream distributions. Each directory includes its distribution's license files. See [sources.json](sources.json) for package versions, source paths, exact SHA-256 pins and the independent I/O examples provided to the repair function.

| Project | Distribution | Selected lookup |
|---|---|---|
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | jsonschema 4.26.0 | Minimum number of matching array elements |
| [pytest](https://github.com/pytest-dev/pytest) | pytest 9.2.0 | Number of passed outcomes |
| [packaging](https://github.com/pypa/packaging) | packaging 26.4 | Description character set |
| [Pygments](https://github.com/pygments/pygments) | Pygments 2.21.0 | Formatter style |
| [referencing](https://github.com/python-jsonschema/referencing) | referencing 0.37.0 | Optional schema identifier |

Run `python -S -m evaluation.cross_repo` from the project root. The harness verifies each byte hash and mutates one real mapping lookup to a mandatory subscript. Only the failing expression, local variable name and three behavior examples go to the shared rule. The omitted-field example supplies the expected default. This tests whether the rule can reconstruct the right form and preserve explicit values when given an oracle.

The grader checks seven separate inputs per expression, including null, a Boolean, zero and an unrelated key. It compares the patched full-module AST with the original AST. The source is parsed as data. No package import, native execution of proposed changes, upstream test suite, repository-wide diagnosis or original upstream defect is claimed. The snapshots represent five distinct repositories, two maintained by the same organization.
