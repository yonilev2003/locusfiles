# Cost probe (task B0): three runs that are not part of any registered question set

These three questions exist only to measure what one benchmark run costs in tokens, turns and time on corpus C1,
so batches can be sized. They are not scored, not
registered, and never appear in a result table. Costs are taken from the harness's own token counts; the account
meter delta is recorded beside them but is confounded by other work on the same account.

    python bench/harness/run_arm.py --arm N --qid P1 --questions bench/probe/questions.json \
        --corpus /home/user/bench-corpora/c1 --out <runs dir>
