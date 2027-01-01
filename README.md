# Aws_python_scripts

Two boto3 scripts from when I was learning the AWS SDK in early 2024. Neither has a `.py` extension, so run them as `python3 S3`.

```bash
python3 -m pip install -r requirements.txt
```

Credentials come from the usual places (`aws configure`, environment variables, instance role). Don't put keys in the files.

## S3

Creates one private bucket in `us-west-1`.

```bash
python3 S3
```

The bucket name is `yourName` plus today's date as `monthdayyear`, for example `yourName1222024`. Edit `bucketName` before running it, because S3 bucket names have to be lowercase and `yourName` isn't.

## movefile

Moves objects from one prefix to another directory inside the same bucket: copy each object, then delete the original. It uses the default boto3 credentials. Try a dry run first, since it deletes the source objects.

```bash
python3 movefile --bucket my-bucket --source-prefix inbox/ --destination archive --dry-run
python3 movefile --bucket my-bucket --source-prefix inbox/ --destination archive
```

Each argument falls back to an environment variable if you leave it out. Arguments on the command line win if both are set.

| Argument | Environment variable |
| --- | --- |
| `--bucket` | `S3_BUCKET` |
| `--source-prefix` | `S3_SOURCE_PREFIX` |
| `--destination` | `S3_DESTINATION_DIR` |

The script checks all three before contacting S3. The source prefix can't be empty (that would match the whole bucket), and the source and destination can't overlap. Include the trailing slash in `inbox/` if you mean that folder; `inbox` also matches keys like `inbox-old/a.txt`.

It still flattens subfolders, so `inbox/a.txt` and `inbox/sub/a.txt` would both go to `archive/a.txt`. Before moving anything it now checks for duplicate filenames and existing objects at the destination, and stops without changing anything if it finds either. Empty folder objects that the S3 console creates are left where they are.

## Tests

```bash
python3 -m pip install pytest moto
python3 -m pytest -q
```

The tests use [moto](https://github.com/getmoto/moto) to fake S3, so they don't need AWS credentials. They cover creating the bucket, the generated bucket name, and `movefile` copying objects to the new prefix and deleting the originals. For `movefile` they also cover command-line arguments, environment variables, invalid input and dry runs.

## TODO

- Take the bucket name and region for `S3` from the command line instead of hardcoding them.
