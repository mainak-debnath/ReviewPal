# Design decisions

Each entry records what was chosen, why, and what it costs.

## Fixed pipeline instead of an autonomous agent
A review has known steps: parse, retrieve, generate, verify, validate, post. Plain
code orchestrates them, which keeps model calls bounded and each step testable.
**Cost:** the model cannot ask for more context when it needs it. Revisit once an
evaluation set can measure whether that improves results.

## Interleaved context from three retrieval strategies
Same-file, semantic and lexical results take turns filling the context budget.
Concatenating them let the first two crowd out semantic matches.
**Alternative:** score-based fusion such as reciprocal rank fusion. Interleaving
needs no comparable scores and no tuning. **Cost:** a weak match can take a slot.

## Precision over recall
Every generated comment gets a second model call, and unverifiable ones are
dropped. Noisy reviewers get ignored. **Cost:** more model calls, and some real
issues are lost.

## The verifier sees what the generator saw
It receives the same retrieved code and standards, so findings that depend on
other files can be checked. The lower of the two confidence scores is kept.
**Cost:** longer verification prompts, and one doubtful score can block a real
issue. The same model does both steps, so they can share blind spots.

## Evaluation with seeded edits
Each case edits one demo repository and is scored by place and keyword. Coding
standards are left out so they cannot describe the bug.
**Alternative:** a second model as judge, which costs more calls and needs checking
itself. **Cost:** keyword matching can miscount, and 24 cases in one small project
only reveal large differences.

## Hard limits on every review
At most 20 diff sections of 200 lines are reviewed, with 5 candidate comments each
going to verification. That caps a review at 120 model calls, not counting embeddings
and retries, whatever the PR size.
Files left out are named in the posted review. Limits count sections rather than
tokens because each section costs a request, which is the scarcer quota.
**Cost:** files late in the PR's order are the ones cut, regardless of importance,
and a long hunk may be split in the middle of a function.

## Partial reviews are posted and marked incomplete
If some diff sections fail (for example on a rate limit), the successful comments
are posted, the review says it is incomplete, and the run exits non-zero.
**Alternative:** all or nothing, which would waste the model calls already spent.

## Repeat comments are detected by line content
Each posted comment carries a hidden hash of its file path and line text. Line
numbers shift between pushes and model wording varies, so neither is reliable.
**Cost:** identical lines in one file share a hash, so a later comment on the
second one is suppressed. Editing a line makes it eligible again. The whole PR is
still re-analysed on every push.
