"""Command line flags."""



def test_command_line_flags(capsys):
    from firefox_theme_installer.__main__ import main, parse_args

    opts = parse_args(["app", "-platform", "offscreen", "~/Downloads/RealFire.ZIP", "--smoke-test"])
    assert opts["import_path"] == "~/Downloads/RealFire.ZIP" and opts["smoke_test"] and not opts["version"]
    assert parse_args(["app", "notes.txt"])["import_path"] is None
    assert main(["app", "--version"]) == 0
    assert capsys.readouterr().out.startswith("Firefox Theme Installer ")
