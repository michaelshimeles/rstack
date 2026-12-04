from tally.cli import main


def test_prints_report(tmp_path, capsys):
    path = tmp_path / "week.txt"
    path.write_text("2026-03-02 website 1h30m\n2026-03-03 website 30m\n")
    assert main([str(path)]) == 0
    assert "website  2h00m" in capsys.readouterr().out


def test_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "missing.txt")]) == 2
    assert capsys.readouterr().err.startswith("error: ")
