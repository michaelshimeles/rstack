from tally.entries import Entry, read_entries


def test_reads_entries_and_skips_comments():
    lines = ["# week 10\n", "\n", "2026-03-02 website 1h30m\n", "2026-03-02 api 45m\n"]
    assert read_entries(lines) == [
        Entry("2026-03-02", "website", 90),
        Entry("2026-03-02", "api", 45),
    ]
