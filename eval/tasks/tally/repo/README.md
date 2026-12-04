# tally

Totals time-tracking entries per project.

```
$ cat week.txt
# week 10
2026-03-02 website 1h30m
2026-03-02 api 45m
2026-03-03 website 2h

$ python -m tally week.txt
api      0h45m
website  3h30m
total    4h15m
```

Each line is `DAY PROJECT DURATION`. Durations use `h` and `m`, like `2h`, `45m`, or `1h30m`.
