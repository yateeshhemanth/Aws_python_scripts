import datetime
import importlib.machinery
import importlib.util
import os
import subprocess
import sys

import boto3
import pytest
from moto import mock_aws

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def aws_credentials(monkeypatch):
    # moto shouldn't pick up real credentials or a real profile
    for key in ("S3_BUCKET", "S3_SOURCE_PREFIX", "S3_DESTINATION_DIR"):
        monkeypatch.delenv(key, raising=False)
    for key in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-1")


@pytest.fixture
def s3_script():
    return load("S3")


@pytest.fixture
def movefile():
    return load("movefile")


@mock_aws
def test_create_bucket_in_us_west_1(s3_script, capsys):
    s3_script.s3Bucket("my-test-bucket-123").createS3Bucket()
    assert "S3 bucket creation Successful!" in capsys.readouterr().out

    client = boto3.client("s3", region_name="us-west-1")
    names = [b["Name"] for b in client.list_buckets()["Buckets"]]
    assert "my-test-bucket-123" in names
    location = client.get_bucket_location(Bucket="my-test-bucket-123")
    assert location["LocationConstraint"] == "us-west-1"
    acl = client.get_bucket_acl(Bucket="my-test-bucket-123")
    public = [g for g in acl["Grants"] if g["Grantee"].get("URI", "").endswith("AllUsers")]
    assert public == []


@mock_aws
def test_create_bucket_prints_error_instead_of_raising(s3_script, capsys):
    # creating the same bucket twice fails, and the script prints the error
    s3_script.s3Bucket("my-test-bucket-123").createS3Bucket()
    capsys.readouterr()
    s3_script.s3Bucket("my-test-bucket-123").createS3Bucket()
    out = capsys.readouterr().out
    assert "Successful" not in out
    assert out.strip() != ""


def test_bucket_name_uses_month_day_year(s3_script):
    assert s3_script.bucket_name_for(datetime.datetime(2024, 12, 2)) == "yourName1222024"


