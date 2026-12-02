from pathlib import Path

from mtl_parking.config import DEFAULT_DATABASE_URL, load_settings, read_dotenv


def test_dotenv_reader(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text('# comment\n\nDATABASE_URL="postgresql://a@b/c"\nRAW_DATA_DIR=/x\nnot a pair\n')
    assert read_dotenv(env) == {"DATABASE_URL": "postgresql://a@b/c", "RAW_DATA_DIR": "/x"}


def test_environment_wins_over_dotenv(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("RAW_DATA_DIR=/from-file\nDATABASE_PASSWORD_FILE=/run/secrets/pw\n")
    s = load_settings({"RAW_DATA_DIR": "/from-env"}, dotenv=env)
    assert s.raw_dir == Path("/from-env")
    assert s.database_password_file == Path("/run/secrets/pw")
    assert s.database_url == DEFAULT_DATABASE_URL
