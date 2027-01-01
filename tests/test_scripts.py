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


@mock_aws
def test_movefile_cli_prints_error_when_bucket_is_empty(movefile, capsys):
    # bucketName is "" in the committed script, so it fails and prints the error
    movefile.moveFile()
    assert capsys.readouterr().out.strip() != ""


def test_movefile_runs_as_script():
    result = subprocess.run([sys.executable, os.path.join(HERE, "movefile")], capture_output=True, text=True)
    assert result.returncode == 0
