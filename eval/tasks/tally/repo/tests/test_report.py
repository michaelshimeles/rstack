from tally.entries import Entry
from tally.report import render, totals_by_project


def test_totals_by_project():
    entries = [Entry("d1", "web", 30), Entry("d2", "api", 15), Entry("d2", "web", 60)]
    assert totals_by_project(entries) == {"api": 15, "web": 90}


def test_render():
    entries = [Entry("d1", "web", 30), Entry("d2", "api", 15)]
    assert render(entries) == "api    0h15m\nweb    0h30m\ntotal  0h45m"