def test_s3_cli_runs(s3_script):
    # the name it builds has capitals, so it prints the error and exits 0
    result = subprocess.run([sys.executable, os.path.join(HERE, "S3")], capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout.strip() != ""


def put(client, bucket, key, body=b"data"):
    client.put_object(Bucket=bucket, Key=key, Body=body)


def keys(client, bucket):
    resp = client.list_objects_v2(Bucket=bucket)
    return sorted(o["Key"] for o in resp.get("Contents", []))


@mock_aws
def test_move_objects_copies_then_deletes_source(movefile):
    client = boto3.client("s3", region_name="us-west-1")
    client.create_bucket(Bucket="files-bucket", CreateBucketConfiguration={"LocationConstraint": "us-west-1"})
    put(client, "files-bucket", "inbox/a.txt", b"aaa")
    put(client, "files-bucket", "inbox/sub/b.txt", b"bbb")
    put(client, "files-bucket", "other/c.txt", b"ccc")

    resource = boto3.resource("s3", region_name="us-west-1")
    movefile.move_objects(resource.Bucket("files-bucket"), "inbox/", "archive")

    assert keys(client, "files-bucket") == ["archive/a.txt", "archive/b.txt", "other/c.txt"]
    assert client.get_object(Bucket="files-bucket", Key="archive/a.txt")["Body"].read() == b"aaa"
    assert client.get_object(Bucket="files-bucket", Key="archive/b.txt")["Body"].read() == b"bbb"


@mock_aws
def test_move_objects_with_no_matches_does_nothing(movefile):
    client = boto3.client("s3", region_name="us-west-1")
    client.create_bucket(Bucket="files-bucket", CreateBucketConfiguration={"LocationConstraint": "us-west-1"})
    put(client, "files-bucket", "other/c.txt")

    resource = boto3.resource("s3", region_name="us-west-1")
    movefile.move_objects(resource.Bucket("files-bucket"), "inbox/", "archive")

    assert keys(client, "files-bucket") == ["other/c.txt"]


def run_movefile(*args, env=None):
    return subprocess.run(
        [sys.executable, os.path.join(HERE, "movefile"), *args],
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    )


@pytest.fixture
def bucket():
    with mock_aws():
        client = boto3.client("s3", region_name="us-west-1")
        client.create_bucket(
            Bucket="files-bucket",
            CreateBucketConfiguration={"LocationConstraint": "us-west-1"},
        )
        put(client, "files-bucket", "inbox/a.txt", b"aaa")
        put(client, "files-bucket", "other/c.txt", b"ccc")
        yield client


def set_move_env(monkeypatch, bucket="files-bucket", source="inbox/", destination="archive"):
    monkeypatch.setenv("S3_BUCKET", bucket)
    monkeypatch.setenv("S3_SOURCE_PREFIX", source)
    monkeypatch.setenv("S3_DESTINATION_DIR", destination)


def test_cli_arguments_move_objects(movefile, bucket, capsys):
    result = movefile.main([
        "--bucket", "files-bucket",
        "--source-prefix", "inbox/",
        "--destination", "archive/",
    ])
    assert result == 0
    assert keys(bucket, "files-bucket") == ["archive/a.txt", "other/c.txt"]
    assert bucket.get_object(Bucket="files-bucket", Key="archive/a.txt")["Body"].read() == b"aaa"
    assert "moved 1 object(s)" in capsys.readouterr().out


def test_cli_uses_environment_fallback(movefile, bucket, monkeypatch):
    set_move_env(monkeypatch)
    assert movefile.main([]) == 0
    assert keys(bucket, "files-bucket") == ["archive/a.txt", "other/c.txt"]


def test_cli_arguments_override_environment(movefile, bucket, monkeypatch):
    set_move_env(monkeypatch, bucket="wrong-bucket", source="other/", destination="unused")
    result = movefile.main([
        "--bucket", "files-bucket",
        "--source-prefix", "inbox/",
        "--destination", "archive",
    ])
    assert result == 0
    assert keys(bucket, "files-bucket") == ["archive/a.txt", "other/c.txt"]


def test_cli_argument_can_be_mixed_with_environment(movefile, bucket, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "files-bucket")
    monkeypatch.setenv("S3_SOURCE_PREFIX", "inbox/")
    assert movefile.main(["--destination", "archive"]) == 0
    assert keys(bucket, "files-bucket") == ["archive/a.txt", "other/c.txt"]


def test_cli_missing_settings_fail_before_creating_client(movefile, monkeypatch, capsys):
    def unexpected_client(*args, **kwargs):
        pytest.fail("should validate inputs before creating an S3 client")

    monkeypatch.setattr(movefile.boto3, "resource", unexpected_client)
    with pytest.raises(SystemExit) as exc:
        movefile.main([])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    for name in ("--bucket", "--source-prefix", "--destination"):
        assert name in err


@pytest.mark.parametrize(
    "option,value",
    [
        ("--bucket", ""),
        ("--bucket", "ab"),
        ("--bucket", "a" * 64),
        ("--bucket", "MyBucket"),
        ("--bucket", "s3://files-bucket"),
        ("--bucket", "-files-bucket"),
        ("--bucket", "files--.bucket..com"),
        ("--bucket", "192.168.0.1"),
        ("--source-prefix", ""),
        ("--source-prefix", "   "),
        ("--source-prefix", " inbox/"),
        ("--source-prefix", "inbox/\n"),
        ("--destination", ""),
        ("--destination", "/"),
        ("--destination", "/archive"),
        ("--destination", "archive\nbad"),
        ("--destination", "a" * 1025),
        ("--destination", "inbox"),
        ("--destination", "inbox/"),
        ("--destination", "inbox/sub"),
    ],
)
def test_cli_rejects_invalid_arguments(movefile, bucket, monkeypatch, capsys, option, value):
    set_move_env(monkeypatch)
    with pytest.raises(SystemExit) as exc:
        movefile.main([f"{option}={value}"])
    assert exc.value.code == 2
    assert capsys.readouterr().err
    assert keys(bucket, "files-bucket") == ["inbox/a.txt", "other/c.txt"]


def test_cli_rejects_invalid_environment(movefile, bucket, monkeypatch, capsys):
    set_move_env(monkeypatch, bucket="Invalid_Bucket")
    with pytest.raises(SystemExit) as exc:
        movefile.main([])
    assert exc.value.code == 2
    assert "invalid bucket name" in capsys.readouterr().err
    assert keys(bucket, "files-bucket") == ["inbox/a.txt", "other/c.txt"]


def test_cli_rejects_source_inside_destination(movefile, bucket, monkeypatch):
    set_move_env(monkeypatch, source="archive/inbox/", destination="archive")
    with pytest.raises(SystemExit) as exc:
        movefile.main([])
    assert exc.value.code == 2


def test_cli_dry_run_leaves_objects_unchanged(movefile, bucket, monkeypatch, capsys):
    set_move_env(monkeypatch)
    assert movefile.main(["--dry-run"]) == 0
    assert keys(bucket, "files-bucket") == ["inbox/a.txt", "other/c.txt"]
    assert "would move inbox/a.txt -> archive/a.txt" in capsys.readouterr().out


def test_cli_does_not_overwrite_existing_destination(movefile, bucket, monkeypatch, capsys):
    put(bucket, "files-bucket", "archive/a.txt", b"keep me")
    set_move_env(monkeypatch)
    assert movefile.main([]) == 1
    assert "refusing to overwrite" in capsys.readouterr().err
    assert keys(bucket, "files-bucket") == ["archive/a.txt", "inbox/a.txt", "other/c.txt"]
    assert bucket.get_object(Bucket="files-bucket", Key="archive/a.txt")["Body"].read() == b"keep me"


def test_cli_duplicate_filenames_move_nothing(movefile, bucket, monkeypatch):
    put(bucket, "files-bucket", "inbox/sub/a.txt", b"another")
    set_move_env(monkeypatch)
    assert movefile.main([]) == 1
    assert keys(bucket, "files-bucket") == [
        "inbox/a.txt", "inbox/sub/a.txt", "other/c.txt"
    ]


def test_cli_missing_bucket_returns_error(movefile, bucket, monkeypatch, capsys):
    set_move_env(monkeypatch, bucket="does-not-exist-bucket")
    assert movefile.main([]) == 1
    assert "NoSuchBucket" in capsys.readouterr().err


def test_cli_skips_console_folder_markers(movefile, bucket, monkeypatch):
    put(bucket, "files-bucket", "inbox/", b"")
    set_move_env(monkeypatch)
    assert movefile.main([]) == 0
    assert keys(bucket, "files-bucket") == ["archive/a.txt", "inbox/", "other/c.txt"]


def test_movefile_runs_as_script():
    result = run_movefile()
    assert result.returncode == 2
    assert "missing --bucket" in result.stderr

    result = run_movefile("--help")
    assert result.returncode == 0
    assert "S3_DESTINATION_DIR" in result.stdout
