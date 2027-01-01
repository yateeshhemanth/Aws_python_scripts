# AWS Python Scripts

Two small Python scripts that use Boto3 to work with Amazon S3. The files do not have a `.py` extension, but they can be run directly with Python.

## Setup

```bash
python3 -m pip install boto3
```

Do not store AWS credentials in this repository.

## `S3`: create a private bucket

```bash
python3 S3
```

This script creates a private S3 bucket in `us-west-1` using the default Boto3 credential chain. Configure credentials beforehand, for example with `aws configure` or AWS environment variables.

The generated bucket name starts with `yourName` followed by the current date. S3 bucket names must be lowercase, so change the bucket-name prefix before running the script.

## `movefile`: move objects

This script is incomplete and should not be run until it is corrected:

- `awsAccessKeyId`, `awsSecretAccessKey`, `bucketName`, and `directoryName` are empty.
- It refers to `destinationDirectory`, which is not defined.

Once configured, it lists objects under the source prefix, copies each object to the destination prefix in the same bucket, and deletes the source object. **This script cannot undo deletion of the source object.** Use the default AWS credential chain rather than adding credentials to the file.
