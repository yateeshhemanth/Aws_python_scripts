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

Meant to move objects from one prefix to another inside the same bucket: copy each object, then delete the original.

It doesn't work as committed. `bucketName`, `directoryName` and `destinationDirectory` are empty, and it builds its own client from `awsAccessKeyId` / `awsSecretAccessKey` instead of the default credential chain. I added `destinationDirectory = ""` so it at least gets past the `NameError`, but it still won't do anything useful until those values are filled in.

If you do get it running, remember it deletes the source objects after copying them.

## TODO

- Take the bucket name and region for `S3` from the command line instead of hardcoding them.
- Make `movefile` read its settings from arguments or environment variables, and add a dry-run flag before it deletes anything.
